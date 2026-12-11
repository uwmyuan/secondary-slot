"""Inject full Gurobi solution + fix remaining C24 gap at (3,4,2)"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from solution import Solution
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn

def parse_full(text_path):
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
            is_rail = m.group(2) == '铁路'; b, j, k = int(m.group(3)), int(m.group(4)), int(m.group(5))
            arr, dep = float(m.group(6)), float(m.group(7))
            yard = b + 4 if is_rail else b
            fp = (yard, j, k); ep = m.end(); nt = content[ep:ep+400]
            sp = sarr = sdep = None
            sm = re.search(r'第二箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', nt)
            if sm:
                s_is_rail = sm.group(1) == '铁路'; sb, sj, sk = int(sm.group(2)), int(sm.group(3)), int(sm.group(4))
                sarr, sdep = float(sm.group(5)), float(sm.group(6))
                syard = sb + 4 if s_is_rail else sb; sp = (syard, sj, sk)
            containers.append((ct, cid, fp, arr, dep, sp, sarr, sdep))
    return containers

dat_path = 'mod0610/example_bigger2.dat'
data = DataLoader(dat_path).data

for report in ['mod0610/bigD+20F=4080+20X0=4080报告.txt']:
    containers = parse_full(report)
    sol = Solution(data)
    ctm = {}
    for cid in range(1,13):
        ctm[('M1',cid)]={'type':'M1','original_id':cid}
        ctm[('M2',cid)]={'type':'M2','original_id':cid}
    for cid in range(1,23):
        ctm[('N1',cid)]={'type':'N1','original_id':cid}
        ctm[('N2',cid)]={'type':'N2','original_id':cid}
    ip=data.get('initial_positions',{})
    for k in ctm: ctm[k]['locked_first']=k in ip
    sol.container_type_map=ctm
    for ct,cid,fp,arr,dep,sp,sarr,sdep in containers:
        k=(ct,cid); sol.first_position[k]=fp; sol.arrival_time[k]=arr; sol.departure_time[k]=dep
        if sp: sol.second_position[k]=sp; sol.second_arrival_time[k]=sarr; sol.second_departure_time[k]=sdep

    alns=EnhancedALNS(data,C=0,yard_balance_penalty_weight=20.0,enable_adaptive=False,enable_violation_aware=False)
    
    # Full pipeline
    mn._recalculate_all_times(sol,data,alns,0,1)
    mn._assign_m1_m2_second_positions(sol,data,alns,0,1)
    mn._assign_n1_n2_second_positions(sol,data,alns,0,1)
    mn._enforce_feasibility(sol,data,alns,0,1,max_rounds=5)
    mn._enforce_n1_import_ratio(sol,data,alns)
    mn._smart_allocator_c24_reverse_fix(sol,data,use_sol_times=True)
    mn._recalculate_all_times(sol,data,alns,0,1)
    mn._fix_c23_cascade_relocation(sol,data,alns)
    
    # Try: extend M2[1] dep to cover M1[9]
    k_m2=(('M2',1))
    if sol.departure_time.get(k_m2) is not None and sol.departure_time[k_m2]==35.0:
        sol.departure_time[k_m2]=36.0
        print("Fixed M2[1] dep: 35→36")
    
    checker=ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr=checker.constraint_results
    alns._calculate_transport_distances(sol)
    d=sum(sol.transport_distance.values())
    tv=sum(v for v in cr.values())
    
    print(f"C24={cr.get('position_state_violations',0)} C23={cr.get('grouped_simultaneous_ops_violations',0)} C21={cr.get('position_conflicts',0)}")
    print(f"import={cr.get('import_ratio_violation',0)} export={cr.get('export_ratio_violation',0)} yard={cr.get('yard_balance_violations',0)}")
    print(f"Total={tv} D={d:.0f} Seconds={len(sol.second_position)}")
    
    if cr.get('position_state_violations',0)==0 and cr.get('grouped_simultaneous_ops_violations',0)==0:
        print("*** C24=C23=0! ***")
        # Show violation details
        for k,v in checker.violation_details.items():
            if v:
                for item in v[:3]: print(f"  [{k}] {item}")
