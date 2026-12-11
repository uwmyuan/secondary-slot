# -*- coding: utf-8 -*-
"""截断窗口嵌套(truncated-window nesting)假设验证 —— 冲 unassigned=0 的最后一条路。

背景(前序诊断结论):
  idx28 = N2, A=22, L=62 -> _compute_times 给出满窗 [23, 60], 宽 37。
  数据层面 0 个宿主: 没有任何箱的窗口能"真包含" [23,60], 故满窗下 idx28 只能占一层。
  但 24 个栈里 14 个的一层被 M 首箱位(dat 固定不可动)占死, 剩 10 个候选全部试过 -> un=1。

本脚本要验证的机制(来自 _truncate_first / _plan_second 的读码发现):
  N 箱一旦拿到二次位, _truncate_first 会把它的**首位占用区间截断**到 t_le1',
  而 _leave_window_first 明确写着: k>1 时 hi = min(自然离开, 下层箱有效离开 - margin)。
  => 若把 idx28 首位放到某个 M 箱**正上方**(R 场 k>=2), 它的首位占用会自动被压缩成
     [23, M离开 - margin], 这个短窗口是能被 M 真包含的! 随后 t_ar2 = t_le1'+1,
     二次位去 P 场待到 t_le2 = L-2 = 60, C4/C5(N2: R->P) 天然满足。

为什么现有修复找不到这条路(根因):
  _repair_unassigned_joint 的 cands() 对相位 1 用 _compute_times 拿**满窗** [23,60],
  再用 _state_valid / _support_ok 校验 —— M 在 45 就离开, 45 > 60 不成立, 候选被判死。
  截断只发生在二次位敲定**之后**, 而 _plan_second 又要求首位**已经**在 assignments 里。
  典型的先有鸡还是先有蛋: 校验用满窗 -> 永远进不去 -> 永远拿不到二次位 -> 永远不截断。

本脚本做法: 手工打破这个循环 —— 直接用"支撑上限截断窗"落位首位, 再补二次位, 再回溯修复。
"""
import pickle, sys, time
sys.path.insert(0, '.')

MARGIN = 1e-3
EPS = 1e-6
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')

base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
m0 = base.six_metrics()
print('基线: %s  F6=%s' % (m0, base._compute_F6()), flush=True)

U = [i for i, c in enumerate(base.containers)
     if c.get('type') in ('N1', 'N2') and (i, 1) not in base.assignments]
print('未分配箱: %s' % U, flush=True)
if not U:
    print('已经 unassigned=0, 无需本脚本')
    sys.exit(0)

u = U[0]
c0 = base.containers[u]
A, L = c0.get('A'), c0.get('L')
t_ar = A + 1
full_le = L - 2
print('目标箱 idx%d: type=%s A=%s L=%s 满窗=[%s, %s] 宽=%s  L-4=%s'
      % (u, c0.get('type'), A, L, t_ar, full_le, full_le - t_ar, L - 4), flush=True)

# ---------- 第一步: 枚举 R 场 k>=2 的"支撑上限截断窗"候选 ----------
# 只有 R 场首位才触发 C4/C5 的二次转运(N2: R->P), 也才可能被截断。
# N2 首位落 P 场时按 C4/C5 无需二次位 -> 无截断 -> 就是已经试过的满窗路径。
need_yard = 'R' if c0.get('type') == 'N2' else 'P'
all_pos = base._all_positions()
pidx0 = base._build_pos_index()

print('\n---- R 场 k>=2 支撑扫描 (t_ar=%s) ----' % t_ar, flush=True)
cand = []
for p in all_pos:
    yard, i, j, k = p
    if yard != need_yard or k < 2:
        continue
    lower = base.occupancy.get(base._key((yard, i, j, k - 1)), [])
    cap = None
    src = None
    for la, ll in lower:
        if la > t_ar + EPS:
            continue                     # 下层箱来得比我晚, 撑不住我
        eff = base._effective_departure(yard, i, j, k - 1, la, ll)
        if eff <= t_ar + 1 + EPS:
            continue                     # 下层走得太早, 连最短停留都撑不住
        c_le = min(full_le, eff - MARGIN)
        if cap is None or c_le > cap:
            cap, src = c_le, (la, ll, eff)
    if cap is None or cap < t_ar + 1 - EPS:
        continue
    # 首位截断窗 = [t_ar, cap]; 该窗口内本层 + 上层的阻碍
    blk = base._blockers_at(p, t_ar, cap, pidx0)
    if blk is None:
        note = 'M首位不可动'
        nb = -1
    else:
        blk = [(b, bp) for (b, bp) in blk if b != u]
        nb = len(blk)
        note = ''
    print('%-16s 下层=%s -> 截断窗=[%s, %.3f] 阻碍=%s %s'
          % (str(p), src, t_ar, cap, nb if nb >= 0 else 'x', note), flush=True)
    if blk is not None:
        cand.append((nb, cap, p, blk))

if not cand:
    print('\n没有任何 R 场 k>=2 截断窗候选 -> 假设不成立')
    sys.exit(0)

cand.sort(key=lambda x: (x[0], -x[1]))
print('\n共 %d 个截断窗候选, 按阻碍数升序试' % len(cand), flush=True)

# ---------- 第二步: 逐个落位 + 补二次位 + 受保护回溯修复 ----------
best = None
for nb, cap, p, blk in cand:
    env = pickle.loads(pickle.dumps(base))
    t0 = time.time()
    for b, bp in sorted(blk, key=lambda x: -x[1]):
        if env.containers[b].get('type') in ('M1', 'M2'):
            env._remove_assignment(b, 2)          # M 只动二次位
        else:
            env._remove_assignment(b, 2)
            env._remove_assignment(b, 1)
    if not env._state_valid(p, t_ar, cap):
        print('%-16s 驱逐后截断窗仍非法, 跳过' % str(p), flush=True)
        continue
    # 用截断窗落首位(这正是现有 cands() 因为用满窗而永远做不到的一步)
    env.assignments[(u, 1)] = (p, t_ar, cap)
    env._apply_occupancy(p, t_ar, cap)
    env._update_workload6(p)
    env._assign_list.append((u, 1, p, t_ar, cap))

    ok2 = env._reinsert_second_n(u, c0)           # C4/C5: R -> P 二次位
    if not ok2:
        print('%-16s 首位截断成功但补不出二次位(C4/C5 违规), 跳过' % str(p), flush=True)
        continue

    env._repair_unassigned_joint(max_depth=20, max_remaining=14, max_evict_per_step=5,
                                 call_budget=250000, time_budget=30.0, protected={u})
    for idx, cc in enumerate(env.containers):
        if (cc.get('type') in ('N1', 'N2') and (idx, 1) in env.assignments
                and (idx, 2) not in env.assignments and env._n_requires_second(idx)):
            env._reinsert_second_n(idx, cc)
    env.post_repair()
    m = env.six_metrics()
    tot = sum(m[k] for k in HARD)
    print('%-16s 驱逐%d -> un=%d C21=%d C23=%d C24=%d f=%d init=%d F6=%s %.0fs %s'
          % (str(p), nb, m['unassigned'], m['C21'], m['C23'], m['C24'],
             m['formula_fail'], m['init_mismatch'], env._compute_F6(),
             time.time() - t0, '<== 全零' if tot == 0 else ''), flush=True)
    if tot == 0:
        best = (p, cap, env)
        break

if best:
    p, cap, env = best
    print('\n*** unassigned=0 全零解! ***')
    print('idx%d 首位 %s 截断窗 [%s, %.3f], 二次位 %s'
          % (u, str(p), t_ar, cap, str(env.assignments.get((u, 2), ('?',))[0])))
    print('F6=%s workload6=%s' % (env._compute_F6(), env.workload6))
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('\n截断窗嵌套仍未全零')
