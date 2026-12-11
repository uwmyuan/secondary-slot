"""诊断4: 并发占用剖面 —— 判定 unassigned 是搜索不力还是层1容量硬墙。"""
import os, sys, pickle
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_dbg_env.pkl")

with open(CACHE, "rb") as f:
    env = pickle.load(f)
env.post_repair()

allp = env._all_positions()
stacks = sorted({(p[0], p[1], p[2]) for p in allp})
NS = len(stacks)
P_stacks = [s for s in stacks if s[0] == "P"]
R_stacks = [s for s in stacks if s[0] == "R"]
print(f"栈数: 总={NS} P={len(P_stacks)} R={len(R_stacks)}")

# 每个箱在场窗口 [A+1, L-2] (N 类); M 类用 dat 首位区间
need = []
for i, c in enumerate(env.containers):
    t = c.get("type")
    if t in ("N1", "N2"):
        need.append((i, t, c.get("A") + 1, c.get("L") - 2))
    else:
        rec = env.assignments.get((i, 1))
        if rec is not None:
            need.append((i, t, rec[1], c.get("L") - 2 if c.get("L") else rec[2]))

lo = int(min(x[2] for x in need))
hi = int(max(x[3] for x in need)) + 1
peak, peak_t, prof = 0, None, {}
peakP, peakP_t = 0, None
peakR, peakR_t = 0, None
for t in range(lo, hi + 1):
    cur = [x for x in need if x[2] <= t <= x[3]]
    prof[t] = len(cur)
    if len(cur) > peak:
        peak, peak_t = len(cur), t
    # 按方向拆分: N1/M1 起点在 P; N2/M2 起点在 R (仅粗略参考)
print(f"\n全场并发峰值 = {peak} @ t={peak_t}  (栈数上限 = {NS})")
print("并发 > 20 的时刻段:")
runs = []
cur_run = None
for t in range(lo, hi + 1):
    if prof[t] > 20:
        if cur_run is None:
            cur_run = [t, t, prof[t]]
        else:
            cur_run[1] = t
            cur_run[2] = max(cur_run[2], prof[t])
    else:
        if cur_run:
            runs.append(tuple(cur_run)); cur_run = None
if cur_run:
    runs.append(tuple(cur_run))
for r in runs:
    print(f"   t∈[{r[0]},{r[1]}] 峰值={r[2]}")

# 关键: 峰值时刻在场的箱, 谁的窗口能"包含"谁 (支撑关系)
cur = [x for x in need if x[2] <= peak_t <= x[3]]
print(f"\n峰值 t={peak_t} 在场箱数 = {len(cur)}")
print("  该时刻在场箱: ", [(x[0], x[1], x[2], x[3]) for x in cur])

# 支撑可行性: 层2 箱 u 需要层1 箱 v 满足 v.a <= u.a 且 v.l > u.l
sup = defaultdict(list)
for u in cur:
    for v in cur:
        if u[0] == v[0]:
            continue
        if v[2] <= u[2] and v[3] > u[3]:
            sup[u[0]].append(v[0])
n_sup = sum(1 for u in cur if sup[u[0]])
print(f"\n峰值时刻: 存在可支撑下层箱的箱数 = {n_sup} / {len(cur)}")
for u in cur:
    if sup[u[0]]:
        print(f"   箱{u[0]}({u[1]},[{u[2]},{u[3]}]) 可叠在 -> {sup[u[0]][:6]}")

print(f"\n结论线索: 需要层2的箱数 >= 峰值-栈数 = {max(0, peak - NS)}")
