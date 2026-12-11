# -*- coding: utf-8 -*-
"""真正可行的 unassigned=0 路径: idx28 占一层(R 场 tier-1), 不截断、无二次位时序冲突。

之前 _dbg13/_dbg15 只驱逐 N 箱, 但 idx28 满窗 [23,60] 与 R 场 tier-1 的 M 首箱位[M2 首位于
R, 窗口 ~0..离开]重叠; 这些 M 首箱位不可动。但 M 的**二次位**是可移动的 —— 若某 R tier-1
槽的 tier-1 已被一个 M 首箱位占死(无法挪), 那就没戏; 但若该 slot 的 tier-1 是被"另一个箱的
二次位"占着, 或者该 slot 的 M 首箱位离开够晚、idx28 能嵌进去, 则有戏。

本脚本穷举所有 R 场 tier-1 候选, 对每个: 用全窗 [23,60] 找阻碍, 驱逐(遇 M 首箱位则跳过该候选,
遇 M 二次位/N 则拔), 落 idx28, 跑受保护回溯修复, 看能否 unassigned=0 且 C23/C24=0。

若某候选成功, 它就是"未被截断污染"的干净解; 若全失败, 则确认 unassigned=1 是结构下限。
"""
import pickle, sys, time
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
print('基线: %s' % base.six_metrics(), flush=True)
U = [i for i, c in enumerate(base.containers)
     if c.get('type') in ('N1', 'N2') and (i, 1) not in base.assignments]
u = U[0]
c0 = base.containers[u]
A, L = c0.get('A'), c0.get('L')
t_ar, t_le = A + 1, L - 2

all_pos = base._all_positions()
pidx0 = base._build_pos_index()
cand = []
for p in all_pos:
    if p[0] != 'R' or p[3] != 1:
        continue
    blk = base._blockers_at(p, t_ar, t_le, pidx0)
    if blk is None:
        cand.append((len(blk) if blk is not None else 999, p, []))  # 不可能
        continue
    blk = [(b, bp) for (b, bp) in blk if b != u]
    # 含 M 首箱位阻碍 -> 该槽 tier-1 被 dat 固定死, 无法腾出 -> 跳过
    if any(base.containers[b].get('type') in ('M1', 'M2') and bp == 1 for (b, bp) in blk):
        continue
    cand.append((len(blk), p, blk))
cand.sort()
print('R tier-1 候选(无 M 首位阻碍): %d 个' % len(cand), flush=True)
for n, p, _ in cand[:12]:
    print('  %s 阻碍=%d' % (str(p), n), flush=True)

best = None
for nb, p, blk in cand:
    env = pickle.loads(pickle.dumps(base))
    t0 = time.time()
    for b, bp in sorted(blk, key=lambda x: -x[1]):
        if env.containers[b].get('type') in ('M1', 'M2'):
            env._remove_assignment(b, 2)          # M 二次位可动
        else:
            env._remove_assignment(b, 2)
            env._remove_assignment(b, 1)
    if not env._state_valid(p, t_ar, t_le):
        print('%-14s 驱逐后仍非法' % str(p), flush=True)
        continue
    env.assignments[(u, 1)] = (p, t_ar, t_le)
    env._apply_occupancy(p, t_ar, t_le)
    env._update_workload6(p)
    env._assign_list.append((u, 1, p, t_ar, t_le))
    env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                                 call_budget=250000, time_budget=25.0, protected={u})
    for idx, cc in enumerate(env.containers):
        if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
                and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
            env._reinsert_second_n(idx, cc)
    env.post_repair()
    m = env.six_metrics()
    tot = sum(m[k] for k in HARD)
    print('%-14s 驱逐%d -> un=%d C21=%d C23=%d C24=%d f=%d F6=%s %.0fs %s'
          % (str(p), nb, m['unassigned'], m['C21'], m['C23'], m['C24'], m['formula_fail'],
             env._compute_F6(), time.time()-t0, '<== 全零' if tot==0 else ''), flush=True)
    if tot == 0:
        best = (p, env); break
if best:
    print('\n*** 干净全零解(一层 R 场)! 落位 %s ***' % str(best[0]))
    pickle.dump(best[1], open('_dbg_env_zero.pkl', 'wb'))
    print('saved _dbg_env_zero.pkl')
else:
    print('\nR tier-1 路径也未能全零 -> unassigned=1 确为结构下限')
