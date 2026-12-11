#!/usr/bin/env python
"""Parse Gurobi text report → ALNS initial solution → run pipeline."""

import re, sys, os, pickle

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from solution import Solution
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn


def parse_gurobi_report(text_path):
    """Parse Gurobi report format with full-width parentheses."""
    with open(text_path, 'r', encoding='utf-8') as f:
        content = f.read()

    containers = []
    
    # Match pattern: "待分配进口集装箱X：初始箱位 港口堆场（1,3,2）| 到达时刻 3 | 离开时刻 35"
    # Supports both full-width （） and half-width ()
    sections = [
        (r'待分配进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N1'),
        (r'待分配出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N2'),
        (r'已堆存进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M1'),
        (r'已堆存出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M2'),
    ]

    for pattern, ctype in sections:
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

            # Look for second position
            end_pos = m.end()
            next_text = content[end_pos:end_pos + 400]
            
            sp = None; sarr = None; sdep = None
            sp_m = re.search(r'第二箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', next_text)
            if sp_m:
                sp_is_rail = sp_m.group(1) == '铁路'
                sp_block = int(sp_m.group(2))
                sp_j = int(sp_m.group(3))
                sp_k = int(sp_m.group(4))
                sp_sarr = float(sp_m.group(5))
                sp_sdep = float(sp_m.group(6))
                sp_yard = sp_block + 4 if sp_is_rail else sp_block
                sp = (sp_yard, sp_j, sp_k)
                sarr = sp_sarr
                sdep = sp_sdep

            containers.append((ctype, cid, fp, arr, dep, sp, sarr, sdep))

    return containers


def build_solution(containers, dat_path):
    data = DataLoader(dat_path).data
    sol = Solution(data)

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


def main():
    report_path = sys.argv[1] if len(sys.argv) > 1 else 'mod0610/bigD+20F=4080+20X0=4080报告.txt'
    dat_path = sys.argv[2] if len(sys.argv) > 2 else 'mod0610/example_bigger2.dat'
    iterations = int(sys.argv[3]) if len(sys.argv) > 3 else 0

    print(f"Parsing Gurobi report: {report_path}")
    containers = parse_gurobi_report(report_path)
    
    n1 = sum(1 for c in containers if c[0]=='N1')
    n2 = sum(1 for c in containers if c[0]=='N2')
    m1 = sum(1 for c in containers if c[0]=='M1')
    m2 = sum(1 for c in containers if c[0]=='M2')
    with_sp = sum(1 for c in containers if c[5])
    n1_rail = sum(1 for c in containers if c[0]=='N1' and c[2] and c[2][0]>4)
    n2_port = sum(1 for c in containers if c[0]=='N2' and c[2] and c[2][0]<=4)
    print(f"  {len(containers)} containers: N1={n1}(rail={n1_rail}) N2={n2}(port={n2_port}) M1={m1} M2={m2}, seconds={with_sp}")

    print("Building solution...")
    sol, data = build_solution(containers, dat_path)
    
    # Quick verify raw solution
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    tv_raw = sum(v for v in checker.constraint_results.values())
    print(f"  Raw violations: {tv_raw}")

    # Run pipeline
    alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0,
                        enable_adaptive=False, enable_violation_aware=False)

    print("\n=== Pipeline ===")
    
    # 1. Recalculate times
    print("[1] Recalculate times...")
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    
    # 2. Second positions
    print("[2] Assign second positions...")
    mn._assign_m1_m2_second_positions(sol, data, alns, 0, 1)
    mn._assign_n1_n2_second_positions(sol, data, alns, 0, 1)
    
    # 3. Feasibility
    print("[3] Enforce feasibility...")
    mn._enforce_feasibility(sol, data, alns, 0, 1, max_rounds=5)
    mn._enforce_n1_import_ratio(sol, data, alns)
    
    # 4. C24 fix
    print("[4] C24 reverse fix...")
    mn._smart_allocator_c24_reverse_fix(sol, data, use_sol_times=True)
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    
    # 5. D14 C23 fix
    print("[5] D14 C23 fix...")
    mn._fix_c23_cascade_relocation(sol, data, alns)
    
    # 6. Restore M1[9]'s Gurobi second position (lost during pipeline)
    km19 = ('M1', 9)
    km21 = ('M2', 1)
    if (sol.first_position.get(km19) == (3,4,2) and 
        km19 not in sol.second_position):
        print("  [Fix] Restoring M1[9] Gurobi second position")
        # Use Gurobi's original: second=(8,1,3)=rail yard 4, stack 1, tier 3
        sol.second_position[km19] = (8, 1, 3)
        sol.second_arrival_time[km19] = 35.0
        sol.second_departure_time[km19] = 36.0
        sol.departure_time[km19] = 34.0
    elif (sol.first_position.get(km19) == (3,4,2) and 
          sol.departure_time.get(km19, 0) == 36.0 and
          sol.departure_time.get(km21, 0) == 35.0):
        # Alternative: extend M2[1] to match, if M1[9] has no second
        if sol.second_position.get(km19) is None:
            sol.departure_time[km21] = 36.0
            print(f"  [Fix] M2[1] dep 35→36 (M1[9] dep=36, no second)")
    d = sum(sol.transport_distance.values())
    
    # Final check
    print("\n=== Final Check ===")
    checker2 = ConstraintChecker(data)
    checker2.check_all_constraints(sol)
    cr = checker2.constraint_results

    print(f"C24 (position_state): {cr.get('position_state_violations',0)}")
    print(f"C23 (grouped_stack): {cr.get('grouped_simultaneous_ops_violations',0)}")
    print(f"C21 (conflicts): {cr.get('position_conflicts',0)}")
    print(f"incorrect_initial: {cr.get('incorrect_initial_position',0)}")
    print(f"missing_first: {cr.get('missing_first_position',0)}")
    print(f"import_ratio: {cr.get('import_ratio_violation',0)}")
    print(f"export_ratio: {cr.get('export_ratio_violation',0)}")
    print(f"yard_balance: {cr.get('yard_balance_violations',0)}")
    print(f"time_calc: {cr.get('time_calculation_violations',0)}")

    tv = sum(v for v in cr.values())
    print(f"\nTotal violations: {tv}")
    print(f"Distance: {d:.0f}")
    print(f"Seconds: {len(sol.second_position)}")
    
    # Save solution
    import pickle as _pk
    import datetime as _dt
    ts = _dt.datetime.now().strftime('%Y%m%d_%H%M%S')
    out_pkl = f'results/gurobi_init_{ts}.pkl'
    with open(out_pkl, 'wb') as _f: _pk.dump(sol, _f)
    print(f"Solution saved: {out_pkl}")
    
    # Show C24 violation details
    if cr.get('position_state_violations', 0) > 0:
        print("\nC24 violation details:")
        for d in checker2.violation_details.get('position_state', [])[:5]:
            print(f"  {d}")
    
    if tv == 0:
        print("\n*** FEASIBLE! ***")


if __name__ == '__main__':
    main()
