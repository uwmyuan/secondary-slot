import os, sys, pickle as _pk
from contextlib import redirect_stdout
dn = open(os.devnull, 'w')
sys.path.insert(0, '.')
import c23_resolver as R
import main
main.ConstraintChecker._print = lambda s, m: None
from main import (_resolve_c24, _global_c24_reassign, _detect_stacking_violations,
                 _recalculate_all_times, _fix_c23_by_position, _fix_same_l_n1_c23,
                 _enforce_position_uniqueness, _ensure_locked_initial_positions, _place_unassigned,
                 _unified_total_violations)

sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0
_recalculate_all_times(sol, data, alns, C, v)
print('start c24=', R._counts(sol, data)['c24'])

# Test _resolve_c24 only
s1 = R._snap(sol)
r1 = _resolve_c24(sol, data, alns, C, v)
print('after _resolve_c24: progressed=%s c24=%d' % (r1, R._counts(sol, data)['c24']))
R._rest(sol, s1)

# Test _global_c24_reassign only
s2 = R._snap(sol)
r2 = _global_c24_reassign(sol, data, alns, C, v)
print('after _global_c24_reassign: progressed=%s c24=%d' % (r2, R._counts(sol, data)['c24']))
R._rest(sol, s2)

# Test both in sequence
s3 = R._snap(sol)
_recalculate_all_times(sol, data, alns, C, v)
g = _detect_stacking_violations(sol, C)
if g:
    _resolve_c24(sol, data, alns, C, v)
_g = _detect_stacking_violations(sol, C)
if _g:
    _global_c24_reassign(sol, data, alns, C, v)
print('after resolve+global: c24=%d c23=%d' % (R._counts(sol, data)['c24'], R._counts(sol, data)['c23']))
R._rest(sol, s3)
