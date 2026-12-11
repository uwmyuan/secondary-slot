import os, sys, pickle as _pk
import main; main.ConstraintChecker._print = lambda s, m: None
from main import _recalculate_all_times
import c23_resolver as R
sys.path.insert(0, '.')

sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0
R._recalculate_all_times = _recalculate_all_times
R._recalculate_all_times(sol, data, alns, C, v)

def c24_gaps():
    chk = main.ConstraintChecker(data); chk.check_all_constraints(sol)
    msgs = chk.violation_details.get('position_state', [])
    gaps = []
    for m in msgs:
        s = str(m)
        if '约束(24)' in s and '下层箱位' in s:
            # parse (yi,sj,tier) empty
            import re
            mm = re.search(r'下层箱位 \((\d+),\s*(\d+),\s*(\d+)\)', s)
            if mm:
                gaps.append((int(mm.group(1)), int(mm.group(2)), int(mm.group(3))))
    return gaps

gaps = c24_gaps()
print('C24 gaps:', len(gaps), gaps)

# For each gap, find the container at (yi,sj,2) [or 3] and move it down to (yi,sj,1)
fixed = 0
for (yi, sj, empty_tier) in sorted(set(gaps)):
    # find occupied upper tiers in this stack
    upper_c = None
    for tk in (3, 2):
        p = (yi, sj, tk)
        for c, pp in sol.first_position.items():
            if pp == p:
                upper_c = (c, tk); break
        if upper_c:
            break
    if upper_c is None:
        print('  gap (%d,%d): no upper container found' % (yi, sj))
        continue
    c, tk = upper_c
    target = (yi, sj, 1)
    cur = R._counts(sol, data)
    s = R._snap(sol)
    # move c to target (tier-1) keeping same first-position stack
    acc = R._try_mut(sol, data, alns, lambda: R._mut_move_first(sol, data, alns, c, target), cur, target='c24')
    if acc:
        fixed += 1
        print('  FIXED (%d,%d): %s %s->%s c24=%d' % (yi, sj, c, (yi,sj,tk), target, R._counts(sol, data)['c24']))
    else:
        R._rest(sol, s)
        print('  BLOCKED (%d,%d): %s (tier %d) move to %s' % (yi, sj, c, tk, target))

print('After direct down-moves: c24=', R._counts(sol, data)['c24'], 'c23=', R._counts(sol, data)['c23'])
