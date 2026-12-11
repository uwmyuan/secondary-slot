# -*- coding: utf-8 -*-
"""多起点随机构造: 判定 unassigned=0 究竟可不可达。

动机: _dbg12/_dbg14 显示"构造一次"只要毫秒级(0.0s), 而定向回溯每条要 60s。
既然构造这么便宜, 就别再跟回溯搜索死磕 —— 直接做几千次随机重启构造,
看 unassigned 的分布下界。若有任何一次到 0, 说明可达, 并且我们拿到了可行的落位方案;
若几千次最好仍是 1, 那 unassigned=1 就是这套 M 钉死布局下的实际下界(强证据)。

随机化维度: (a) 同优先级内箱顺序洗牌; (b) 候选位打分加噪; (c) 叠层/一层偏好随机。
M 首箱位始终不动。
"""
import pickle, sys, time, random, collections
sys.path.insert(0, '.')

TRIALS = int(sys.argv[1]) if len(sys.argv) > 1 else 3000

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('基线:', env.six_metrics(), flush=True)

C = env.containers
N_idx = [i for i, c in enumerate(C) if c.get('type') in ('N1', 'N2')]

def nat(i):
    return env._compute_times(C[i], ('P', 1, 1, 1))

NAT = {i: nat(i) for i in N_idx}

# 数据级宿主数(仅用于优先级)
def host_cnt(i):
    ai, li = NAT[i]
    n = 0
    for j, cj in enumerate(C):
        if j == i:
            continue
        if cj.get('type') in ('M1', 'M2'):
            a = env.assignments.get((j, 1))
            if not a:
                continue
            aj, lj = a[1], a[2]
        else:
            if j not in NAT:
                continue
            aj, lj = NAT[j]
        if aj <= ai + 1e-6 and lj > li + 1e-6:
            n += 1
    return n

HOST = {i: host_cnt(i) for i in N_idx}

# 清空所有 N, 记录"只有 M"的基态
for i in N_idx:
    env._remove_assignment(i, 2)
    env._remove_assignment(i, 1)
BASE = env._state_snapshot()

ALLP = env._all_positions()
POS1 = [p for p in ALLP if p[3] == 1]

best = None
dist = collections.Counter()
t0 = time.time()
for trial in range(TRIALS):
    env._state_restore(BASE)
    rnd = random.Random(trial)
    # 优先级: 零宿主优先, 组内洗牌
    groups = collections.defaultdict(list)
    for i in N_idx:
        groups[HOST[i]].append(i)
    order = []
    for h in sorted(groups):
        g = groups[h][:]
        rnd.shuffle(g)
        order.extend(g)
    # 少量整体扰动
    if rnd.random() < 0.5:
        for _ in range(rnd.randint(1, 6)):
            a = rnd.randrange(len(order)); b = rnd.randrange(len(order))
            order[a], order[b] = order[b], order[a]

    prefer_high = rnd.random() < 0.5
    for i in order:
        c = C[i]
        cands = []
        for p in ALLP:
            t_ar, t_le = env._compute_times(c, p)
            if not env._time_feasible(c, t_ar, t_le):
                continue
            if not env._state_valid(p, t_ar, t_le):
                continue
            occ = len(env.occupancy.get(env._key(p), []))
            key = (-p[3] if prefer_high else p[3], -occ, rnd.random())
            cands.append((key, p, t_ar, t_le))
        if not cands:
            continue
        cands.sort(key=lambda x: x[0])
        _, p, t_ar, t_le = cands[0]
        env.assignments[(i, 1)] = (p, t_ar, t_le)
        env._apply_occupancy(p, t_ar, t_le)
        env._update_workload6(p)
        env._assign_list.append((i, 1, p, t_ar, t_le))

    un = sum(1 for i in N_idx if (i, 1) not in env.assignments)
    dist[un] += 1
    if best is None or un < best[0]:
        best = (un, env._state_snapshot(), trial)
        print('  trial %d: unassigned=%d  (%.0fs)' % (trial, un, time.time() - t0), flush=True)
        if un == 0:
            break

print('\n跑了 %d 次, 用时 %.0fs' % (sum(dist.values()), time.time() - t0))
print('unassigned 分布:', dict(sorted(dist.items())))
print('最好 = %d (trial %d)' % (best[0], best[2]))

if best[0] == 0:
    env._state_restore(best[1])
    for i in N_idx:
        if (i, 1) in env.assignments and (i, 2) not in env.assignments and env._n_requires_second(i):
            env._reinsert_second_n(i, C[i])
    m = env.six_metrics()
    print('\n补二次位后:', m)
    print('F6=%s workload6=%s' % (env._compute_F6(), env.workload6))
    pickle.dump(env, open('_dbg_env_zero_raw.pkl', 'wb'))
    print('已保存 _dbg_env_zero_raw.pkl')
