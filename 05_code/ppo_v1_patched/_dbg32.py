# -*- coding: utf-8 -*-
"""决定性测试: 对 fresh best_env 直接用 _dbg22 同款强修复参数, 看能否 un=0。
若仍 un=1, 说明该 env 拓扑本身难修; 若可达 0, 说明 post_repair(deep) 路径有 bug。"""
import pickle, sys, time
sys.path.insert(0, '.')
from ppo import YardEnvPPO

env = pickle.load(open('results/ppo/verify_wl6_20260811_144614/best_env.pkl', 'rb'))
print('修复前:', env.six_metrics())

t0 = time.time()
env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                             call_budget=300000, time_budget=60.0)
m1 = env.six_metrics()
print('强修复后:', m1, ' %.1fs' % (time.time() - t0))

for idx, cc in enumerate(env.containers):
    if cc.get('type') in ('N1','N2') and (idx,1) in env.assignments \
       and (idx,2) not in env.assignments and env._n_requires_second(idx):
        env._reinsert_second_n(idx, cc)
m2 = env.six_metrics()
print('补二次位后:', m2)

HARD = ('C21','C23','C24','unassigned','formula_fail','init_mismatch')
print('六项合计:', sum(m2[k] for k in HARD))
print('未分配 N:', [(i,c.get('type')) for i,c in enumerate(env.containers)
                    if c.get('type') in ('N1','N2') and (i,1) not in env.assignments])
