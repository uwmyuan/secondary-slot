# -*- coding: utf-8 -*-
"""构造式重排: 把每条栈看成"时间片可复用"的机器, 做区间调度(贪心可染色)。

理论依据(_dbg10/11 + 上方计数):
  - N 首位窗口与位置无关 = [A+1, L-2];
  - 24 条栈的一层, 在任何时刻"必须占一层"的需求 <=20 (<24) -> 一层一定排得下;
  - 有宿主的箱(窗口能被某箱真包含)可叠到该箱上方, 不挤占一层。

构造算法(关键修正 _dbg12 的"优先高层"错误):
  1. 列出每个箱"能不能叠"(是否有宿主)以及其窗口;
  2. 排序: 零宿主者优先(它们必须占一层, 是稀缺资源), 次按窗口起点/宽度;
  3. 逐箱选"合法且当前占用最满"的栈(最大化复用一层, 给后续零宿主者留空间):
       - 零宿主箱 -> 选第 1 层空闲且整窗无冲突的栈;
       - 有宿主箱 -> 优先叠到其宿主上方(第 2/3 层), 否则也放第 1 层。
  4. M 箱原位不动(它们已在第一层钉好, 等价于已占好时间片)。

若此构造能到 unassigned=0 且不违反硬约束, 则证实"可解码", 并给出修复层可复用的范式。
"""
import pickle, sys, time
sys.path.insert(0, '.')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('基线:', env.six_metrics(), flush=True)

C = env.containers
N_idx = [i for i, c in enumerate(C) if c.get('type') in ('N1', 'N2')]

def nat(i):
    return env._compute_times(C[i], ('P', 1, 1, 1))

# 宿主关系(数据级): host_of[i] = 能真包含 i 的箱集合(用于叠层)
def contains(x, y):
    ax, lx, _ = (env.assignments.get((x, 1)) or (None, *nat(x)))
    if (x, 1) in env.assignments:
        ax, lx = env.assignments[(x, 1)][1], env.assignments[(x, 1)][2]
    else:
        ax, lx = nat(x)
    ay, ly = nat(y)
    return ax <= ay + 1e-6 and lx > ly + 1e-6

host_of = {i: set() for i in range(len(C))}
for i, c in enumerate(C):
    ai, li = nat(i)
    for j, cj in enumerate(C):
        if j == i:
            continue
        if cj.get('type') in ('M1', 'M2'):
            a = env.assignments.get((j, 1))
            if not a:
                continue
            aj, lj = a[1], a[2]
        else:
            aj, lj = nat(j)
        if aj <= ai + 1e-6 and lj > li + 1e-6:
            host_of[i].add(j)

# 清空所有 N 分配
for i in N_idx:
    env._remove_assignment(i, 2)
    env._remove_assignment(i, 1)

# 排序: 零宿主优先, 其次窗口更宽/更早
def rank(i):
    zero = 0 if host_of[i] else 1   # 零宿主=0 排前
    a, l = nat(i)
    return (zero, a, -(l - a), i)

order = sorted(N_idx, key=rank)
print('\n前 8 个(零宿主优先):')
for i in order[:8]:
    a, l = nat(i)
    zh = '零宿主' if not host_of[i] else '有宿主'
    print('  idx%-3d %-3s %s 窗[%3.0f,%3.0f]' % (i, C[i].get('type'), zh, a, l))

def fits(p, t_ar, t_le):
    return env._state_valid(p, t_ar, t_le)

t0 = time.time()
placed = 0
for i in order:
    c = C[i]
    a, l = nat(i)
    chosen = None
    # 优先: 叠到某宿主上方(第 2/3 层)
    for h in sorted(host_of[i]):
        ha = env.assignments.get((h, 1))
        if not ha:
            continue
        for tier in (2, 3):
            p = (ha[0][0], ha[0][1], ha[0][2], tier)
            t_ar, t_le = env._compute_times(c, p)
            if env._time_feasible(c, t_ar, t_le) and fits(p, t_ar, t_le):
                chosen = (p, t_ar, t_le)
                break
        if chosen:
            break
    # 否则: 选一层(占用最满的栈优先, 以复用空间)
    if chosen is None:
        best_fill = None
        bestp = None
        for p in env._all_positions():
            if p[3] != 1:
                continue
            t_ar, t_le = env._compute_times(c, p)
            if not env._time_feasible(c, t_ar, t_le):
                continue
            if not fits(p, t_ar, t_le):
                continue
            occ = env.occupancy.get(env._key(p), [])
            fill = len(occ)
            # 偏好已被较多占用的栈(把"空栈"留作后续零宿主者的缓冲), 平手取序号小
            if best_fill is None or fill > best_fill:
                best_fill = fill
                bestp = (p, t_ar, t_le)
        chosen = bestp
    if chosen is None:
        continue
    p, t_ar, t_le = chosen
    env.assignments[(i, 1)] = (p, t_ar, t_le)
    env._apply_occupancy(p, t_ar, t_le)
    env._update_workload6(p)
    env._assign_list.append((i, 1, p, t_ar, t_le))
    placed += 1

print('构造放置 %d/%d, 用时 %.1fs' % (placed, len(N_idx), time.time() - t0), flush=True)
un = [i for i in N_idx if (i, 1) not in env.assignments]
print('未分配:', un, flush=True)

# 联合修复补漏
env._repair_unassigned_joint(max_depth=16, max_remaining=12, max_evict_per_step=4,
                             call_budget=120000, time_budget=40.0)
un = [i for i in N_idx if (i, 1) not in env.assignments]
print('联合修复后未分配:', un, flush=True)

for i in N_idx:
    if (i, 1) in env.assignments and (i, 2) not in env.assignments and env._n_requires_second(i):
        env._reinsert_second_n(i, C[i])
m_before = env.six_metrics()
env.post_repair()
m = env.six_metrics()
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
print('\n修复前:', m_before)
print('收尾后:', m, flush=True)
print('F6=%s  workload6=%s' % (env._compute_F6(), env.workload6), flush=True)
if sum(m[k] for k in HARD) == 0:
    print('*** 全零! 保存 _dbg_env_zero.pkl ***')
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
else:
    print('未全零:', {k: m[k] for k in HARD if m[k]})
