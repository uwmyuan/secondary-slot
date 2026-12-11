import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _is_position_safe, _snapshot_containers,
                 _restore_containers, _safe_place_first, _kick_for_c24)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0
_recalculate = __import__('main')._recalculate_all_times
_recalculate(sol, data, alns, C, v)

conflicts = [
    ("(5,1) depart45", ('N1',4), (5,1,1), ('N1',5), (5,1,2)),
    ("(5,2) depart43", ('N1',3), (5,2,1), ('N2',4), (5,2,2)),
    ("(2,4) arrive10", ('N2',3), (2,4,1), ('M2',11), (2,4,2)),
]

for name, a, apos, b, bpos in conflicts:
    print(f"\n=== C23 conflict {name}: {a}@{apos} vs {b}@{bpos} ===")
    # Try moving a (b is the alternative). Capture why a can't move via the gate.
    # Simulate: temporarily set a to each candidate, test is_position_safe with moved_from=apos
    snap = _snapshot_containers(sol, [a, b])
    reasons_a = {}
    moved_any = False
    for yi in range(1,9):
        for yj in (range(1,5) if yi<=4 else range(1,3)):
            for yk in range(1,4):
                np = (yi,yj,yk)
                if np == apos: continue
                # is np occupied?
                occ = [c for c,p in sol.first_position.items() if p==np]
                if occ: continue
                safe, r = _is_position_safe(sol, a, np, data, moved_from=apos)
                if safe:
                    moved_any = True
                    print(f"   MOVE {a} -> {np} OK (would resolve C23)")
                    break
                else:
                    cat = r.split(':')[0]
                    reasons_a[cat] = reasons_a.get(cat,0)+1
            if moved_any: break
        if moved_any: break
    if not moved_any:
        print(f"   {a} cannot move: reasons={reasons_a}")
    # Now try chain: move a to tier-1 freeing support? Actually try moving the UPPER b if b is upper and a supports it
    # Try moving b (the other) similarly
    reasons_b = {}
    moved_b = False
    for yi in range(1,9):
        for yj in (range(1,5) if yi<=4 else range(1,3)):
            for yk in range(1,4):
                np = (yi,yj,yk)
                if np == bpos: continue
                occ = [c for c,p in sol.first_position.items() if p==np]
                if occ: continue
                safe, r = _is_position_safe(sol, b, np, data, moved_from=bpos)
                if safe:
                    moved_b = True
                    print(f"   MOVE {b} -> {np} OK (would resolve C23)")
                    break
                else:
                    cat = r.split(':')[0]
                    reasons_b[cat] = reasons_b.get(cat,0)+1
            if moved_b: break
        if moved_b: break
    if not moved_b:
        print(f"   {b} cannot move: reasons={reasons_b}")
    _restore_containers(sol, snap)
print("\nDONE")
