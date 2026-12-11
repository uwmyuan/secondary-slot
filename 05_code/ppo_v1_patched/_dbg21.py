# -*- coding: utf-8 -*-
"""定位 _dbg20 的 formula_fail=2: 打印每个 assignment 的公式校验细节, 找出谁不通过。"""
import pickle, sys
sys.path.insert(0, '.')
env = pickle.load(open('_dbg_env_zero.pkl', 'rb'))
print('six: %s' % env.six_metrics(), flush=True)
eps = 1e-4
bad = []
for (idx, phase), (pos, t_ar, t_le) in env.assignments.items():
    c = env.containers[idx]; t = c.get('type')
    A = c.get('A', 0); L = c.get('L', 0)
    has_second = (idx, 2) in env.assignments
    if phase == 1:
        exp_ar = 0.0 if t in ('M1', 'M2') else (A + 1)
        if abs(t_ar - exp_ar) > eps:
            bad.append((idx, phase, pos, 'ar', t_ar, exp_ar))
        if not has_second:
            if abs(t_le - (L - 2)) > eps:
                bad.append((idx, phase, pos, 'le(无二次)', t_le, L - 2))
        else:
            if t_le < t_ar + 1 - eps:
                bad.append((idx, phase, pos, 'le(有二次)<t_ar+1', t_le, t_ar + 1))
    else:
        first = env.assignments.get((idx, 1))
        if first:
            f_le = first[2]
            exp_ar = f_le + 1
            exp_le = L - 2
            if abs(t_ar - exp_ar) > eps:
                bad.append((idx, phase, pos, 'ar', t_ar, exp_ar))
            if abs(t_le - exp_le) > eps:
                bad.append((idx, phase, pos, 'le', t_le, exp_le))
for b in bad:
    print('FAIL idx%d ph%d %s %s got=%s exp=%s' % b, flush=True)
if not bad:
    print('无公式不通过 —— 重新加载后已不一致? 直接重算')
