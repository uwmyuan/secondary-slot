"""诊断7: 用"链覆盖/反链"上界判定 idx28 是否真的无处可放。

堆栈语义: 同一栈同一时刻的占用必须是自底向上的连续前缀, 且上层箱窗口被下层箱窗口
真包含(下层 a <= 上层 a 且 下层有效离开 > 上层离开)。于是"某时刻在场的箱"按窗口
包含关系构成偏序, 一个栈 = 一条链(长度 <= 层数 K)。
=> 需要的栈数 >= 最大反链大小(Dilworth), 也 >= ceil(在场箱数 / K)。
若 最大反链 > 栈数, 则该时刻无论如何都放不下 -> 实例级不可行。
"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_dbg_env.pkl")

with open(CACHE, "rb") as f:
    env = pickle.load(f)

allp = env._all_positions()
stacks = sorted({(p[0], p[1], p[2]) for p in allp})
NS = len(stacks)
Kmax = max(len({p[3] for p in allp if (p[0], p[1], p[2]) == s}) for s in stacks)
print(f"栈数 = {NS}, 每栈层数 = {Kmax}, 槽位 = {NS*Kmax}")

# 每个箱的"必须在场"窗口
box = {}
for i, c in enumerate(env.containers):
    t = c.get("type")
    if t in ("N1", "N2"):
        box[i] = (t, c.get("A") + 1, c.get("L") - 2)
    else:
        rec = env.assignments.get((i, 1))
        if rec is None:
            continue
        box[i] = (t, rec[1], rec[2])   # M 首位以 dat 实际区间为准

lo = int(min(v[1] for v in box.values()))
hi = int(max(v[2] for v in box.values()))


def max_antichain(items):
    """items: [(id, a, l)]; 偏序 b>=b' 当 b.a<=b'.a 且 b.l>b'.l。
    最大反链 = 按 a 升序后 l 严格递增的最长子序列(同 a 时按 l 降序打破并列)。"""
    seq = sorted(items, key=lambda x: (x[1], -x[2]))
    tails = []
    import bisect
    for _, a, l in seq:
        p = bisect.bisect_left(tails, l)
        if p == len(tails):
            tails.append(l)
        else:
            tails[p] = l
    return len(tails)


worst = (0, None, 0, 0)
for t in range(lo, hi + 1):
    cur = [(i, v[1], v[2]) for i, v in box.items() if v[1] <= t <= v[2]]
    if not cur:
        continue
    ac = max_antichain(cur)
    need_by_k = -(-len(cur) // Kmax)
    score = max(ac, need_by_k)
    if score > worst[0]:
        worst = (score, t, len(cur), ac)

print(f"\n最紧时刻 t={worst[1]}: 在场 {worst[2]} 箱, 最大反链 = {worst[3]}, "
      f"下界(栈数需求) = {worst[0]}  vs  实际栈数 {NS}")
print("=> " + ("超出栈数, 实例级不可行!" if worst[0] > NS else "未超出栈数, 存在放得下的可能"))

# 单独看 idx28 窗口内最紧的时刻
t28a, t28l = box[28][1], box[28][2]
print(f"\nidx28 窗口 [{t28a},{t28l}] 内逐时刻紧度:")
rows = []
for t in range(int(t28a), int(t28l) + 1):
    cur = [(i, v[1], v[2]) for i, v in box.items() if v[1] <= t <= v[2]]
    ac = max_antichain(cur)
    rows.append((t, len(cur), ac, -(-len(cur) // Kmax)))
for r in rows:
    if r[0] % 5 == 0 or r[2] >= NS - 2:
        print(f"   t={r[0]:3d} 在场={r[1]:2d} 最大反链={r[2]:2d} 层数下界={r[3]:2d}")

mx = max(rows, key=lambda r: r[2])
print(f"\nidx28 窗口内最大反链 = {mx[2]} @ t={mx[0]} (栈数 {NS})")
