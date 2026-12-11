import os, sys, pickle as _pk
from contextlib import redirect_stdout
dn = open(os.devnull, 'w')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c23_resolver as R
import main
main.ConstraintChecker._print = lambda s, m: None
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
res = R.resolve_c23(sol, data, alns)
print('FINAL', res)
print('conflicts:', R._detect_c23(sol))
