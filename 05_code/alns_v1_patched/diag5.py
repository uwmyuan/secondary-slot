import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from main import _safe_place_first, _is_position_safe
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

# count seconds at tier1
secs_t1 = [(c, p) for c, p in sol.second_position.items() if isinstance(p, tuple) and p[2] == 1]
print("seconds at tier1:", len(secs_t1))
for c, p in secs_t1[:10]:
    print(f"  {c} second at {p} sarr={sol.second_arrival_time.get(c)} sdep={sol.second_departure_time.get(c)}")
print("free tier1:", len(U._free_tier1_slots(sol, data)))

# Test: for each second at tier1, try to lift to a supported higher tier (any stack
# where lower covers its short window). Count how many succeed.
lifted = 0
for c, p in list(secs_t1):
    sarr = sol.second_arrival_time.get(c)
    sdep = sol.second_departure_time.get(c)
    moved = False
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (2, 3):
                np = (yi, sj, sk)
                if np in U._occupied(sol) or np == p:
                    continue
                # validate via _is_position_safe after placing second
                s = U._snap(sol)
                sol.second_position[c] = np
                ok, reason = _is_position_safe(sol, c, np, data, moved_from=None)
                if ok:
                    # also ensure it doesn't worsen other hard (quick: re-check c21/c23 at this pos)
                    cnt = U._counts(sol, data)
                    # we only care it's placeable; accept first
                    print(f"  LIFT {c}: {p} -> {np}  (sarr={sarr},sdep={sdep}) reason={reason}")
                    lifted += 1
                    moved = True
                    U._rest(sol, s)
                    break
                U._rest(sol, s)
            if moved: break
        if moved: break
    if lifted >= 8:
        break
print("lifted examples:", lifted)
