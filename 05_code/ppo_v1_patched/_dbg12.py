# -*- coding: utf-8 -*-
"""全局"最受约束优先"重排 —— 决定性实验。

已确认的事实链:
  1. N 箱首位窗口 = [A+1, L-2], 与位置无关(_dbg8);
  2. idx28 窗口 [23,60] 在数据层面没有任何箱能真包含它 -> 只能落一层(_dbg10);
  3. 24 条栈里 14 条的一层被 dat 钉死的 M 箱占着(它们都从 t=0 起, 到 t=25~45 才走),
     全部与 idx28 窗口的开头重叠 -> 只剩 10 条栈可用(_dbg11);
  4. 那 10 条栈现在都被 N 箱占着, 逐条定向驱逐都只能到 unassigned=1(_dbg9)。

因此瓶颈不是容量(峰值只需 11 条栈), 而是**放置顺序**: idx28 是全场最受约束的箱
(零宿主 + 最宽窗口), 却被解码排在最后, 好位置早被灵活的箱占光了。
本实验把所有 N 箱推倒重来, 按"宿主数升序, 窗口宽度降序"重排, 并优先往高层叠
(把稀缺的一层留给真正需要它的箱)。若这样能到 unassigned=0, 说明是顺序问题, 有救。
"""
import pickle, sys, time
sys.path.insert(0, '.')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('基线:', env.six_metrics())

C = env.containers
N_idx = [i for i, c in enumerate(C) if c.get('type') in ('N1', 'N2')]

# ---- 自然窗口(与位置无关) ----
def nat(i):
    return env._compute_times(C[i], ('P', 1, 1, 1))

# ---- 潜在宿主数: 数据层面能真包含它的箱(M 首位用其固定窗口, N 用自然窗口) ----
def host_count(i):
    ai, li = nat(i)
    n = 0
    for j, c in enumerate(C):
        if j == i:
            continue
        if c.get('type') in ('M1', 'M2'):
            a = env.assignments.get((j, 1))
            if not a:
                continue
            aj, lj = a[1], a[2]
        else:
            aj, lj = nat(j)
        if aj <= ai + 1e-6 and lj > li + 1e-6:
            n += 1
    return n

order = sorted(N_idx, key=lambda i: (host_count(i), -(nat(i)[1] - nat(i)[0]), i))
print('\n最受约束的前 8 个 N 箱 (宿主数, 窗宽):')
for i in order[:8]:
    a, l = nat(i)
    print('  idx%-3d %-3s 宿主=%-2d 窗口=[%3s,%3s] 宽=%s'
          % (i, C[i].get('type'), host_count(i), a, l, l - a))

# ---- 推倒所有 N 分配(M 首位/二次位保留) ----
for i in N_idx:
    env._remove_assignment(i, 2)
    env._remove_assignment(i, 1)
print('\n已清空 %d 个 N 箱的分配' % len(N_idx))

# ---- 按顺序重放: 优先高层(保住稀缺的一层) ----
t0 = time.time()
placed = 0
for i in order:
    c = C[i]
    cands = []
    for p in env._all_positions():
        t_ar, t_le = env._compute_times(c, p)
        if not env._time_feasible(c, t_ar, t_le):
            continue
        if not env._state_valid(p, t_ar, t_le):
            continue
        cands.append((-p[3], p, t_ar, t_le))   # 层号大的优先 -> 少占一层
    if not cands:
        continue
    cands.sort()
    _, p, t_ar, t_le = cands[0]
    env.assignments[(i, 1)] = (p, t_ar, t_le)
    env._apply_occupancy(p, t_ar, t_le)
    env._update_workload6(p)
    env._assign_list.append((i, 1, p, t_ar, t_le))
    placed += 1

print('贪心重放安置 %d/%d, 用时 %.1fs' % (placed, len(N_idx), time.time() - t0))
un = [i for i in N_idx if (i, 1) not in env.assignments]
print('重放后未分配:', un)

# ---- 联合回溯补漏 ----
env._repair_unassigned_joint(max_depth=14, max_remaining=12, max_evict_per_step=4,
                             call_budget=80000, time_budget=30.0)
un = [i for i in N_idx if (i, 1) not in env.assignments]
print('联合修复后未分配:', un)

# ---- 补二次位 + 收尾 ----
for i in N_idx:
    if (i, 1) in env.assignments and (i, 2) not in env.assignments and env._n_requires_second(i):
        env._reinsert_second_n(i, C[i])
env.post_repair()
m = env.six_metrics()
print('\n最终 six_metrics:', m)
hard = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
if sum(m[k] for k in hard) == 0:
    print('*** 全零! 保存 _dbg_env_zero.pkl ***')
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
else:
    print('未全零, 剩余问题:', {k: m[k] for k in hard if m[k]})
print('workload6:', env.workload6)
