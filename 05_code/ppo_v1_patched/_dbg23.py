# -*- coding: utf-8 -*-
"""在已保存的 _dbg_env_zero.pkl 上找 2 个 formula_fail 的箱: 它们的首/二次位状态。"""
import pickle, sys
sys.path.insert(0, '.')
env = pickle.load(open('_dbg_env_zero.pkl', 'rb'))
print('six: %s' % env.six_metrics(), flush=True)
eps = 1e-4
bad = []
for (idx, phase), (pos, t_ar, t_le) in sorted(env.assignments.items()):
    c = env.containers[idx]; t = c.get('type')
    A = c.get('A', 0); L = c.get('L', 0)
    has_second = (idx, 2) in env.assignments
    if phase == 1:
        exp_ar = 0.0 if t in ('M1', 'M2') else (A + 1)
        if abs(t_ar - exp_ar) > eps:
            bad.append((idx, phase, pos, 'ar', t_ar, exp_ar))
        if not has_second:
            if abs(t_le - (L - 2)) > eps:
                bad.append((idx, phase, pos, 'le(无二)', t_le, L - 2))
        else:
            if t_le < t_ar + 1 - eps:
                bad.append((idx, phase, pos, 'le(有二)<a+1', t_le, t_ar + 1))
    else:
        first = env.assignments.get((idx, 1))
        if first:
            f_le = first[2]
            if abs(t_ar - (f_le + 1)) > eps:
                bad.append((idx, phase, pos, 'ar', t_ar, f_le + 1))
            if abs(t_le - (L - 2)) > eps:
                bad.append((idx, phase, pos, 'le', t_le, L - 2))
for b in bad:
    print('FAIL idx%d ph%d %s %s got=%s exp=%s' % b, flush=True)

# 额外: 找"有首位但按 C4/C5 应二次位却无"的箱
print('\n-- 应二次位却缺失 --', flush=True)
for idx, c in enumerate(env.containers):
    if (idx, 1) in env.assignments and (idx, 2) not in env.assignments:
        if env._n_requires_second(idx):
            print('idx%d %s 首位%s 需要二次位但缺失' % (idx, c.get('type'), env.assignments[(idx,1)][0]), flush=True)
print('done', flush=True)
