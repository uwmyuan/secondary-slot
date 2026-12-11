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
R._recalculate_all_times = _recalculate_all_times
sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
C, v = 0.0, 1.0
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
confs = R._detect_c23(sol)
print('N2,3 fp=', sol.first_position.get(('N2', 3)))
occ = R._occupied(sol)
print('(3,2,1) in occ:', (3, 2, 1) in occ)
print('conflicts:', [(c, t, [(cc, pp) for cc, pp, _ in it]) for c, t, it in confs])

for rnd in range(60):
    base = R._counts(sol, data)
    if base['c23'] == 0:
        break
    confs = R._detect_c23(sol)
    if not confs:
        break
    improved = False
    for (stack, t, items) in confs:
        if stack != (2, 4):
            continue
        for (c, pos, ptype) in items:
            print('  PROC', c, 'ptype', ptype, 'in_fp', c in sol.first_position, 'in_sp', c in sol.second_position)
            if c in sol.first_position:
                cur2 = R._counts(sol, data)
                tried = 0
                for yi in range(1, 9):
                    sjmax = 5 if yi <= 4 else 3
                    for sj in range(1, sjmax):
                        np = (yi, sj, 1)
                        if np in occ or np == sol.first_position[c]:
                            continue
                        tried += 1
                        b = R._snap(sol)
                        acc = R._try_mut(sol, data, alns, lambda: R._mut_move_first(sol, data, alns, c, np), cur2)
                        if acc:
                            print('    ACCEPT', c, '->', np, R._counts(sol, data))
                            improved = True
                            break
                    if improved:
                        break
                print('    tried', tried, 'np for', c)
                if improved:
                    break
        if improved:
            break
    if not improved:
        print('NO IMPROVEMENT round', rnd)
        break
print('FINAL', R._counts(sol, data))
