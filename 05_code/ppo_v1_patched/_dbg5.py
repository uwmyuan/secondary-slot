"""诊断5: 定向验证 "驱逐-上叠" 手法。
假设: idx27 放 P-2-4 层1(驱逐 idx6/idx25), 再把 idx6 叠到 P-2-4 层2(其窗口被 idx27 包含)。
若成立 -> 说明问题是搜索次序/预算, 而非模型不可行。"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_dbg_env.pkl")

with open(CACHE, "rb") as f:
    env = pickle.load(f)
env.post_repair()
print("起始六项:", env.six_metrics())

def wnd(i):
    c = env.containers[i]
    return (c.get("A") + 1, c.get("L") - 2)

# 谁能支撑 27 / 28 (需要 a<=t_ar 且 eff_l > t_le)
for u in (27, 28):
    ua, ul = wnd(u)
    print(f"\nidx{u} 窗口 [{ua},{ul}]")
    sup = []
    for (b, bp), (bpos, ba, bl) in env.assignments.items():
        if ba <= ua + 1e-6 and bl > ul + 1e-6:
            sup.append((b, env.containers[b].get("type"), bp, tuple(bpos), ba, bl))
    print(f"  现有分配中窗口可覆盖它的箱: {sup if sup else '无'}")
    # 谁能被它支撑(即可叠到它上面)
    on = []
    for (b, bp), (bpos, ba, bl) in env.assignments.items():
        if bp != 1 or env.containers[b].get("type") in ("M1", "M2"):
            continue
        if ua <= ba + 1e-6 and ul > bl + 1e-6:
            on.append((b, env.containers[b].get("type"), tuple(bpos), ba, bl))
    print(f"  可叠到 idx{u} 上方的已放置 N 箱: {on if on else '无'}")

print("\n--- 定向执行: idx27 -> P-2-4 层1, idx6 上叠 P-2-4 层2 ---")
inst = ("P", 2, 4, 1)
cal = ("P", 2, 4, 2)
c27 = env.containers[27]
t_ar, t_le = env._compute_times(c27, inst)
blk = env._blockers_at(inst, t_ar, t_le)
print(f"idx27 @ {inst} t=[{t_ar},{t_le}] 阻碍={blk}")
saved = {}
for b, bp in sorted(blk, key=lambda x: -x[1]):
    saved[(b, bp)] = env._remove_assignment(b, bp)
    if bp == 1:
        saved[(b, 2)] = env._remove_assignment(b, 2)
print(f"驱逐后 _state_valid({inst}) = {env._state_valid(inst, t_ar, t_le)}")
env.assignments[(27, 1)] = (inst, t_ar, t_le)
env._apply_occupancy(inst, t_ar, t_le)
env._update_workload6(inst)
env._assign_list.append((27, 1, inst, t_ar, t_le))
print("已放置 idx27")

c6 = env.containers[6]
a6, l6 = env._compute_times(c6, cal)
print(f"idx6 @ {cal} t=[{a6},{l6}] blk={env._blockers_at(cal, a6, l6)} "
      f"state_valid={env._state_valid(cal, a6, l6)}")
if env._state_valid(cal, a6, l6):
    env.assignments[(6, 1)] = (cal, a6, l6)
    env._apply_occupancy(cal, a6, l6)
    env._update_workload6(cal)
    env._assign_list.append((6, 1, cal, a6, l6))
    print("  >> idx6 成功上叠 层2!")
    ok = env._reinsert_second_n(6, c6)
    print(f"  >> idx6 补二次位: {ok}")
# 重插 idx25
for b in sorted({b for b, _ in blk}):
    if b == 6:
        continue
    if (b, 1) not in env.assignments:
        r = env._reinsert_first_evict(b, env.containers[b])
        print(f"  重插 idx{b}: {r}")
        if r and env._n_requires_second(b):
            print(f"    补二次位: {env._reinsert_second_n(b, env.containers[b])}")

print("\n剩余未分配:", [i for i, c in enumerate(env.containers)
                        if c.get("type") in ("N1", "N2") and (i, 1) not in env.assignments])
print("六项:", env.six_metrics())
