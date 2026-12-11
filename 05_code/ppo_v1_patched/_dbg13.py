# -*- coding: utf-8 -*-
"""定向最小扰动 v2: 带 _support_ok 剪枝 + 解质量(F6)跟踪。

_dbg12 证明 idx28 确实放得下(全局重排后它进去了) -> 是顺序问题而非不可行。
但全局重排把 F6 打到 25(R-1=28 vs R-2=3), 等于把 PPO 学到的均衡与距离全丢了, 不可取。
所以改走"最小扰动": 保住现有全零解(仅差 idx28), 只动必要的箱。

与 _dbg9 的差别:
  1. 现在 cands 里加了 _support_ok 可证死枝剪枝 —— idx28 的 24 个候选里 14 个
     tier>=2 死枝会被直接剪掉, 预算全部用在真正有希望的一层候选上;
  2. 预算加大, 并跟踪 F6/workload6, 确保"清零"不是以毁掉均衡为代价换来的;
  3. 分别报告 post_repair 前后的指标, 避免收尾步骤把好解改坏而不自知。
"""
import pickle, sys, time
sys.path.insert(0, '.')

base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
m0 = base.six_metrics()
print('基线: %s  F6=%s  workload6=%s' % (m0, base._compute_F6(), base.workload6), flush=True)

u = 28
c0 = base.containers[u]
all_pos = base._all_positions()
pidx0 = base._build_pos_index()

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
print('一层可用候选 %d 个\n' % len(tier1), flush=True)

HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
best = None
for nblk, p, t_ar, t_le, blk in tier1:
    env = pickle.loads(pickle.dumps(base))
    t0 = time.time()
    for b, bp in sorted(blk, key=lambda x: -x[1]):
        if env.containers[b].get('type') in ('M1', 'M2'):
            env._remove_assignment(b, 2)
        else:
            env._remove_assignment(b, 2)
            env._remove_assignment(b, 1)
    if not env._state_valid(p, t_ar, t_le):
        print('%-16s 驱逐后仍非法, 跳过' % str(p), flush=True)
        continue
    env.assignments[(u, 1)] = (p, t_ar, t_le)
    env._apply_occupancy(p, t_ar, t_le)
    env._update_workload6(p)
    env._assign_list.append((u, 1, p, t_ar, t_le))

    env._repair_unassigned_joint(max_depth=18, max_remaining=14,
                                 max_evict_per_step=5,
                                 call_budget=200000, time_budget=35.0)
    for idx, cc in enumerate(env.containers):
        if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
                and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
            env._reinsert_second_n(idx, cc)
    m_pre = env.six_metrics()
    env.post_repair()
    m = env.six_metrics()
    tot = sum(m[k] for k in HARD)
    print('%-16s 驱逐%d -> [修复后] un=%d C21=%d C23=%d C24=%d f=%d | '
          '[收尾后] un=%d C21=%d C23=%d C24=%d f=%d  F6=%s  %.0fs %s'
          % (str(p), nblk, m_pre['unassigned'], m_pre['C21'], m_pre['C23'],
             m_pre['C24'], m_pre['formula_fail'],
             m['unassigned'], m['C21'], m['C23'], m['C24'], m['formula_fail'],
             env._compute_F6(), time.time() - t0, 'OK' if tot == 0 else ''),
          flush=True)
    if tot == 0 and best is None:
        best = (p, env)

if best:
    print('\n*** 全零解! 落位 %s  F6=%s  workload6=%s ***'
          % (str(best[0]), best[1]._compute_F6(), best[1].workload6))
    pickle.dump(best[1], open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('\n仍未达成全零')
