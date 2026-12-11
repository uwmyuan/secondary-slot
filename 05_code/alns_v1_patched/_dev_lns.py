"""开发用：加载卡住的 hard=3 状态，检查残留结构，并测试弹射链 LNS 算子。
运行：python _dev_lns.py
"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constraints import ConstraintChecker
import unified_repair as ur

with open('sol_post_repair.pkl', 'rb') as f:
    sol, data, alns = pickle.load(f)

def show(tag):
    cnt = ur._counts(sol, data)
    print(f"[{tag}] hard={ur._total_hard(cnt)}  {cnt}")
    return cnt

print("=" * 60)
cnt = show("stuck")

# 残留详情
print("\n-- C24 gaps (stacks) --", ur.detect_c24(sol, data))
print("-- C23 confs --")
for stk, t, items in ur.detect_c23(sol):
    print(f"   stack {stk} t={t}: {[(c, pos, pt) for c, pos, pt in items]}")
print("-- C21 groups --")
for pos, mem in ur.detect_c21(sol):
    print(f"   {pos}: {mem}")

# 时间违反
chk = ConstraintChecker(data); chk.verbose = False; chk.check_all_constraints(sol)
tmsgs = chk.violation_details.get('time_calculation', [])
print("-- time viol --")
for m in tmsgs:
    print("   ", m)

# 受影响栈的完整占用（core 候选）
print("\n-- occupancy of affected stacks --")
affected = set(ur.detect_c24(sol, data))
for stk, t, items in ur.detect_c23(sol):
    affected.add(stk)
for c, pos, pt in [(c, sol.first_position.get(c), 'F') for c in sol.first_position]:
    pass
for stk in sorted(affected):
    print(f"   stack {stk}:")
    for c, p in sol.first_position.items():
        if isinstance(p, tuple) and (p[0], p[1]) == stk:
            print(f"      F {c} {p} arr={sol.arrival_time.get(c)} dep={sol.departure_time.get(c)}"
                  f" sec={sol.second_position.get(c)}")
    for c, p in sol.second_position.items():
        if isinstance(p, tuple) and (p[0], p[1]) == stk:
            print(f"      S {c} {p} sarr={sol.second_arrival_time.get(c)} sdep={sol.second_departure_time.get(c)}")

# 全局 tier-1 占用地图（理解饱和度）
print("\n-- tier-1 occupancy map --")
occ = ur._occupied(sol)
for yi in range(1, 9):
    sjmax = 5 if yi <= 4 else 3
    row = []
    for sj in range(1, sjmax):
        p = (yi, sj, 1)
        who = None
        for c, fp in sol.first_position.items():
            if fp == p: who = ('F', c); break
        if who is None:
            for c, sp in sol.second_position.items():
                if isinstance(sp, tuple) and sp == p: who = ('S', c); break
        row.append(f"({yi},{sj}):{'.' if who is None else who[1]}")
    print("   " + "  ".join(row))
print("-- free tier-1 slots --", ur._free_tier1_slots(sol, data))

# N2-8 精确位置
print("\n-- N2-8 location --")
for c in sol.first_position:
    if c[0] == 'N2' and str(c[1]) == '8':
        print(f"   {c} first={sol.first_position.get(c)} arr={sol.arrival_time.get(c)} dep={sol.departure_time.get(c)}"
              f" sec={sol.second_position.get(c)} sarr={sol.second_arrival_time.get(c)} sdep={sol.second_departure_time.get(c)}")
        tt = ur._recompute_times(sol, c, data)
        print(f"   formula recompute -> {tt}")

# 若已实现算子，测试它
if hasattr(ur, '_repair_deadlock_lns'):
    os.environ['LNS_DEBUG'] = '1'
    for er in (False,):
        print("\n" + "=" * 60)
        print(f"### test extra_region={er}")
        s0 = ur._snap(sol)
        base = ur._counts(sol, data)
        ok = ur._repair_deadlock_lns(sol, data, alns, base, extra_region=er)
        print(f"_repair_deadlock_lns(extra_region={er}) returned {ok}")
        show("after LNS")
        if not ok:
            ur._rest(sol, s0)
else:
    print("\n(_repair_deadlock_lns 未实现)")
