import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _resolve_c24, _global_c24_reassign,
                 _fix_c23_by_position, _fix_same_l_n1_c23, _enforce_position_uniqueness,
                 _ensure_locked_initial_positions, _place_unassigned,
                 _unified_total_violations, _recalculate_all_times, ConstraintChecker)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0

# Run the SAME repair loop as test_kick_repair.py (C24 + existing C23 fixers)
_recalculate_all_times(sol, data, alns, C, v)
for rnd in range(50):
    total = _unified_total_violations(sol, data, C)
    if total == 0:
        print(f"converged at round {rnd}")
        break
    progressed = False
    if _ensure_locked_initial_positions(sol, data):
        progressed = True
    if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v):
        progressed = True
    if _detect_stacking_violations(sol, C):
        if _resolve_c24(sol, data, alns, C, v):
            progressed = True
    _fix_c23_by_position(sol, data, alns, C, v)
    _fix_same_l_n1_c23(sol, data, alns, C, v)
    _enforce_position_uniqueness(sol, data, alns, C, v)
    if _detect_stacking_violations(sol, C):
        if _global_c24_reassign(sol, data, alns, C, v):
            progressed = True
    total2 = _unified_total_violations(sol, data, C)
    if total2 >= total and not progressed:
        break

chk = ConstraintChecker(data); chk.check_all_constraints(sol)
print("AFTER REPAIR: grouped_simul(C23)=", chk.constraint_results.get('grouped_simultaneous_ops_violations'),
      "stacking(C24)=", chk.constraint_results.get('stacking_violations'),
      "position_state=", chk.constraint_results.get('position_state_violations'))

def stack_layout(yi, sj):
    print(f"\n=== stack ({yi},{sj}) ===")
    for tier in (1,2,3):
        pos = (yi, sj, tier)
        occ = []
        for c, p in sol.first_position.items():
            if p == pos:
                occ.append(('F', c, sol.arrival_time.get(c,0), sol.departure_time.get(c,0),
                            '2nd' if c in sol.second_position else ''))
        for c, p in sol.second_position.items():
            if p == pos:
                occ.append(('S', c, sol.second_arrival_time.get(c,0), sol.second_departure_time.get(c,0),'2nd'))
        if occ:
            print(f"  tier{tier}: {occ}")

for s in [(5,1),(5,2),(2,4)]:
    stack_layout(s[0], s[1])

# Show all C23 conflicts after repair via direct detection
def detect_c23():
    ev = {}
    for c,p in sol.first_position.items():
        if not isinstance(p,tuple): continue
        ev.setdefault(p,[]).append((c,'F','arr',sol.arrival_time.get(c,0)))
        ev.setdefault(p,[]).append((c,'F','dep',sol.departure_time.get(c,100)))
    for c,p in sol.second_position.items():
        if not isinstance(p,tuple): continue
        ev.setdefault(p,[]).append((c,'S','arr',sol.second_arrival_time.get(c,0)))
        ev.setdefault(p,[]).append((c,'S','dep',sol.second_departure_time.get(c,100)))
    from collections import defaultdict as dd
    sev = dd(list)
    for p,lst in ev.items():
        sev[(p[0],p[1],p[2])].extend(lst)
    conf = []
    for s,lst in sev.items():
        byt = dd(list)
        for (c,kind,etype,t) in lst:
            byt[t].append((c,kind,etype))
        for t,items in byt.items():
            if len(items)>1:
                conf.append((s,t,items))
    return conf

print("\n=== C23 conflicts after repair ===")
for s,t,items in sorted(detect_c23()):
    print("stack",s,"t=",t,items)
