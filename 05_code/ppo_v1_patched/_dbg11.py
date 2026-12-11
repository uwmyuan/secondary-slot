# -*- coding: utf-8 -*-
"""M 类首箱位的层位分布 —— 找出真正卡死 idx28 的东西。

_dbg10 证明容量不是瓶颈(峰值只需 11 条栈, 有 24 条),
但 _dbg8 显示 idx28 的 24 条栈里有 14 条一层被判"触及 M 首箱位不可动"。
两者要同时成立, 只有一种解释: M 的首箱位被 dat 钉在了二层/三层,
于是它下面的一层槽虽然是空的, 却不能放箱(不能在已有箱下方插箱, 会把上面的箱架空)。
本脚本核实这一点, 并量化到底损失了多少一层容量。
"""
import pickle, sys, collections
sys.path.insert(0, '.')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()

C = env.containers
print('=== M 类首箱位(dat 钉死)层位分布 ===')
tier_cnt = collections.Counter()
m_first = []
for i, c in enumerate(C):
    if c.get('type') not in ('M1', 'M2'):
        continue
    asg = env.assignments.get((i, 1))
    if not asg:
        continue
    pos, a, l = asg
    tier_cnt[pos[3]] += 1
    m_first.append((i, c.get('type'), pos, a, l))

for k in sorted(tier_cnt):
    print('  层 %d: %d 个 M 首箱位' % (k, tier_cnt[k]))

print('\n=== 被 M 架空的一层槽 (M 首箱位在 k>=2 且其下方一层为空) ===')
occ = env.occupancy
floating = []
for i, t, pos, a, l in sorted(m_first, key=lambda x: x[2]):
    if pos[3] < 2:
        continue
    below = (pos[0], pos[1], pos[2], pos[3] - 1)
    cal = occ.get(env._key(below), [])
    cover = [(ca, cl) for ca, cl in cal if ca <= a + 1e-6 and cl > l + 1e-6]
    tag = '下层有支撑' if cover else '下层悬空(架空)'
    if not cover:
        floating.append((i, t, pos, a, l))
    print('  idx%-3d %-3s @%s win=[%3s,%3s]  %s' % (i, t, str(pos), a, l, tag))

print('\n架空的 M 首箱位共 %d 个' % len(floating))

# 量化: idx28 窗口 [23,60] 内, 有多少条栈的一层因为上方 M 而不可用
u = 28
c0 = C[u]
au, lu = env._compute_times(c0, ('P', 1, 1, 1))
print('\n=== idx%d win=[%s,%s] 期间, 一层槽可用性分解 ===' % (u, au, lu))
all_pos = env._all_positions()
pidx = env._build_pos_index()
stacks = sorted({(p[0], p[1], p[2]) for p in all_pos})
cat = collections.Counter()
detail = []
for st in stacks:
    inst = (st[0], st[1], st[2], 1)
    blk = env._blockers_at(inst, au, lu, pidx)
    if blk is None:
        # 找出到底是哪个 M 首箱位挡的
        who = []
        for k in (1, 2, 3):
            for (b, bp, ba, bl) in pidx.get((st[0], st[1], st[2], k), ()):
                if bp == 1 and C[b].get('type') in ('M1', 'M2') \
                        and not (bl <= au + 1e-6 or ba >= lu - 1e-6):
                    who.append('idx%d(%s)@层%d' % (b, C[b].get('type'), k))
        upper = [w for w in who if '层1' not in w]
        if upper and not [w for w in who if '层1' in w]:
            cat['被上层M首箱位挡住(一层其实是空的)'] += 1
        else:
            cat['一层被M首箱位直接占用'] += 1
        detail.append((st, 'M-FIXED', who))
    else:
        blk = [(b, bp) for (b, bp) in blk if b != u]
        cat['可用(需驱逐%d箱)' % len(blk)] += 1
        detail.append((st, 'OK', blk))

print()
for k, v in sorted(cat.items(), key=lambda x: -x[1]):
    print('  %-32s %d' % (k, v))
print('\n逐栈明细:')
for st, kind, info in detail:
    print('  %-14s %-9s %s' % (str(st), kind, info))
