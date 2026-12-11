# -*- coding: utf-8 -*-
"""诊断 best_env.pkl 上 idx28 的修复可达性。
1) 看 ('R',2,1,1) 当前被谁占; 2) 手动模拟 _dbg29: 清掉占 ('R',2,1,1) 的 M 二次位, 落 idx28;
3) post_repair 补二次位; 4) 打印六指标。若手动可达 0 而 deep 修不到, 说明修复搜索有缺陷。"""
import pickle, sys, time, traceback
sys.path.insert(0, '.')
from ppo import YardEnvPPO

env = pickle.load(open('results/ppo/verify_wl6_20260811_144614/best_env.pkl', 'rb'))
print('初始六指标:', env.six_metrics())
i = 28; c = env.containers[i]

# 1) 谁在 ('R',2,1,1)
occ = [(b, ph, a, l) for (b, ph), (pos, a, l) in env.assignments.items()
       if tuple(pos) == ('R', 2, 1, 1)]
print("('R',2,1,1) 占用:", occ)

# 2) 手动落 idx28 @ ('R',2,1,1): 先清同槽全部(含上方闭包), 再落 idx28
def clear_slot(env, pos):
    yard, ii, j, k = pos
    K_set = env.data.get("K1" if yard == "P" else "K2") or [1, 2]
    removed = []
    for kk in range(1, max(K_set) + 1):
        cal = (yard, ii, j, kk)
        for (b, ph), (pp, a, l) in list(env.assignments.items()):
            if tuple(pp) == cal:
                env._remove_assignment(b, ph); removed.append((b, ph))
    return removed

removed = clear_slot(env, ('R', 2, 1, 1))
print('清除:', removed)
ta, tl = env._compute_times(c, ('R', 2, 1, 1))
ok = env._state_valid(('R', 2, 1, 1), ta, tl)
print('idx28 落 ('R',2,1,1) 校验:', ok, '窗', (ta, tl))
env.assignments[(i, 1)] = (('R', 2, 1, 1), ta, tl)
env._apply_occupancy(('R', 2, 1, 1), ta, tl)
env._update_workload6(('R', 2, 1, 1))
print('落位后六指标:', env.six_metrics())

# 3) 补二次位
for idx, cc in enumerate(env.containers):
    if cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments \
       and (idx, 2) not in env.assignments and env._n_requires_second(idx):
        env._reinsert_second_n(idx, cc)
print('补二次位后六指标:', env.six_metrics())

# 4) 再跑一次 post_repair 收尾
try:
    t0 = time.time()
    env.post_repair(deep=True)
    print('post_repair(deep) 后:', env.six_metrics(), ' %.1fs' % (time.time() - t0))
except Exception as e:
    print('post_repair(deep) 异常:', repr(e))
    traceback.print_exc()
print('最终六指标:', env.six_metrics())
