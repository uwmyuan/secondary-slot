"""Minimal Gurobi injection: first positions only, full pipeline."""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from solution import Solution
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn

def parse_report_1st_only(text_path):
    with open(text_path, encoding='utf-8') as f: content = f.read()
    containers = []
    for pat, ct in [
        (r'待分配进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N1'),
        (r'待分配出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N2'),
        (r'已堆存进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M1'),
        (r'已堆存出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M2'),
    ]:
        for m in re.finditer(pat, content):
            cid = int(m.group(1))
            is_rail = m.group(2) == '铁路'
            b, j, k = int(m.group(3)), int(m.group(4)), int(m.group(5))
            arr, dep = float(m.group(6)), float(m.group(7))
            yard = b + 4 if is_rail else b
            containers.append((ct, cid, (yard, j, k), arr, dep))
    return containers

dat_path = 'mod0610/example_bigger2.dat'
data = DataLoader(dat_path).data

# Try best report: 4080
for report in ['mod0610/bigD+20F=4080+20X0=4080报告.txt', 'mod0610/bigD+20F=4098+20X0=4098报告.txt']:
    print(f"\n{'='*60}")
    print(f"Testing: {report}")
    containers = parse_report_1st_only(report)
    
    sol = Solution(data)
    ctm = {}
    for cid in range(1,13):
        ctm[('M1',cid)] = {'type':'M1','original_id':cid}
        ctm[('M2',cid)] = {'type':'M2','original_id':cid}
    for cid in range(1,23):
        ctm[('N1',cid)] = {'type':'N1','original_id':cid}
        ctm[('N2',cid)] = {'type':'N2','original_id':cid}
    ip = data.get('initial_positions',{})
    for k in ctm: ctm[k]['locked_first'] = k in ip
    sol.container_type_map = ctm

    for ct, cid, fp, arr, dep in containers:
        k = (ct, cid)
        sol.first_position[k] = fp
        sol.arrival_time[k] = arr
        sol.departure_time[k] = dep

    # Use formula times for N-type (Gurobi uses different formula)
    for ct in ['N1','N2']:
        akey = 'Aimp' if ct=='N1' else 'Aexp'
        lkey = 'Limp_n' if ct=='N1' else 'Lexp_n'
        for cid in range(1,23):
            k = (ct, cid)
            if k in sol.first_position:
                A = float(data.get(akey,{}).get(cid,0))
                L = float(data.get(lkey,{}).get(cid,100))
                sol.arrival_time[k] = float(int(A) + 1)
                sol.departure_time[k] = float(int(L) - 2)

    alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0, enable_adaptive=False, enable_violation_aware=False)

    # Pipeline
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    mn._assign_m1_m2_second_positions(sol, data, alns, 0, 1)
    mn._assign_n1_n2_second_positions(sol, data, alns, 0, 1)
    mn._enforce_feasibility(sol, data, alns, 0, 1, max_rounds=5)
    mn._enforce_n1_import_ratio(sol, data, alns)
    mn._smart_allocator_c24_reverse_fix(sol, data, use_sol_times=True)
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    mn._fix_c23_cascade_relocation(sol, data, alns)
    
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr = checker.constraint_results
    tv = sum(v for v in cr.values())
    alns._calculate_transport_distances(sol)
    d = sum(sol.transport_distance.values())
    print(f"C24={cr.get('position_state_violations',0)} C23={cr.get('grouped_simultaneous_ops_violations',0)} C21={cr.get('position_conflicts',0)}")
    print(f"import={cr.get('import_ratio_violation',0)} export={cr.get('export_ratio_violation',0)} yard={cr.get('yard_balance_violations',0)}")
    print(f"Total={tv} D={d:.0f} Seconds={len(sol.second_position)}")
