import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
env = dict(os.environ); env['DUMP_PREREP'] = '1'
subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '30', '--no_gurobi'], env=env, capture_output=True, text=True)
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
before = U._counts(sol, data)
print("BEFORE", before)
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
after = U._counts(sol, data)
HARD = ['c23','c24','c21','sec','miss','init','time']
print("AFTER ", after, "HARD_SUM", sum(after[k] for k in HARD))
# show remaining details
print("C21 groups:", U.detect_c21(sol))
print("C24 gaps:", sorted(set(U.detect_c24(sol, data))))
