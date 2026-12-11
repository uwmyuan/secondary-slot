# -*- coding: utf-8 -*-
"""整数网格截断窗 —— 修掉 _dbg18 残留的 C23=1。

_dbg18 已证明"截断窗嵌套"可让 idx28 落位 (unassigned 首次到 0),
但 ('R',2,1,2) 方案残留 C23=1。根因定位:

  _leave_window_first 用 margin = 1e-3 表达"严格早于下层箱离开":
      hi = eff_ll - 1e-3      # 43 - 0.001 = 42.999
  而 C23 校验把同栈事件按 **1e-3 容差聚类**, 同簇内 >1 个事件即违反:
      abs(43 - 42.999) = 9.999999999976694e-04 < 1e-3   -> 同簇 -> C23 += 1
  即 margin 恰好压在 C23 的聚类容差边界上, 浮点误差让它落在"违反"一侧。

为什么整数网格才是正解(不是把 margin 调成 2e-3 之类的魔数):
  1. 时间模型本身是整数的: A、L 来自 dat 均为整数, 首位 t_ar = A+1, 无二次位时
     t_le = L-2, 二次位 t_ar2 = t_le1'+1、t_le2 = L-2 —— 全是整数。
     只有 t_le1' 因为这个 1e-3 margin 变成小数, 进而污染 t_ar2 = 42.999+1 = 43.999。
  2. 公式校验对"有二次位的首位离开"只要求 t_le >= t_ar + 1 (six_metrics 2072-2075 行),
     t_le1' 是**自由变量**, 完全可以取整数, 不存在必须贴着 eff_ll 的理由。
  3. 在整数时间轴上,"严格早于"就是"至多 eff_ll - 1", 天然与 1e-3 容差拉开 1000 倍距离。

本脚本用 cap = floor(eff_ll) - 1 (整数) 复跑 _dbg18 的候选, 验证 C23 归零。
"""
import pickle, sys, time, math
sys.path.insert(0, '.')

EPS = 1e-6
HARD = ('C21', 'C23', 'C24', 'unassigned', 'formula_fail', 'init_mismatch')

base = pickle.load(open('_dbg_env.pkl', 'rb'))
base.post_repair()
print('基线: %s  F6=%s' % (base.six_metrics(), base._compute_F6()), flush=True)

# ---- 先扫一遍: 现有解里有多少非整数时刻(都是 1e-3 margin 的产物) ----
frac = []
for key, cal in base.occupancy.items():
    for (a, l) in cal:
        if abs(a - round(a)) > 1e-9 or abs(l - round(l)) > 1e-9:
            frac.append((key, a, l))
print('非整数时刻占用项: %d 条 %s' % (len(frac), frac[:6]), flush=True)

U = [i for i, c in enumerate(base.containers)
     if c.get('type') in ('N1', 'N2') and (i, 1) not in base.assignments]
u = U[0]
c0 = base.containers[u]
A, L = c0.get('A'), c0.get('L')
t_ar = A + 1
full_le = L - 2
need_yard = 'R' if c0.get('type') == 'N2' else 'P'
print('目标箱 idx%d: %s A=%s L=%s 满窗=[%s,%s]' % (u, c0.get('type'), A, L, t_ar, full_le), flush=True)

all_pos = base._all_positions()
pidx0 = base._build_pos_index()
cand = []
for p in all_pos:
    yard, i, j, k = p
    if yard != need_yard or k < 2:
        continue
    lower = base.occupancy.get(base._key((yard, i, j, k - 1)), [])
    cap = None; src = None
    for la, ll in lower:
        if la > t_ar + EPS:
            continue
        eff = base._effective_departure(yard, i, j, k - 1, la, ll)
        # 整数网格: 严格早于下层离开 => 至多 floor(eff) - 1
        c_le = min(full_le, math.floor(eff + 1e-9) - 1)
        if c_le < t_ar + 1:
            continue
        if cap is None or c_le > cap:
            cap, src = c_le, (la, ll, eff)
    if cap is None:
        continue
    blk = base._blockers_at(p, t_ar, cap, pidx0)
    if blk is None:
        continue
    blk = [(b, bp) for (b, bp) in blk if b != u]
    print('%-16s 下层=%s -> 整数截断窗=[%s, %s] 阻碍=%d'
          % (str(p), src, t_ar, cap, len(blk)), flush=True)
    cand.append((len(blk), cap, p, blk))

cand.sort(key=lambda x: (x[0], -x[1]))
print('\n共 %d 个整数截断窗候选' % len(cand), flush=True)

best = None
for nb, cap, p, blk in cand:
    env = pickle.loads(pickle.dumps(base))
    t0 = time.time()
    for b, bp in sorted(blk, key=lambda x: -x[1]):
        if env.containers[b].get('type') in ('M1', 'M2'):
            env._remove_assignment(b, 2)
        else:
            env._remove_assignment(b, 2)
            env._remove_assignment(b, 1)
    if not env._state_valid(p, t_ar, cap):
        print('%-16s 驱逐后仍非法' % str(p), flush=True)
        continue
    env.assignments[(u, 1)] = (p, t_ar, cap)
    env._apply_occupancy(p, t_ar, cap)
    env._update_workload6(p)
    env._assign_list.append((u, 1, p, t_ar, cap))
    if not env._reinsert_second_n(u, c0):
        print('%-16s 补不出二次位' % str(p), flush=True)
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
    if tot == 0 and best is None:
        best = (p, cap, env)

if best:
    p, cap, env = best
    print('\n*** 六项硬指标全零! ***')
    print('idx%d 首位 %s 窗口 [%s, %s]; 二次位 %s 窗口 %s'
          % (u, str(p), t_ar, cap,
             str(env.assignments[(u, 2)][0]), str(env.assignments[(u, 2)][1:])))
    print('F6=%s workload6=%s' % (env._compute_F6(), env.workload6))
    pickle.dump(env, open('_dbg_env_zero.pkl', 'wb'))
    print('已保存 _dbg_env_zero.pkl')
else:
    print('\n整数截断窗仍未全零')
