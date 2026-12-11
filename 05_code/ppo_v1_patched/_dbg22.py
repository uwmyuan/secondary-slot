# -*- coding: utf-8 -*-
"""与 _dbg20 同样流程, 但分别在 修复后 / post_repair后 打印六项, 看 formula_fail 何时清零。"""
import pickle, sys, time
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()

t0 = time.time()
env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                             call_budget=300000, time_budget=40.0)
m1 = env.six_metrics()
print('仅修复后: %s  %.1fs' % (m1, time.time() - t0), flush=True)

for idx, cc in enumerate(env.containers):
    if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
            and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
        env._reinsert_second_n(idx, cc)
m2 = env.six_metrics()
print('补二次位后: %s' % m2, flush=True)

env.post_repair()
m3 = env.six_metrics()
print('post_repair后: %s  F6=%s' % (m3, env._compute_F6()), flush=True)
tot = sum(m3[k] for k in HARD)
print('六项合计=%d %s' % (tot, '<== 全零' if tot == 0 else '仍非零'))
if tot == 0:
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
    print('saved')
