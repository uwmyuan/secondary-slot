"""Quick test: check M1[9] state and try fixes"""
import re, sys, os, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from solution import Solution
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn


def parse_report(text_path):
    with open(text_path, encoding='utf-8') as f: content = f.read()
    containers = []
    for pat, ct in [
        (r'待分配进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+)\s*\|\s*离开时刻\s+(\d+)', 'N1'),
        (r'待分配出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+)\s*\|\s*离开时刻\s+(\d+)', 'N2'),
        (r'已堆存进口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+)\s*\|\s*离开时刻\s+(\d+)', 'M1'),
        (r'已堆存出口集装箱(\d+)：初始箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+(\d+)\s*\|\s*离开时刻\s+(\d+)', 'M2'),
    ]:
        for m in re.finditer(pat, content):
            cid = int(m.group(1))
            is_rail = m.group(2) == '铁路'
            b, j, k = int(m.group(3)), int(m.group(4)), int(m.group(5))
            arr, dep = int(m.group(6)), int(m.group(7))
            yard = b + 4 if is_rail else b
            fp = (yard, j, k)
            ep = m.end()
            nt = content[ep:ep+400]
            sp = sarr = sdep = None
            sm = re.search(r'第二箱位\s*(港口|铁路)堆场[（(](\d+),(\d+),(\d+)[）)]\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', nt)
            if sm:
                s_is_rail = sm.group(1) == '铁路'
                sb, sj, sk = int(sm.group(2)), int(sm.group(3)), int(sm.group(4))
                sarr, sdep = float(sm.group(5)), float(sm.group(6))
                syard = sb + 4 if s_is_rail else sb
                sp = (syard, sj, sk)
            containers.append((ct, cid, fp, arr, dep, sp, sarr, sdep))
    return containers


dat_path = 'mod0610/example_bigger2.dat'
data = DataLoader(dat_path).data

report = 'mod0610/bigD+20F=4080+20X0=4080报告.txt'
containers = parse_report(report)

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

for ct, cid, fp, arr, dep, sp, sarr, sdep in containers:
    k = (ct, cid)
    sol.first_position[k] = fp
    sol.arrival_time[k] = float(arr)
    sol.departure_time[k] = float(dep)
    if sp:
        sol.second_position[k] = sp
        sol.second_arrival_time[k] = sarr
        sol.second_departure_time[k] = sdep

print(f"Loaded: {len(sol.first_position)} first, {len(sol.second_position)} second")

# Check M1[9] specifically
k9 = ('M1', 9)
print(f"M1[9]: first={sol.first_position.get(k9)} dep={sol.departure_time.get(k9)} second={sol.second_position.get(k9)} sarr={sol.second_arrival_time.get(k9)} sdep={sol.second_departure_time.get(k9)}")

# LIGHT pipeline - just recalculate and fix
alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0, enable_adaptive=False, enable_violation_aware=False)

# Only recalculate times (preserve existing deps)
mn._recalculate_all_times(sol, data, alns, 0, 1)

# Check M1[9] again
print(f"M1[9] after recalc: first={sol.first_position.get(k9)} dep={sol.departure_time.get(k9)} second={sol.second_position.get(k9)}")

# Quick verify
checker = ConstraintChecker(data)
checker.check_all_constraints(sol)
cr = checker.constraint_results
tv = sum(v for v in cr.values())
print(f"After recalc only: C24={cr.get('position_state_violations',0)} C23={cr.get('grouped_simultaneous_ops_violations',0)} Total={tv}")

# Try: keep M1[9] second position, extend M2[1] dep to 36
k_m2_1 = ('M2', 1)
old_dep = sol.departure_time.get(k_m2_1)
sol.departure_time[k_m2_1] = old_dep + 1
print(f"M2[1] dep: {old_dep} → {old_dep+1}")
checker2 = ConstraintChecker(data)
checker2.check_all_constraints(sol)
cr2 = checker2.constraint_results
tv2 = sum(v for v in cr2.values())
print(f"After M2[1] dep+1: C24={cr2.get('position_state_violations',0)} C23={cr2.get('grouped_simultaneous_ops_violations',0)} Total={tv2}")
