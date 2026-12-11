import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from unified_repair import _counts, _snap, _rest, _total_hard
# Dump the LIVE-equivalent state with fixed hash seed
env = dict(os.environ); env['DUMP_PREREP'] = '1'; env['PYTHONHASHSEED'] = '0'
subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '30', '--no_gurobi'], env=env,
               capture_output=True, text=True)
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
pre = _counts(sol, data)
print("PRE-REPAIR", pre, "HARD_SUM", _total_hard(pre))
# brute force all single first relocations (incl occupied slots) from PRE state
HARD=['c23','c24','c21','sec','miss','init','time']
best=[]
for c in [c for c in sol.first_position if isinstance(sol.first_position[c], tuple) and c[0] not in ('M1','M2')]:
    orig=sol.first_position[c]
    for yi in range(1,9):
        sjmax=5 if yi<=4 else 3
        for sj in range(1,sjmax):
            for sk in range(1,4):
                np=(yi,sj,sk)
                if np==orig: continue
                s=_snap(sol); sol.first_position[c]=np
                cnt=_counts(sol,data)
                if _total_hard(cnt)<_total_hard(pre):
                    best.append((_total_hard(cnt),c,np,cnt))
                _rest(sol,s)
best.sort()
print(f"found {len(best)} single first-moves reducing total hard from PRE")
for b in best[:10]:
    print("  total=%d move %s -> %s %s"%(b[0],b[1],b[2],b[3]))
# also run the oracle and see where it gets stuck
U.unified_constraint_repair(sol,data,alns,0.0,1.0,max_rounds=400)
post=_counts(sol,data)
print("AFTER ORACLE", post, "HARD_SUM", _total_hard(post))
