"""港口(1-4) tier-1/tier-2 全窗口，用于判断 N1-5 / N2-8 的可行落点。"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

with open('sol_post_repair.pkl', 'rb') as f:
    sol, data, alns = pickle.load(f)

# 每个 port 栈 tier-1 的占用窗口
print("== PORT tier-1 windows (yards 1-4) ==")
for yi in range(1, 5):
    for jj in range(1, 5):
        pos = (yi, jj, 1)
        occs = []
        for c, p in sol.first_position.items():
            if p == pos:
                occs.append((sol.arrival_time.get(c), sol.departure_time.get(c), 'F', c))
        for c, p in sol.second_position.items():
            if isinstance(p, tuple) and p == pos:
                occs.append((sol.second_arrival_time.get(c), sol.second_departure_time.get(c), 'S', c))
        occs.sort()
        print(f"  ({yi},{jj},1): " + " | ".join(f"{c}[{a},{d}]{k}" for a, d, k, c in occs))

# N1-5 首@港+二@铁 方案：first@port dep=43[15,43], second@rail sarr=44 sdep=45[44,45]
# 找 port tier-1 在 [15,43] 空闲的槽（无 C21 重叠）
print("\n== port tier-1 slots FREE during N1-5 first window [15,43] ==")
for yi in range(1, 5):
    for jj in range(1, 5):
        pos = (yi, jj, 1)
        busy = False
        for c, p in sol.first_position.items():
            if p == pos:
                a, d = sol.arrival_time.get(c, 0), sol.departure_time.get(c, 0)
                if a < 43 - 1e-6 and d > 15 + 1e-6:
                    busy = True; break
        if not busy:
            for c, p in sol.second_position.items():
                if isinstance(p, tuple) and p == pos:
                    a, d = sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 0)
                    if a < 43 - 1e-6 and d > 15 + 1e-6:
                        busy = True; break
        if not busy:
            print(f"  FREE {pos}")

# rail tier-1 slots free during N1-5 second window [44,45]
print("\n== rail tier-1 slots FREE during N1-5 second window [44,45] ==")
for yi in range(5, 9):
    for jj in range(1, 3):
        pos = (yi, jj, 1)
        busy = False
        for c, p in sol.first_position.items():
            if p == pos:
                a, d = sol.arrival_time.get(c, 0), sol.departure_time.get(c, 0)
                if a < 45 - 1e-6 and d > 44 + 1e-6:
                    busy = True; break
        if not busy:
            for c, p in sol.second_position.items():
                if isinstance(p, tuple) and p == pos:
                    a, d = sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 0)
                    if a < 45 - 1e-6 and d > 44 + 1e-6:
                        busy = True; break
        if not busy:
            print(f"  FREE {pos}")

# N2-8 no-second port [28,61]: free port tier-1?
print("\n== port tier-1 slots FREE during N2-8 no-second [28,61] ==")
for yi in range(1, 5):
    for jj in range(1, 5):
        pos = (yi, jj, 1)
        busy = False
        for c, p in sol.first_position.items():
            if p == pos:
                a, d = sol.arrival_time.get(c, 0), sol.departure_time.get(c, 0)
                if a < 61 - 1e-6 and d > 28 + 1e-6:
                    busy = True; break
        if not busy:
            for c, p in sol.second_position.items():
                if isinstance(p, tuple) and p == pos:
                    a, d = sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 0)
                    if a < 61 - 1e-6 and d > 28 + 1e-6:
                        busy = True; break
        if not busy:
            print(f"  FREE {pos}")
