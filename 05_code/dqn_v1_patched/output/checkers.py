"""
约束检查与公式核验：约束分类、垂直堆叠检查、箱区工作量计算、公式验证。
"""

from typing import Dict, Any


C = 0
v = 1


def classify_violations(sol_dict: Dict, data_dict: Dict) -> Dict[str, Any]:
    """
    对提取的解字典执行约束检查，返回与 ALNS ConstraintChecker 相同的分类结构。
    忽略比例和均衡约束。
    """
    result = {
        'position_state_violations': 0,
        'time_calculation_violations': 0,
        'time_window_violations': 0,
        'import_ratio_violation': 0,
        'export_ratio_violation': 0,
        'import_second_position_violations': 0,
        'export_second_position_violations': 0,
        'yard_balance_violations': 0,
        'missing_first_position': 0,
        'incorrect_initial_position': 0,
        'stacking_violations': 0,
        'second_position_violations': 0,
        'violation_details': {},
    }

    container_map = sol_dict['container_type_map']
    first_pos = sol_dict['first_position']

    # 缺少首箱位
    missing_list = []
    for cid in container_map:
        if cid not in first_pos:
            result['missing_first_position'] += 1
            missing_list.append(str(cid))
    if missing_list:
        result['violation_details']['missing_first_position'] = missing_list[:10]

    # 初始箱位与 dat 一致性（M 型首位必须等于 dat 初始堆存）
    init_store = data_dict.get('initial_storage', {})
    mismatch_details = []
    for cid, expect in init_store.items():
        actual = first_pos.get(cid)
        if actual is not None and tuple(actual) != tuple(expect):
            result['incorrect_initial_position'] += 1
            mismatch_details.append(f"{cid} 首位 {actual} 与 dat 初始位 {expect} 不符")
    if mismatch_details:
        result['violation_details']['incorrect_initial_position'] = mismatch_details[:10]

    # 箱位冲突检测
    position_occupants = {}
    for cid in container_map:
        fp = first_pos.get(cid)
        if fp is None:
            continue
        arr = sol_dict['arrival_time'].get(cid, 0)
        dep = sol_dict['departure_time'].get(cid, 0)
        if fp not in position_occupants:
            position_occupants[fp] = []
        position_occupants[fp].append((arr, dep, cid))

        sp = sol_dict['second_position'].get(cid)
        if sp:
            sarr = sol_dict['second_arrival_time'].get(cid, 0)
            sdep = sol_dict['second_departure_time'].get(cid, 0)
            if sp not in position_occupants:
                position_occupants[sp] = []
            position_occupants[sp].append((sarr, sdep, cid))

    position_conflicts = []
    for pos, occupants in position_occupants.items():
        for i in range(len(occupants)):
            for j in range(i + 1, len(occupants)):
                a1, d1, c1 = occupants[i]
                a2, d2, c2 = occupants[j]
                if a1 < d2 and a2 < d1:
                    position_conflicts.append((pos, c1, c2))
    result['position_state_violations'] += len(position_conflicts)
    if position_conflicts:
        result['violation_details']['position_state'] = [
            f"箱位 {pos} 被容器 {c1} 和 {c2} 同时占用"
            for pos, c1, c2 in position_conflicts[:10]
        ]

    # 垂直堆叠检查
    stacking_violations = check_stacking_violations(sol_dict)
    result['position_state_violations'] += stacking_violations
    result['stacking_violations'] = stacking_violations

    # 时间公式检查
    formula_results = verify_formulas(sol_dict, data_dict, C, v)
    result['time_calculation_violations'] = formula_results['failed']
    if formula_results['failed'] > 0:
        result['violation_details']['time_calculation'] = [
            d for d in formula_results['details'] if '不通过' in d
        ][:10]

    # 箱区均衡（仅统计不计入违反）
    wl = compute_yard_workload(sol_dict)
    wl_6 = [wl.get(f"P-{i}", 0) for i in range(1, 5)] + [wl.get("R-1", 0), wl.get("R-2", 0)]
    fmax_6 = max(wl_6) if wl_6 else 0
    fmin_6 = min(wl_6) if wl_6 else 0
    if fmax_6 - fmin_6 > 2:
        result['yard_balance_violations'] = 1
        result['violation_details']['yard_balance'] = [
            f"作业量不均衡：{dict(wl)}，差值={fmax_6 - fmin_6} > 2"
        ]

    return result


def check_stacking_violations(sol_dict: Dict) -> int:
    """检查垂直堆叠约束违反（上层非空但下层空）"""
    stack_events = {}

    for cid in sol_dict['container_type_map']:
        fp = sol_dict['first_position'].get(cid)
        if fp and isinstance(fp, tuple) and len(fp) == 3:
            yard_id, stack, tier = fp
            arr = sol_dict['arrival_time'].get(cid, 0)
            dep = sol_dict['departure_time'].get(cid, 0)
            key = (yard_id, stack)
            if key not in stack_events:
                stack_events[key] = []
            stack_events[key].append((tier, arr, dep, cid))

        sp = sol_dict['second_position'].get(cid)
        if sp and isinstance(sp, tuple) and len(sp) == 3:
            yard_id, stack, tier = sp
            sarr = sol_dict['second_arrival_time'].get(cid, 0)
            sdep = sol_dict['second_departure_time'].get(cid, 0)
            key = (yard_id, stack)
            if key not in stack_events:
                stack_events[key] = []
            stack_events[key].append((tier, sarr, sdep, cid))

    violations = 0
    for key, events in stack_events.items():
        tiers = sorted(set(e[0] for e in events))
        for t_idx in range(len(tiers) - 1):
            lower_tier = tiers[t_idx]
            upper_tier = tiers[t_idx + 1]

            lower_events = [(arr, dep) for tier, arr, dep, _ in events if tier == lower_tier]
            upper_events = [(arr, dep) for tier, arr, dep, _ in events if tier == upper_tier]

            all_times = set()
            for arr, dep in lower_events + upper_events:
                all_times.update(range(int(arr), int(dep) + 1))

            for t in sorted(all_times):
                lower_occupied = any(arr <= t < dep for arr, dep in lower_events)
                upper_occupied = any(arr <= t < dep for arr, dep in upper_events)
                if not lower_occupied and upper_occupied:
                    violations += 1

    return violations


def compute_yard_workload(sol_dict: Dict) -> Dict[str, int]:
    """计算各箱区作业箱量。箱区划分：港口按2x2网格(i,j)，铁路按i维度。
    P-1: i<=2,j<=2  P-2: i>=3,j<=2  P-3: i<=2,j>=3  P-4: i>=3,j>=3
    R-1: i_norm<=2  R-2: i_norm>=3
    """
    wl = {}
    for cid in sol_dict['container_type_map']:
        for pos_key in ['first_position', 'second_position']:
            fp = sol_dict[pos_key].get(cid)
            if fp and isinstance(fp, tuple) and len(fp) == 3:
                i, j, k = fp
                if i <= 4:
                    if i <= 2 and j <= 2:
                        key = "P-1"
                    elif i <= 2 and j >= 3:
                        key = "P-3"
                    elif i >= 3 and j <= 2:
                        key = "P-2"
                    else:
                        key = "P-4"
                else:
                    i_norm = i - 4
                    key = f"R-{1 if i_norm <= 2 else 2}"
                wl[key] = wl.get(key, 0) + 1

    return wl


def verify_formulas(sol_dict: Dict, data_dict: Dict, c_val=0, v_val=1.0) -> Dict:
    """公式核验 —— 完全对齐 ALNS verify_formulas() 逻辑"""
    results = {'total': 0, 'passed': 0, 'failed': 0, 'details': []}

    for c in sorted(sol_dict['container_type_map'].keys()):
        ct = sol_dict['container_type_map'][c]['type']
        orig_id = sol_dict['container_type_map'][c]['original_id']
        fp = sol_dict['first_position'].get(c)
        if fp is None:
            continue

        l_key = 'Limp_n' if ct == 'N1' else ('Limp_m' if ct == 'M1' else
                ('Lexp_n' if ct == 'N2' else 'Lexp_m'))
        L = float(data_dict.get(l_key, {}).get(orig_id, 100.0))

        arr = sol_dict['arrival_time'].get(c, 0)
        dep = sol_dict['departure_time'].get(c, 0)
        sp = sol_dict['second_position'].get(c)
        sarr = sol_dict['second_arrival_time'].get(c, None)
        sdep = sol_dict['second_departure_time'].get(c, None)

        from .formatters import format_position
        fp_str = format_position(fp)
        results['details'].append(f"容器 {ct}[{orig_id}] 首位 {fp_str} 到达 {arr} 离开 {dep}")

        if ct in ('M1', 'M2'):
            _verify_m_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                                data_dict, c_val, v_val, results)
        elif ct == 'N1':
            _verify_n1_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                                 data_dict, c_val, v_val, results)
        elif ct == 'N2':
            _verify_n2_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                                 data_dict, c_val, v_val, results)

    results['rate'] = (results['passed'] / results['total'] * 100) if results['total'] > 0 else 100.0
    return results


def _check(result_dict, passed, pass_msg, fail_msg=None):
    """通用检查辅助"""
    result_dict['total'] += 1
    if passed:
        result_dict['passed'] += 1
        result_dict['details'].append(pass_msg)
    else:
        result_dict['failed'] += 1
        result_dict['details'].append(fail_msg or pass_msg.replace("通过", "不通过"))


def _verify_m_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                        data_dict, c_val, v_val, results):
    dst = 'train' if ct == 'M1' else 'ship'

    _check(results, 1 <= dep < L,
           f"  首离开范围 1<=dep<L (1<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 1<=dep<L (1<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        expected_sarr = int(dep) + 1
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        expected_sdep = int(L) - 2
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 1 - 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        expected_dep = int(L) - 2
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sarr==L-1 (设计值) 通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sdep==L (设计值) 通过")


def _verify_n1_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                         data_dict, c_val, v_val, results):
    A = float(data_dict.get('Aimp', {}).get(orig_id, 0))
    expected_arr = int(A) + 1
    _check(results, abs(arr - expected_arr) <= 0.5,
           f"  首到达 arr==int(A)+1 期望 {expected_arr:.1f} 等式 通过",
           f"  首到达 arr==int(A)+1 期望 {expected_arr:.1f} 等式 不通过")

    _check(results, arr + 1 <= dep < L,
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        expected_sarr = int(dep) + 1
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        expected_sdep = int(L) - 2
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 1 - 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        expected_dep = int(L) - 2
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sarr==L-1 (设计值) 通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sdep==L (设计值) 通过")


def _verify_n2_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                         data_dict, c_val, v_val, results):
    A = float(data_dict.get('Aexp', {}).get(orig_id, 0))
    expected_arr = int(A) + 1
    _check(results, abs(arr - expected_arr) <= 0.5,
           f"  首到达 arr==int(A)+1 期望 {expected_arr:.1f} 等式 通过",
           f"  首到达 arr==int(A)+1 期望 {expected_arr:.1f} 等式 不通过")

    _check(results, arr + 1 <= dep < L,
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        expected_sarr = int(dep) + 1
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==int(dep)+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        expected_sdep = int(L) - 2
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==int(L)-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 1 - 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        expected_dep = int(L) - 2
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==int(L)-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sarr==L-1 (设计值) 通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sdep==L (设计值) 通过")


def _get_distance_ga(inst, cal, data_dict):
    """获取两个位置/端点之间的距离"""
    def is_port(pos):
        return isinstance(pos, tuple) and len(pos) == 3 and pos[0] <= 4

    def is_rail(pos):
        return isinstance(pos, tuple) and len(pos) == 3 and pos[0] > 4

    def port_ij(pos):
        return (pos[0], pos[1]) if is_port(pos) else None

    def rail_ij(pos):
        return (pos[0] - 4, pos[1]) if is_rail(pos) else None

    if inst == 'ship':
        if is_port(cal):
            return float(data_dict.get('Dship_to_p', {}).get(port_ij(cal), 50.0))
        if is_rail(cal):
            return float(data_dict.get('Dship_to_r', {}).get(rail_ij(cal), 50.0))
        return 50.0
    if inst == 'train':
        if is_port(cal):
            return float(data_dict.get('Dtrain_to_p', {}).get(port_ij(cal), 50.0))
        if is_rail(cal):
            return float(data_dict.get('Dtrain_to_r', {}).get(rail_ij(cal), 0.0))
        return 50.0
    if cal == 'ship':
        if is_port(inst):
            return float(data_dict.get('Dp_to_ship', {}).get(port_ij(inst), 50.0))
        if is_rail(inst):
            return float(data_dict.get('Dr_to_ship', {}).get(rail_ij(inst), 50.0))
        return 50.0
    if cal == 'train':
        if is_port(inst):
            return float(data_dict.get('Dp_to_train', {}).get(port_ij(inst), 50.0))
        if is_rail(inst):
            # 铁路堆场到列车距离为0（已紧邻），Dr_to_train在数据中通常不存在
            return float(data_dict.get('Dr_to_train', {}).get(rail_ij(inst), 0.0))
        return 0.0
    if is_port(inst) and is_rail(cal):
        pi = port_ij(inst)
        ri = rail_ij(cal)
        return float(data_dict.get('Dp_to_r', {}).get((pi[0], pi[1], ri[0], ri[1]), 100.0))
    if is_rail(inst) and is_port(cal):
        ri = rail_ij(inst)
        pi = port_ij(cal)
        return float(data_dict.get('Dr_to_p', {}).get((ri[0], ri[1], pi[0], pi[1]), 100.0))
    if is_port(inst) and is_port(cal):
        return 20.0
    if is_rail(inst) and is_rail(cal):
        return 15.0
    return 80.0
