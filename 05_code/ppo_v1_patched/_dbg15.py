# -*- coding: utf-8 -*-
"""受保护播种: 先把 idx28 强制落位, 再调用 _repair_unassigned_joint(protected={28}),
让回溯只重排别的箱给它让路, 绝不把它自己掀掉。预期能把 _dbg13 的 unassigned=1 推到 0。

逐条试 6 个有希望的一层候选(按阻碍数升序), 每条只用 ~25s 深回溯 + 受保护约束。
"""
import pickle, sys, time
sys.path.insert(0, '.')

base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
print('基线: %s' % base.six_metrics(), flush=True)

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
tier1 = tier1[:6]
print('试 %d 个候选' % len(tier1), flush=True)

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

    env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                                 call_budget=250000, time_budget=25.0, protected={u})
    for idx, cc in enumerate(env.containers):
        if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
                and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
            env._reinsert_second_n(idx, cc)
    env.post_repair()
    m = env.six_metrics()
    tot = sum(m[k] for k in HARD)
    print('%-16s 驱逐%d -> un=%d C21=%d C23=%d C24=%d f=%d F6=%s %.0fs %s'
          % (str(p), nblk, m['unassigned'], m['C21'], m['C23'], m['C24'],
             m['formula_fail'], env._compute_F6(), time.time() - t0,
             'OK' if tot == 0 else ''), flush=True)
    if tot == 0 and best is None:
        best = (p, env)
        break

if best:
    print('\n*** 全零解! 落位 %s  F6=%s  workload6=%s ***'
          % (str(best[0]), best[1]._compute_F6(), best[1].workload6))
    pickle.dump(best[1], open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('\n受保护播种仍未能全零')
