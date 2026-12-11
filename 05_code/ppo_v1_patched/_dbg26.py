# -*- coding: utf-8 -*-
"""保存 _repair_unassigned_joint 直出状态(不经后续手动循环/post_repair), 供定点检查 C23。"""
import pickle, sys
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('入口: %s' % env.six_metrics(), flush=True)
env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                             call_budget=300000, time_budget=40.0)
m = env.six_metrics()
print('修复直出: %s  F6=%s' % (m, env._compute_F6()), flush=True)
pickle.dump(env, open('_dbg_env_repair_out.pkl', 'wb'))
print('saved _dbg_env_repair_out.pkl')
