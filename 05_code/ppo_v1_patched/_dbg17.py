# -*- coding: utf-8 -*-
"""LNS(大邻域搜索)冲刺 unassigned=0。

为什么换成 LNS:
  - 相位感知回溯(_repair_unassigned_joint)是"精确但窄"的: 只驱逐直接阻碍, 级联一深就爆,
    实测反复停在 unassigned=1(把 idx28 放进去, 又把 idx25 挤出来), 60s/次太贵;
  - 纯随机构造很便宜(4000 次 18s), 但起点差, 最好只有 4;
  - PPO 解已经很好(un=1, F6=17)。所以正确做法是: 以 PPO 解为起点, 用"摧毁一小片 + 重建"
    的大邻域搜索去跳出这个局部最优 —— 这也是本项目 ALNS 一贯的范式。

摧毁算子(轮换):
  a) 时间邻域: 拆掉与未分配箱窗口重叠的若干 N 箱(最相关);
  b) 栈邻域:   随机挑 1~3 条栈, 拆掉其上所有可动 N 箱(整条腾空, 正好对付"需要整窗一层"的宽箱);
  c) 随机:     随机拆 K 个 N 箱。
重建: 未分配箱(含刚拆的)按"零宿主优先 + 窗口宽优先"重排, 随机打破平手。
接受准则: 字典序 (unassigned, 硬违规, F6) 不变差就接受(允许平移以逃出平台期)。
"""
import pickle, sys, time, random, collections
sys.path.insert(0, '.')

TIME_LIMIT = float(sys.argv[1]) if len(sys.argv) > 1 else 240.0

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
m0 = env.six_metrics()
print('起点: %s F6=%s' % (m0, env._compute_F6()), flush=True)

C = env.containers
N_idx = [i for i, c in enumerate(C) if c.get('type') in ('N1', 'N2')]
ALLP = env._all_positions()
STACKS = sorted({(p[0], p[1], p[2]) for p in ALLP})

def nat(i):
    return env._compute_times(C[i], ('P', 1, 1, 1))
NAT = {i: nat(i) for i in N_idx}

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

def unassigned_list():
    return [i for i in N_idx if (i, 1) not in env.assignments]

def hard_score():
    """返回 (未分配数, 硬违规和, F6) —— 字典序越小越好"""
    m = env.six_metrics()
    viol = m['C21'] + m['C23'] + m['C24'] + m['formula_fail'] + m['init_mismatch']
    return (m['unassigned'], viol, env._compute_F6()), m

def rebuild(pool, rnd):
    """把 pool 里的箱按最受约束优先重放"""
    order = sorted(pool, key=lambda i: (HOST[i], -(NAT[i][1] - NAT[i][0]), rnd.random()))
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
            cands.append(((p[3], -occ, rnd.random()), p, t_ar, t_le))
        if not cands:
            continue
        cands.sort(key=lambda x: x[0])
        _, p, t_ar, t_le = cands[0]
        env.assignments[(i, 1)] = (p, t_ar, t_le)
        env._apply_occupancy(p, t_ar, t_le)
        env._update_workload6(p)
        env._assign_list.append((i, 1, p, t_ar, t_le))

def strip(idxs):
    for i in idxs:
        env._remove_assignment(i, 2)
        env._remove_assignment(i, 1)

cur_score, _ = hard_score()
best_score = cur_score
best_snap = env._state_snapshot()
print('起点分数 (un, viol, F6) =', cur_score, flush=True)

rnd = random.Random(12345)
t0 = time.time()
it = 0
accepted = 0
while time.time() - t0 < TIME_LIMIT:
    it += 1
    snap = env._state_snapshot()
    un = unassigned_list()
    op = rnd.random()
    pool = set(un)
    if op < 0.40 and un:
        # a) 时间邻域
        u = rnd.choice(un)
        ua, ul = NAT[u]
        cand = [i for i in N_idx if (i, 1) in env.assignments
                and NAT[i][0] < ul and NAT[i][1] > ua]
        rnd.shuffle(cand)
        pool |= set(cand[:rnd.randint(4, 12)])
    elif op < 0.75:
        # b) 栈邻域: 腾空 1~3 条栈上的可动 N 箱
        for st in rnd.sample(STACKS, rnd.randint(1, 3)):
            for i in N_idx:
                a = env.assignments.get((i, 1))
                if a and (a[0][0], a[0][1], a[0][2]) == st:
                    pool.add(i)
    else:
        # c) 随机
        cand = [i for i in N_idx if (i, 1) in env.assignments]
        rnd.shuffle(cand)
        pool |= set(cand[:rnd.randint(5, 15)])

    strip(pool)
    rebuild(pool, rnd)
    sc, m = hard_score()
    if sc <= cur_score:
        cur_score = sc
        accepted += 1
        if sc < best_score:
            best_score = sc
            best_snap = env._state_snapshot()
            print('  it=%d 新最好 (un,viol,F6)=%s  %.0fs' % (it, sc, time.time() - t0), flush=True)
            if sc[0] == 0 and sc[1] == 0:
                break
    else:
        env._state_restore(snap)

print('\n迭代 %d 次, 接受 %d, 用时 %.0fs' % (it, accepted, time.time() - t0))
print('最好 (un, viol, F6) =', best_score)

env._state_restore(best_snap)
for i in N_idx:
    if (i, 1) in env.assignments and (i, 2) not in env.assignments and env._n_requires_second(i):
        env._reinsert_second_n(i, C[i])
m = env.six_metrics()
print('补二次位后:', m)
print('F6=%s workload6=%s' % (env._compute_F6(), env.workload6))
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')
if sum(m[k] for k in HARD) == 0:
    print('*** 全零! ***')
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('剩余:', {k: m[k] for k in HARD if m[k]})
