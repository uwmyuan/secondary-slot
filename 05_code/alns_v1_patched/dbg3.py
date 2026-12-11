import os, sys, pickle as _pk
from contextlib import redirect_stdout
devnull = open(os.devnull, 'w')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c23_resolver as R
from main import (_resolve_c24, _global_c24_reassign, _fix_c23_by_position, _fix_same_l_n1_c23,
                 _enforce_position_uniqueness, _ensure_locked_initial_positions, _place_unassigned,
                 _unified_total_violations, _detect_stacking_violations, _recalculate_all_times, ConstraintChecker)

sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
C, v = 0.0, 1.0
R._recalculate_all_times(sol, data, alns, C, v)
with redirect_stdout(devnull):
    for rnd in range(50):
        total = _unified_total_violations(sol, data, C)
        if total == 0:
            break
        prog = False
        if _ensure_locked_initial_positions(sol, data): prog = True
        if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v): prog = True
        if _detect_stacking_violations(sol, C) and _resolve_c24(sol, data, alns, C, v): prog = True
        _fix_c23_by_position(sol, data, alns, C, v); _fix_same_l_n1_c23(sol, data, alns, C, v)
        _enforce_position_uniqueness(sol, data, alns, C, v)
        if _detect_stacking_violations(sol, C) and _global_c24_reassign(sol, data, alns, C, v): prog = True
        if _unified_total_violations(sol, data, C) >= total and not prog: break

chk = ConstraintChecker(data); chk.check_all_constraints(sol)
print('POST-C24 c23 =', chk.constraint_results['grouped_simultaneous_ops_violations'])
print('N2,3 current pos=', sol.first_position.get(('N2', 3)),
      'arr', sol.arrival_time.get(('N2', 3)), 'dep', sol.departure_time.get(('N2', 3)),
      'has_second=', ('N2', 3) in sol.second_position)

def show(np):
    s = R._snap(sol)
    sol.first_position[('N2', 3)] = np
    R._recalculate_all_times(sol, data, alns, C, v)
    _enforce_position_uniqueness(sol, data, alns, C, v)
    cnt = R._counts(sol, data)
    confs = R._detect_c23(sol)
    print(f'N2,3->{np}  c23={cnt["c23"]} c24={cnt["c24"]} c21={cnt["c21"]} sec={cnt["sec"]}  confs={len(confs)}')
    R._rest(sol, s)

for np in [(3,1,1),(3,2,1),(1,3,1),(4,4,1),(2,3,1),(4,3,1),(1,4,1),(2,2,1),(3,4,1),(4,1,1)]:
    show(np)
