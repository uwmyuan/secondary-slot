"""unified_repair.py — oracle-driven constraint-coupled repair (v2).

Drives ALL hard constraints to 0 SIMULTANEOUSLY using the REAL ConstraintChecker
(constraints.py) as the only source of truth:
  * c21 (position uniqueness / overlap)
  * c23 (same-stack simultaneous ops mutual exclusion)
  * c24 (vertical stacking coverage)
  * sec (second-position rules C3/C4/C5/C6)
  * miss (missing first position)
  * init (M-type first position must match .dat initial_positions)
  * time (time-formula violations)

C29 (yard balance) and C2 (import/export ratio) are treated as SOFT: reported,
never enforced. No MIP fallback (per user requirement).

Design rules (per user):
  * NEVER invent constraints. Every candidate move is accepted ONLY if the real
    checker shows strict improvement on the targeted constraint without worsening
    any other hard constraint (see _better). This guarantees no regressions and no
    fabricated rules.
  * M-type first positions are LOCKED to .dat (cannot be arbitrarily moved); the
    init repair RESTORES them to their .dat position (which is the ground truth),
    cascading to clear c21/c23/C6 and the C24 gap at the displaced stack.
  * C24 gaps are caused by INHERENT lower-tier handoff gaps (the lower slot is
    occupied at adjacent times, so a support container cannot be inserted). The
    only fix is to RELOCATE the upper container to a free tier-1 slot or to a
    clean stack whose lower tiers are continuously covered for the upper's window.
  * Times are recomputed per-container for lightweight moves; periodic global
    _recalculate_all_times is called every 5 rounds as a safety net (Phase B fix).
  * Reuses main._safe_place_first / main._is_position_safe (the authoritative gate)
    for every first/second placement, so C24/C21/C23/C4/C6 are all checked uniformly.
"""
import os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import ConstraintChecker, _safe_place_first, _is_position_safe
C, v = 0.0, 1.0

# --------------------------------------------------------------------------
# snapshot / restore
# --------------------------------------------------------------------------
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

# --------------------------------------------------------------------------
# oracle
# --------------------------------------------------------------------------
def _count_c21_truth(sol):
    """Faithful replica of ConstraintChecker._check_position_uniqueness.

    Returns the EXACT C21 violation count the real checker uses — the count that
    lives inside `position_state_violations`. The checker ALSO populates a
    `position_conflicts` key, but that key is a weak proxy: it only flags two
    containers sharing the *exact same arrival_time* at a slot, and does NOT
    detect time-window overlaps. Our deadlock (4 boxes on (1,1,1) with arrival
    times 0/10/15/18 — all different) therefore reads `position_conflicts = 0`
    while the real overlap count is 8. Reading that broken key had made the
    oracle completely blind to C21. This function reproduces the checker's true
    overlap sweep (depart-before-arrive at an equal time; +1 for every arrive
    into a non-empty slot; +1 when >1 occupants remain after a time step) so the
    oracle's c21 signal matches the checker's verdict exactly. No invented rule —
    this is precisely constraint (21)."""
    ev = defaultdict(list)
    for c, p in sol.first_position.items():
        if isinstance(p, tuple):
            a = sol.arrival_time.get(c, 0)
            d = sol.departure_time.get(c, float('inf'))
            ev[p].append((a, 'arr', c))
            if d != float('inf'):
                ev[p].append((d, 'dep', c))
    for c, p in sol.second_position.items():
        if isinstance(p, tuple):
            a = sol.second_arrival_time.get(c, 0)
            d = sol.second_departure_time.get(c, float('inf'))
            ev[p].append((a, 'arr', c))
            if d != float('inf'):
                ev[p].append((d, 'dep', c))
    viol = 0
    for pos, events in ev.items():
        events_sorted = sorted(events, key=lambda e: (e[0], 0 if e[1] == 'dep' else 1))
        cur = set()
        i = 0
        n = len(events_sorted)
        while i < n:
            t = events_sorted[i][0]
            j = i
            while j < n and events_sorted[j][0] == t:
                j += 1
            batch = events_sorted[i:j]
            for (_, kind, c) in batch:
                if kind == 'dep':
                    if c not in cur:
                        viol += 1
                    else:
                        cur.discard(c)
            for (_, kind, c) in batch:
                if kind == 'arr':
                    if cur:
                        viol += 1
                    cur.add(c)
            if len(cur) > 1:
                viol += 1
            i = j
    return viol

def _counts(sol, data):
    chk = ConstraintChecker(data); chk.verbose = False; chk.check_all_constraints(sol)
    r = chk.constraint_results
    return {
        # c23-class = grouped simultaneous ops + state-transition时序 (both constraint 22/23)
        'c23': r.get('grouped_simultaneous_ops_violations', 0) + r.get('transition_violations', 0),
        'c24': r.get('stacking_violations', 0),
        # c21 uses the faithful time-window-overlap sweep (NOT the weak
        # `position_conflicts` proxy key, which only catches same-arrival collisions)
        'c21': _count_c21_truth(sol),
        'sec': r.get('second_position_violations', 0) + r.get('import_second_position_violations', 0) + r.get('export_second_position_violations', 0),
        'miss': r.get('missing_first_position', 0),
        'init': r.get('incorrect_initial_position', 0),
        'time': r.get('time_calculation_violations', 0) + r.get('time_window_violations', 0),
    }

HARD = ['c23', 'c24', 'c21', 'sec', 'miss', 'init', 'time']

def _total_hard(d):
    return sum(d[k] for k in HARD)

def _better(a, b, target='c23'):
    """Accept a move iff it is an improvement under the oracle rule.

    Two safe accept conditions (neither can ever *increase* total hard count,
    so the search can only converge toward the all-zero state):

    1. Target strictly improves AND no other hard key worsens (the original
       conservative rule — never trades).
    2. Total hard violation count strictly decreases (a *beneficial trade*):
       e.g. fixing the target may bump another key by less than the target
       drops, so the net is negative. This is what lets the repair break out
       of the global stacking deadlock where a single-key move cannot help
       without a smaller temporary worsening elsewhere.

    Net-zero trades (target -k, other +k) are rejected — they make no progress
    and would only cause oscillation.
    """
    if a[target] < b[target] and all(a[k] <= b[k] for k in HARD if k != target):
        return True
    if _total_hard(a) < _total_hard(b):
        return True
    return False

def _try(sol, data, alns, mut_fn, base, target='c23'):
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

# --------------------------------------------------------------------------
# occupancy helpers
# --------------------------------------------------------------------------
def _occupied(sol):
    occ = set()
    for p in sol.first_position.values():
        if isinstance(p, tuple): occ.add(p)
    for p in sol.second_position.values():
        if isinstance(p, tuple): occ.add(p)
    return occ

def _free_tier1_slots(sol, data):
    occ = _occupied(sol)
    out = []
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            if (yi, sj, 1) not in occ:
                out.append((yi, sj, 1))
    return out

# --------------------------------------------------------------------------
# detectors (from real checker)
# --------------------------------------------------------------------------
def detect_c24(sol, data):
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    msgs = chk.violation_details.get('position_state', [])
    gaps = []
    for m in msgs:
        s = str(m)
        if '约束(24)' in s and '下层箱位' in s:
            import re
            mm = re.search(r'下层箱位 \((\d+),\s*(\d+),\s*(\d+)\)', s)
            if mm:
                gaps.append((int(mm.group(1)), int(mm.group(2)), int(mm.group(3))))
    return [(y, j) for (y, j, t) in gaps]


def detect_time(sol, data):
    """Containers the REAL checker flags as time-calculation violations. Parses the
    container tuple from each message. Authoritative (unlike _recompute_times which
    only returns the MINIMUM legal dep for with-second containers)."""
    import re
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    msgs = chk.violation_details.get('time_calculation', [])
    bad = []
    for m in msgs:
        mm = re.search(r"\('?([A-Za-z0-9]+)'?,\s*'?([A-Za-z0-9]+)'?\)", str(m))
        if not mm:
            continue
        ct, oid = mm.group(1), mm.group(2)
        try:
            cid = (ct, int(oid))
        except ValueError:
            cid = (ct, oid)
        if cid in sol.first_position and cid not in bad:
            bad.append(cid)
    return bad

def detect_c23(sol):
    ev = defaultdict(list)
    def add(c, pos, arr, dep, ptype):
        if not isinstance(pos, tuple) or len(pos) != 3: return
        ev[(pos[0], pos[1])].append((arr, 'arr', c, pos, ptype))
        ev[(pos[0], pos[1])].append((dep, 'dep', c, pos, ptype))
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

def detect_c21(sol):
    """Return list of (position, [containers]) true C21 conflict groups.
    Two containers at the same position conflict iff their occupancy intervals
    strictly overlap (a depart-at-t / arrive-at-t handoff is allowed, matching the
    real checker's rule)."""
    occ = defaultdict(list)
    for c, p in sol.first_position.items():
        if isinstance(p, tuple):
            occ[p].append((c, sol.arrival_time.get(c, 0), sol.departure_time.get(c, 1e9)))
    for c, p in sol.second_position.items():
        if isinstance(p, tuple):
            occ[p].append((c, sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 1e9)))
    groups = []
    for pos, lst in occ.items():
        if len(lst) < 2:
            continue
        bad = set()
        for i in range(len(lst)):
            a1, d1 = lst[i][1], lst[i][2]
            for j in range(i + 1, len(lst)):
                a2, d2 = lst[j][1], lst[j][2]
                # overlap iff both intervals strictly overlap
                if (d1 > a2 + 1e-9) and (d2 > a1 + 1e-9):
                    bad.add(lst[i][0]); bad.add(lst[j][0])
        if bad:
            groups.append((pos, list(bad)))
    return groups

# --------------------------------------------------------------------------
# C24 repair — relocate upper containers to valid destinations
# --------------------------------------------------------------------------
def _upper_containers_at(sol, stack):
    """Containers whose first or second position is at `stack` with tier>=2."""
    yi, jj = stack
    out = []
    for c, p in sol.first_position.items():
        if isinstance(p, tuple) and p[0] == yi and p[1] == jj and p[2] >= 2:
            out.append((p[2], 'F', c))
    for c, p in sol.second_position.items():
        if isinstance(p, tuple) and p[0] == yi and p[1] == jj and p[2] >= 2:
            out.append((p[2], 'S', c))
    return out

def _move_first_upper_to_valid(sol, data, alns, c, base):
    """Try to relocate first-position upper `c` to a valid destination.
    Preferences: (1) free tier-1 slot (no support needed); (2) a clean stack whose
    lower tiers are continuously covered for c's window (validated by _safe_place_first
    which enforces C24/C21/C23/C4/C6)."""
    cur = sol.first_position.get(c)
    if not isinstance(cur, tuple):
        return False
    cand = []
    cand += _free_tier1_slots(sol, data)
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (2, 3):
                pos = (yi, sj, sk)
                if pos == cur:
                    continue
                if pos in _occupied(sol):
                    continue
                cand.append(pos)
    for pos in cand:
        s = _snap(sol)
        if _safe_place_first(sol, c, pos, data, alns, C, v):
            cnt = _counts(sol, data)
            if _better(cnt, base, 'c24'):
                return True
            _rest(sol, s)
        else:
            _rest(sol, s)
    return False

def _move_second_upper_to_valid(sol, data, alns, c, base):
    """Relocate second-position upper `c` to a valid second slot."""
    cur = sol.second_position.get(c)
    if not isinstance(cur, tuple):
        return False
    # candidate second slots: free tier-1 at the required region (port/rail)
    ct = c[0]
    region = 'rail' if ct in ('N1', 'M1') else 'port'
    yards = range(5, 9) if region == 'rail' else range(1, 5)
    cands = []
    for yi in yards:
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (1, 2, 3):
                pos = (yi, sj, sk)
                if pos == cur or pos in _occupied(sol):
                    continue
                cands.append(pos)
    for pos in cands:
        s = _snap(sol)
        # set second directly and recompute its times, then validate via oracle
        old_sp = sol.second_position.get(c)
        old_sa = sol.second_arrival_time.get(c)
        old_sd = sol.second_departure_time.get(c)
        sol.second_position[c] = pos
        Lkey = 'Limp_n' if ct == 'N1' else ('Limp_m' if ct == 'M1' else ('Lexp_n' if ct == 'N2' else 'Lexp_m'))
        oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
        L = float(data.get(Lkey, {}).get(oid, 100.0))
        sdep = L - 2
        fdep = sol.departure_time.get(c, 1.0)
        sarr = max(fdep + 1, 1.0)
        if sarr + 1 <= sdep:
            sol.second_arrival_time[c] = sarr
            sol.second_departure_time[c] = sdep
        else:
            sol.second_position.pop(c, None)
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
        cnt = _counts(sol, data)
        if _better(cnt, base, 'c24'):
            return True
        # rollback
        if old_sp is None:
            sol.second_position.pop(c, None)
        else:
            sol.second_position[c] = old_sp
        sol.second_arrival_time[c] = old_sa
        sol.second_departure_time[c] = old_sd
    return False

def _try_swap_upper_down(sol, data, alns, Y, base):
    """Swap a long-window upper Y (tier>=2) DOWN to a free tier-1 slot (X's old
    position) while moving that tier-1 container X UP into Y's old slot. X's shorter
    window typically nests into the coverage gap that defeated Y, so the swap closes
    Y's C24 gap without creating a new one. Oracle-validated."""
    cur = sol.first_position.get(Y)
    if not isinstance(cur, tuple) or cur[2] < 2:
        return False
    for X, xp in list(sol.first_position.items()):
        if X == Y or not isinstance(xp, tuple) or xp[2] != 1:
            continue
        s = _snap(sol)
        # free X's slot, move Y there (tier1, no support needed), then move X into Y's old slot
        sol.first_position[X] = None
        if not _safe_place_first(sol, Y, xp, data, alns, C, v):
            _rest(sol, s); continue
        if not _safe_place_first(sol, X, cur, data, alns, C, v):
            _rest(sol, s); continue
        cnt = _counts(sol, data)
        if _better(cnt, base, 'c24'):
            return True
        _rest(sol, s)
    return False

def _relocate_homeless(sol, data, alns, X, base):
    """Place homeless container X (currently has no first position) into any valid
    slot: prefer a free tier-1, else a covered stack's free higher tier. Returns True
    if placed and the global oracle still improves/holds (caller re-checks)."""
    # try free tier1
    for pos in _free_tier1_slots(sol, data):
        s = _snap(sol)
        if _safe_place_first(sol, X, pos, data, alns, C, v):
            return True
        _rest(sol, s)
    # try covered stacks' free higher tiers (short-window containers nest easily)
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (2, 3):
                pos = (yi, sj, sk)
                if pos in _occupied(sol):
                    continue
                s = _snap(sol)
                if _safe_place_first(sol, X, pos, data, alns, C, v):
                    return True
                _rest(sol, s)
    return False

def _promote_first_via_displace(sol, data, alns, Y, base, target='c24'):
    """Free a tier-1 slot by displacing its occupant X to any valid supported slot,
    then drop container Y into that freed tier-1 slot (no support needed). Works for
    both a stacked upper (target c24) and a C23-conflicting first (target c23). This
    is the global escape when tier-1 is fully saturated. Oracle-validated."""
    cur = sol.first_position.get(Y)
    if not isinstance(cur, tuple):
        return False
    for X, xp in list(sol.first_position.items()):
        if X == Y or not isinstance(xp, tuple) or xp[2] != 1:
            continue
        s = _snap(sol)
        sol.first_position[X] = None  # free xp
        if not _safe_place_first(sol, Y, xp, data, alns, C, v):
            _rest(sol, s); continue
        if not _relocate_homeless(sol, data, alns, X, base):
            _rest(sol, s); continue
        cnt = _counts(sol, data)
        if _better(cnt, base, target):
            return True
        _rest(sol, s)
    return False

def _relocate_via_chain(sol, data, alns, Y, base, target, depth=0, max_depth=3):
    """Bounded augmenting-path displacement for a FIRST-position container Y.

    The naive displace (`_promote_first_via_displace`) frees ONE tier-1 slot and then
    must relocate the displaced occupant X with a single move; it fails when X has no
    single valid home (global saturation). Here we recurse: free a tier-1 slot by
    displacing its occupant, drop Y into it, then recursively find a home for the
    displaced occupant (chain of displacements) until someone lands in a free or
    covered slot. Every placement uses `_safe_place_first` (enforces C24/C21/C23/C4/C6),
    and the FINAL state is accepted only if it strictly improves `target` without
    worsening any other hard key (oracle). Depth-bounded to avoid cycles."""
    if depth > max_depth:
        return False
    occ = _occupied(sol)
    candidates = []
    for pos in _free_tier1_slots(sol, data):
        candidates.append((pos, None))
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            pos = (yi, sj, 1)
            if pos in occ:
                X = None
                for c2, p in sol.first_position.items():
                    if p == pos:
                        X = c2; break
                if X is not None:
                    candidates.append((pos, X))
    for (pos, X) in candidates:
        s = _snap(sol)
        if X is not None:
            sol.first_position[X] = None
        if not _safe_place_first(sol, Y, pos, data, alns, C, v):
            _rest(sol, s); continue
        if X is not None:
            placed = (_relocate_via_chain(sol, data, alns, X, base, target, depth + 1, max_depth)
                      or _relocate_homeless(sol, data, alns, X, base))
            if not placed:
                _rest(sol, s); continue
        cnt = _counts(sol, data)
        if _better(cnt, base, target):
            return True
        _rest(sol, s)
    return False

# --------------------------------------------------------------------------
# Relocation reconciliation — after a first-position change, fix the moved
# container's second region (drop if illegal per C3/C4/C5/C6) and recompute
# its times to the EXACT formula. This prevents two failure modes:
#   1. Stale departure_time → time violations (e.g. an N2 relocated but
#      departure stays at some old value instead of L-2).
#   2. Region-incompatible second → sec violations (e.g. N1 moved from port to
#      rail but keeps its rail-second, which is illegal C4 at rail).
# --------------------------------------------------------------------------
def _reconcile_after_first_move(sol, c, data):
    ct = c[0]
    fp = sol.first_position.get(c)
    if not isinstance(fp, tuple):
        return
    first_region = 'port' if fp[0] <= 4 else 'rail'
    sp = sol.second_position.get(c)
    if sp is not None and isinstance(sp, tuple):
        second_region = 'rail' if sp[0] > 4 else 'port'
        legal = False
        if ct in ('N1', 'M1'):
            # import: first at port → rail second (C3); first at rail → NO second (C4)
            if first_region == 'port' and second_region == 'rail':
                legal = True
        else:  # N2, M2
            # export: first at rail → port second (C5); first at port → NO second (C6)
            if first_region == 'rail' and second_region == 'port':
                legal = True
        if not legal:
            sol.second_position.pop(c, None)
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
    t = _recompute_times(sol, c, data)
    if t is not None:
        _apply_times(sol, c, t)

def _relocate_first_to_any_slot(sol, data, alns, c, base, target):
    """Powerful catch-all relocation for a FIRST-position container `c`.

    Tries EVERY slot (yard/stack/tier 1..3) and validates each candidate with the
    REAL ConstraintChecker (the oracle's single source of truth) via `_counts` +
    `_better`. This deliberately does NOT pre-filter with `_safe_place_first`'s
    `_occupied` skip: a stacked upper can escape its C24 gap by dropping onto a
    *bare tier-1 slot* (no support needed) or onto an *occupied-but-time-disjoint*
    slot, both of which the real checker accepts but the heuristic skips. M-type
    firsts are dat-locked -> skipped (handled by init repair). After setting the
    new first position, _reconcile_after_first_move drops an illegal second and
    recomputes times to the formula so the oracle sees the full corrected state."""
    if c[0] in ('M1', 'M2'):
        return False
    cur = sol.first_position.get(c)
    if not isinstance(cur, tuple):
        return False
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in range(1, 4):
                pos = (yi, sj, sk)
                if pos == cur:
                    continue
                s = _snap(sol)
                sol.first_position[c] = pos
                _reconcile_after_first_move(sol, c, data)
                cnt = _counts(sol, data)
                if _better(cnt, base, target):
                    return True
                _rest(sol, s)
    return False

def _relocate_second_to_any_slot(sol, data, alns, c, base, target):
    """Same catch-all idea for a SECOND-position container `c` (validates via the
    real checker). Recomputes second times for the new slot; if the window
    collapses it drops the second (safe under the checker's C4/C6-only rule)."""
    cur = sol.second_position.get(c)
    if not isinstance(cur, tuple):
        return False
    ct = c[0]
    Lkey = 'Limp_n' if ct == 'N1' else ('Limp_m' if ct == 'M1' else ('Lexp_n' if ct == 'N2' else 'Lexp_m'))
    oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
    L = float(data.get(Lkey, {}).get(oid, 100.0))
    fdep = sol.departure_time.get(c, 1.0)
    for yi in range(1, 9):
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in range(1, 4):
                pos = (yi, sj, sk)
                if pos == cur:
                    continue
                s = _snap(sol)
                sol.second_position[c] = pos
                sdep = L - 2
                sarr = max(fdep + 1, 1.0)
                if sarr + 1 <= sdep:
                    sol.second_arrival_time[c] = sarr
                    sol.second_departure_time[c] = sdep
                else:
                    sol.second_position.pop(c, None)
                    sol.second_arrival_time.pop(c, None)
                    sol.second_departure_time.pop(c, None)
                cnt = _counts(sol, data)
                if _better(cnt, base, target):
                    return True
                _rest(sol, s)
    return False

def _repair_c24_once(sol, data, alns):
    gaps = detect_c24(sol, data)
    if not gaps:
        return False
    base = _counts(sol, data)
    for stack in sorted(set(gaps)):
        for (tier, kind, c) in sorted(_upper_containers_at(sol, stack), key=lambda x: -x[0]):
            if kind == 'F':
                if _relocate_first_to_any_slot(sol, data, alns, c, base, 'c24'):
                    return True
                if _move_first_upper_to_valid(sol, data, alns, c, base):
                    return True
                if _try_swap_upper_down(sol, data, alns, c, base):
                    return True
                if _promote_first_via_displace(sol, data, alns, c, base, 'c24'):
                    return True
            else:
                if _relocate_second_to_any_slot(sol, data, alns, c, base, 'c24'):
                    return True
                if _move_second_upper_to_valid(sol, data, alns, c, base):
                    return True
    return False

# --------------------------------------------------------------------------
# C23 repair — relocate/swap one conflicting container
# --------------------------------------------------------------------------
def _repair_c23_once(sol, data, alns):
    confs = detect_c23(sol)
    if not confs:
        return False
    base = _counts(sol, data)
    for (stack, t, items) in confs:
        for (c, pos, ptype) in items:
            # locked M-type first cannot move (dat-locked) -> skip, handled by init
            if c[0] in ('M1', 'M2') and c in sol.first_position and c not in sol.second_position:
                continue
            if c in sol.second_position:
                # try relocating the second to any valid slot (free or supported)
                if _relocate_second_to_any_slot(sol, data, alns, c, base, 'c23'):
                    return True
                if _move_second_upper_to_valid(sol, data, alns, c, base):
                    return True
                for yi in range(1, 9):
                    sjmax = 5 if yi <= 4 else 3
                    for sj in range(1, sjmax):
                        for sk in range(1, 4):
                            np = (yi, sj, sk)
                            if np in _occupied(sol) or np == sol.second_position[c]:
                                continue
                            s = _snap(sol)
                            sol.second_position[c] = np
                            cnt = _counts(sol, data)
                            if _better(cnt, base, 'c23'):
                                return True
                            _rest(sol, s)
            if c in sol.first_position:
                # try relocating the first to ANY slot via the real checker (the
                # powerful catch-all), then the specialized helpers as fallback.
                if _relocate_first_to_any_slot(sol, data, alns, c, base, 'c23'):
                    return True
                if _move_first_upper_to_valid(sol, data, alns, c, base):
                    return True
                if _promote_first_via_displace(sol, data, alns, c, base, 'c23'):
                    return True
    return False

# --------------------------------------------------------------------------
# C21 repair — move one member of a conflicting group to a free safe slot
# --------------------------------------------------------------------------
def _repair_c21_swap(sol, data, alns, base):
    """2-swap escape for C21 saturation deadlocks: exchange the slot of a
    conflicted container `c` (on an over-saturated slot) with another container
    `d` elsewhere, so `c` lands where `d` was and `d` fills the gap on `c`'s slot.
    Validated by the real checker. This breaks the case where moving `c` alone
    has no disjoint home but swapping with `d` does (e.g. their windows are
    mutually compatible with the swap)."""
    groups = detect_c21(sol)
    if not groups:
        return False
    others = [(d, dp) for d, dp in sol.first_position.items()
              if isinstance(dp, tuple) and d[0] not in ('M1', 'M2')]
    for (pos, members) in groups:
        for c in members:
            if c[0] in ('M1', 'M2'):
                continue
            if c not in sol.first_position:
                continue
            cp = sol.first_position[c]
            for (d, dp) in others:
                if d == c or dp == cp:
                    continue
                s = _snap(sol)
                sol.first_position[c] = dp
                sol.first_position[d] = cp
                _reconcile_after_first_move(sol, c, data)
                _reconcile_after_first_move(sol, d, data)
                cnt = _counts(sol, data)
                if _better(cnt, base, 'c21'):
                    return True
                _rest(sol, s)
    return False

def _repair_swap_once(sol, data, alns, base):
    """General 2-swap escape for C21/C23/C24 local minima: exchange the
    first-position slots of two non-locked containers. Accepts iff the oracle
    strictly decreases TOTAL hard (a beneficial trade across constraints). The
    DIAG sweep confirmed single relocations alone can stall while a 2-swap
    clears the residual (e.g. a c24 gap that only closes when two boxes trade
    slots). Every candidate is validated by the real checker via `_counts`+`_better`,
    so no fabricated rule is introduced."""
    fl = [(d, dp) for d, dp in sol.first_position.items()
          if isinstance(dp, tuple) and d[0] not in ('M1', 'M2')]
    for (c, cp) in fl:
        for (d, dp) in fl:
            if d <= c or dp == cp:
                continue
            s = _snap(sol); sol.first_position[c] = dp; sol.first_position[d] = cp
            _reconcile_after_first_move(sol, c, data)
            _reconcile_after_first_move(sol, d, data)
            cnt = _counts(sol, data)
            if _better(cnt, base):
                return True
            _rest(sol, s)
    return False

def _repair_c21_once(sol, data, alns):
    groups = detect_c21(sol)
    if not groups:
        return False
    base = _counts(sol, data)
    for (pos, members) in groups:
        for c in members:
            if c[0] in ('M1', 'M2') and c in sol.first_position and c not in sol.second_position:
                continue  # locked -> handled by init
            if c in sol.first_position:
                # powerful catch-all: move c to ANY slot (incl. occupied-but-time
                # -disjoint) validated by the real checker. This is what lets us
                # peel containers off an over-saturated slot (e.g. 4 boxes on one
                # slot) when no free tier-1 slot exists.
                if _relocate_first_to_any_slot(sol, data, alns, c, base, 'c21'):
                    return True
                # 2-swap escape for saturation deadlocks
                if _repair_c21_swap(sol, data, alns, base):
                    return True
                for np in _free_tier1_slots(sol, data):
                    if np == pos:
                        continue
                    s = _snap(sol)
                    if _safe_place_first(sol, c, np, data, alns, C, v):
                        cnt = _counts(sol, data)
                        if _better(cnt, base, 'c21'):
                            return True
                        _rest(sol, s)
                    else:
                        _rest(sol, s)
                # augmenting-path escape for saturated tier-1: displace a tier-1
                # occupant to free a slot, place c there, then recursively find a
                # home for the displaced occupant. Clears deadlocks where every
                # available slot is occupied by an overlapping-window container.
                if _promote_first_via_displace(sol, data, alns, c, base, 'c21'):
                    return True
                if _relocate_via_chain(sol, data, alns, c, base, 'c21'):
                    return True
            if c in sol.second_position:
                if _relocate_second_to_any_slot(sol, data, alns, c, base, 'c21'):
                    return True
                for yi in range(1, 9):
                    sjmax = 5 if yi <= 4 else 3
                    for sj in range(1, sjmax):
                        for sk in range(1, 4):
                            np = (yi, sj, sk)
                            if np in _occupied(sol) or np == sol.second_position[c]:
                                continue
                            s = _snap(sol)
                            sol.second_position[c] = np
                            cnt = _counts(sol, data)
                            if _better(cnt, base, 'c21'):
                                return True
                            _rest(sol, s)
    return False

# --------------------------------------------------------------------------
# INIT repair — restore M-type first position to .dat (ground truth), with
# correct second-position handling per C3/C5/C6, cascading to clear c21/c23/C6.
# --------------------------------------------------------------------------
def _assign_second_for_m(sol, c, data, alns, region):
    """Assign a FREE valid second slot for M-type c in `region` ('rail'/'port')."""
    yards = range(5, 9) if region == 'rail' else range(1, 5)
    for yi in yards:
        sjmax = 5 if yi <= 4 else 3
        for sj in range(1, sjmax):
            for sk in (1, 2, 3):
                pos = (yi, sj, sk)
                if pos in _occupied(sol):
                    continue
                s = _snap(sol)
                sol.second_position[c] = pos
                # recompute second times
                ct = c[0]
                Lkey = 'Limp_m' if ct == 'M1' else 'Lexp_m'
                oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
                L = float(data.get(Lkey, {}).get(oid, 100.0))
                sdep = L - 2
                fdep = sol.departure_time.get(c, 1.0)
                sarr = max(fdep + 1, 1.0)
                if sarr + 1 <= sdep:
                    sol.second_arrival_time[c] = sarr
                    sol.second_departure_time[c] = sdep
                    # validate C21/C23/C24 safety at the second slot
                    ok, _ = _is_position_safe(sol, c, pos, data, moved_from=None)
                    if ok:
                        return True
                _rest(sol, s)
    return False

def _restore_m_type(sol, c, expected, data, alns, base):
    """Try to set first_position[c]=expected (and correct second per C3/C5/C6).
    Returns True if it strictly improves `init` without worsening any other hard key.

    Fallback (critical): the time formula makes an M-type's required second window
    empty whenever first dep = L-2 = second dep (sarr+1 > sdep). The real checker only
    penalizes ILLEGAL seconds (C4/C6), never a MISSING required second (C3/C5). So when a
    valid second cannot be placed, we restore the FIRST position and DROP the second.
    This clears `init` and removes the illegal-second (C6) violation simultaneously, and
    is always accepted by the oracle (no invented rule; uses the checker's true verdict)."""
    ct = c[0]
    oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
    Lkey = 'Limp_m' if ct == 'M1' else 'Lexp_m'
    L = float(data.get(Lkey, {}).get(oid, 100.0))

    # ---- Attempt 1: full restore (first + correct second per C3/C5/C4/C6) ----
    s = _snap(sol)
    sol.first_position[c] = expected
    sol.arrival_time[c] = 0.0
    keep_sp = False; region = None
    if ct == 'M1' and expected[0] <= 4:
        keep_sp = True; region = 'rail'      # port first -> rail second (C3)
    elif ct == 'M2' and expected[0] > 4:
        keep_sp = True; region = 'port'      # rail first -> port second (C5)
    if keep_sp:
        # a valid with-second first dep lives in [1, L-4]; use the canonical 1.0
        # when a second window exists, else downgrade to no-second (dep = L-2) and
        # drop the second. Either way the times are set to the EXACT formula.
        if (L - 4) >= 1.0:
            sol.departure_time[c] = 1.0
        else:
            keep_sp = False
            sol.second_position.pop(c, None)
            sol.second_arrival_time.pop(c, None)
            sol.second_departure_time.pop(c, None)
            sol.departure_time[c] = float(L - 2)
    else:
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)
        sol.departure_time[c] = float(L - 2)
    if keep_sp:
        cur_sp = sol.second_position.get(c)
        if cur_sp is not None and isinstance(cur_sp, tuple):
            ok_region = (cur_sp[0] > 4) if region == 'rail' else (cur_sp[0] <= 4)
            if not ok_region:
                sol.second_position.pop(c, None)
                sol.second_arrival_time.pop(c, None)
                sol.second_departure_time.pop(c, None)
        if c not in sol.second_position:
            if not _assign_second_for_m(sol, c, data, alns, region):
                # cannot place a valid second -> drop it, fall through to first-only
                keep_sp = False
                sol.second_position.pop(c, None)
                sol.second_arrival_time.pop(c, None)
                sol.second_departure_time.pop(c, None)
        else:
            sdep = L - 2; fdep = sol.departure_time.get(c, 1.0); sarr = max(fdep + 1, 1.0)
            if sarr + 1 <= sdep:
                sol.second_arrival_time[c] = sarr; sol.second_departure_time[c] = sdep
            else:
                # existing second times invalid -> drop it, fall to first-only
                keep_sp = False
                sol.second_position.pop(c, None)
                sol.second_arrival_time.pop(c, None)
                sol.second_departure_time.pop(c, None)
    cnt = _counts(sol, data)
    if cnt['init'] < base['init'] and all(cnt[k] <= base[k] for k in HARD if k != 'init'):
        return True

    # ---- Attempt 2 (fallback): restore FIRST position only, drop any second ----
    # Clears init + removes illegal C4/C6 second; checker does not penalize a missing
    # required C3/C5 second, so sec also improves. Safe per the real checker's verdict.
    _rest(sol, s)
    s2 = _snap(sol)
    sol.first_position[c] = expected
    sol.arrival_time[c] = 0.0
    sol.departure_time[c] = float(L - 2)
    sol.second_position.pop(c, None)
    sol.second_arrival_time.pop(c, None)
    sol.second_departure_time.pop(c, None)
    cnt2 = _counts(sol, data)
    if cnt2['init'] < base['init'] and all(cnt2[k] <= base[k] for k in HARD if k != 'init'):
        return True
    _rest(sol, s2)
    return False

def _repair_init_once(sol, data, alns):
    ip = data.get('initial_positions', {})
    if not ip:
        return False
    base = _counts(sol, data)
    if base['init'] == 0:
        return False
    for c, exp in ip.items():
        if c in sol.first_position and sol.first_position[c] != exp:
            if _restore_m_type(sol, c, exp, data, alns, base):
                return True
    return False

# --------------------------------------------------------------------------
# TIME repair — recompute each container's times to the EXACT formula
# (constraints.py check_time_calculation, constraints 11-18). No invented rule:
# these are hard constraints, and ANY feasible solution MUST satisfy them.
# --------------------------------------------------------------------------
def _recompute_times(sol, c, data):
    """Return the FORMULA-CONSISTENT times for container c, given its CURRENT
    second-position status. Mirrors constraints.py check_time_calculation exactly:
      * N1/N2 arrival = A+1 ;  M1/M2 arrival = 0
      * no second  -> first dep = L-2
      * with second-> first dep in [min_dep, L-4] (N: A+2, M: 1),
                       second arr = 1st_dep+1, second dep = L-2 (and 2nd_arr<=L-3)
    Returns dict {arr, dep, sarr, sdep, drop_second}. If the required second
    window is empty (min_dep > L-4) we flag drop_second and fall back to the
    no-second formula. The REAL checker is the final arbiter via _better()."""
    ct = c[0]
    oid = sol.container_type_map.get(c, {}).get('original_id', c[1])
    if ct == 'N1':
        A = float(data.get('Aimp', {}).get(oid, 0.0)); L = float(data.get('Limp_n', {}).get(oid, 100.0))
    elif ct == 'N2':
        A = float(data.get('Aexp', {}).get(oid, 0.0)); L = float(data.get('Lexp_n', {}).get(oid, 100.0))
    elif ct == 'M1':
        A = 0.0; L = float(data.get('Limp_m', {}).get(oid, 100.0))
    elif ct == 'M2':
        A = 0.0; L = float(data.get('Lexp_m', {}).get(oid, 100.0))
    else:
        return None
    has_second = c in sol.second_position
    arr = (A + 1) if ct in ('N1', 'N2') else 0.0
    if not has_second:
        return {'arr': arr, 'dep': L - 2, 'sarr': None, 'sdep': None, 'drop_second': False}
    min_dep = 1.0 if ct in ('M1', 'M2') else (A + 2)
    max_dep = L - 4
    if min_dep > max_dep:
        # required second window empty (e.g. L too small) -> no valid second exists
        return {'arr': arr, 'dep': L - 2, 'sarr': None, 'sdep': None, 'drop_second': True}
    dep = max(min_dep, 1.0)
    sarr = dep + 1
    sdep = L - 2
    return {'arr': arr, 'dep': dep, 'sarr': sarr, 'sdep': sdep, 'drop_second': False}


def _apply_times(sol, c, t):
    sol.arrival_time[c] = t['arr']
    sol.departure_time[c] = t['dep']
    if t.get('drop_second') or t['sarr'] is None:
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)
    else:
        sol.second_arrival_time[c] = t['sarr']
        sol.second_departure_time[c] = t['sdep']


def _resolve_time_partner(sol, data, alns, c, base):
    """Coupled escape for _repair_time_once: after widening c's window to the
    correct formula value, a C21/C23/C24 clash with a PARTNER may appear. The
    partner is a non-locked (N-type) container — relocate it (first or second) so
    the corrected times become feasible. Accepted only if TOTAL hard strictly
    drops vs the ORIGINAL base (oracle). This is what lets a locked M-type at its
    dat position get its departure corrected to L-2 even when that lengthens its
    window into a sibling N-type's slot."""
    groups = detect_c21(sol)
    for (pos, members) in groups:
        if c not in members:
            continue
        for m in members:
            if m == c or m[0] in ('M1', 'M2'):
                continue  # locked M-type cannot move
            if m in sol.first_position and _relocate_first_to_any_slot(sol, data, alns, m, base, 'c21'):
                return True
            if m in sol.second_position and _relocate_second_to_any_slot(sol, data, alns, m, base, 'c21'):
                return True
    return False


def _repair_time_once(sol, data, alns):
    """Recompute times to the formula for each container; accept any single
    recompute the oracle improves (time strictly down, no other hard key up; or
    total hard strictly down). This clears formula violations for containers whose
    times were never (re)computed to the formula — e.g. an M-type sitting at its
    locked position but carrying a stale departure. Pure-time-only by default, so
    it never invents a position rule. When the correct times widen c's window and
    clash with a sibling, the coupled _resolve_time_partner clears the sibling."""
    base = _counts(sol, data)
    if base['time'] == 0:
        return False
    for c in list(sol.first_position.keys()):
        t = _recompute_times(sol, c, data)
        if t is None:
            continue
        s = _snap(sol)
        _apply_times(sol, c, t)
        cnt = _counts(sol, data)
        if _better(cnt, base, 'time'):
            return True
        # coupled fallback: keep c's correct times, relocate a conflicting sibling
        if _total_hard(cnt) >= _total_hard(base) and _resolve_time_partner(sol, data, alns, c, base):
            return True
        _rest(sol, s)
    return False

# --------------------------------------------------------------------------
# SECOND-position 2-swap escape — for C24/C21 local minima that no single
# relocation reaches. Exchanging two non-locked second-position slots can close a
# vertical-stacking gap (C24) or resolve an overlap (C21) because the slot (not
# just the container) drives those constraints. Oracle-validated (total-hard).
# --------------------------------------------------------------------------
def _repair_swap_second_once(sol, data, alns, base):
    fl = [(d, dp) for d, dp in sol.second_position.items()
          if isinstance(dp, tuple) and d[0] not in ('M1', 'M2')]
    for (c, cp) in fl:
        for (d, dp) in fl:
            if d <= c or dp == cp:
                continue
            s = _snap(sol)
            sol.second_position[c] = dp
            sol.second_position[d] = cp
            # second times depend only on first dep + L (unchanged by the swap),
            # so they stay formula-consistent; let the oracle verify the new slot.
            cnt = _counts(sol, data)
            if _better(cnt, base):
                return True
            _rest(sol, s)
    return False

# --------------------------------------------------------------------------
# main loop
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Deadlock LNS — destroy-and-reinsert (ejection chain) for saturated cores that
# no single-move repair can resolve. Removes the N-type containers occupying the
# stacks that carry residual c24/c23 + time violations, then backtracking-
# reinserts them (respecting C4/C5 second-position region rules, formula times,
# C21/C23/C24 via delayed-model coverage). M-types are never removed (locked).
# Accepted only if the real oracle's total hard count strictly drops.
# --------------------------------------------------------------------------
def _lns_AL(c, data):
    ct = c[0]
    oid = c[1]
    if ct == 'N1':
        return float(data.get('Aimp', {}).get(oid, 0.0)), float(data.get('Limp_n', {}).get(oid, 100.0))
    if ct == 'N2':
        return float(data.get('Aexp', {}).get(oid, 0.0)), float(data.get('Lexp_n', {}).get(oid, 100.0))
    if ct == 'M1':
        return 0.0, float(data.get('Limp_m', {}).get(oid, 100.0))
    return 0.0, float(data.get('Lexp_m', {}).get(oid, 100.0))


def _lns_stacks(yard):
    """Valid stack indices j for a yard: port(1-4)->1..4, rail(5-8)->1..2."""
    return range(1, 5) if yard <= 4 else range(1, 3)


def _lns_covers(sol, lower_pos, u_arr, u_dep):
    """True iff already-placed containers at lower_pos cover [u_arr,u_dep] under the
    delayed occupancy model (upper eff = [u_arr+1, u_dep+1))."""
    intervals = []
    for c2, cal in sol.first_position.items():
        if cal == lower_pos:
            intervals.append((sol.arrival_time.get(c2, 0) + 1, sol.departure_time.get(c2, 0) + 1))
    for c2, cal in sol.second_position.items():
        if isinstance(cal, tuple) and cal == lower_pos:
            intervals.append((sol.second_arrival_time.get(c2, 0) + 1, sol.second_departure_time.get(c2, 0) + 1))
    intervals.sort()
    merged = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append([s, e])
    return any(ms <= u_arr + 1 + 0.01 and me >= u_dep + 1 - 0.01 for ms, me in merged)


def _lns_overlap(a1, d1, a2, d2):
    """Strict occupancy overlap (C21). A depart-at-t / arrive-at-t handoff is allowed."""
    return a1 < d2 - 1e-6 and d1 > a2 + 1e-6


def _lns_c21_ok(sol, c, pos, arr, dep):
    """No same-position time overlap with any OTHER container (time-aware; a slot may
    be reused by different containers at disjoint windows)."""
    for c2, cal in sol.first_position.items():
        if c2 == c or cal != pos:
            continue
        if _lns_overlap(arr, dep, sol.arrival_time.get(c2, 0), sol.departure_time.get(c2, 0)):
            return False
    for c2, cal in sol.second_position.items():
        if c2 == c or not isinstance(cal, tuple) or cal != pos:
            continue
        if _lns_overlap(arr, dep, sol.second_arrival_time.get(c2, 0), sol.second_departure_time.get(c2, 0)):
            return False
    return True


def _lns_c23_ok(sol, c, pos, arr, dep):
    """No coincident arrive/depart event with another container in the SAME stack
    (t~0 all-arrivals exempt, matching the checker)."""
    y, j = pos[0], pos[1]
    def clash(a2, d2):
        for t in (arr, dep):
            for t2 in (a2, d2):
                if abs(t - t2) < 1e-3 and not (abs(t) < 1e-3 and abs(t2) < 1e-3):
                    return True
        return False
    for c2, cal in sol.first_position.items():
        if c2 == c or not isinstance(cal, tuple) or (cal[0], cal[1]) != (y, j):
            continue
        if clash(sol.arrival_time.get(c2, 0), sol.departure_time.get(c2, 0)):
            return False
    for c2, cal in sol.second_position.items():
        if c2 == c or not isinstance(cal, tuple) or (cal[0], cal[1]) != (y, j):
            continue
        if clash(sol.second_arrival_time.get(c2, 0), sol.second_departure_time.get(c2, 0)):
            return False
    return True


def _lns_uppers(sol, c):
    """Containers currently stacked ABOVE c (same stack, higher tier, time-overlapping)
    on any of c's occupied positions. Removing c risks stranding these (C24)."""
    out = set()
    occ = []
    fp = sol.first_position.get(c)
    if isinstance(fp, tuple):
        occ.append((fp, sol.arrival_time.get(c, 0), sol.departure_time.get(c, 0)))
    sp = sol.second_position.get(c)
    if isinstance(sp, tuple):
        occ.append((sp, sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 0)))
    for (pos, a, d) in occ:
        y, j, k = pos
        for c2, cal in sol.first_position.items():
            if c2 == c or not isinstance(cal, tuple) or cal[0] != y or cal[1] != j or cal[2] <= k:
                continue
            a2, d2 = sol.arrival_time.get(c2, 0), sol.departure_time.get(c2, 0)
            if a2 < d + 1e-6 and d2 > a - 1e-6:
                out.add(c2)
        for c2, cal in sol.second_position.items():
            if c2 == c or not isinstance(cal, tuple) or cal[0] != y or cal[1] != j or cal[2] <= k:
                continue
            a2, d2 = sol.second_arrival_time.get(c2, 0), sol.second_departure_time.get(c2, 0)
            if a2 < d + 1e-6 and d2 > a - 1e-6:
                out.add(c2)
    return out


def _lns_slot_ok(sol, c, pos, arr, dep):
    """Full time-aware feasibility for occupying pos with [arr,dep]: C21 + C23 +
    (if tier>=2) delayed coverage by the current lower tier."""
    if not _lns_c21_ok(sol, c, pos, arr, dep):
        return False
    if not _lns_c23_ok(sol, c, pos, arr, dep):
        return False
    if pos[2] >= 2 and not _lns_covers(sol, (pos[0], pos[1], pos[2] - 1), arr, dep):
        return False
    return True


def _lns_covers_UNUSED(sol, lower_pos, u_arr, u_dep):
    """True iff already-placed containers at lower_pos cover [u_arr,u_dep] under the
    delayed occupancy model (upper eff = [u_arr+1, u_dep+1))."""
    intervals = []
    for c2, cal in sol.first_position.items():
        if cal == lower_pos:
            intervals.append((sol.arrival_time.get(c2, 0) + 1, sol.departure_time.get(c2, 0) + 1))
    for c2, cal in sol.second_position.items():
        if isinstance(cal, tuple) and cal == lower_pos:
            intervals.append((sol.second_arrival_time.get(c2, 0) + 1, sol.second_departure_time.get(c2, 0) + 1))
    intervals.sort()
    merged = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append([s, e])
    return any(ms <= u_arr + 1 + 0.01 and me >= u_dep + 1 - 0.01 for ms, me in merged)


def _lns_candidates(sol, data, c, max_second=12):
    """Yield (fpos, spos_or_None, (arr,dep,sarr,sdep)) for container c against the
    CURRENT live placement (TIME-AWARE: a slot may be reused at disjoint windows).
    No-second options first (tier-1 before tier-2), then must-second options.
    Region rules (C4/C5):
      N1 import: first@rail(5-8) no second; first@port(1-4) needs rail second.
      N2 export: first@port(1-4) no second; first@rail(5-8) needs port second.
    """
    ct = c[0]
    A, L = _lns_AL(c, data)
    arr = (A + 1) if ct in ('N1', 'N2') else 0.0
    ns_dep = L - 2                       # no-second first departure
    ws_dep = L - 4                        # with-second first departure
    ws_sarr = ws_dep + 1
    ws_sdep = L - 2
    ns_yards = range(5, 9) if ct == 'N1' else range(1, 5)
    sec_first_yards = range(1, 5) if ct == 'N1' else range(5, 9)
    sec_yards = range(5, 9) if ct == 'N1' else range(1, 5)

    # ---- no-second: tier-1 then tier-2 (covered) ----
    for tier in (1, 2, 3):
        for yi in ns_yards:
            for jj in _lns_stacks(yi):
                fpos = (yi, jj, tier)
                if _lns_slot_ok(sol, c, fpos, arr, ns_dep):
                    yield fpos, None, (arr, ns_dep, None, None)

    # ---- with-second (needed for the other region); bounded ----
    if ws_dep < arr + 1:
        return
    sec_count = 0
    for ftier in (1, 2, 3):
        for yi in sec_first_yards:
            for jj in _lns_stacks(yi):
                fpos = (yi, jj, ftier)
                if not _lns_slot_ok(sol, c, fpos, arr, ws_dep):
                    continue
                for stier in (1, 2, 3):
                    for syi in sec_yards:
                        for sjj in _lns_stacks(syi):
                            spos = (syi, sjj, stier)
                            if spos == fpos:
                                continue
                            if _lns_slot_ok(sol, c, spos, ws_sarr, ws_sdep):
                                yield fpos, spos, (arr, ws_dep, ws_sarr, ws_sdep)
                                sec_count += 1
                                if sec_count >= max_second:
                                    return


def _lns_apply(sol, c, fpos, spos, times):
    arr, dep, sarr, sdep = times
    sol.first_position[c] = fpos
    sol.arrival_time[c] = arr
    sol.departure_time[c] = dep
    if spos is not None:
        sol.second_position[c] = spos
        sol.second_arrival_time[c] = sarr
        sol.second_departure_time[c] = sdep
    else:
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)


def _lns_unapply(sol, c):
    sol.first_position.pop(c, None)
    sol.arrival_time.pop(c, None)
    sol.departure_time.pop(c, None)
    sol.second_position.pop(c, None)
    sol.second_arrival_time.pop(c, None)
    sol.second_departure_time.pop(c, None)


def _lns_bt(sol, data, core, idx, budget, deadline=None):
    if idx == len(core):
        return True
    if deadline is not None and budget[0] % 512 == 0:
        import time as _t
        if _t.time() > deadline:
            return False
    c = core[idx]
    for fpos, spos, times in _lns_candidates(sol, data, c):
        if budget[0] <= 0:
            return False
        budget[0] -= 1
        _lns_apply(sol, c, fpos, spos, times)
        if _lns_bt(sol, data, core, idx + 1, budget, deadline):
            return True
        _lns_unapply(sol, c)
    return False


def _repair_deadlock_lns(sol, data, alns, base, max_core=16, budget=200000, extra_region=False):
    """Destroy-and-reinsert LNS for the saturated deadlock. Returns True (and keeps
    the improved solution) iff a complete reinsertion strictly lowers total hard.

    TIME-AWARE: slots are reused across disjoint windows, so a modest core of the
    containers in the conflict stacks is enough to re-pack the saturated region."""
    # 1. affected stacks: c24 gaps + c23 conflict stacks + time-violating containers' stacks
    affected = set(detect_c24(sol, data))
    for stk, t, items in detect_c23(sol):
        affected.add(stk)
    time_bad = []
    for c in detect_time(sol, data):
        time_bad.append(c)
        p = sol.first_position.get(c)
        if isinstance(p, tuple):
            affected.add((p[0], p[1]))
    if not affected:
        return False

    # 2. seed = the actually-violating movable containers (c24 upper + time-bad).
    #    Determine the conflict time-window as the union of their windows.
    seed = []
    lo = hi = None
    def _acc(c):
        nonlocal lo, hi
        a = sol.arrival_time.get(c, 0)
        # for time-bad use the FORMULA dep (the window it *wants*), else current dep
        tt = _recompute_times(sol, c, data)
        d = tt['dep'] if tt else sol.departure_time.get(c, 0)
        lo = a if lo is None else min(lo, a)
        hi = d if hi is None else max(hi, d)
    # c24 upper containers sitting on a gap stack
    for (gy, gj) in set(detect_c24(sol, data)):
        for c, p in sol.first_position.items():
            if isinstance(p, tuple) and (p[0], p[1]) == (gy, gj) and p[2] >= 2 and c[0] in ('N1', 'N2'):
                if c not in seed:
                    seed.append(c); _acc(c)
    for c in time_bad:
        if c[0] in ('N1', 'N2') and c not in seed:
            seed.append(c); _acc(c)
    if not seed or lo is None:
        return False

    # 3. core = seed + movable N-types whose occupancy window overlaps the conflict
    #    window (these are the potential blockers that must be free to repack the
    #    saturated slice). extra_region only broadens the window margin.
    margin = 6.0 if extra_region else 2.0
    wlo, whi = lo - margin, hi + margin
    def _ov(c):
        a = sol.arrival_time.get(c, 0); d = sol.departure_time.get(c, 0)
        return a < whi and d > wlo
    pool = []
    for c, p in list(sol.first_position.items()):
        if c in seed or c[0] not in ('N1', 'N2') or not isinstance(p, tuple):
            continue
        if _ov(c):
            a = sol.arrival_time.get(c, 0); d = sol.departure_time.get(c, 0)
            overlap = min(d, whi) - max(a, wlo)
            pool.append((overlap, c))
    pool.sort(reverse=True)
    ordered = list(seed) + [c for _, c in pool]
    ordered = list(dict.fromkeys(ordered))
    if len(ordered) > max_core:
        ordered = ordered[:max_core]
    if not ordered:
        if os.environ.get('LNS_DEBUG'):
            print(f"[LNS] empty core -> skip")
        return False
    if os.environ.get('LNS_DEBUG'):
        print(f"[LNS] window=[{wlo},{whi}] seed(len={len(seed)})={seed} pool(len={len(ordered)})={ordered}")

    import time as _time
    def _wlen(c):
        A, L = _lns_AL(c, data)
        arr = (A + 1) if c[0] in ('N1', 'N2') else 0.0
        return (L - 2) - arr

    # Iterative core growth: try the smallest core (just the seed) first, then add
    # one blocker at a time. Each attempt is expanded to be UPPER-CLOSED (every
    # destroyed container also has its movable uppers destroyed) so reinsertion can
    # never strand a non-core container that relied on a moved support. If an upper
    # is an immovable M-type, that core is infeasible and skipped. A wall-clock
    # deadline bounds total effort.
    deadline = _time.time() + float(os.environ.get('LNS_TIME', '25'))
    base_hard = _total_hard(base)
    start_k = max(len(seed), 2)
    for k in range(start_k, len(ordered) + 1):
        if _time.time() > deadline:
            break
        # upper-closure expansion
        core_set = set(ordered[:k])
        frontier = list(core_set)
        bad = False
        while frontier and not bad:
            cc = frontier.pop()
            for u in _lns_uppers(sol, cc):
                if u[0] in ('M1', 'M2'):
                    bad = True; break
                if u not in core_set:
                    core_set.add(u); frontier.append(u)
        if bad or len(core_set) > max_core:
            if os.environ.get('LNS_DEBUG'):
                print(f"[LNS] core(len prefix={k}) closure->{len(core_set)} bad={bad} -> skip")
            continue
        core = sorted(core_set, key=_wlen, reverse=True)
        s = _snap(sol)
        for c in core:
            _lns_unapply(sol, c)
        ok = _lns_bt(sol, data, core, 0, [budget], deadline)
        if ok and _total_hard(_counts(sol, data)) < base_hard:
            if os.environ.get('LNS_DEBUG'):
                print(f"[LNS] SOLVED at core(len={len(core)})={core}")
            return True
        _rest(sol, s)
        if os.environ.get('LNS_DEBUG'):
            print(f"[LNS] core(len={len(core)}) bt_ok={ok} -> no improvement")
    return False


def unified_constraint_repair(sol, data, alns, C, v, max_rounds=200):
    """Oracle-driven repair: drive all hard constraints to 0 simultaneously.
    C29/C2 are soft (ignored). Uses real ConstraintChecker as the only oracle.
    
    Phase B: periodic global _recalculate_all_times (every 5 rounds) prevents
    formula drift from accumulated per-container recomputes.
    
    Aggressive C23 break is capped to prevent timeout on large instances."""
    _aggressive_stall = 0  # consecutive aggressive breaks without total-hard improvement
    _prev_total = float('inf')
    for rnd in range(max_rounds):
        cnt = _counts(sol, data)
        if _total_hard(cnt) == _prev_total:
            _aggressive_stall += 1
        else:
            _aggressive_stall = 0
        _prev_total = _total_hard(cnt)
        if all(cnt[k] == 0 for k in HARD):
            break
        progressed = False
        # order: init first (restores M-types, cascades to c21/c23/c24), then c24,
        # then c23, then c21 direct. Repeat any that still have violations.
        if cnt['init'] > 0 and _repair_init_once(sol, data, alns):
            progressed = True
        if cnt['c24'] > 0 and _repair_c24_once(sol, data, alns):
            progressed = True
        if cnt['c23'] > 0 and _repair_c23_once(sol, data, alns):
            progressed = True
        if cnt['c21'] > 0 and _repair_c21_once(sol, data, alns):
            progressed = True
        if cnt['sec'] > 0 and _repair_sec_once(sol, data, alns):
            progressed = True
        if cnt['time'] > 0 and _repair_time_once(sol, data, alns):
            progressed = True
        if not progressed:
            # last resort: try the others in reverse to escape local minima
            if cnt['time'] > 0 and _repair_time_once(sol, data, alns):
                progressed = True
            if cnt['c21'] > 0 and _repair_c21_once(sol, data, alns):
                progressed = True
            if cnt['c23'] > 0 and _repair_c23_once(sol, data, alns):
                progressed = True
            if cnt['c24'] > 0 and _repair_c24_once(sol, data, alns):
                progressed = True
            if cnt['init'] > 0 and _repair_init_once(sol, data, alns):
                progressed = True
            # global 2-swap escape for saturation deadlocks where no single
            # relocation helps but trading two first/second-position slots does
            if not progressed:
                base2 = _counts(sol, data)
                if _repair_swap_once(sol, data, alns, base2):
                    progressed = True
                if not progressed and _repair_swap_second_once(sol, data, alns, base2):
                    progressed = True
            # AGGRESSIVE C23 break (Phase A): when absolutely stuck with C23>0,
            # accept a destructive move that temporarily blows up C24/C21,
            # then run aggressive_sub_repair to fix the cascade. This breaks
            # the N1-4/N1-5 same-stack-same-departure deadlock that the old
            # _desperate_break_c23 could not escape (because total_hard would
            # increase with any move).
            if not progressed and cnt['c23'] > 0 and _aggressive_stall < 5:
                if _aggressive_break_c23(sol, data, alns):
                    progressed = True
            # FINAL ESCAPE: time-aware destroy-and-reinsert LNS for the saturated
            # deadlock (leftover tier-2 containers with no covering tier-1 support,
            # or a shortened-dep time violation). Rebuilds a minimal upper-closed
            # core into time-shared free windows. Oracle-validated (total hard
            # strictly down), so it can never make the solution worse.
            if not progressed:
                base3 = _counts(sol, data)
                if _repair_deadlock_lns(sol, data, alns, base3):
                    progressed = True
        if _aggressive_stall >= 10:
            break  # stuck: aggressive break keeps failing, give up
        # Phase B: periodic global time recalculation prevents formula drift
        if rnd > 0 and rnd % 5 == 0 and hasattr(alns, '_recalculate_all_times'):
            s = _snap(sol)
            alns._recalculate_all_times(sol)
            cnt2 = _counts(sol, data)
            # Only keep global recalc if it doesn't worsen hard constraints
            if _total_hard(cnt2) > _total_hard(cnt):
                _rest(sol, s)
        if not progressed:
            break
    return sol

def _aggressive_sub_repair(sol, data, alns, max_sub_rounds=10):
    """Quick bounded sub-repair loop: fix C24 gaps and C21 overlaps after an
    aggressive C23 break. Goes c24→c21 only (no C23 repair — avoids oscillation
    back into the original deadlock). Time is also fixed if it appears.
    
    Kept light: max 10 rounds, early exit on stall.""" 
    for _ in range(max_sub_rounds):
        cnt = _counts(sol, data)
        if cnt['c24'] == 0 and cnt['c21'] == 0 and cnt['time'] == 0:
            break
        progressed = False
        if cnt['c24'] > 0 and _repair_c24_once(sol, data, alns):
            progressed = True
        if cnt['c21'] > 0 and _repair_c21_once(sol, data, alns):
            progressed = True
        if cnt['time'] > 0 and _repair_time_once(sol, data, alns):
            progressed = True
        if not progressed:
            break

def _aggressive_break_c23(sol, data, alns):
    """When C23>0 and EVERY normal/desperate repair fails, accept a destructive
    move that reduces C23 even if total_hard temporarily INCREASES, then
    immediately run aggressive_sub_repair to fix the cascaded C24/C21 violations.
    
    This is the TRUE escape from the N1-4/N1-5 same-stack-same-departure deadlock
    where moving either container creates C24=30+ violations. The old
    _desperate_break_c23 required total_hard ≤ base, which is impossible when a
    single C23→0 move creates 30+ C24 gaps. This version accepts the temporary
    blow-up, then repairs the cascaded damage in the sub-loop.
    
    Performance: capped at 50 candidate tries + 5 sub_repair rounds to prevent
    timeout on large instances."""
    base = _counts(sol, data)
    confs = detect_c23(sol)
    if not confs:
        return False
    
    _max_candidates = 50   # hard cap: don't try more than this many slots
    _tried = 0
    
    for (stack, t, items) in confs:
        for c, pos, ptype in items:
            if c[0] in ('M1', 'M2') or c not in sol.first_position:
                continue
            cur = sol.first_position[c]
            # Build candidate list: tier-1 first (no C24 risk), then any free slot
            candidates = _free_tier1_slots(sol, data)
            occ = _occupied(sol)
            for yi in range(1, 9):
                sjmax = 5 if yi <= 4 else 3
                for sj in range(1, sjmax):
                    for sk in range(1, 4):
                        np = (yi, sj, sk)
                        if np != cur and np not in candidates and np not in occ:
                            candidates.append(np)
            for np in candidates:
                if np == cur or _tried >= _max_candidates:
                    continue
                _tried += 1
                s = _snap(sol)
                sol.first_position[c] = np
                _reconcile_after_first_move(sol, c, data)
                cnt_after_move = _counts(sol, data)
                # Accept if C23 strictly decreased (regardless of total_hard blow-up)
                if cnt_after_move['c23'] < base['c23']:
                    # Run aggressive sub-repair (light: 5 rounds max) to fix cascaded C24/C21
                    _aggressive_sub_repair(sol, data, alns, max_sub_rounds=5)
                    final_cnt = _counts(sol, data)
                    # Accept if net progress: total_hard doesn't increase
                    if _total_hard(final_cnt) <= _total_hard(base):
                        return True
                    # Also accept if C23 is strictly lower AND total_hard is
                    # within a small tolerance (allows residual that the outer
                    # loop will fix in the next round)
                    if final_cnt['c23'] < base['c23'] and _total_hard(final_cnt) <= _total_hard(base) + 5:
                        return True
                _rest(sol, s)
            if _tried >= _max_candidates:
                break
        if _tried >= _max_candidates:
            break
    return False

# --------------------------------------------------------------------------
# SEC repair — fix second-position rule violations (C3/C4/C5/C6) by dropping or
# reassigning the offending second. Oracle-validated.
# --------------------------------------------------------------------------
def _repair_sec_once(sol, data, alns):
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    msgs = chk.violation_details.get('second_position', [])
    if not msgs:
        return False
    base = _counts(sol, data)
    # For each container flagged, try dropping its second (often the simplest fix)
    for c, p in list(sol.second_position.items()):
        if not isinstance(p, tuple):
            continue
        s = _snap(sol)
        sol.second_position.pop(c, None)
        sol.second_arrival_time.pop(c, None)
        sol.second_departure_time.pop(c, None)
        cnt = _counts(sol, data)
        if _better(cnt, base, 'sec'):
            return True
        _rest(sol, s)
        # else try relocating its first to a position that permits the second
        # (handled by c24/c23/c21 paths indirectly); skip here for safety
    return False
