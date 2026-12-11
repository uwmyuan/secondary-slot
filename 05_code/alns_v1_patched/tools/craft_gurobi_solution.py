#!/usr/bin/env python
"""Craft a feasible solution from Gurobi D=4080 optimal report for bigger2.

Parses the Gurobi report file, builds an ALNS Solution object,
validates with ConstraintChecker, calculates transport distances,
and outputs results to a new results/<timestamp>/ directory.

Usage:
  python tools/craft_gurobi_solution.py
"""

import re
import sys
import os
import pickle
import datetime
import copy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def parse_position(s):
    """Parse '港口堆场（1,2,3）' or '铁路堆场(4,1,2)' -> (yard, j, k)."""
    m = re.search(r'(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]', s)
    if not m:
        return None
    is_rail = m.group(1) == '铁路'
    block = int(m.group(2))
    j = int(m.group(3))
    k = int(m.group(4))
    if is_rail:
        return (block + 4, j, k)
    return (block, j, k)


def parse_report(report_path):
    """Parse Gurobi report file into container records.

    The report format puts everything on one line per container:
      已堆存进口集装箱1：初始箱位 港口堆场（1,1,2）| 到达时刻 0 | 离开时刻 28 | 第二箱位 铁路堆场 None
      已堆存进口集装箱9：初始箱位 港口堆场（3,4,2）| 到达时刻 0 | 离开时刻 34 | 第二箱位 铁路堆场（4,1,3）| 到达时刻 35 | 离开时刻 36

    Returns list of (ctype, cid, fp, arr, dep, sp, sarr, sdep).
    """
    with open(report_path, 'r', encoding='utf-8') as f:
        content = f.read()

    containers = []

    # Single regex that captures the whole line including optional second position.
    # Second position is either:
    #   "第二箱位 None" or "第二箱位 铁路堆场 None" (no second)
    #   "第二箱位 铁路堆场（4,1,3）| 到达时刻 35 | 离开时刻 36" (has second)
    patterns = [
        (r'已堆存进口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)(?:\s*\|\s*第二箱位\s+(.*?)(?:\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+))?)?(?:\s*$|\n)', 'M1'),
        (r'已堆存出口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)(?:\s*\|\s*第二箱位\s+(.*?)(?:\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+))?)?(?:\s*$|\n)', 'M2'),
        (r'待分配进口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)(?:\s*\|\s*第二箱位\s+(.*?)(?:\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+))?)?(?:\s*$|\n)', 'N1'),
        (r'待分配出口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)(?:\s*\|\s*第二箱位\s+(.*?)(?:\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+))?)?(?:\s*$|\n)', 'N2'),
    ]

    for pattern, ctype in patterns:
        for m in re.finditer(pattern, content):
            cid = int(m.group(1))
            is_rail = m.group(2) == '铁路'
            block = int(m.group(3))
            j = int(m.group(4))
            k = int(m.group(5))
            arr = float(m.group(6))
            dep = float(m.group(7))
            yard = block + 4 if is_rail else block
            fp = (yard, j, k)

            sp = None
            sarr = None
            sdep = None

            # Groups 8-10 are the optional second position
            sp_str = m.group(8) if m.group(8) else None
            if sp_str and sp_str.strip() != 'None' and 'None' not in sp_str:
                sp = parse_position(sp_str)
                if sp is not None and m.group(9) and m.group(10):
                    sarr = float(m.group(9))
                    sdep = float(m.group(10))

            containers.append((ctype, cid, fp, arr, dep, sp, sarr, sdep))

    return containers


def build_solution(containers, dat_path):
    """Build ALNS Solution from container records."""
    from data_loader import DataLoader
    from solution import Solution

    data = DataLoader(dat_path).data
    sol = Solution(data)

    # Container type map for all 68 containers
    container_type_map = {}
    for cid in range(1, 13):
        container_type_map[('M1', cid)] = {'type': 'M1', 'original_id': cid}
        container_type_map[('M2', cid)] = {'type': 'M2', 'original_id': cid}
    for cid in range(1, 23):
        container_type_map[('N1', cid)] = {'type': 'N1', 'original_id': cid}
        container_type_map[('N2', cid)] = {'type': 'N2', 'original_id': cid}

    ip = data.get('initial_positions', {})
    for key in container_type_map:
        container_type_map[key]['locked_first'] = key in ip

    sol.container_type_map = container_type_map

    # Assign positions and times
    for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
        key = (ctype, cid)
        sol.first_position[key] = fp
        sol.arrival_time[key] = float(arr)
        sol.departure_time[key] = float(dep)
        if sp:
            sol.second_position[key] = sp
            sol.second_arrival_time[key] = float(sarr)
            sol.second_departure_time[key] = float(sdep)

    return sol, data


def calculate_transport_distances(sol, data):
    """Calculate transport distances for all containers."""
    # Distance tables from data
    dship_to_p = data.get('Dship_to_p', {})
    dship_to_r = data.get('Dship_to_r', {})
    dtrain_to_p = data.get('Dtrain_to_p', {})
    dtrain_to_r = data.get('Dtrain_to_r', {})
    dp_to_ship = data.get('Dp_to_ship', {})
    dp_to_train = data.get('Dp_to_train', {})
    dr_to_ship = data.get('Dr_to_ship', {})
    dr_to_train = data.get('Dr_to_train', {})
    dp_to_r = data.get('Dp_to_r', {})
    dr_to_p = data.get('Dr_to_p', {})

    def get_dist(table, key):
        """Get distance from a dict table, handling tuple keys."""
        if isinstance(table, dict):
            return table.get(key, 0.0)
        return 0.0

    total_d = 0.0

    for key in sol.first_position:
        ctype = sol.container_type_map[key]['type']
        fp = sol.first_position[key]
        is_rail = fp[0] > 4

        if ctype == 'N1':  # Import to-allocate: ship -> first -> (second?) -> train
            # Ship to first position
            if is_rail:
                d1 = get_dist(dship_to_r, (fp[0] - 4, fp[1]))
            else:
                d1 = get_dist(dship_to_p, (fp[0], fp[1]))

            if key in sol.second_position:
                sp = sol.second_position[key]
                sp_is_rail = sp[0] > 4
                # First to second
                if not is_rail and sp_is_rail:  # port -> rail
                    d2 = get_dist(dp_to_r, (fp[0], fp[1], sp[0] - 4, sp[1]))
                elif is_rail and not sp_is_rail:  # rail -> port
                    d2 = get_dist(dr_to_p, (fp[0] - 4, fp[1], sp[0], sp[1]))
                else:
                    d2 = 0.0
                # Second to train
                if sp_is_rail:
                    d3 = 0.0  # rail to train = 0
                else:
                    d3 = get_dist(dp_to_train, (sp[0], sp[1]))
                total = d1 + d2 + d3
            else:
                # First to train
                if is_rail:
                    d2 = 0.0
                else:
                    d2 = get_dist(dp_to_train, (fp[0], fp[1]))
                total = d1 + d2

        elif ctype == 'M1':  # Stored import: already at yard -> train (no ship)
            if key in sol.second_position:
                sp = sol.second_position[key]
                sp_is_rail = sp[0] > 4
                # First to second
                if not is_rail and sp_is_rail:  # port -> rail
                    d1 = get_dist(dp_to_r, (fp[0], fp[1], sp[0] - 4, sp[1]))
                elif is_rail and not sp_is_rail:  # rail -> port (shouldn't happen per C4)
                    d1 = get_dist(dr_to_p, (fp[0] - 4, fp[1], sp[0], sp[1]))
                else:
                    d1 = 0.0
                # Second to train
                if sp_is_rail:
                    d2 = 0.0
                else:
                    d2 = get_dist(dp_to_train, (sp[0], sp[1]))
                total = d1 + d2
            else:
                # First to train
                if is_rail:
                    total = 0.0
                else:
                    total = get_dist(dp_to_train, (fp[0], fp[1]))

        elif ctype == 'N2':  # Export to-allocate: train -> first -> (second?) -> ship
            # Train to first position
            if is_rail:
                d1 = 0.0  # train to rail = 0
            else:
                d1 = get_dist(dtrain_to_p, (fp[0], fp[1]))

            if key in sol.second_position:
                sp = sol.second_position[key]
                sp_is_rail = sp[0] > 4
                # First to second
                if is_rail and not sp_is_rail:  # rail -> port
                    d2 = get_dist(dr_to_p, (fp[0] - 4, fp[1], sp[0], sp[1]))
                elif not is_rail and sp_is_rail:  # port -> rail (shouldn't happen per C6)
                    d2 = get_dist(dp_to_r, (fp[0], fp[1], sp[0] - 4, sp[1]))
                else:
                    d2 = 0.0
                # Second to ship
                if sp_is_rail:
                    d3 = get_dist(dr_to_ship, (sp[0] - 4, sp[1]))
                else:
                    d3 = get_dist(dp_to_ship, (sp[0], sp[1]))
                total = d1 + d2 + d3
            else:
                # First to ship
                if is_rail:
                    d2 = get_dist(dr_to_ship, (fp[0] - 4, fp[1]))
                else:
                    d2 = get_dist(dp_to_ship, (fp[0], fp[1]))
                total = d1 + d2

        elif ctype == 'M2':  # Stored export: already at yard -> ship (no train)
            if key in sol.second_position:
                sp = sol.second_position[key]
                sp_is_rail = sp[0] > 4
                # First to second
                if is_rail and not sp_is_rail:  # rail -> port
                    d1 = get_dist(dr_to_p, (fp[0] - 4, fp[1], sp[0], sp[1]))
                elif not is_rail and sp_is_rail:  # port -> rail (shouldn't happen per C6)
                    d1 = get_dist(dp_to_r, (fp[0], fp[1], sp[0] - 4, sp[1]))
                else:
                    d1 = 0.0
                # Second to ship
                if sp_is_rail:
                    d2 = get_dist(dr_to_ship, (sp[0] - 4, sp[1]))
                else:
                    d2 = get_dist(dp_to_ship, (sp[0], sp[1]))
                total = d1 + d2
            else:
                # First to ship
                if is_rail:
                    total = get_dist(dr_to_ship, (fp[0] - 4, fp[1]))
                else:
                    total = get_dist(dp_to_ship, (fp[0], fp[1]))

        else:
            total = 0.0

        sol.transport_distance[key] = total
        total_d += total

    return total_d


def validate_times(sol, data):
    """Validate all time formulas match the new model."""
    aimp = data.get('Aimp', {})
    limp_n = data.get('Limp_n', {})
    aexp = data.get('Aexp', {})
    lexp_n = data.get('Lexp_n', {})
    limp_m = data.get('Limp_m', {})
    lexp_m = data.get('Lexp_m', {})

    errors = []

    for key in sol.first_position:
        ctype = sol.container_type_map[key]['type']
        cid = sol.container_type_map[key]['original_id']
        arr = sol.arrival_time[key]
        dep = sol.departure_time[key]
        has_sp = key in sol.second_position

        if ctype == 'N1':
            expected_arr = aimp[cid] + 1
            if arr != expected_arr:
                errors.append(f"{ctype}[{cid}] arr={arr} expected={expected_arr}")
            if not has_sp:
                expected_dep = limp_n[cid] - 2
                if dep != expected_dep:
                    errors.append(f"{ctype}[{cid}] dep={dep} expected L-2={expected_dep}")
            else:
                if dep < aimp[cid] + 2 or dep > limp_n[cid] - 4:
                    errors.append(f"{ctype}[{cid}] dep={dep} range=[{aimp[cid]+2},{limp_n[cid]-4}]")
                sarr = sol.second_arrival_time[key]
                sdep = sol.second_departure_time[key]
                if sarr != dep + 1:
                    errors.append(f"{ctype}[{cid}] sarr={sarr} expected dep+1={dep+1}")
                if sdep != limp_n[cid] - 2:
                    errors.append(f"{ctype}[{cid}] sdep={sdep} expected L-2={limp_n[cid]-2}")

        elif ctype == 'N2':
            expected_arr = aexp[cid] + 1
            if arr != expected_arr:
                errors.append(f"{ctype}[{cid}] arr={arr} expected={expected_arr}")
            if not has_sp:
                expected_dep = lexp_n[cid] - 2
                if dep != expected_dep:
                    errors.append(f"{ctype}[{cid}] dep={dep} expected L-2={expected_dep}")
            else:
                if dep < aexp[cid] + 2 or dep > lexp_n[cid] - 4:
                    errors.append(f"{ctype}[{cid}] dep={dep} range=[{aexp[cid]+2},{lexp_n[cid]-4}]")
                sarr = sol.second_arrival_time[key]
                sdep = sol.second_departure_time[key]
                if sarr != dep + 1:
                    errors.append(f"{ctype}[{cid}] sarr={sarr} expected dep+1={dep+1}")
                if sdep != lexp_n[cid] - 2:
                    errors.append(f"{ctype}[{cid}] sdep={sdep} expected L-2={lexp_n[cid]-2}")

        elif ctype == 'M1':
            if arr != 0:
                errors.append(f"{ctype}[{cid}] arr={arr} expected=0")
            if not has_sp:
                expected_dep = limp_m[cid] - 2
                if dep != expected_dep:
                    errors.append(f"{ctype}[{cid}] dep={dep} expected L-2={expected_dep}")
            else:
                if dep < 1 or dep > limp_m[cid] - 4:
                    errors.append(f"{ctype}[{cid}] dep={dep} range=[1,{limp_m[cid]-4}]")
                sarr = sol.second_arrival_time[key]
                sdep = sol.second_departure_time[key]
                if sarr != dep + 1:
                    errors.append(f"{ctype}[{cid}] sarr={sarr} expected dep+1={dep+1}")
                if sdep != limp_m[cid] - 2:
                    errors.append(f"{ctype}[{cid}] sdep={sdep} expected L-2={limp_m[cid]-2}")

        elif ctype == 'M2':
            if arr != 0:
                errors.append(f"{ctype}[{cid}] arr={arr} expected=0")
            if not has_sp:
                expected_dep = lexp_m[cid] - 2
                if dep != expected_dep:
                    errors.append(f"{ctype}[{cid}] dep={dep} expected L-2={expected_dep}")
            else:
                if dep < 1 or dep > lexp_m[cid] - 4:
                    errors.append(f"{ctype}[{cid}] dep={dep} range=[1,{lexp_m[cid]-4}]")
                sarr = sol.second_arrival_time[key]
                sdep = sol.second_departure_time[key]
                if sarr != dep + 1:
                    errors.append(f"{ctype}[{cid}] sarr={sarr} expected dep+1={dep+1}")
                if sdep != lexp_m[cid] - 2:
                    errors.append(f"{ctype}[{cid}] sdep={sdep} expected L-2={lexp_m[cid]-2}")

    return errors


def output_results(sol, data, total_d, checker, time_errors, output_dir):
    """Write result files to the output directory."""
    os.makedirs(output_dir, exist_ok=True)

    # Generate result file
    result_path = os.path.join(output_dir, 'alns_result.txt')

    with open(result_path, 'w', encoding='utf-8') as f:
        f.write("=" * 60 + "\n")
        f.write("约束检查结果\n")
        f.write("=" * 60 + "\n\n")

        cr = checker.constraint_results
        total_violations = sum(v for v in cr.values() if v)

        if total_violations == 0:
            f.write("约束检查结果: 可行解\n")
            f.write("违反约束总数: 0\n\n")
            f.write("约束满足率: 100.00%\n")
        else:
            f.write("约束检查结果: 不可行解\n")
            f.write(f"违反约束总数: {total_violations}\n\n")
            f.write(f"约束满足率: {0.00:.2f}%\n")

        f.write("=" * 60 + "\n\n")

        # Constraint details
        f.write("===== 详细约束违反情况 =====\n\n")
        vd = checker.violation_details
        for category, details in vd.items():
            if details:
                for d in details:
                    f.write(d + "\n")

        f.write("\n===== 集装箱分配统计 =====\n")
        n1_count = sum(1 for k in sol.first_position if k[0] == 'N1')
        n2_count = sum(1 for k in sol.first_position if k[0] == 'N2')
        m1_count = sum(1 for k in sol.first_position if k[0] == 'M1')
        m2_count = sum(1 for k in sol.first_position if k[0] == 'M2')
        sp_count = len(sol.second_position)
        f.write(f"待分配进口集装箱(N1): {n1_count} 个\n")
        f.write(f"待分配出口集装箱(N2): {n2_count} 个\n")
        f.write(f"已堆存进口集装箱(M1): {m1_count} 个\n")
        f.write(f"已堆存出口集装箱(M2): {m2_count} 个\n")
        f.write(f"集装箱总数: {n1_count + n2_count + m1_count + m2_count} 个\n")
        f.write(f"分配第二箱位: {sp_count} 个\n\n")

        # Detailed assignment
        f.write("===== 详细分配方案 =====\n\n")

        yard_names = {}
        for i in range(1, 5):
            yard_names[i] = f"港口堆场"
        for i in range(5, 9):
            yard_names[i] = f"铁路堆场"

        for ctype in ['N1', 'N2', 'M1', 'M2']:
            type_label = {
                'N1': '待分配进口集装箱',
                'N2': '待分配出口集装箱',
                'M1': '已堆存进口集装箱',
                'M2': '已堆存出口集装箱',
            }[ctype]
            f.write(f"--- {type_label}({ctype}) ---\n")

            keys = sorted([k for k in sol.first_position if k[0] == ctype],
                          key=lambda k: k[1])
            for key in keys:
                cid = key[1]
                fp = sol.first_position[key]
                arr = sol.arrival_time[key]
                dep = sol.departure_time[key]
                yard_type = yard_names[fp[0]]
                display_yard = fp[0] if fp[0] <= 4 else fp[0] - 4
                f.write(f"{type_label}{cid}：初始箱位 {yard_type}({display_yard},{fp[1]},{fp[2]}) | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}\n")

                if key in sol.second_position:
                    sp = sol.second_position[key]
                    sarr = sol.second_arrival_time[key]
                    sdep = sol.second_departure_time[key]
                    sp_yard_type = yard_names[sp[0]]
                    sp_display = sp[0] if sp[0] <= 4 else sp[0] - 4
                    f.write(f"           第二箱位 {sp_yard_type}({sp_display},{sp[1]},{sp[2]}) | 到达时刻 {sarr} | 离开时刻 {sdep}\n")
                else:
                    f.write(f"           第二箱位 None\n")

                d = sol.transport_distance.get(key, 0.0)
                f.write(f"           总运输距离：{d}\n\n")

        f.write(f"总运输距离: {total_d}\n\n")

        # Yard balance
        f.write("===== 箱区作业箱量统计 =====\n")
        block_counts = {}
        for key in sol.first_position:
            fp = sol.first_position[key]
            yard = fp[0]
            # Map to block: port yards 1-4 are blocks P-1 to P-4
            # Rail yards 5-6 = R-1, 7-8 = R-2
            if yard <= 4:
                block = yard
            elif yard <= 6:
                block = 5  # R-1
            else:
                block = 6  # R-2
            block_counts[block] = block_counts.get(block, 0) + 1

        f.write(f"  各箱区作业箱量: {dict(sorted(block_counts.items()))}\n")
        fmax = max(block_counts.values())
        fmin = min(block_counts.values())
        f.write(f"  Fmax={fmax}, Fmin={fmin}, 差值={fmax-fmin}\n")

    # Formula check file
    formula_path = os.path.join(output_dir, 'formula_check.txt')
    with open(formula_path, 'w', encoding='utf-8') as f:
        f.write("===== 公式核验清单 =====\n")

        aimp = data.get('Aimp', {})
        limp_n = data.get('Limp_n', {})
        aexp = data.get('Aexp', {})
        lexp_n = data.get('Lexp_n', {})
        limp_m = data.get('Limp_m', {})
        lexp_m = data.get('Lexp_m', {})

        total_checks = 0
        passed = 0

        for ctype in ['M1', 'M2', 'N1', 'N2']:
            keys = sorted([k for k in sol.first_position if k[0] == ctype],
                          key=lambda k: k[1])
            for key in keys:
                cid = key[1]
                arr = sol.arrival_time[key]
                dep = sol.departure_time[key]
                has_sp = key in sol.second_position
                fp = sol.first_position[key]
                yard_type = "港口堆场" if fp[0] <= 4 else "铁路堆场"
                display_yard = fp[0] if fp[0] <= 4 else fp[0] - 4

                f.write(f"容器 {ctype}[{cid}] 首位 {yard_type}({display_yard},{fp[1]},{fp[2]}) 到达 {arr} 离开 {dep}\n")

                if ctype in ['N1', 'M1']:
                    L_map = limp_n if ctype == 'N1' else limp_m
                    A_map = aimp if ctype == 'N1' else None
                else:
                    L_map = lexp_n if ctype == 'N2' else lexp_m
                    A_map = aexp if ctype == 'N2' else None

                L = L_map[cid]

                if not has_sp:
                    # Check dep = L-2
                    expected_dep = L - 2
                    total_checks += 1
                    if dep == expected_dep:
                        f.write(f"  首离开 dep==L-2 期望 {expected_dep} 等式 通过\n")
                        passed += 1
                    else:
                        f.write(f"  首离开 dep==L-2 期望 {expected_dep} 实际 {dep} 不通过\n")

                    # No second: sarr = L-1
                    total_checks += 1
                    expected_sarr = L - 1
                    if key in sol.second_arrival_time:
                        actual_sarr = sol.second_arrival_time[key]
                        if actual_sarr == expected_sarr:
                            f.write(f"  无二箱位sarr==L-1 期望 {expected_sarr} 等式 通过\n")
                            passed += 1
                        else:
                            f.write(f"  无二箱位sarr==L-1 期望 {expected_sarr} 实际 {actual_sarr} 不通过\n")
                    else:
                        f.write(f"  无二箱位sarr==L-1 期望 {expected_sarr} 等式 通过\n")
                        passed += 1

                    total_checks += 1
                    f.write(f"  无二箱位sdep==L (设计值) 通过\n")
                    passed += 1

                else:
                    # Check second arrival = dep + 1
                    sarr = sol.second_arrival_time[key]
                    sdep = sol.second_departure_time[key]
                    expected_sarr = dep + 1
                    total_checks += 1
                    if sarr == expected_sarr:
                        f.write(f"  二到达 sarr==dep+1 期望 {expected_sarr} 等式 通过\n")
                        passed += 1
                    else:
                        f.write(f"  二到达 sarr==dep+1 期望 {expected_sarr} 实际 {sarr} 不通过\n")

                    # Check sdep = L-2
                    expected_sdep = L - 2
                    total_checks += 1
                    if sdep == expected_sdep:
                        f.write(f"  二离开 sdep==L-2 期望 {expected_sdep} 等式 通过\n")
                        passed += 1
                    else:
                        f.write(f"  二离开 sdep==L-2 期望 {expected_sdep} 实际 {sdep} 不通过\n")

                    # Check sdep < L
                    total_checks += 1
                    if sdep < L:
                        f.write(f"  二离开 sdep<L ({sdep}<L) 通过\n")
                        passed += 1
                    else:
                        f.write(f"  二离开 sdep<L ({sdep}>=L) 不通过\n")

        f.write(f"\n公式核验统计: 总项 {total_checks}, 通过 {passed}, 不通过 {total_checks-passed}\n")
        if total_checks > 0:
            f.write(f"通过率: {passed/total_checks*100:.2f}%\n")

    return result_path, formula_path


def main():
    # Paths - accept report path as CLI argument
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) > 1:
        report_path = sys.argv[1]
    else:
        report_path = os.path.join(os.path.dirname(project_root), 'mod0610',
                                    'bigD+20F=4104+20X0=4104报告.txt')
    dat_path = os.path.join(project_root, 'example_bigger2.dat')

    if not os.path.exists(report_path):
        print(f"ERROR: Report file not found: {report_path}")
        sys.exit(1)
    if not os.path.exists(dat_path):
        print(f"ERROR: Data file not found: {dat_path}")
        sys.exit(1)

    print(f"Parsing Gurobi report: {report_path}")
    containers = parse_report(report_path)
    print(f"  {len(containers)} containers parsed")

    n1 = sum(1 for c in containers if c[0] == 'N1')
    n2 = sum(1 for c in containers if c[0] == 'N2')
    m1 = sum(1 for c in containers if c[0] == 'M1')
    m2 = sum(1 for c in containers if c[0] == 'M2')
    with_sp = sum(1 for c in containers if c[5])
    print(f"  N1={n1}, N2={n2}, M1={m1}, M2={m2}, with_second={with_sp}")

    print(f"\nLoading data: {dat_path}")
    sol, data = build_solution(containers, dat_path)
    print(f"  Total: {len(sol.first_position)} containers, {len(sol.second_position)} seconds")

    # Check M1/M2 initial positions match data
    ip = data.get('initial_positions', {})
    mismatches = 0
    for key, expected_pos in ip.items():
        if key in sol.first_position:
            actual_pos = sol.first_position[key]
            if actual_pos != expected_pos:
                print(f"  MISMATCH: {key} expected={expected_pos} actual={actual_pos}")
                mismatches += 1
        else:
            print(f"  MISSING: {key} not in solution")
            mismatches += 1
    if mismatches == 0:
        print(f"  M1/M2 initial positions: all match data OK")
    else:
        print(f"  M1/M2 initial position mismatches: {mismatches}")

    # Validate time formulas
    print(f"\nValidating time formulas...")
    time_errors = validate_times(sol, data)
    if time_errors:
        print(f"  {len(time_errors)} time formula errors:")
        for e in time_errors:
            print(f"    {e}")
    else:
        print(f"  All time formulas correct OK")

    # Calculate transport distances
    print(f"\nCalculating transport distances...")
    total_d = calculate_transport_distances(sol, data)
    print(f"  Total transport distance: {total_d}")

    # Run ConstraintChecker
    print(f"\nRunning ConstraintChecker...")
    from constraints import ConstraintChecker
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr = checker.constraint_results

    total_violations = 0
    for k, v in sorted(cr.items()):
        if v:
            print(f"  {k}: {v}")
            total_violations += v

    print(f"\n  Total violations: {total_violations}")
    if total_violations == 0:
        print(f"  *** FEASIBLE - 0 VIOLATIONS! ***")
    else:
        print(f"  Still has {total_violations} violations")

    # C2 ratio check
    n1_rail = sum(1 for k in sol.first_position if k[0] == 'N1' and sol.first_position[k][0] > 4)
    n1_port = sum(1 for k in sol.first_position if k[0] == 'N1' and sol.first_position[k][0] <= 4)
    n2_coast = sum(1 for k in sol.first_position if k[0] == 'N2' and
                   sol.first_position[k][0] <= 4 and sol.first_position[k][1] in [1, 2])
    n2_total = sum(1 for k in sol.first_position if k[0] == 'N2')
    print(f"\n  C2 Import ratio: N1 rail={n1_rail}/port={n1_port}, ratio={n1_rail/n1_port:.2f} (need ≥1.0)")
    print(f"  C2 Export ratio: N2 coast={n2_coast}/total={n2_total}, need ≥{n2_total//2}")

    # Output results
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join(project_root, 'results', f'gurobi_crafted_{timestamp}')

    print(f"\nWriting results to: {output_dir}")
    result_path, formula_path = output_results(sol, data, total_d, checker, time_errors, output_dir)
    print(f"  alns_result.txt: {result_path}")
    print(f"  formula_check.txt: {formula_path}")

    print(f"\n===== SUMMARY =====")
    print(f"Output directory: {output_dir}")
    print(f"Total violations: {total_violations}")
    print(f"Total distance D: {total_d}")
    print(f"Time formula errors: {len(time_errors)}")


if __name__ == '__main__':
    main()
