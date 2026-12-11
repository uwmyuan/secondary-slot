import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0
M._recalculate_all_times(sol, data, alns, C, v)

# Build occupancy intervals per position from first & second positions.
# Delayed model: occupies [arr+1, dep+1)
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

# Enumerate all tier-1 slots (k==1) for port yards 1-4 and rail yards 5-8
def all_slots():
    slots = []
    for yi in range(1, 9):
        js = range(1, 5) if yi <= 4 else range(1, 3)
        for yj in js:
            for yk in range(1, 4):
                slots.append((yi, yj, yk))
    return slots

WIN = (15, 45)  # N1-5 window [arr,dep] = [15,45]
wa, wd = WIN[0]+1, WIN[1]+1  # delayed occupancy window

print(f"=== Tier-1 availability during N1-5 window (delayed [{wa},{wd})) ===")
free_tier1 = []
busy_tier1 = []
for yi in range(1,9):
    js = range(1,5) if yi<=4 else range(1,3)
    for yj in js:
        pos = (yi, yj, 1)
        ivs = occ.get(pos, [])
        # does any interval overlap [wa, wd)?
        conflict = [iv for iv in ivs if not (iv[1] <= wa or iv[0] >= wd)]
        if conflict:
            busy_tier1.append((pos, conflict))
        else:
            free_tier1.append(pos)

print(f"FREE tier-1 slots over full window: {free_tier1}")
print(f"# free tier-1 = {len(free_tier1)}  |  # busy tier-1 = {len(busy_tier1)}")
print()
print("Busy tier-1 detail (pos -> conflicting occupants):")
for pos, cf in busy_tier1:
    print(f"  {pos}: " + ", ".join(f"{who}[{a},{d})" for a,d,who in cf))

# Also: count total tier-1 slots and how many occupied at each integer time in window
print()
print("=== Tier-1 occupied count per time step in window ===")
tier1_positions = [(yi,yj,1) for yi in range(1,9) for yj in (range(1,5) if yi<=4 else range(1,3))]
total_t1 = len(tier1_positions)
for t in range(WIN[0], WIN[1]+1):
    cnt = 0
    for pos in tier1_positions:
        for a,d,who in occ.get(pos, []):
            if a <= t < d:
                cnt += 1
                break
    if t % 3 == 0 or cnt == total_t1:
        print(f"  t={t:3d}: {cnt}/{total_t1} tier-1 occupied  (free={total_t1-cnt})")
print(f"\nTotal tier-1 slots = {total_t1}")
