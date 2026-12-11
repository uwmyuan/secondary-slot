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

occ = R._occupied(sol)
# total capacity
total_slots = 0
free_t1 = []
free_t2 = []
free_t3 = []
empty_stacks = []
for yi in range(1, 9):
    sjmax = 5 if yi <= 4 else 3
    for sj in range(1, sjmax):
        used = sum(1 for k in (1, 2, 3) if (yi, sj, k) in occ)
        if used == 0:
            empty_stacks.append((yi, sj))
        for k in (1, 2, 3):
            total_slots += 1
            if (yi, sj, k) not in occ:
                if k == 1:
                    free_t1.append((yi, sj, k))
                elif k == 2:
                    free_t2.append((yi, sj, k))
                else:
                    free_t3.append((yi, sj, k))
print('total slots =', total_slots, 'occupied =', len(occ))
print('free tier-1:', len(free_t1))
print('free tier-2:', len(free_t2))
print('free tier-3:', len(free_t3))
print('empty stacks (no tiers used):', len(empty_stacks), empty_stacks[:20])
# containers needing placement
n_first = len([p for p in sol.first_position.values() if isinstance(p, tuple)])
n_second = len([p for p in sol.second_position.values() if isinstance(p, tuple)])
print('first positions:', n_first, 'second positions:', n_second, 'total placed:', n_first + n_second)
