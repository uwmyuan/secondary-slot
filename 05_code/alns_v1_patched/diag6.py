import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

for c in [(('N1', 6), 'Aimp', 'Limp_n'), (('N2', 8), 'Aexp', 'Lexp_n')]:
    cc_, akey, Lkey = c
    print(f"\n=== {cc_} arr={sol.arrival_time.get(cc_)} dep={sol.departure_time.get(cc_)} ===")
    A = float(data.get(akey, {}).get(cc_[1], 0))
    L = float(data.get(Lkey, {}).get(cc_[1], 100.0))
    need = (float(int(A)+1)+1, float(int(L)-2)+1)
    print(f"  needs lower cover ~[{need[0]},{need[1]})")
    for yi in range(1, 5):
        sjmax = 5
        for sj in range(1, sjmax):
            cov = []
            for c2, cal in sol.first_position.items():
                if isinstance(cal, tuple) and cal == (yi, sj, 1):
                    cov.append((sol.arrival_time.get(c2,0)+1, sol.departure_time.get(c2,0)+1))
            for c2, cal in sol.second_position.items():
                if isinstance(cal, tuple) and cal == (yi, sj, 1):
                    cov.append((sol.second_arrival_time.get(c2,0)+1, sol.second_departure_time.get(c2,0)+1))
            cov.sort()
            merged=[]
            for s2,e2 in cov:
                if merged and s2 <= merged[-1][1]: merged[-1]=(merged[-1][0],max(merged[-1][1],e2))
                else: merged.append([s2,e2])
            covers = any(ms<=need[0] and me>=need[1] for ms,me in merged)
            free_t2 = (yi,sj,2) not in U._occupied(sol)
            free_t3 = (yi,sj,3) not in U._occupied(sol)
            if (free_t2 or free_t3):
                print(f"  stack ({yi},{sj}): tier1cov={merged} covers={covers} free_t2={free_t2} free_t3={free_t3}")
