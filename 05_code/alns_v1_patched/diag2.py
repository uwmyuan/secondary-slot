"""diag2.py — detailed inspection of C24 gaps and init mismatches on fresh pkl."""
import os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import ConstraintChecker
from unified_repair import detect_c24, _counts

with open('sol_pre_repair_fresh.pkl', 'rb') as f:
    sol, data, alns = pickle.load(f)

print("=== COUNTS ===")
print(_counts(sol, data))

# ---- C24 gap detail ----
print("\n=== C24 GAPS DETAIL ===")
gaps = detect_c24(sol, data)
# dedupe stacks
stacks = sorted(set(gaps))
for (yi, jj) in stacks:
    print(f"\n--- stack ({yi},{jj}) ---")
    # gather containers at this stack
    rows = []
    for c, p in sol.first_position.items():
        if isinstance(p, tuple) and p[0] == yi and p[1] == jj:
            rows.append((p[2], 'F', c, sol.arrival_time.get(c, 0), sol.departure_time.get(c, 1e9)))
    for c, p in sol.second_position.items():
        if isinstance(p, tuple) and p[0] == yi and p[1] == jj:
            rows.append((p[2], 'S', c, sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 1e9)))
    rows.sort(key=lambda x: x[0])
    for (tier, kind, c, a, b) in rows:
        print(f"  tier{tier} {kind} {c} arr={a} dep={b}")
    # compute C24 gap windows: for each upper tier, find times lower empty
    # build per-tier occupied intervals
    occ = {}
    for (tier, kind, c, a, b) in rows:
        occ.setdefault(tier, []).append((a, b))
    for upper in (2, 3):
        if upper not in occ:
            continue
        lower = upper - 1
        lower_ints = occ.get(lower, [])
        for (ua, ub) in occ[upper]:
            # gap: times in [ua, ub) where lower not covered
            # sample: find uncovered subintervals
            # check at several times
            cov = []
            t = ua
            step = 1.0
            uncovered = []
            tt = ua
            while tt < ub:
                covered = any(la <= tt < lb for (la, lb) in lower_ints)
                if not covered:
                    uncovered.append(tt)
                tt += step
            if uncovered:
                print(f"  C24 GAP upper tier{upper} {c if False else ''} window [{ua},{ub}) uncovered times: {uncovered[:6]}{'...' if len(uncovered)>6 else ''}")

# ---- init mismatch detail ----
print("\n=== INIT MISMATCH DETAIL ===")
ip = data.get('initial_positions', {})
for c in sol.container_type_map:
    if c[0] in ('M1', 'M2') and c in sol.first_position:
        exp = ip.get(c)
        act = sol.first_position[c]
        if exp is not None and act != exp:
            print(f"\n  {c}: actual={act} expected={exp}")
            # what is at expected?
            for cc, pp in sol.first_position.items():
                if isinstance(pp, tuple) and pp == exp:
                    print(f"    expected occupied by: {cc} (arr={sol.arrival_time.get(cc)}, dep={sol.departure_time.get(cc)})")
            # what is at expected lower tiers?
            for k in range(1, exp[2]):
                lp = (exp[0], exp[1], k)
                occs = [cc for cc, pp in sol.first_position.items() if isinstance(pp, tuple) and pp == lp] + \
                       [cc for cc, pp in sol.second_position.items() if isinstance(pp, tuple) and pp == lp]
                print(f"    lower tier{k} ({lp}) occupied by: {occs}")
            # what is at actual lower tiers?
            for k in range(1, act[2]):
                lp = (act[0], act[1], k)
                occs = [cc for cc, pp in sol.first_position.items() if isinstance(pp, tuple) and pp == lp] + \
                       [cc for cc, pp in sol.second_position.items() if isinstance(pp, tuple) and pp == lp]
                print(f"    actual lower tier{k} ({lp}) occupied by: {occs}")
