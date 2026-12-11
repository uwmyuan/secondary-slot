import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _is_position_safe, _snapshot_containers,
                 _restore_containers, _safe_place_first)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0

gaps = _detect_stacking_violations(sol, C)
print("gaps:", gaps)

def formula_times(c, at_pos):
    ctype = c[0]
    oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
    if ctype in ('N1', 'N2'):
        a_key = 'Aimp' if ctype == 'N1' else 'Aexp'
        base_a = float(data.get(a_key, {}).get(oid, 0))
    else:
        base_a = 0.0
    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
    L = float(data.get(l_key, {}).get(oid, 100.0))
    has_sp = c in sol.second_position
    keep_sp = False
    if has_sp:
        if ctype in ('M1', 'M2'):
            if (ctype == 'M1' and at_pos[0] <= 4) or (ctype == 'M2' and at_pos[0] > 4):
                keep_sp = True
        elif ctype == 'N1' and at_pos[0] <= 4:
            keep_sp = True
        elif ctype == 'N2' and at_pos[0] > 4:
            keep_sp = True
    new_arr = float(int(base_a) + 1) if ctype in ('N1', 'N2') else 0.0
    new_dep = float(int(L) - 4) if keep_sp else float(int(L) - 2)
    return new_arr, new_dep

upper_pos, upper_c = gaps[0]
up_arr = sol.arrival_time.get(upper_c, 0); up_dep = sol.departure_time.get(upper_c, 100)
print(f"upper {upper_c} @ {upper_pos} win=[{up_arr},{up_dep})")

# enumerate tier-1 blockers
blockers = []
for c, fp in sol.first_position.items():
    if isinstance(fp, tuple) and fp[2] == 1:
        a = sol.arrival_time.get(c,0); d = sol.departure_time.get(c,100)
        if up_arr < d + 0.01 and up_dep > a - 0.01:  # overlaps upper window
            blockers.append((c, fp, a, d))
print(f"tier-1 blockers overlapping upper window: {len(blockers)}")
for c, fp, a, d in blockers:
    print(f"   {c} @ {fp} win=[{a},{d})")

# For each blocker, try to relocate it to a covered tier>=2 slot, then test upper at its slot
print("\n--- KICK PROBE ---")
for c, fp, a, d in blockers:
    # does c have a narrow window that could stack on something?
    snap = _snapshot_containers(sol, [upper_c, c])
    placed_c = False
    for yi in range(1, 9):
        for yj in (range(1,5) if yi<=4 else range(1,3)):
            for yk in (2,3):
                alt = (yi, yj, yk)
                if alt == fp: continue
                if _safe_place_first(sol, c, alt, data, alns, C, v):
                    placed_c = True
                    break
            if placed_c: break
        if placed_c: break
    if not placed_c:
        _restore_containers(sol, snap)
        continue
    # now fp (tier-1 slot) is free; try upper there
    ok_u, r_u = _is_position_safe(sol, upper_c, fp, data)
    # need to temporarily set upper to fp to test properly with formula times
    old = (sol.first_position.get(upper_c), sol.arrival_time.get(upper_c), sol.departure_time.get(upper_c),
           sol.second_position.get(upper_c), sol.second_arrival_time.get(upper_c,None), sol.second_departure_time.get(upper_c,None))
    na, nd = formula_times(upper_c, fp)
    sol.first_position[upper_c] = fp; sol.arrival_time[upper_c] = na; sol.departure_time[upper_c] = nd
    sol.second_position.pop(upper_c, None); sol.second_arrival_time.pop(upper_c,None); sol.second_departure_time.pop(upper_c,None)
    ok_u2, r_u2 = _is_position_safe(sol, upper_c, fp, data)
    # restore upper
    sol.first_position[upper_c]=old[0]; sol.arrival_time[upper_c]=old[1]; sol.departure_time[upper_c]=old[2]
    if old[3] is not None:
        sol.second_position[upper_c]=old[3]
        if old[4] is not None: sol.second_arrival_time[upper_c]=old[4]
        if old[5] is not None: sol.second_departure_time[upper_c]=old[5]
    else:
        sol.second_position.pop(upper_c,None); sol.second_arrival_time.pop(upper_c,None); sol.second_departure_time.pop(upper_c,None)
    # restore c
    _restore_containers(sol, snap)
    print(f"   blocker {c} @ {fp}: relocate_ok={placed_c} then upper_safe={ok_u2} reason={r_u2}")
    if ok_u2:
        print(f"   >>> KICK WORKS via blocker {c}!")
        break
print("DONE")
