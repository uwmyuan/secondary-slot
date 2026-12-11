"""聚焦探查：stack (2,3)/(2,4) 全列，N2-18/N2-3 窗口，以及谁能覆盖 N1-5/N2-8。"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unified_repair as ur

with open('sol_post_repair.pkl', 'rb') as f:
    sol, data, alns = pickle.load(f)


def win(c):
    return (sol.arrival_time.get(c), sol.departure_time.get(c),
            sol.second_position.get(c), sol.second_arrival_time.get(c),
            sol.second_departure_time.get(c))


def dump_stack(y, j):
    print(f"\n== stack ({y},{j}) ==")
    for k in (1, 2, 3):
        p = (y, j, k)
        for c, fp in sol.first_position.items():
            if fp == p:
                a, d, sp, sa, sd = win(c)
                print(f"   F t{k} {c} arr={a} dep={d} sec={sp} sarr={sa} sdep={sd}")
        for c, scal in sol.second_position.items():
            if isinstance(scal, tuple) and scal == p:
                print(f"   S t{k} {c} sarr={sol.second_arrival_time.get(c)} sdep={sol.second_departure_time.get(c)}")


dump_stack(2, 3)
dump_stack(2, 4)

# 谁的一层窗口能覆盖 N1-5 [16,46) （arr<=15, dep>=45）
print("\n-- tier-1 containers whose window covers N1-5 need [arr<=15,dep>=45] --")
for c, p in sol.first_position.items():
    if isinstance(p, tuple) and p[2] == 1:
        a = sol.arrival_time.get(c, 0); d = sol.departure_time.get(c, 0)
        if a <= 15 and d >= 45:
            print(f"   {c} {p} arr={a} dep={d}")

# N1-5 若要 tier-1 无二层：需铁路(5-8)空位；若港口tier-1+铁路second
print("\n-- N1-5 detail --")
for c in sol.first_position:
    if c[0]=='N1' and str(c[1])=='5':
        print("   ", c, win(c), "first=", sol.first_position.get(c))
        al = ur._lns_AL(c, data); print("   A,L=", al, "L-2=", al[1]-2, "L-4=", al[1]-4)

# N2-8/N2-18 formula
print("\n-- N2-8 / N2-18 recompute --")
for cid in ('8','18'):
    for c in sol.first_position:
        if c[0]=='N2' and str(c[1])==cid:
            print(f"   N2-{cid} pos={sol.first_position.get(c)} win={win(c)} recompute={ur._recompute_times(sol,c,data)}")

# 铁路stack占用与窗口（看能否腾出一个给N1-5）
print("\n-- rail tier-1 windows (5-8) --")
for c, p in sol.first_position.items():
    if isinstance(p, tuple) and p[0] >= 5 and p[2] == 1:
        print(f"   {c} {p} arr={sol.arrival_time.get(c)} dep={sol.departure_time.get(c)} sec={sol.second_position.get(c)}")
