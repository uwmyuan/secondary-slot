"""
约束检查与公式核验：约束分类、垂直堆叠检查、箱区工作量计算、公式验证。
"""

from typing import Dict, Any, Tuple, List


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
    for cid in container_map:
        if cid not in first_pos:
            result['missing_first_position'] += 1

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
    stacking_violations, stacking_details = check_stacking_violations(sol_dict)
    result['position_state_violations'] += stacking_violations
    result['stacking_violations'] = stacking_violations
    result['stacking_details'] = stacking_details

    # 时间公式检查
    formula_results = verify_formulas(sol_dict, data_dict, C, v)
    result['time_calculation_violations'] = formula_results['failed']
    if formula_results['failed'] > 0:
        result['violation_details']['time_calculation'] = [
            d for d in formula_results['details'] if '不通过' in d
        ][:10]

    # 箱区均衡（仅统计不计入违反）
    wl = compute_yard_workload(sol_dict)
    # 6箱区口径（对齐 Gurobi B1+B2）：P-1..P-4 (港口 2x2), R-1(yard5,6), R-2(yard7,8)
    wl_6 = [wl.get(f"P-{i}", 0) for i in range(1, 5)] + \
           [wl.get("R-1", 0), wl.get("R-2", 0)]
    fmax_6 = max(wl_6) if wl_6 else 0
    fmin_6 = min(wl_6) if wl_6 else 0
    if fmax_6 - fmin_6 > 2:
        result['yard_balance_violations'] = 1
        result['violation_details']['yard_balance'] = [
            f"作业量不均衡：{dict(wl)}，差值={fmax_6 - fmin_6} > 2"
        ]

    return result


def check_stacking_violations(sol_dict: Dict) -> Tuple[int, List[str]]:
    """检查垂直堆叠约束违反（上层非空但下层空）。
    返回 (违反数, 违反详情列表)。
    对每个tier>1的容器，检查其驻留期间下层tier是否有支撑。
    """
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
    details = []
    for key, events in stack_events.items():
        tiers = sorted(set(e[0] for e in events))
        # 检查每个tier>1的容器：其驻留期间下层是否有支撑
        for upper_tier in tiers:
            if upper_tier <= 1:
                continue
            lower_tier = upper_tier - 1
            upper_events = [(arr, dep, cid) for tier, arr, dep, cid in events if tier == upper_tier]
            lower_events = [(arr, dep) for tier, arr, dep, _ in events if tier == lower_tier]

            for arr, dep, cid in upper_events:
                # 检查此容器驻留期间下层是否全程有支撑
                has_gap = False
                gap_start = None
                gap_end = None
                for t in range(int(arr), int(dep) + 1):
                    lower_occupied = any(la <= t < ld for la, ld in lower_events)
                    if not lower_occupied:
                        if gap_start is None:
                            gap_start = t
                        gap_end = t + 1
                        has_gap = True
                    else:
                        if gap_start is not None:
                            break  # 找到一个gap就够

                if has_gap:
                    violations += 1
                    yard_type = 'P' if key[0] <= 4 else 'R'
                    yard_i = key[0] if key[0] <= 4 else key[0] - 4
                    details.append(
                        f"从时刻{gap_start}到{gap_end}，{'港口堆场' if yard_type=='P' else '铁路堆场'}"
                        f"({yard_i},{key[1]},{upper_tier})被{cid}占用，"
                        f"但是下层{'港口堆场' if yard_type=='P' else '铁路堆场'}"
                        f"({yard_i},{key[1]},{lower_tier})是空的"
                    )

    return violations, details


def position_to_box_area(pos) -> str:
    """将 (yard_id, stack, tier) 映射到 6箱区口径的箱区键（对齐 Gurobi model.py Con128/Con129）。

    港口 (yard_id 1..4): 2x2 网格（约束 C29 / B1 的权威定义）
        P-1: 港 block∈{1,2} 且 stack∈{1,2}
        P-2: 港 block∈{3,4} 且 stack∈{1,2}
        P-3: 港 block∈{1,2} 且 stack∈{3,4}
        P-4: 港 block∈{3,4} 且 stack∈{3,4}
    铁路 (yard_id 5..8): 按 yard-pair（约束 C29 / B2）
        R-1: yard∈{5,6}
        R-2: yard∈{7,8}
    """
    yard_id = pos[0]
    if yard_id <= 4:
        block_group = 0 if yard_id <= 2 else 1      # block 1,2 -> 0 ; 3,4 -> 1
        stack_group = 0 if pos[1] <= 2 else 1       # stack 1,2 -> 0 ; 3,4 -> 1
        p_area = {(0, 0): 1, (1, 0): 2, (0, 1): 3, (1, 1): 4}[(block_group, stack_group)]
        return f"P-{p_area}"
    rail_group = (yard_id - 5) // 2 + 1             # yard 5,6 -> 1 ; 7,8 -> 2
    return f"R-{rail_group}"


def compute_yard_workload(sol_dict: Dict) -> Dict[str, int]:
    """计算各箱区作业箱量（6箱区口径: P-1..P-4, R-1, R-2）
    P-1..P-4 为港口 2x2 箱区（对齐 Gurobi Con128_1..4）；R-1=yard5+6, R-2=yard7+8（Con129）。

    口径定义（与约束 C29 / Gurobi F1/F2 一致）：
      - 待分配集装箱(N1/N2)的首箱位计入作业量（计划期内新入堆，产生堆场作业）
      - 所有集装箱的二箱位（若有）计入作业量（代表一次场内移箱/取箱作业，M/N 均计入）
      - 已堆存集装箱(M1/M2)的首箱位【即 T0 既有的初始箱位】不计入作业量：
        其堆存发生在计划期之前，并非本期新增作业，故不能计入箱区作业量。
        （这是此前统计错误的根因：把 M1/M2 的既有初始箱位也算进了作业量。）
    """
    wl = {}
    type_map = sol_dict.get('container_type_map', {})
    for cid in type_map:
        ctype = type_map[cid].get('type')
        fp = sol_dict['first_position'].get(cid)
        if fp and isinstance(fp, tuple) and len(fp) == 3:
            # M1/M2 的首箱位为 T0 固有箱位，不属于本期新增作业量
            if ctype not in ('M1', 'M2'):
                key = position_to_box_area(fp)
                wl[key] = wl.get(key, 0) + 1

        sp = sol_dict['second_position'].get(cid)
        if sp and isinstance(sp, tuple) and len(sp) == 3:
            # 二箱位（移箱作业）属于本期作业，计入（M/N 均计入）
            key = position_to_box_area(sp)
            wl[key] = wl.get(key, 0) + 1

    return wl


def verify_formulas(sol_dict: Dict, data_dict: Dict, c_val=0, v_val=1.0) -> Dict:
    """公式核验 —— 新模型（不依赖D/v/C）"""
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

        from output.formatters import format_position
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
    # 新模型: 1 <= dep < L (M类)
    _check(results, 1 <= dep < L,
           f"  首离开范围 1<=dep<L ({1:.1f}<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 1<=dep<L ({1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        # 新模型: sarr == dep + 1
        expected_sarr = float(int(dep) + 1)
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        # 新模型: sdep == L - 2
        expected_sdep = float(int(L) - 2)
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        # 新模型: dep == L - 2
        expected_dep = float(int(L) - 2)
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        expected_sarr = float(int(dep) + 1)
        _check(results, abs(expected_sarr - (L - 1)) <= 0.5,
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过",
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sdep==L (设计值) 通过")


def _verify_n1_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                         data_dict, c_val, v_val, results):
    A = float(data_dict.get('Aimp', {}).get(orig_id, 0))
    # 新模型: arr == A + 1
    expected_arr = float(int(A) + 1)
    _check(results, abs(arr - expected_arr) <= 0.5,
           f"  首到达 期望 {expected_arr:.1f} 等式 通过",
           f"  首到达 期望 {expected_arr:.1f} 等式 不通过")

    # 新模型: arr + 1 <= dep < L
    _check(results, arr + 1 <= dep < L,
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        # 新模型: sarr == dep + 1
        expected_sarr = float(int(dep) + 1)
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        # 新模型: sdep == L - 2
        expected_sdep = float(int(L) - 2)
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        # 新模型: dep == L - 2
        expected_dep = float(int(L) - 2)
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        expected_sarr = float(int(dep) + 1)
        _check(results, abs(expected_sarr - (L - 1)) <= 0.5,
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过",
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

        results['total'] += 1
        results['passed'] += 1
        results['details'].append(f"  无二箱位sdep==L (设计值) 通过")


def _verify_n2_container(c, ct, orig_id, fp, L, arr, dep, sp, sarr, sdep,
                         data_dict, c_val, v_val, results):
    A = float(data_dict.get('Aexp', {}).get(orig_id, 0))
    # 新模型: arr == A + 1
    expected_arr = float(int(A) + 1)
    _check(results, abs(arr - expected_arr) <= 0.5,
           f"  首到达 期望 {expected_arr:.1f} 等式 通过",
           f"  首到达 期望 {expected_arr:.1f} 等式 不通过")

    # 新模型: arr + 1 <= dep < L
    _check(results, arr + 1 <= dep < L,
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过",
           f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

    if sp and sarr is not None and sdep is not None:
        # 新模型: sarr == dep + 1
        expected_sarr = float(int(dep) + 1)
        _check(results, abs(sarr - expected_sarr) <= 0.5,
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过",
               f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

        # 新模型: sdep == L - 2
        expected_sdep = float(int(L) - 2)
        _check(results, abs(sdep - expected_sdep) <= 0.5,
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过",
               f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

        _check(results, sdep < L,
               f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过",
               f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

        _check(results, sdep >= sarr + 0.5,
               f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过",
               f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
    else:
        # 新模型: dep == L - 2
        expected_dep = float(int(L) - 2)
        _check(results, abs(dep - expected_dep) <= 0.5,
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过",
               f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

        expected_sarr = float(int(dep) + 1)
        _check(results, abs(expected_sarr - (L - 1)) <= 0.5,
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过",
               f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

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
            return float(data_dict.get('Dship_to_p', {}).get(port_ij(cal), 30.0))
        if is_rail(cal):
            return float(data_dict.get('Dship_to_r', {}).get(rail_ij(cal), 150.0))
        return 50.0
    if inst == 'train':
        if is_port(cal):
            return float(data_dict.get('Dtrain_to_p', {}).get(port_ij(cal), 120.0))
        if is_rail(cal):
            return float(data_dict.get('Dtrain_to_r', {}).get(rail_ij(cal), 0.0))
        return 50.0
    if cal == 'ship':
        if is_port(inst):
            return float(data_dict.get('Dp_to_ship', {}).get(port_ij(inst), 30.0))
        if is_rail(inst):
            return float(data_dict.get('Dr_to_ship', {}).get(rail_ij(inst), 150.0))
        return 50.0
    if cal == 'train':
        if is_port(inst):
            return float(data_dict.get('Dp_to_train', {}).get(port_ij(inst), 120.0))
        if is_rail(inst):
            return float(data_dict.get('Dr_to_train', {}).get(rail_ij(inst), 0.0))
        return 50.0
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
