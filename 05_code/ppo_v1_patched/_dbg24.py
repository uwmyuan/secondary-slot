# -*- coding: utf-8 -*-
"""在 _dbg22 同样流程下, 于 post_repair 后打印 6 项; 并定位 formula_fail 的 2 个箱。
同时尝试给每个"应二次位却缺失"的箱暴力补插, 看是否真无合法槽(还是逻辑漏了)。
"""
import pickle, sys, time
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                             call_budget=300000, time_budget=40.0)
for idx, cc in enumerate(env.containers):
    if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
            and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
        env._reinsert_second_n(idx, cc)
env.post_repair()
print('six: %s' % env.six_metrics(), flush=True)

# 定位 formula_fail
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
print('-- formula_fail 明细 --', flush=True)
for b in bad:
    print('FAIL idx%d ph%d %s %s got=%s exp=%s' % b, flush=True)

print('-- 应二次位却缺失 --', flush=True)
missing = []
for idx, c in enumerate(env.containers):
    if (idx, 1) in env.assignments and (idx, 2) not in env.assignments and env._n_requires_second(idx):
        missing.append(idx)
        print('idx%d %s 首位%s 需二次位缺失; 暴力尝试:', flush=True)
        placed = False
        for p in env._all_positions():
            plan = env._plan_second(idx, c, p)
            if plan is None:
                continue
            _, a2, l2 = plan
            if env._state_valid(p, a2, l2):
                print('   可行槽 %s (a2=%s l2=%s)' % (str(p), a2, l2), flush=True)
                placed = True
                break
        if not placed:
            print('   无任何合法二次位槽!', flush=True)
print('done missing=%s' % missing, flush=True)
