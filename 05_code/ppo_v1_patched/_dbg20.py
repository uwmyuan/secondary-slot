# -*- coding: utf-8 -*-
"""回归验证: 集成截断窗候选后, 走真实 _repair_unassigned_joint 入口能否自动 unassigned=0。

不重新训练, 直接对 _dbg_env.pkl(ppo 解 + post_repair 基线, un=1)调用深档修复,
确认 trunc_cap 集成进了 cands 之后, idx28 能被自动落到 M 箱正上方(无需手动播种)。
"""
import pickle, sys, time
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('入口基线: %s  F6=%s' % (env.six_metrics(), env._compute_F6()), flush=True)

t0 = time.time()
env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                             call_budget=300000, time_budget=40.0)
for idx, cc in enumerate(env.containers):
    if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
            and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
        env._reinsert_second_n(idx, cc)
env.post_repair()
m = env.six_metrics()
tot = sum(m[k] for k in HARD)
print('深档修复后: %s  F6=%s  %.0fs' % (m, env._compute_F6(), time.time() - t0), flush=True)
print('六项合计=%d %s' % (tot, '<== 全零!' if tot == 0 else ''), flush=True)

if (28, 1) in env.assignments:
    f = env.assignments[(28, 1)]
    s = env.assignments.get((28, 2))
    print('idx28 首位 %s 窗口 %s' % (str(f[0]), str((f[1], f[2]))))
    if s:
        print('idx28 二次位 %s 窗口 %s' % (str(s[0]), str((s[1], s[2]))))

if tot == 0:
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
