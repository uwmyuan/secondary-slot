"""Self-contained deadlock diagnosis for N=100.
Dumps its own N=100 pre-repair seed, runs the oracle repair, then brute-forces
ALL single-container relocations to see whether any strictly reduces total hard.
If none exists, the stuck state is a true local minimum for single moves and a
cycle/chain escape is required to break it.
"""
import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from unified_repair import _counts, _snap, _rest, _total_hard

env = dict(os.environ); env['DUMP_PREREP'] = '1'
subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '100', '--no_gurobi'], env=env,
               capture_output=True, text=True)
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
HARD = ['c23', 'c24', 'c21', 'sec', 'miss', 'init', 'time']
cur = _counts(sol, data)
base_total = _total_hard(cur)
print("POST-REPAIR:", cur, "HARD_SUM", base_total)
print("C24 gaps (stacks):", sorted(set(U.detect_c24(sol, data))))
for (st, t, items) in U.detect_c23(sol):
    print(f"  C23 conf stack={st} t={t}: {items}")

best = []
for c in [c for c in sol.first_position if isinstance(sol.first_position[c], tuple)]:
    if c[0] in ('M1', 'M2'):
        continue  # locked, skip arbitrary moves
    orig = sol.first_position[c]
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in range(1, 4):
                np = (yi, sj, sk)
                if np == orig:
                    continue
                s = _snap(sol); sol.first_position[c] = np
                cnt = _counts(sol, data)
                if _total_hard(cnt) < base_total:
                    best.append((_total_hard(cnt), c, np, cnt))
                _rest(sol, s)
for c in [c for c in sol.second_position if isinstance(sol.second_position[c], tuple)]:
    orig = sol.second_position[c]
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in range(1, 4):
                np = (yi, sj, sk)
                if np == orig:
                    continue
                s = _snap(sol); sol.second_position[c] = np
                cnt = _counts(sol, data)
                if _total_hard(cnt) < base_total:
                    best.append((_total_hard(cnt), ('SEC', c), np, cnt))
                _rest(sol, s)

best.sort()
print(f"\nFound {len(best)} single moves that reduce total hard.")
for b in best[:15]:
    print(f"  total={b[0]}  move {b[1]} -> {b[2]}  counts={b[3]}")
if not best:
    print("  >>> NO single move reduces total hard -> true local min (need cycle/chain escape).")
