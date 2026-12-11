# -*- coding: utf-8 -*-
"""复现 _dbg19 的 ('R',2,1,2) 放置, 但用当前(整数网格)代码, 看 C23 是否真为 0。
(dbg19 当时跑的是 1e-3 margin 旧代码, 可能掩盖了 C23; 现在应暴露)。"""
import pickle, sys, time
sys.path.insert(0, '.')
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
u = [i for i, c in enumerate(base.containers)
     if c.get('type') in ('N1', 'N2') and (i, 1) not in base.assignments][0]
c0 = base.containers[u]
A, L = c0.get('A'), c0.get('L')
t_ar = A + 1
p = ('R', 2, 1, 2)
lower = base.occupancy.get(base._key((p[0], p[1], p[2], p[3]-1)), [])
print('下层(%s)=%s' % (str((p[0],p[1],p[2],p[3]-1)), lower), flush=True)
for la, ll in lower:
    print('  la=%s ll=%s eff=%s' % (la, ll, base._effective_departure(p[0],p[1],p[2],p[3]-1,la,ll)), flush=True)
# 整数截断窗
cap = None
for la, ll in lower:
    if la <= t_ar + 1e-6:
        eff = base._effective_departure(p[0],p[1],p[2],p[3]-1,la,ll)
        c_le = min(L-2, __import__('math').floor(eff+1e-9)-1)
        if cap is None or c_le > cap:
            cap = c_le
print('整数截断窗 [%s, %s]' % (t_ar, cap), flush=True)
# 冲突: 同栈(任意层)在 t_ar2=cap+1 是否有事件
t_ar2 = cap + 1
print('t_ar2(二次位到达)=%s' % t_ar2, flush=True)
for (yard,i,j,k), cal in base.occupancy.items():
    if (yard,i,j) == (p[0],p[1],p[2]):
        for (ea, el) in cal:
            if abs(ea-t_ar2) < 1e-3 or abs(el-t_ar2) < 1e-3:
                print('  同栈事件冲突: 层%s %s~%s' % (k, ea, el), flush=True)

env = pickle.loads(pickle.dumps(base))
# 移除同层阻碍
pidx0 = base._build_pos_index()
blk = base._blockers_at(p, t_ar, cap, pidx0)
print('blkers=%s' % [(b, bp) for (b,bp) in blk if b!=u], flush=True)
for b, bp in sorted([(b,bp) for (b,bp) in blk if b!=u], key=lambda x:-x[1]):
    if env.containers[b].get('type') in ('M1','M2'):
        env._remove_assignment(b, 2)
    else:
        env._remove_assignment(b, 2); env._remove_assignment(b, 1)
env.assignments[(u,1)] = (p, t_ar, cap)
env._apply_occupancy(p, t_ar, cap)
env._update_workload6(p)
env._assign_list.append((u,1,p,t_ar,cap))
env._reinsert_second_n(u, c0)
env.post_repair()
m = env.six_metrics()
print('结果: %s 六项合计=%d' % (m, sum(m[k] for k in HARD)), flush=True)
