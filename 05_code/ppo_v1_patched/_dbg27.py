# -*- coding: utf-8 -*-
"""诊断: (1) trunc_cap 对 ('R',2,1,2) 返回什么? (2) 集成修复的 cands 对 idx28 生成了哪些截断候选?"""
import pickle, sys
sys.path.insert(0, '.')
env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
U = [i for i, c in enumerate(env.containers)
     if c.get('type') in ('N1', 'N2') and (i, 1) not in env.assignments]
u = U[0]
c0 = env.containers[u]
A, L = c0.get('A'), c0.get('L')
t_ar = A + 1

print('idx%d type=%s A=%s L=%s' % (u, c0.get('type'), A, L), flush=True)
# (1) 对几个 R 场 k>=2 直接问 trunc_cap
for p in env._all_positions():
    if p[0] == 'R' and p[3] >= 2:
        wc = env.trunc_cap(p, t_ar, L - 2, c0)
        if wc is not None:
            print('trunc_cap %s -> %s' % (str(p), wc), flush=True)

# (2) 构造一个临时 repair 调用, 截获 cands 输出(只读, 不改状态)
# 用反射拿 cands: 通过 _repair_unassigned_joint 内部定义, 这里直接复刻简化版枚举
print('\n-- 模拟 cands 截断候选(仅看 idx28 ph1) --', flush=True)
seen = set()
for p in env._all_positions():
    t_ar2, t_le2 = env._compute_times(c0, p)
    if not env._time_feasible(c0, t_ar2, t_le2):
        continue
    wc = env.trunc_cap(p, t_ar2, t_le2, c0)
    if wc is not None:
        ta, tl = wc
        key = (p, ta, tl)
        if key in seen:
            continue
        seen.add(key)
        print('截断候选 %s 窗口[%s,%s]' % (str(p), ta, tl), flush=True)
print('done', flush=True)
