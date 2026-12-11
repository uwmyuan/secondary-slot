# -*- coding: utf-8 -*-
"""定向播种: 强制把 idx28 放进每个一层候选槽, 再修复被驱逐的箱, 看哪条路能通。

_dbg8 结论: idx28 窗口 [23,60] 在所有 72 个位置都相同(N 首位时刻与位置无关),
且当前解里没有任何箱的窗口能真包含它 -> idx28 只能落一层(tier=1)。
24 条栈的一层里 14 条被 M 首箱位(dat 固定)占死, 只剩 10 条有"可驱逐阻碍"。
通用搜索会先去试 tier>=2 的低代价槽(M 二次位代价 1.0 < 重安置代价 1.5), 但那些槽
因为无下层支撑而必然失败 —— 预算被耗在死枝上。这里跳过启发式, 直接逐条试这 10 个槽。
"""
import pickle, sys, time
sys.path.insert(0, '.')

base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
print('基线:', base.six_metrics())

u = 28
c0 = base.containers[u]
all_pos = base._all_positions()
pidx0 = base._build_pos_index()

# 收集一层可驱逐候选
tier1 = []
for p in all_pos:
    if p[3] != 1:
        continue
    t_ar, t_le = base._compute_times(c0, p)
    blk = base._blockers_at(p, t_ar, t_le, pidx0)
    if blk is None:
        continue
    blk = [(b, bp) for (b, bp) in blk if b != u]
    tier1.append((len(blk), p, t_ar, t_le, blk))
tier1.sort()
print('一层可用候选 %d 个\n' % len(tier1))

best = None
for nblk, p, t_ar, t_le, blk in tier1:
    env = pickle.loads(pickle.dumps(base))
    t0 = time.time()
    # 驱逐阻碍
    for b, bp in sorted(blk, key=lambda x: -x[1]):
        if env.containers[b].get('type') in ('M1', 'M2'):
            env._remove_assignment(b, 2)
        else:
            env._remove_assignment(b, 2)
            env._remove_assignment(b, 1)
    if not env._state_valid(p, t_ar, t_le):
        print('%-16s 驱逐后仍非法(悬空/上层冲突), 跳过' % str(p))
        continue
    # 播种 idx28
    env.assignments[(u, 1)] = (p, t_ar, t_le)
    env._apply_occupancy(p, t_ar, t_le)
    env._update_workload6(p)
    env._assign_list.append((u, 1, p, t_ar, t_le))
    # 修复被驱逐的 N 箱 + 补二次位
    env._repair_unassigned_joint(max_depth=14, max_remaining=12,
                                 max_evict_per_step=4,
                                 call_budget=60000, time_budget=15.0)
    for idx, cc in enumerate(env.containers):
        if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
                and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
            env._reinsert_second_n(idx, cc)
    env.post_repair()
    m = env.six_metrics()
    hard = (m['C21'], m['C23'], m['C24'], m['unassigned'],
            m['formula_fail'], m['init_mismatch'])
    flag = 'OK' if sum(hard) == 0 else ''
    print('%-16s 驱逐%d箱 -> C21=%d C23=%d C24=%d un=%d f=%d init=%d  %.0fs %s'
          % (str(p), nblk, m['C21'], m['C23'], m['C24'], m['unassigned'],
             m['formula_fail'], m['init_mismatch'], time.time() - t0, flag))
    if sum(hard) == 0 and best is None:
        best = (p, env)

if best:
    print('\n*** 找到全零解, 落位 %s ***' % str(best[0]))
    pickle.dump(best[1], open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('\n10 个一层候选均未能达成全零')
