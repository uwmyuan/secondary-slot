import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
# Force 4 containers (incl a locked M-type) onto (1,1,1) to mimic the pathological state
for c in [('N2',3),('N1',5),('N1',6),('M1',10)]:
    if c in sol.first_position:
        sol.first_position[c] = (1,1,1)
before = U._counts(sol, data)
print("BEFORE", before)
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
after = U._counts(sol, data)
HARD=['c23','c24','c21','sec','miss','init','time']
print("AFTER ", after, "HARD_SUM", sum(after[k] for k in HARD))
# where did the 4 land?
for c in [('N2',3),('N1',5),('N1',6),('M1',10)]:
    print(c, "->", sol.first_position.get(c))
