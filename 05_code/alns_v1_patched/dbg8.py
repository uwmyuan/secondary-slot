import os, sys, pickle as _pk
from contextlib import redirect_stdout
dn = open(os.devnull, 'w')
sys.path.insert(0, '.')
import c23_resolver as R
import main
main.ConstraintChecker._print = lambda s, m: None
from main import (_recalculate_all_times, _resolve_c24, _global_c24_reassign, _fix_c23_by_position,
                 _fix_same_l_n1_c23, _enforce_position_uniqueness, _ensure_locked_initial_positions,
                 _place_unassigned, _unified_total_violations, _detect_stacking_violations)
sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
C, v = 0.0, 1.0
R._recalculate_all_times = _recalculate_all_times
R._recalculate_all_times(sol, data, alns, C, v)
with redirect_stdout(dn):
    for rnd in range(50):
        total = _unified_total_violations(sol, data, C)
        if total == 0:
            break
        prog = False
        if _ensure_locked_initial_positions(sol, data):
            prog = True
        if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v):
            prog = True
        if _detect_stacking_violations(sol, C) and _resolve_c24(sol, data, alns, C, v):
            prog = True
        _fix_c23_by_position(sol, data, alns, C, v); _fix_same_l_n1_c23(sol, data, alns, C, v)
        _enforce_position_uniqueness(sol, data, alns, C, v)
        if _detect_stacking_violations(sol, C) and _global_c24_reassign(sol, data, alns, C, v):
            prog = True
        if _unified_total_violations(sol, data, C) >= total and not prog:
            break

print('BASE', R._counts(sol, data))
occ = R._occupied(sol)
# free tier-1 slots
free_t1 = [(yi, sj, 1) for yi in range(1, 9) for sj in (range(1, 5) if yi <= 4 else range(1, 3))
           if (yi, sj, 1) not in occ]
print('free tier-1 count =', len(free_t1))
# test each free slot for N2,3 first move
cur = R._counts(sol, data)
accepted = []
for np in free_t1:
    b = R._snap(sol)
    acc = R._try_mut(sol, data, alns, lambda: R._mut_move_first(sol, data, alns, ('N2', 3), np), cur)
    if acc:
        accepted.append((np, R._counts(sol, data)))
    R._rest(sol, b)
print('N2,3 accepted moves:', len(accepted))
for np, cnt in accepted[:20]:
    print('  ->', np, cnt)
