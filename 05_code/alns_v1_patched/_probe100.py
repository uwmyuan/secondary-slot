import os, sys, re, subprocess, pickle as _pk, time
sys.path.insert(0, '.')
import unified_repair as U
env = dict(os.environ); env['DUMP_PREREP'] = '1'
t0 = time.time()
r = subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                    '--iterations', '100', '--no_gurobi'],
                   env=env, capture_output=True, text=True)
print(f"ALNS pipeline N=100 elapsed={time.time()-t0:.1f}s")
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl','rb'))
before = U._counts(sol, data)
t1 = time.time()
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
print(f"repair elapsed={time.time()-t1:.1f}s")
after = U._counts(sol, data)
HARD=['c23','c24','c21','sec','miss','init','time']
print("BEFORE", before)
print("AFTER ", after, "HARD_SUM", sum(after[k] for k in HARD))
