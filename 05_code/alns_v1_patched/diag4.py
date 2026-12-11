import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from main import _is_position_safe, _safe_place_first
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

c = ('N1', 6)
print("N1[6] arr=", sol.arrival_time.get(c), "dep=", sol.departure_time.get(c))
print("Aimp[6]=", data.get('Aimp', {}).get(6), "Limp_n[6]=", data.get('Limp_n', {}).get(6))

# enumerate rail free higher-tier slots and test directly
for yi in range(5, 9):
    sjmax = 3
    for sj in range(1, sjmax):
        for sk in (2, 3):
            pos = (yi, sj, sk)
            if pos in U._occupied(sol):
                continue
            # mimic _safe_place_first placement then _is_position_safe
            s = U._snap(sol)
            old_fp = sol.first_position.get(c)
            sol.first_position[c] = pos
            sol.arrival_time[c] = float(int(data.get('Aimp', {}).get(6, 0)) + 1)
            L = float(data.get('Limp_n', {}).get(6, 100.0))
            sol.departure_time[c] = float(int(L) - 2)
            sol.second_position.pop(c, None)
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
            safe, reason = _is_position_safe(sol, c, pos, data, moved_from=old_fp)
            if not safe:
                print(f"  pos={pos} UNSAFE: {reason}")
            else:
                print(f"  pos={pos} SAFE")
            U._rest(sol, s)
