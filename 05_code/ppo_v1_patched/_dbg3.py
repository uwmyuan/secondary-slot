"""诊断3: 层1支撑分析 —— 未分配 N 箱到底缺的是"空槽"还是"下层支撑"。"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_dbg_env.pkl")

with open(CACHE, "rb") as f:
    env = pickle.load(f)
env.post_repair()
print("六项:", env.six_metrics())

un = [i for i, c in enumerate(env.containers)
      if c.get("type") in ("N1", "N2") and (i, 1) not in env.assignments]
print("未分配 N:", un)

allp = env._all_positions()
stacks = sorted({(p[0], p[1], p[2]) for p in allp})
print(f"\n栈总数 = {len(stacks)}; 位置总数 = {len(allp)}")

# 每个栈的层1占用情况
print("\n=== 各栈 层1 占用区间 (箱号,类型,相位,[a,l],有效离开) ===")
occ1 = {}
for s in stacks:
    pos = (s[0], s[1], s[2], 1)
    items = []
    for (bidx, bph), (bpos, ba, bl) in env.assignments.items():
        if tuple(bpos) == pos:
            eff = env._effective_departure(s[0], s[1], s[2], 1, ba, bl)
            items.append((bidx, env.containers[bidx].get("type"), bph,
                          round(ba, 1), round(bl, 1), round(eff, 1)))
    items.sort(key=lambda x: x[3])
    occ1[s] = items
    print(f"  {s}: {items}")

# 对每个未分配箱, 检查各栈层1能否覆盖其窗口
for idx in un:
    c = env.containers[idx]
    t_ar, t_le = env._compute_times(c, ("P", 1, 1, 1))
    print(f"\n=== idx={idx} {c.get('type')} 需要窗口 [{t_ar},{t_le}] ===")
    cover_ok = []
    for s in stacks:
        for (bidx, bt, bph, ba, bl, eff) in occ1[s]:
            if ba <= t_ar + 1e-6 and eff > t_le + 1e-6:
                cover_ok.append((s, bidx, bt, bph, ba, eff))
    print(f"  层1可全程支撑该窗口的栈: {cover_ok if cover_ok else '无'}")
    # 层1空闲(整个窗口无占用)的栈
    free1 = []
    for s in stacks:
        clash = [it for it in occ1[s] if not (it[4] <= t_ar or it[3] >= t_le)]
        if not clash:
            free1.append(s)
    print(f"  层1整窗空闲的栈: {free1 if free1 else '无'}")
    # 层1有占用但全是可动 N 的栈
    movable = []
    for s in stacks:
        clash = [it for it in occ1[s] if not (it[4] <= t_ar or it[3] >= t_le)]
        if clash and all(not (it[1] in ("M1", "M2") and it[2] == 1) for it in clash):
            movable.append((s, [(it[0], it[1], it[2]) for it in clash]))
    print(f"  层1占用但可驱逐的栈: {movable if movable else '无'}")
