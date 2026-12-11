"""诊断6: 先用已验证手法安置 idx27, 再单独攻 idx28, 并统计联合搜索节点数。"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_dbg_env.pkl")

with open(CACHE, "rb") as f:
    env = pickle.load(f)
env.post_repair()
print("起始:", env.six_metrics())

# ---- 手法: idx27 -> P-2-4 层1 (驱逐 idx6 首位 + idx25 二次位), idx6 上叠层2 ----
inst, cal = ("P", 2, 4, 1), ("P", 2, 4, 2)
c27 = env.containers[27]
t_ar, t_le = env._compute_times(c27, inst)
blk = env._blockers_at(inst, t_ar, t_le)
for b, bp in sorted(blk, key=lambda x: -x[1]):
    env._remove_assignment(b, 2)
    if bp == 1:
        env._remove_assignment(b, 1)
env.assignments[(27, 1)] = (inst, t_ar, t_le)
env._apply_occupancy(inst, t_ar, t_le)
env._update_workload6(inst)
env._assign_list.append((27, 1, inst, t_ar, t_le))
c6 = env.containers[6]
a6, l6 = env._compute_times(c6, cal)
assert env._state_valid(cal, a6, l6)
env.assignments[(6, 1)] = (cal, a6, l6)
env._apply_occupancy(cal, a6, l6)
env._update_workload6(cal)
env._assign_list.append((6, 1, cal, a6, l6))
env._reinsert_second_n(6, c6)
# idx25 的二次位补回
if (25, 1) in env.assignments and (25, 2) not in env.assignments:
    print("  idx25 补二次位:", env._reinsert_second_n(25, env.containers[25]))
print("安置 idx27 后:", env.six_metrics())

# ---- 现在只剩 idx28: 穷举它的所有可行落点 ----
c28 = env.containers[28]
print(f"\nidx28 窗口 = {env._compute_times(c28, ('P',1,1,1))}")
opts = []
for p in env._all_positions():
    ta, tl = env._compute_times(c28, p)
    if not env._time_feasible(c28, ta, tl):
        continue
    b = env._blockers_at(p, ta, tl)
    if b is None:
        continue
    sv = env._state_valid(p, ta, tl)
    if not b and not sv:
        continue
    opts.append((p, ta, tl, [(x, y, env.containers[x].get("type")) for x, y in b], sv))
print(f"idx28 候选落点数(排除悬空空槽) = {len(opts)}")
for o in opts:
    print("   ", o)

# ---- 让联合搜索单独处理 idx28 ----
import time
t0 = time.time()
env._repair_unassigned_joint(time_budget=120.0, call_budget=200000)
print(f"\n联合搜索耗时 {time.time()-t0:.1f}s")
print("最终未分配:", [i for i, c in enumerate(env.containers)
                      if c.get("type") in ("N1", "N2") and (i, 1) not in env.assignments])
print("最终六项:", env.six_metrics())
