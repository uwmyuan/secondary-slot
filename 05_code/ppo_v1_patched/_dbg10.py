# -*- coding: utf-8 -*-
"""严格计数证书: unassigned=0 到底可不可达?

关键简化(已由 _dbg8 证实): N 箱首位时刻 = [A+1, L-2], 与位置无关。
所以"谁能叠在谁上面"完全由数据决定, 与解码无关 —— 可以脱离搜索直接算界。

栈的语义(来自 _state_valid): 一条栈自底向上是"窗口严格嵌套"的链,
上层箱窗口必须被下层箱窗口真包含(下层 a <= 上层 a 且 下层有效离开 > 上层离开)。
推论: 同一时刻互不嵌套的箱(反链)必须各占一条栈 -> 反链宽度就是栈数下界。

再叠加 M 类首箱位由 dat 钉死这一现实约束, 给出更紧的界。
"""
import pickle, sys, collections
sys.path.insert(0, '.')

env = pickle.load(open('_dbg_env.pkl', 'rb'))
env.post_repair()
print('基线:', env.six_metrics())

C = env.containers
n = len(C)

# ---- 1. 每个箱的"自然窗口"(与位置无关) ----
win = {}
for i, c in enumerate(C):
    t = c.get('type')
    if t in ('N1', 'N2'):
        a, l = env._compute_times(c, ('P', 1, 1, 1))
        win[i] = (a, l, t)
    else:
        asg = env.assignments.get((i, 1))
        if asg:
            win[i] = (asg[1], asg[2], t)

print('参与计数的箱数:', len(win))

# ---- 2. 每时刻的在场箱 & 反链宽度 ----
def contains(x, y):
    """x 能作为 y 的下层宿主(x 真包含 y)"""
    ax, lx, _ = win[x]
    ay, ly, _ = win[y]
    return ax <= ay + 1e-6 and lx > ly + 1e-6

times = sorted({v for (a, l, _) in win.values() for v in (a, l)})
all_pos = env._all_positions()
n_stacks = len({(p[0], p[1], p[2]) for p in all_pos})
print('栈总数:', n_stacks, ' 位置总数:', len(all_pos))

worst = None
for t in times:
    present = [i for i in win if win[i][0] <= t < win[i][1]]
    if not present:
        continue
    # 必须占一层的箱: 在场箱里没有任何其他在场箱能真包含它
    must1 = [i for i in present if not any(contains(j, i) for j in present if j != i)]
    # M 类钉死的一层栈(该时刻)
    m_busy = set()
    for i in present:
        if win[i][2] in ('M1', 'M2'):
            asg = env.assignments.get((i, 1))
            if asg and asg[0][3] == 1:
                m_busy.add((asg[0][0], asg[0][1], asg[0][2]))
    rec = (len(must1), t, len(present), len(m_busy))
    if worst is None or rec > worst:
        worst = rec

print('\n--- 峰值时刻 ---')
print('t=%s  在场箱=%d  必须占一层的箱=%d  M钉死的一层栈=%d  可用栈=%d' %
      (worst[1], worst[2], worst[0], worst[3], n_stacks))
print('判据: 必须占一层的箱数 %d %s 栈数 %d' %
      (worst[0], '>' if worst[0] > n_stacks else '<=', n_stacks))
if worst[0] > n_stacks:
    print('=> 鸽笼证明: 本例 unassigned=0 不可达(与解码无关)')
else:
    print('=> 不构成鸽笼冲突, 一层容量够用')

# ---- 3. idx28 的宿主分析(与解码无关) ----
u = 28
print('\n--- idx%d 的数据级宿主分析 ---' % u)
au, lu, tu = win[u]
print('idx%d(%s) 自然窗口 [%s,%s]' % (u, tu, au, lu))
hosts = [j for j in win if j != u and contains(j, u)]
print('数据上能真包含 idx%d 的箱: %s' % (u, hosts if hosts else '无 (=> 只能落一层)'))

# ---- 4. 与 idx28 时间重叠且同样"必须占一层"的箱 ----
overlap = [i for i in win if i != u and win[i][0] < lu and win[i][1] > au]
must1_ov = [i for i in overlap
            if not any(contains(j, i) for j in overlap + [u] if j != i)]
print('\n与 idx%d 重叠的箱: %d 个; 其中同样"无宿主必须占一层"的: %d 个'
      % (u, len(overlap), len(must1_ov)))
print('  加上 idx%d 本身 = %d, 栈数 = %d' % (u, len(must1_ov) + 1, n_stacks))

# ---- 5. 更紧的界: 限定在 idx28 窗口内, 逐时刻算"必须占一层" ----
print('\n--- idx%d 窗口 [%s,%s] 内逐时刻的一层压力 ---' % (u, au, lu))
peak = None
for t in [x for x in times if au <= x < lu]:
    present = [i for i in win if win[i][0] <= t < win[i][1]]
    must1 = [i for i in present if not any(contains(j, i) for j in present if j != i)]
    if peak is None or len(must1) > peak[0]:
        peak = (len(must1), t, must1)
print('窗口内一层压力峰值: t=%s 需要 %d 条栈的一层 (共 %d 条)'
      % (peak[1], peak[0], n_stacks))
if peak[0] >= n_stacks:
    print('=> idx%d 无处可放的直接原因: 其在场期间一层已被占满' % u)
    for i in sorted(peak[2]):
        asg = env.assignments.get((i, 1))
        print('   idx%-3d %-3s win=[%3s,%3s] pos=%s' %
              (i, win[i][2], win[i][0], win[i][1], asg[0] if asg else '未分配'))
