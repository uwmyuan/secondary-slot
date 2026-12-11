# -*- coding: utf-8 -*-
"""idx28 结构性诊断: 它到底被什么挡住?

问题背景: 快档 post_repair 后 unassigned=1, 只剩 idx28(N2)。
_dbg7 已用 Dilworth 界证明整例不是容量不可行(12 < 24 栈)。
那么 idx28 放不下只可能是三种原因之一:
  (a) 所有候选槽的一层被 M 首箱位(dat 固定)占死  -> 局部修复无解, 只能改解码/训练信号
  (b) 阻碍箱可驱逐, 但驱逐后无处回填              -> 搜索深度/顺序问题, 可调参
  (c) idx28 窗口过宽, 只能落一层, 而一层全忙       -> 需要让出整条栈, 属全局同步问题
本脚本逐槽给出判据, 直接区分 (a)/(b)/(c)。
"""
import pickle, sys, collections
sys.path.insert(0, '.')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
m = env.six_metrics()
print('post_repair 后 six_metrics:', m)

un = [i for i, c in enumerate(env.containers)
      if c.get('type') in ('N1', 'N2') and (i, 1) not in env.assignments]
print('未分配:', un)
if not un:
    print('已无未分配箱')
    sys.exit(0)

u = un[0]
c = env.containers[u]
print('\n=== 目标箱 idx%d ===' % u)
print('type=%s A=%s L=%s require_second=%s' %
      (c.get('type'), c.get('A'), c.get('L'), c.get('require_second')))

all_pos = env._all_positions()
pidx = env._build_pos_index()

# 该箱在各候选位的时间窗(N 首位时刻只与位置的距离项有关)
stats = collections.Counter()
tier1_detail = []
evictable_slots = []

for p in all_pos:
    t_ar, t_le = env._compute_times(c, p)
    if not env._time_feasible(c, t_ar, t_le):
        stats['时间不可行'] += 1
        continue
    blk = env._blockers_at(p, t_ar, t_le, pidx)
    if blk is None:
        stats['触及M首箱位(不可动)'] += 1
        if p[3] == 1:
            tier1_detail.append((p, t_ar, t_le, 'M-FIXED'))
        continue
    blk = [(b, bp) for (b, bp) in blk if b != u]
    if not blk:
        ok = env._state_valid(p, t_ar, t_le)
        if ok:
            stats['空槽且合法(应该能放!)'] += 1
            evictable_slots.append((p, t_ar, t_le, []))
        else:
            stats['空槽但悬空(下层无支撑)'] += 1
            if p[3] == 1:
                tier1_detail.append((p, t_ar, t_le, 'EMPTY-INVALID'))
    else:
        stats['有阻碍但可驱逐(%d个)' % len(blk)] += 1
        evictable_slots.append((p, t_ar, t_le, blk))
        if p[3] == 1:
            tier1_detail.append((p, t_ar, t_le, 'BLK:%s' % blk))

print('\n--- 候选槽分类统计 (共 %d 个位置) ---' % len(all_pos))
for k, v in sorted(stats.items(), key=lambda x: -x[1]):
    print('  %-28s %d' % (k, v))

print('\n--- 一层(tier=1)槽逐个说明 ---')
for p, a, l, why in sorted(tier1_detail):
    print('  %s  win=[%.0f,%.0f]  %s' % (str(p), a, l, why))

print('\n--- 可驱逐候选槽(共 %d), 按阻碍数排序 ---' % len(evictable_slots))
for p, a, l, blk in sorted(evictable_slots, key=lambda x: len(x[3]))[:20]:
    desc = []
    for b, bp in blk:
        bt = env.containers[b].get('type')
        bpos, ba, bl = env.assignments[(b, bp)]
        desc.append('idx%d(%s,ph%d,win[%.0f,%.0f])' % (b, bt, bp, ba, bl))
    print('  %s win=[%.0f,%.0f] 阻碍=%s' % (str(p), a, l, ' '.join(desc) or '无'))

# 关键判据: idx28 窗口有多宽? 有多少箱的窗口能"真包含"它(即它能叠在谁头上)
print('\n--- idx%d 能否叠在别人头上? (需下层 a<=本箱a 且 dep>本箱l) ---' % u)
sample_p = all_pos[0]
ta, tl = env._compute_times(c, sample_p)
print('idx%d 典型窗口 = [%.0f, %.0f], 宽度 %.0f' % (u, ta, tl, tl - ta))
hosts = 0
for (b, bp), (bpos, ba, bl) in sorted(env.assignments.items()):
    if ba <= ta + 1e-6 and bl > tl + 1e-6:
        hosts += 1
        print('  可作下层宿主: idx%d(%s) ph%d @%s win=[%.0f,%.0f]' %
              (b, env.containers[b].get('type'), bp, str(bpos), ba, bl))
print('可作下层宿主的箱数 =', hosts)
