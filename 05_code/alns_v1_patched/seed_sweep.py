"""seed_sweep.py — Fix N=30, vary ALNS_SEED 0..9, check whether unified_repair
consistently achieves HARD=0."""
import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')

ok = 0; fail = 0; results = []
for seed in range(10):
    env = dict(os.environ)
    env['DUMP_PREREP'] = '1'
    env['PYTHONHASHSEED'] = '0'
    env['ALNS_SEED'] = str(seed)
    subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                    '--iterations', '30', '--no_gurobi'], env=env,
                   capture_output=True, text=True)
    pkl = 'sol_pre_repair_fresh.pkl'
    if not os.path.exists(pkl):
        results.append((seed, "DUMP_FAILED"))
        fail += 1; continue
    sol, data, alns = _pk.load(open(pkl, 'rb'))
    import unified_repair as U
    before = sum(U._counts(sol, data).values())
    U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
    after_cnt = U._counts(sol, data)
    after_sum = U._total_hard(after_cnt)
    status = "OK" if after_sum == 0 else f"RESIDUAL={after_cnt}"
    if after_sum == 0: ok += 1
    else: fail += 1
    results.append((seed, before, after_sum, status))
    print(f"seed={seed:>3}  before={before}  after_hard={after_sum}  {status}")

print(f"\n=== SUMMARY: OK={ok}/{ok+fail}  FAIL={fail}/{ok+fail} ===")
for r in results:
    print(f"  seed={r[0]:>3}  {r[-1]}")
