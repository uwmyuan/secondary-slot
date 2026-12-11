"""Standalone C23 resolver (test harness) v2 — stable recompute + joint transplant.
Uses real ConstraintChecker as oracle. Isolate here, validate, then transplant into main.py.
"""
import os, sys, pickle as _pk
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import ConstraintChecker
C, v = 0.0, 1.0

def _snap(sol):
    return {
        'fp': dict(sol.first_position), 'sp': dict(sol.second_position),
        'at': dict(sol.arrival_time), 'dt': dict(sol.departure_time),
        'sat': dict(sol.second_arrival_time), 'sdt': dict(sol.second_departure_time),
    }

def _rest(sol, s):
    sol.first_position.clear(); sol.first_position.update(s['fp'])
    sol.second_position.clear(); sol.second_position.update(s['sp'])
    sol.arrival_time.clear(); sol.arrival_time.update(s['at'])
    sol.departure_time.clear(); sol.departure_time.update(s['dt'])
    sol.second_arrival_time.clear(); sol.second_arrival_time.update(s['sat'])
    sol.second_departure_time.clear(); sol.second_departure_time.update(s['sdt'])

def _counts(sol, data):
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    r = chk.constraint_results
    return {
        'c23': r.get('grouped_simultaneous_ops_violations', 0),
        'c24': r.get('stacking_violations', 0),
        'c21': r.get('position_conflicts', 0),
        'sec': r.get('second_position_violations', 0) + r.get('import_second_position_violations', 0) + r.get('export_second_position_violations', 0),
        'miss': r.get('missing_first_position', 0),
        'init': r.get('incorrect_initial_position', 0),
        'time': r.get('time_calculation_violations', 0),
    }

def _detect_c23(sol):
    ev = defaultdict(list)
    def add(c, pos, arr, dep, ptype):
        if not isinstance(pos, tuple) or len(pos) != 3: return
        stack = (pos[0], pos[1])
        ev[stack].append((arr, 'arr', c, pos, ptype))
        ev[stack].append((dep, 'dep', c, pos, ptype))
    for c, p in sol.first_position.items():
        add(c, p, sol.arrival_time.get(c, 0), sol.departure_time.get(c, 1e9), 'F')
    for c, p in sol.second_position.items():
        add(c, p, sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 1e9), 'S')
    confs = []
    for stack, lst in ev.items():
        byt = defaultdict(list)
        for (t, et, c, pos, ptype) in lst:
            byt[t].append((et, c, pos, ptype))
        for t, items in byt.items():
            if len(items) > 1:
                if abs(t) < 1e-3 and all(et == 'arr' for et, *_ in items):
                    continue
                confs.append((stack, t, [(c, pos, ptype) for et, c, pos, ptype in items]))
    return confs

# ---- stable per-container time recompute (no destructive C21 auto-delete) ----
def _recalc_container_times(sol, data, alns, c):
    ctype = c[0]
    oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
    fp = sol.first_position.get(c)
    if fp is None or not isinstance(fp, tuple):
        return
    Lkey = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
    L = float(data.get(Lkey, {}).get(oid, 100.0))
    # arrival
    if ctype in ('M1', 'M2'):
        sol.arrival_time[c] = 0.0
    else:
        Akey = 'Aimp' if ctype == 'N1' else 'Aexp'
        base_a = float(data.get(Akey, {}).get(oid, 0))
        sol.arrival_time[c] = float(int(base_a) + 1)
    # second validity (C3/C4/C5/C6)
    sp = sol.second_position.get(c)
    if sp is not None and isinstance(sp, tuple):
        bad = False
        if ctype in ('N1', 'M1') and fp[0] > 4:
            bad = True   # C4: import first rail -> no second
        elif ctype in ('N2', 'M2') and fp[0] <= 4 and fp[1] <= 2:
            bad = True   # C6: export first port coast -> no second
        elif ctype in ('N1', 'M1') and sp[0] <= 4:
            bad = True   # C3: import second must be rail
        elif ctype in ('N2', 'M2') and sp[0] > 4:
            bad = True   # C5: export second must be port
        if bad:
            del sol.second_position[c]
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
            sp = None
    if sp is not None:
        sdep = L - 2
        deinst = max(L - 4, 1.0)
        sarr = deinst + 1
        if sarr + 1 <= sdep and 1 <= deinst < L:
            sol.departure_time[c] = float(deinst)
            sol.second_arrival_time[c] = float(sarr)
            sol.second_departure_time[c] = float(sdep)
        else:
            del sol.second_position[c]
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
            sol.departure_time[c] = float(L - 2)
    else:
        sol.departure_time[c] = float(L - 2)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)

def _needs_second(c, first_pos):
    """Per C4/C5: does container c need a second position given its first location?"""
    ct = c[0]
    if ct in ('N1', 'M1'):
        return first_pos[0] <= 4          # import first at port -> rail second
    if ct in ('N2', 'M2'):
        return first_pos[0] > 4           # export first at rail -> port second
    return False

def _second_region(c):
    """Required region for c's second position: ('rail' for import, 'port' for export)."""
    ct = c[0]
    if ct in ('N1', 'M1'):
        return 'rail'
    if ct in ('N2', 'M2'):
        return 'port'
    return None

def _find_second_slot(sol, data, alns, c, exclude=()):
    """Find a free second slot in c's required region (tier-1 preferred)."""
    region = _second_region(c)
    if region is None:
        return None
    occ = set()
    for p in list(sol.first_position.values()) + list(sol.second_position.values()):
        if isinstance(p, tuple):
            occ.add(p)
    cands = []
    if region == 'rail':
        yards = range(5, 9)
    else:
        yards = range(1, 5)
    for yi in yards:
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            np = (yi, sj, 1)  # only tier-1 second positions (never need support -> no C24)
            if np in occ or np in exclude:
                continue
            cands.append(np)
    return cands[0] if cands else None

def _occupied(sol):
    occ = set()
    for p in sol.first_position.values():
        if isinstance(p, tuple): occ.add(p)
    for p in sol.second_position.values():
        if isinstance(p, tuple): occ.add(p)
    return occ

# ---- candidate mutations (each mutates sol in place; caller snapshots/restores) ----
def _mut_move_first(sol, data, alns, c, new_first):
    """Move c's first to new_first, fix second per C4/C5, recompute c's times."""
    sol.first_position[c] = new_first
    need = _needs_second(c, new_first)
    if need:
        if c not in sol.second_position:
            sp = _find_second_slot(sol, data, alns, c)
            if sp is None:
                return False
            sol.second_position[c] = sp
    else:
        if c in sol.second_position:
            del sol.second_position[c]
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
    _recalc_container_times(sol, data, alns, c)
    return True

def _mut_move_second(sol, data, alns, c, new_second):
    """Relocate c's second position (keep first)."""
    fp = sol.first_position.get(c)
    # direction check
    if c[0] in ('M2', 'N2') and fp is not None and fp[0] > 4 and new_second[0] > 4:
        return False
    if c[0] in ('M1', 'N1') and fp is not None and fp[0] <= 4 and new_second[0] <= 4:
        return False
    sol.second_position[c] = new_second
    _recalc_container_times(sol, data, alns, c)
    return True

def _mut_transplant(sol, data, alns, sub_col, target_stack):
    """Move a sub-column (list of (c, kind, old_tier)) to target_stack, placing the
    lowest at tier 1, shifting up. kind 'F' moves first_position, 'S' moves second_position.
    Assign/remove second positions per C4/C5 for each moved container."""
    yidx, jj = target_stack
    # assign new positions
    assignments = []
    for (c, kind, old_tier) in sub_col:
        new_tier = old_tier - sub_col[0][2] + 1  # lowest maps to tier 1
        np = (yidx, jj, new_tier)
        assignments.append((c, kind, np))
    for (c, kind, np) in assignments:
        if kind == 'F':
            sol.first_position[c] = np
        else:
            sol.second_position[c] = np
    # fix second positions + recompute for each (order: bottom-up)
    for (c, kind, np) in assignments:
        if kind == 'F':
            need = _needs_second(c, np)
            if need:
                if c not in sol.second_position:
                    sp = _find_second_slot(sol, data, alns, c)
                    if sp is None:
                        return False
                    sol.second_position[c] = sp
            else:
                if c in sol.second_position:
                    del sol.second_position[c]
                    sol.second_arrival_time.pop(c, None)
                    sol.second_departure_time.pop(c, None)
        _recalc_container_times(sol, data, alns, c)
    return True

# ---- acceptance ----
def _better(a, b, target='c23'):
    """Accept if `target` constraint strictly lower AND every other constraint not worse.
    target is the constraint we are actively trying to reduce (e.g. 'c24' or 'c23')."""
    if a[target] >= b[target]:
        return False
    for k in ['c23', 'c24', 'c21', 'sec', 'miss', 'init', 'time']:
        if k == target:
            continue
        if a[k] > b[k]:
            return False
    return True

def _try_mut(sol, data, alns, mut_fn, base, target='c23'):
    s = _snap(sol)
    ok = mut_fn()
    if not ok:
        _rest(sol, s)
        return False
    cnt = _counts(sol, data)
    if _better(cnt, base, target):
        return True
    _rest(sol, s)
    return False

# ---- main resolver ----
def resolve_c23(sol, data, alns, max_rounds=60):
    for rnd in range(max_rounds):
        base = _counts(sol, data)
        if base['c23'] == 0:
            return base
        confs = _detect_c23(sol)
        if not confs:
            return base
        improved = False
        # 1) single-container moves (first/second relocation)
        for (stack, t, items) in confs:
            print(f'  [conf] {stack} t={t} items={[(c, ptype) for c, p, ptype in items]}')
            for (c, pos, ptype) in sorted(items, key=lambda it: (0 if it[2] == 'S' else 1, -(it[1][2] if isinstance(it[1], tuple) else 0))):
                print(f'    [cont] {c} ptype={ptype} in_fp={c in sol.first_position} in_sp={c in sol.second_position}')
                if c[0] in ('M1', 'M2') and c in sol.first_position and c not in sol.second_position:
                    continue
                cur = _counts(sol, data)
                occ = _occupied(sol)
                # second relocation
                if c in sol.second_position:
                    for yi in range(1, 9):
                        sjmax = 5 if yi <= 4 else 3
                        for sj in range(1, sjmax):
                            for sk in range(1, 4):
                                np = (yi, sj, sk)
                                if np in occ or np == sol.second_position[c]:
                                    continue
                                b = _snap(sol)
                                if _try_mut(sol, data, alns, lambda: _mut_move_second(sol, data, alns, c, np), cur):
                                    print(f'  [resolve] ACCEPT second {c}->{np} {_counts(sol,data)}')
                                    improved = True
                                    break
                                if improved: break
                            if improved: break
                        if improved: break
                # first relocation to free tier-1 (and N-type rail->port+second)
                if c in sol.first_position:
                    cur2 = _counts(sol, data)
                    for yi in range(1, 9):
                        sjmax = 5 if yi <= 4 else 3
                        for sj in range(1, sjmax):
                            np = (yi, sj, 1)
                            if np in occ or np == sol.first_position[c]:
                                continue
                            b = _snap(sol)
                            if c == ('N2', 3) or (yi, sj, 1) == (3, 2, 1):
                                print(f'  [trace] first {c} -> ({yi},{sj},1) occ={np in occ}')
                            if _try_mut(sol, data, alns, lambda: _mut_move_first(sol, data, alns, c, np), cur2):
                                print(f'  [resolve] ACCEPT first {c}->{np} {_counts(sol,data)}')
                                improved = True
                                break
                            if improved: break
                        if improved: break
                if improved: break
            if improved: break
        if improved:
            continue
        # 2) transplant fallback: move upper sub-column of a conflict to a fresh PORT stack
        if _transplant_round(sol, data, alns, confs):
            continue
        # no improvement -> stop
        break
    return _counts(sol, data)

def _transplant_round(sol, data, alns, confs):
    base = _counts(sol, data)
    for (stack, t, items) in confs:
        yidx, jj = stack
        # build tier map for this stack
        tier_map = {}
        for c, p in sol.first_position.items():
            if isinstance(p, tuple) and p[0] == yidx and p[1] == jj:
                tier_map[p[2]] = ('F', c)
        for c, p in sol.second_position.items():
            if isinstance(p, tuple) and p[0] == yidx and p[1] == jj:
                tier_map[p[2]] = ('S', c)
        conflict_tiers = [it[1][2] for it in items if isinstance(it[1], tuple)]
        if not conflict_tiers:
            continue
        hi = max(conflict_tiers)
        max_tier = max(tier_map.keys())
        sub_col = []
        for tk in range(hi, max_tier + 1):
            if tk in tier_map:
                sub_col.append((tier_map[tk][1], tier_map[tk][0], tk))
        if not sub_col:
            continue
        # try every fresh PORT stack (port has slack); prefer fully-empty stacks
        targets = [(tyi, tsj) for tyi in range(1, 5) for tsj in range(1, 5)
                  if (tyi, tsj) != (yidx, jj)]
        # sort: fully-empty stacks first
        def _emptiness(t):
            tyi, tsj = t
            occ = _occupied(sol)
            used = sum(1 for k in (1, 2, 3) if (tyi, tsj, k) in occ)
            return used
        targets.sort(key=_emptiness)
        for (tyi, tsj) in targets:
            need_tiers = [tk - hi + 1 for (_, _, tk) in sub_col]
            occ = _occupied(sol)
            if any((tyi, tsj, nt) in occ for nt in need_tiers):
                continue
            b = _snap(sol)
            if _try_mut(sol, data, alns, lambda: _mut_transplant(sol, data, alns, sub_col, (tyi, tsj)), base):
                return True
    return False

if __name__ == '__main__':
    from main import (_resolve_c24, _global_c24_reassign, _fix_c23_by_position, _fix_same_l_n1_c23,
                     _enforce_position_uniqueness, _ensure_locked_initial_positions, _place_unassigned,
                     _unified_total_violations, _detect_stacking_violations, _recalculate_all_times)
    from contextlib import redirect_stdout
    dn = open(os.devnull, 'w')
    sol, data, alns = _pk.load(open('sol_before_repair.pkl', 'rb'))
    _recalculate_all_times(sol, data, alns, C, v)
    print("POST-C24:", _counts(sol, data))
    with redirect_stdout(dn):
        for rnd in range(50):
            total = _unified_total_violations(sol, data, C)
            if total == 0:
                break
            prog = False
            if _ensure_locked_initial_positions(sol, data): prog = True
            if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v): prog = True
            if _detect_stacking_violations(sol, C) and _resolve_c24(sol, data, alns, C, v): prog = True
            _fix_c23_by_position(sol, data, alns, C, v); _fix_same_l_n1_c23(sol, data, alns, C, v)
            _enforce_position_uniqueness(sol, data, alns, C, v)
            if _detect_stacking_violations(sol, C) and _global_c24_reassign(sol, data, alns, C, v): prog = True
            if _unified_total_violations(sol, data, C) >= total and not prog: break
    print("POST-C24+oldfixers:", _counts(sol, data))
    print("Conflicts before resolver:")
    for cf in _detect_c23(sol):
        print("  ", cf)
    res = resolve_c23(sol, data, alns)
    print("AFTER C23 resolver:", res)
    print("Conflicts after resolver:")
    for cf in _detect_c23(sol):
        print("  ", cf)
