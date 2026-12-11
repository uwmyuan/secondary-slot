import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0
M._recalculate_all_times(sol, data, alns, C, v)

def intervals_by_pos():
    occ = {}
    for c, pos in sol.first_position.items():
        a = sol.arrival_time.get(c); d = sol.departure_time.get(c)
        if a is None or d is None: continue
        occ.setdefault(pos, []).append((a+1, d+1, ('1st', c)))
    for c, pos in sol.second_position.items():
        if pos is None: continue
        a = sol.second_arrival_time.get(c); d = sol.second_departure_time.get(c)
        if a is None or d is None: continue
        occ.setdefault(pos, []).append((a+1, d+1, ('2nd', c)))
    return occ

occ = intervals_by_pos()
occupied_positions = set(occ.keys())

wa, wd = 16, 46  # N1-5 delayed window

def covers(pos_lower, wa, wd):
    """does tier-1 below cover [wa,wd) with a single continuous occupant?"""
    for a,d,who in occ.get(pos_lower, []):
        if a <= wa and d >= wd:
            return who
    return None

print("=== Empty tier-2 slots whose tier-1 below fully covers N1-5 window [16,46) ===")
found = []
for yi in range(1,9):
    js = range(1,5) if yi<=4 else range(1,3)
    for yj in js:
        for yk in (2,3):
            pos = (yi,yj,yk)
            if pos in occupied_positions:
                continue  # not empty
            below = (yi,yj,yk-1)
            if below not in occupied_positions:
                continue  # nothing below -> gap
            cov = covers(below, wa, wd)
            if cov:
                # also require tier below the below (for tier-3) is fine; check chain
                found.append((pos, below, cov))
if found:
    for pos, below, cov in found:
        print(f"  EMPTY {pos} covered by {below}={cov}  -> candidate host for N1-5")
else:
    print("  NONE. No empty covered tier-2/3 slot exists.")

print()
print("=== Long-window tier-1 anchors (dep>=46) and their tier-2 occupancy ===")
for yi in range(1,9):
    js = range(1,5) if yi<=4 else range(1,3)
    for yj in js:
        below = (yi,yj,1)
        for a,d,who in occ.get(below, []):
            if a <= 16 and d >= 46:
                t2 = (yi,yj,2)
                t2occ = occ.get(t2, [])
                who2 = [w for _,_,w in t2occ]
                print(f"  anchor {below}={who}[{a},{d}) | tier2 {t2}: {'FREE' if not who2 else who2}")
