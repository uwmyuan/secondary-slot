import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from main import _safe_place_first
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

print("free tier1 slots:", len(U._free_tier1_slots(sol, data)))
print("occupied count:", len(U._occupied(sol)))

# The two stuck uppers (from post-repair analysis): N1[6] @ (1,4,2), N2[8] @ (4,1,2)
for c in [('N1', 6), ('N2', 8)]:
    cur = sol.first_position.get(c)
    print(f"\n=== upper {c} current={cur} arr={sol.arrival_time.get(c)} dep={sol.departure_time.get(c)} ===")
    base = U._counts(sol, data)
    tried = 0
    passed_safe = 0
    passed_better = 0
    examples = []
    # replicate _move_first_upper_to_valid candidate generation
    cand = []
    cand += U._free_tier1_slots(sol, data)
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (2, 3):
                pos = (yi, sj, sk)
                if pos == cur or pos in U._occupied(sol):
                    continue
                cand.append(pos)
    for pos in cand:
        tried += 1
        s = U._snap(sol)
        if _safe_place_first(sol, c, pos, data, alns, C, v):
            passed_safe += 1
            cnt = U._counts(sol, data)
            if U._better(cnt, base, 'c24'):
                passed_better += 1
                if len(examples) < 5:
                    examples.append((pos, cnt['c24'], cnt))
            U._rest(sol, s)
        else:
            U._rest(sol, s)
    print(f"  tried={tried} passed_safe={passed_safe} passed_better={passed_better}")
    for ex in examples:
        print(f"   -> pos={ex[0]} c24={ex[1]} full={ex[2]}")
