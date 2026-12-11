import os, sys, pickle as _pk
from contextlib import redirect_stdout
dn = open(os.devnull, 'w')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c23_resolver as R
import main
main.ConstraintChecker._print = lambda self, m: None
from main import (_recalculate_all_times, _resolve_c24, _global_c24_reassign, _fix_c23_by_position,
                 _fix_same_l_n1_c23, _enforce_position_uniqueness, _ensure_locked_initial_positions,
                 _place_unassigned, _unified_total_violations, _detect_stacking_violations)
sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
C, v = 0.0, 1.0
_recalculate_all_times(sol, data, alns, C, v)
with redirect_stdout(dn):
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
print('BASE', R._counts(sol, data))

def trial(name, fn):
    s = R._snap(sol)
    ok = fn()
    if not ok:
        R._rest(sol, s); print(name, 'INFEASIBLE'); return
    print(name, R._counts(sol, data))
    R._rest(sol, s)

trial('M2,11->(1,1,1) sec', lambda: R._mut_move_second(sol, data, alns, ('M2', 11), (1, 1, 1)))
trial('M2,11->(1,2,1) sec', lambda: R._mut_move_second(sol, data, alns, ('M2', 11), (1, 2, 1)))
trial('M2,11->(3,3,1) sec', lambda: R._mut_move_second(sol, data, alns, ('M2', 11), (3, 3, 1)))
trial('N2,3->(3,2,1) fst', lambda: R._mut_move_first(sol, data, alns, ('N2', 3), (3, 2, 1)))
trial('N2,3->(4,4,1) fst', lambda: R._mut_move_first(sol, data, alns, ('N2', 3), (4, 4, 1)))

# Direct resolver-internal test
base0 = R._counts(sol, data)
acc = R._try_mut(sol, data, alns, lambda: R._mut_move_first(sol, data, alns, ('N2', 3), (3, 2, 1)), base0)
print('RESOLVER _try_mut N2,3->(3,2,1) accepted=', acc, 'state=', R._counts(sol, data))
