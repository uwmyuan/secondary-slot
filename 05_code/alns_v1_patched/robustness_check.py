"""Robustness sweep: for several ALNS iteration counts, regenerate a fresh
pre-repair seed (DUMP_PREREP), then run the oracle-driven unified repair and
report the final HARD_SUM. Confirms the all-zero result is not seed-specific."""
import os, sys, re, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None

HARD = ['c23', 'c24', 'c21', 'sec', 'miss', 'init', 'time']

for N in [30, 50, 100, 150]:
    env = dict(os.environ); env['DUMP_PREREP'] = '1'
    r = subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                        '--iterations', str(N), '--no_gurobi'],
                       env=env, capture_output=True, text=True)
    if not os.path.exists('sol_pre_repair_fresh.pkl'):
        print(f"N={N}: [DUMP FAILED] - main.py exit/res"); continue
    sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
    before = U._counts(sol, data)
    U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
    after = U._counts(sol, data)
    hard = sum(after[k] for k in HARD)
    m = re.search(r'总违反数\(硬约束\):\s*(\d+)', r.stdout)
    soft = re.search(r'Fmax - Fmin = (\d+)', r.stdout)
    print(f"N={N:>3}: BEFORE={before}  AFTER={after}  HARD_SUM={hard}  "
          f"pipeline_hard={m.group(1) if m else 'NA'}  softF={soft.group(1) if soft else 'NA'}")
