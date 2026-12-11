# -*- coding: utf-8 -*-
"""定位 _dbg22 终态的 C23=1: 打印每个栈的事件聚类, 找 >1 事件的同刻簇。"""
import pickle, sys, math
sys.path.insert(0, '.')
env = pickle.load(open('_dbg_env_repair_out.pkl', 'rb'))
print('six: %s' % env.six_metrics(), flush=True)
# 复用 six_metrics 的 C23 聚类逻辑
from collections import defaultdict
eps = 1e-6
stack_events = defaultdict(list)
for (yard, i, j, k), cal in env.occupancy.items():
    for (ar, le) in cal:
        stack_events[(yard, i, j)].append((ar, 'a'))
        stack_events[(yard, i, j)].append((le, 'd'))
print('-- C23 同刻簇 --', flush=True)
found = False
for stack, evs in stack_events.items():
    evs_sorted = sorted(evs, key=lambda x: x[0])
    groups = []
    if evs_sorted:
        cur = [evs_sorted[0]]
        for e in evs_sorted[1:]:
            if abs(e[0] - cur[-1][0]) < 1e-3:
                cur.append(e)
            else:
                groups.append(cur); cur = [e]
        groups.append(cur)
    for g in groups:
        if len(g) <= 1:
            continue
        t0 = g[0][0]
        if abs(t0) < 1e-3 and all(kd == 'a' for _, kd in g):
            continue
        found = True
        members = []
        for (t, kd) in g:
            # 找归属箱
            who = []
            for (yard, i, j, k), cal in env.occupancy.items():
                if (yard, i, j) != stack:
                    continue
                for (ar, le) in cal:
                    if abs(ar - t) < 1e-9 and kd == 'a':
                        who.append((k, 'ar'))
                    if abs(le - t) < 1e-9 and kd == 'd':
                        who.append((k, 'le'))
            members.append((t, kd, who))
        print('栈%s 时刻%.4f 事件=%s' % (str(stack), t0, members), flush=True)
if not found:
    print('未检出 C23 簇(说明是 _dbg_env_repair_out.pkl 之外的状态)')
