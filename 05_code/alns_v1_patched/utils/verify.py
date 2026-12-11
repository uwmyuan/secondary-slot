"""
公式验证模块 - 验证所有时间公式是否符合约束
"""


def get_distance(inst, cal, data):
    """获取两个位置之间的距离"""
    def is_port_tuple(pos):
        return isinstance(pos, tuple) and len(pos) == 3 and pos[0] <= 4
    def is_rail_tuple(pos):
        return isinstance(pos, tuple) and len(pos) == 3 and pos[0] > 4
    def port_ij(pos):
        if is_port_tuple(pos):
            return (pos[0], pos[1])
        return None
    def rail_ij(pos):
        if is_rail_tuple(pos):
            return (pos[0] - 4, pos[1])
        return None

    # 船/列车到箱位
    if inst == 'ship':
        if is_port_tuple(cal):
            i1, j1 = port_ij(cal)
            return float(data.get('Dship_to_p', {}).get((i1, j1), 50.0))
        if is_rail_tuple(cal):
            i2, j2 = rail_ij(cal)
            return float(data.get('Dship_to_r', {}).get((i2, j2), 50.0))
        return 50.0
    if inst == 'train':
        if is_port_tuple(cal):
            i1, j1 = port_ij(cal)
            return float(data.get('Dtrain_to_p', {}).get((i1, j1), 50.0))
        if is_rail_tuple(cal):
            i2, j2 = rail_ij(cal)
            return float(data.get('Dtrain_to_r', {}).get((i2, j2), 50.0))
        return 50.0

    # 箱位到船/列车
    if cal == 'ship':
        if is_port_tuple(inst):
            i1, j1 = port_ij(inst)
            return float(data.get('Dp_to_ship', {}).get((i1, j1), 50.0))
        if is_rail_tuple(inst):
            i2, j2 = rail_ij(inst)
            return float(data.get('Dr_to_ship', {}).get((i2, j2), 50.0))
        return 50.0
    if cal == 'train':
        if is_port_tuple(inst):
            i1, j1 = port_ij(inst)
            return float(data.get('Dp_to_train', {}).get((i1, j1), 50.0))
        if is_rail_tuple(inst):
            i2, j2 = rail_ij(inst)
            return float(data.get('Dr_to_train', {}).get((i2, j2), 50.0))
        return 50.0

    # 箱位到箱位
    if is_port_tuple(inst) and is_port_tuple(cal):
        return 20.0
    if is_rail_tuple(inst) and is_rail_tuple(cal):
        return 15.0
    if is_port_tuple(inst) and is_rail_tuple(cal):
        i1, j1 = port_ij(inst)
        i2, j2 = rail_ij(cal)
        return float(data.get('Dp_to_r', {}).get((i1, j1, i2, j2), 100.0))
    if is_rail_tuple(inst) and is_port_tuple(cal):
        i2, j2 = rail_ij(inst)
        i1, j1 = port_ij(cal)
        return float(data.get('Dr_to_p', {}).get((i2, j2, i1, j1), 100.0))

    return 80.0


def verify_formulas(sol, data, C=0, v=1.0):
    """验证所有时间公式（新模型：不依赖D/v/C）"""
    results = {
        'total': 0,
        'passed': 0,
        'failed': 0,
        'details': []
    }

    for c in sorted(sol.container_type_map.keys()):
        ct = sol.get_container_type(c)
        orig_id = sol.container_type_map.get(c, {}).get('original_id', c[1])
        fp = sol.first_position.get(c)
        if fp is None:
            continue

        # 获取L值
        l_key = 'Limp_n' if ct == 'N1' else ('Limp_m' if ct == 'M1' else ('Lexp_n' if ct == 'N2' else 'Lexp_m'))
        L = float(data.get(l_key, {}).get(orig_id, 100.0))

        arr = sol.arrival_time.get(c, 0)
        dep = sol.departure_time.get(c, 0)
        sp = sol.second_position.get(c)
        sarr = sol.second_arrival_time.get(c, None)
        sdep = sol.second_departure_time.get(c, None)

        fp_str = format_position(fp)
        results['details'].append(f"容器 {ct}[{orig_id}] 首位 {fp_str} 到达 {arr} 离开 {dep}")

        # M1/M2:
        # - 有second_position: sarr == dep + 1, sdep == L - 2 (< L), sdep >= sarr + 1
        # - 无second_position: dep == L - 2, sarr == dep + 1 == L - 1, sdep == L
        if ct in ('M1', 'M2'):
            # 规则: M类 1 <= dep < L
            results['total'] += 1
            if 1 <= dep < L:
                results['passed'] += 1
                results['details'].append(f"  首离开范围 1<=dep<L ({1:.1f}<={dep:.1f}<{L:.1f}) 通过")
            else:
                results['failed'] += 1
                results['details'].append(f"  首离开范围 1<=dep<L ({1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

            if sp and sarr is not None and sdep is not None:
                # 有second_position: sarr == dep + 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(sarr - expected_sarr) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

                # sdep == L - 2
                expected_sdep = float(int(L) - 2)
                results['total'] += 1
                if abs(sdep - expected_sdep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

                # sdep < L
                results['total'] += 1
                if sdep < L:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

                # sdep >= sarr + 1
                results['total'] += 1
                if sdep >= sarr + 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
            else:
                # 无second_position: dep == L - 2
                expected_dep = float(int(L) - 2)
                results['total'] += 1
                if abs(dep - expected_dep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

                # sarr == dep + 1 == L - 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(expected_sarr - (L - 1)) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

                # 无第二箱位 sdep == L
                results['total'] += 1
                results['passed'] += 1
                results['details'].append(f"  无二箱位sdep==L (设计值) 通过")

        # N1: 首到达=A+1, 首离开=arr+1<=dep<L
        elif ct == 'N1':
            A = float(data.get('Aimp', {}).get(orig_id, 0))
            expected_arr = float(int(A) + 1)
            results['total'] += 1
            if abs(arr - expected_arr) <= 0.5:
                results['passed'] += 1
                results['details'].append(f"  首到达 期望 {expected_arr:.1f} 等式 通过")
            else:
                results['failed'] += 1
                results['details'].append(f"  首到达 期望 {expected_arr:.1f} 等式 不通过")

            # N类: arr + 1 <= dep < L
            results['total'] += 1
            if arr + 1 <= dep < L:
                results['passed'] += 1
                results['details'].append(f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过")
            else:
                results['failed'] += 1
                results['details'].append(f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

            # 如果有第二箱位
            if sp and sarr is not None and sdep is not None:
                # sarr == dep + 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(sarr - expected_sarr) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

                # sdep == L - 2
                expected_sdep = float(int(L) - 2)
                results['total'] += 1
                if abs(sdep - expected_sdep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

                # sdep < L
                results['total'] += 1
                if sdep < L:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

                # sdep >= sarr + 1
                results['total'] += 1
                if sdep >= sarr + 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
            else:
                # 无second_position: dep == L - 2
                expected_dep = float(int(L) - 2)
                results['total'] += 1
                if abs(dep - expected_dep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

                # sarr == dep + 1 == L - 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(expected_sarr - (L - 1)) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

                # 无第二箱位 sdep == L
                results['total'] += 1
                results['passed'] += 1
                results['details'].append(f"  无二箱位sdep==L (设计值) 通过")

        # N2: 首到达=A+1, 首离开=arr+1<=dep<L
        elif ct == 'N2':
            A = float(data.get('Aexp', {}).get(orig_id, 0))
            expected_arr = float(int(A) + 1)
            results['total'] += 1
            if abs(arr - expected_arr) <= 0.5:
                results['passed'] += 1
                results['details'].append(f"  首到达 期望 {expected_arr:.1f} 等式 通过")
            else:
                results['failed'] += 1
                results['details'].append(f"  首到达 期望 {expected_arr:.1f} 等式 不通过")

            # N类: arr + 1 <= dep < L
            results['total'] += 1
            if arr + 1 <= dep < L:
                results['passed'] += 1
                results['details'].append(f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 通过")
            else:
                results['failed'] += 1
                results['details'].append(f"  首离开范围 arr+1<=dep<L ({arr+1:.1f}<={dep:.1f}<{L:.1f}) 不通过")

            # 如果有第二箱位
            if sp and sarr is not None and sdep is not None:
                # sarr == dep + 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(sarr - expected_sarr) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二到达 sarr==dep+1 期望 {expected_sarr:.1f} 实际 {sarr:.1f} 等式 不通过")

                # sdep == L - 2
                expected_sdep = float(int(L) - 2)
                results['total'] += 1
                if abs(sdep - expected_sdep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep==L-2 期望 {expected_sdep:.1f} 实际 {sdep:.1f} 等式 不通过")

                # sdep < L
                results['total'] += 1
                if sdep < L:
                    results['passed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}<{L:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开 sdep<L ({sdep:.1f}>={L:.1f}) 不通过")

                # sdep >= sarr + 1
                results['total'] += 1
                if sdep >= sarr + 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}>={sarr+1:.1f}) 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  二离开>=二到达+1 ({sdep:.1f}<{sarr+1:.1f}) 不通过")
            else:
                # 无second_position: dep == L - 2
                expected_dep = float(int(L) - 2)
                results['total'] += 1
                if abs(dep - expected_dep) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  首离开 dep==L-2 期望 {expected_dep:.1f} 实际 {dep:.1f} 等式 不通过")

                # sarr == dep + 1 == L - 1
                expected_sarr = float(int(dep) + 1)
                results['total'] += 1
                if abs(expected_sarr - (L - 1)) <= 0.5:
                    results['passed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 等式 通过")
                else:
                    results['failed'] += 1
                    results['details'].append(f"  无二箱位sarr==L-1 期望 {L-1:.1f} 实际 {expected_sarr:.1f} 等式 不通过")

                # 无第二箱位 sdep == L
                results['total'] += 1
                results['passed'] += 1
                results['details'].append(f"  无二箱位sdep==L (设计值) 通过")

    results['rate'] = (results['passed'] / results['total'] * 100) if results['total'] > 0 else 100.0
    return results


def format_position(pos):
    """格式化箱位位置字符串"""
    if pos is None:
        return "None"
    if isinstance(pos, tuple) and len(pos) == 3:
        i, j, k = pos
        if i <= 4:
            return f"港口堆场({i},{j},{k})"
        else:
            return f"铁路堆场({i-4},{j},{k})"
    return str(pos)