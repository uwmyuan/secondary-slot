import os, sys, pickle as _pk
from contextlib import redirect_stdout
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c23_resolver as R
from main import (_recalculate_all_times, _resolve_c24, _global_c24_reassign, _fix_c23_by_position, _fix_same_l_n1_c23,
                 _enforce_position_uniqueness, _ensure_locked_initial_positions, _place_unassigned,
                 _unified_total_violations, _detect_stacking_violations, _recalculate_all_times, ConstraintChecker)
dn = open(os.devnull, 'w')
sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
C, v = 0.0, 1.0
_recalculate_all_times(sol, data, alns, C, v)
with redirect_stdout(dn):
    for rnd in range(50):
        total = _unified_total_violations(sol, data, C)
        if total == 0: break
        prog = False
        if _ensure_locked_initial_positions(sol, data): prog = True
        if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v): prog = True
        if _detect_stacking_violations(sol, C) and _resolve_c24(sol, data, alns, C, v): prog = True
        _fix_c23_by_position(sol, data, alns, C, v); _fix_same_l_n1_c23(sol, data, alns, C, v)
        _enforce_position_uniqueness(sol, data, alns, C, v)
        if _detect_stacking_violations(sol, C) and _global_c24_reassign(sol, data, alns, C, v): prog = True
        if _unified_total_violations(sol, data, C) >= total and not prog: break

print("BASE:", R._counts(sol, data))
confs = R._detect_c23(sol)
for cf in confs: print("  conflict", cf)

def trial(label, mut_fn):
    s = R._snap(sol)
    ok = mut_fn()
    if not ok:
        R._rest(sol, s)
        print(f"  {label}: INFEASIBLE")
        return
    cnt = R._counts(sol, data)
    print(f"  {label}: c23={cnt['c23']} c24={cnt['c24']} c21={cnt['c21']} sec={cnt['sec']}  ACCEPT={R._better(cnt, base)}")
    R._rest(sol, s)

base = R._counts(sol, data)

# Conflict 3: M2,11 second relocation to every port tier-1 slot
print("\n== M2,11 second relocation ==")
best = None
for yi in range(1,5):
    for sj in range(1,5):
        np=(yi,sj,1)
        s=R._snap(sol)
        if R._mut_move_second(sol,data,alns,('M2',11),np):
            cnt=R._counts(sol,data)
            if best is None or (cnt['c23'],cnt['c24'])<(best[0]['c23'],best[0]['c24']):
                best=(cnt,np)
        R._rest(sol,s)
print("  BEST M2,11 second move:", best)

# Conflict 3: N2,3 first relocation to every free tier-1
print("\n== N2,3 first relocation ==")
best=None
occ=R._occupied(sol)
for yi in range(1,9):
    sjmax=5 if yi<=4 else 3
    for sj in range(1,sjmax):
        np=(yi,sj,1)
        if np in occ: continue
        s=R._snap(sol)
        if R._mut_move_first(sol,data,alns,('N2',3),np):
            cnt=R._counts(sol,data)
            if best is None or (cnt['c23'],cnt['c24'])<(best[0]['c23'],best[0]['c24']):
                best=(cnt,np)
        R._rest(sol,s)
print("  BEST N2,3 first move:", best)
