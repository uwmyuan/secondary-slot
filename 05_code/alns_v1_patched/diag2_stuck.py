"""Pinpoint WHY the N=100 stuck state cannot be fully repaired:
 (1) M2[6] restore to (7,2,2) -- why does _restore_m_type fail?
 (2) each c24 upper -- how many legal destinations exist, and does any improve c24
     without worsening another hard key?"""
import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
from main import _safe_place_first, _is_position_safe

env = dict(os.environ); env['DUMP_PREREP'] = '1'
subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '100', '--no_gurobi'], env=env,
               capture_output=True, text=True)
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
base = U._counts(sol, data)
print("STUCK state:", base)

C, v = 0.0, 1.0

# ---- (1) M2[6] restore detail ----
c = ('M2', 6); exp = (7, 2, 2)
ct = 'M2'
oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
L = float(data.get('Lexp_m', {}).get(oid, 100.0))
print(f"\n--- M2[6] restore: exp={exp} L={L} dep={L-2} ---")
print("  current first:", sol.first_position.get(c), "second:", sol.second_position.get(c))
# attempt A: full restore with second
s = U._snap(sol)
sol.first_position[c] = exp
sol.arrival_time[c] = 0.0
sol.departure_time[c] = float(L - 2)
# assign port second
region = 'port'
yards = range(1, 5)
placed = None
for yi in yards:
    sjmax = 5
    for sj in range(1, sjmax):
        for sk in (1, 2, 3):
            pos = (yi, sj, sk)
            if pos in U._occupied(sol): continue
            sol.second_position[c] = pos
            sdep = L - 2; fdep = sol.departure_time[c]; sarr = max(fdep + 1, 1.0)
            if sarr + 1 <= sdep:
                sol.second_arrival_time[c] = sarr; sol.second_departure_time[c] = sdep
                ok, why = _is_position_safe(sol, c, pos, data, moved_from=None)
                if ok:
                    placed = pos; break
        if placed: break
    if placed: break
cntA = U._counts(sol, data)
print(f"  attempt A (rail-first + port second): placed_second={placed} -> counts={cntA}")
U._rest(sol, s)

# attempt B: rail-first, NO second (accept init fix, sec deferred)
sB = U._snap(sol)
sol.first_position[c] = exp
sol.arrival_time[c] = 0.0
sol.departure_time[c] = float(L - 2)
sol.second_position.pop(c, None); sol.second_arrival_time.pop(c, None); sol.second_departure_time.pop(c, None)
cntB = U._counts(sol, data)
print(f"  attempt B (rail-first, drop second): counts={cntB}  (init delta={cntB['init']-base['init']}, sec delta={cntB['sec']-base['sec']})")
U._rest(sol, sB)

# ---- (2) c24 uppers ----
print("\n--- c24 upper relocation probe ---")
for stack in sorted(set(U.detect_c24(sol, data))):
    for (tier, kind, cc) in U._upper_containers_at(sol, stack):
        legal = []; improving = []
        # candidate destinations
        cands = []
        cands += U._free_tier1_slots(sol, data)
        for yi in range(1, 9):
            sjmax = 5 if yi <= 4 else 3
            for sj in range(1, sjmax):
                for sk in (2, 3):
                    pos = (yi, sj, sk)
                    if pos in U._occupied(sol) or pos == sol.first_position.get(cc):
                        continue
                    cands.append(pos)
        for pos in cands:
            s2 = U._snap(sol)
            if kind == 'F':
                moved = _safe_place_first(sol, cc, pos, data, alns, C, v)
            else:
                moved = False
            if moved:
                cnt = U._counts(sol, data)
                legal.append(pos)
                if cnt['c24'] < base['c24'] and all(cnt[k] <= base[k] for k in U.HARD if k != 'c24'):
                    improving.append(pos)
            U._rest(sol, s2)
        print(f"  {cc} @stack{stack} t{tier}{kind}: legal_dests={len(legal)} improving={len(improving)}")
        if improving:
            print(f"      sample improving: {improving[:3]}")
