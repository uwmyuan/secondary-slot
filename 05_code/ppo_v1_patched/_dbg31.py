# -*- coding: utf-8 -*-
"""可达性测试: 对 idx28 枚举所有 R 场 tier-1 槽位, 仅驱逐与 [23,60] 重叠的占用箱,
再放 idx28, 然后用中等强度 _repair_unassigned_joint 回填被驱逐箱, 看能否 un=0。"""
import pickle, sys, time
sys.path.insert(0, '.')
from ppo import YardEnvPPO

src = 'results/ppo/verify_wl6_20260811_144614/best_env.pkl'
base = pickle.load(open(src, 'rb'))
i = 28; c = base.containers[i]
ta_full, tl_full = base._compute_times(c, ('R', 2, 1, 1))  # [23,60]
print('idx28 窗:', (ta_full, tl_full))

# 枚举所有 R 场 tier-1 槽位
r_slots = [(y, ii, j, 1) for y in ('R',) for (yy, ii, j, kk) in base._all_positions() if kk == 1 and yy == 'R']
seen = set(); slots = []
for s in r_slots:
    if s not in seen:
        seen.add(s); slots.append(s)
print('R 场 tier-1 槽位数:', len(slots))

HARD = ('C21','C23','C24','unassigned','formula_fail','init_mismatch')

best = None
for p in slots:
    env = pickle.loads(pickle.dumps(base))
    # 找与 idx28 窗重叠的占用(同槽任意层)
    blockers = []
    for (b, ph), (pp, a, l) in list(env.assignments.items()):
        if tuple(pp)[:3] == p[:3]:   # 同 yard,i,j (任意层)
            if not (l <= ta_full - 1e-6 or a >= tl_full + 1e-6):
                blockers.append((b, ph, a, l))
    if not blockers:
        # 直接可放
        env.assignments[(i,1)] = (p, ta_full, tl_full)
        env._apply_occupancy(p, ta_full, tl_full); env._update_workload6(p)
    else:
        # 驱逐 blocker 的首位(若 blocker 是首位且窗口重叠)
        for (b, ph, a, l) in blockers:
            if ph == 1:
                env._remove_assignment(b, 1)
        env.assignments[(i,1)] = (p, ta_full, tl_full)
        env._apply_occupancy(p, ta_full, tl_full); env._update_workload6(p)
        # 回填被驱逐的 N 箱
        try:
            env._repair_unassigned_joint(max_depth=14, max_remaining=12, max_evict_per_step=5,
                                         call_budget=60000, time_budget=15.0)
        except Exception as e:
            print('  repair 异常@', p, repr(e)); continue
    # 补二次位
    for idx, cc in enumerate(env.containers):
        if cc.get('type') in ('N1','N2') and (idx,1) in env.assignments \
           and (idx,2) not in env.assignments and env._n_requires_second(idx):
            env._reinsert_second_n(idx, cc)
    m = env.six_metrics()
    tot = sum(m[k] for k in HARD)
    tag = 'OK' if tot == 0 else '..'
    print('  槽 %s blockers=%d -> un=%d C21=%d C23=%d C24=%d f=%d 合计=%d %s' % (
        p, len(blockers), m['unassigned'], m['C21'], m['C23'], m['C24'], m['formula_fail'], tot, tag))
    if tot == 0 and best is None:
        best = (p, blockers)
        break

print('=== 最佳可达槽:', best)
