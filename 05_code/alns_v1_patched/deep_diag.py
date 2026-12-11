import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _is_position_safe, ConstraintChecker)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0

def win(c, is_sp=False):
    if is_sp:
        return sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 100)
    return sol.arrival_time.get(c, 0), sol.departure_time.get(c, 100)

def formula_times(c, at_pos):
    """compute pure-formula arr/dep for c if placed at at_pos (mimic _safe_place_first)."""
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

def test_safe(c, pos):
    """non-mutating: temporarily set c to pos with formula times, test, restore."""
    old_fp = sol.first_position.get(c)
    old_arr = sol.arrival_time.get(c)
    old_dep = sol.departure_time.get(c)
    old_sp = sol.second_position.get(c)
    old_sarr = sol.second_arrival_time.get(c, None)
    old_sdep = sol.second_departure_time.get(c, None)
    na, nd = formula_times(c, pos)
    sol.first_position[c] = pos
    sol.arrival_time[c] = na
    sol.departure_time[c] = nd
    if old_sp is not None:
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)
    safe, r = _is_position_safe(sol, c, pos, data)
    # restore
    sol.first_position[c] = old_fp
    sol.arrival_time[c] = old_arr
    sol.departure_time[c] = old_dep
    if old_sp is not None:
        sol.second_position[c] = old_sp
        if old_sarr is not None: sol.second_arrival_time[c] = old_sarr
        if old_sdep is not None: sol.second_departure_time[c] = old_sdep
    else:
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)
    return safe, r

print("="*70)
print("ALL CONTAINERS IN VIOLATING COLUMNS (before any repair)")
print("="*70)
gaps = _detect_stacking_violations(sol, C)
cols = {}
for upper_pos, upper_c in gaps:
    cols.setdefault((upper_pos[0], upper_pos[1]), []).append((upper_pos, upper_c))

for (yi, yj), items in sorted(cols.items()):
    print(f"\n### Column ({yi},{yj})  yard={'PORT' if yi<=4 else 'RAIL'}")
    in_col = []
    for c, fp in sol.first_position.items():
        if isinstance(fp, tuple) and fp[0]==yi and fp[1]==yj:
            in_col.append((fp[2], c, False))
    for c, sp in sol.second_position.items():
        if isinstance(sp, tuple) and sp[0]==yi and sp[1]==yj:
            in_col.append((sp[2], c, True))
    in_col.sort()
    for tk, c, isp in in_col:
        a, d = win(c, isp)
        locked = sol.container_type_map.get(c, {}).get('locked_first', False)
        print(f"   t{tk} {c} {'SP' if isp else 'FP'} arr={a} dep={d} locked={locked}")
    print(f"   GAPS: {[(p,c) for p,c in items]}")

print("\n" + "="*70)
print("TIER-1 RELOCATION POSSIBILITY FOR EACH GAP UPPER")
print("="*70)
for upper_pos, upper_c in gaps:
    print(f"\n--- GAP upper {upper_c} @ {upper_pos} arr={win(upper_c)[0]} dep={win(upper_c)[1]}")
    tier1_ok = []
    reasons = {}
    for yi in range(1, 9):
        for yj in (range(1,5) if yi<=4 else range(1,3)):
            pos = (yi, yj, 1)
            if pos == upper_pos:
                continue
            ok, r = test_safe(upper_c, pos)
            if ok:
                tier1_ok.append(pos)
            else:
                cat = r.split(':')[0]
                reasons[cat] = reasons.get(cat, 0) + 1
    print(f"   tier-1 safe slots: {len(tier1_ok)}  e.g. {tier1_ok[:8]}")
    print(f"   fail reasons: {reasons}")

print("\n" + "="*70)
print("TIER>=2 RELOCATION POSSIBILITY (with coverage) FOR EACH GAP UPPER")
print("="*70)
for upper_pos, upper_c in gaps:
    print(f"\n--- GAP upper {upper_c} @ {upper_pos}")
    ok2 = []
    reasons = {}
    for yi in range(1, 9):
        for yj in (range(1,5) if yi<=4 else range(1,3)):
            for yk in (2,3):
                pos = (yi, yj, yk)
                if pos == upper_pos:
                    continue
                ok, r = test_safe(upper_c, pos)
                if ok:
                    ok2.append(pos)
                else:
                    cat = r.split(':')[0]
                    reasons[cat] = reasons.get(cat, 0) + 1
    print(f"   tier>=2 safe slots: {len(ok2)}  e.g. {ok2[:8]}")
    print(f"   fail reasons: {reasons}")
print("\nDONE")
