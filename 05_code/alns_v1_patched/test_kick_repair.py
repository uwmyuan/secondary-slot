import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _resolve_c24, _global_c24_reassign,
                 _fix_c23_by_position, _fix_same_l_n1_c23, _enforce_position_uniqueness,
                 _ensure_locked_initial_positions, _place_unassigned,
                 _unified_total_violations, _recalculate_all_times, ConstraintChecker)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0

def report(tag):
    g = _detect_stacking_violations(sol, C)
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    cr = chk.constraint_results
    tot = _unified_total_violations(sol, data, C)
    print(f"[{tag}] total_hard={tot} C24_gaps={len(g)} C23_grouped={cr.get('grouped_simultaneous_ops_violations',0)} "
          f"pos_state={cr.get('position_state_violations',0)} missing={cr.get('missing_first_position',0)} "
          f"init_mis={cr.get('incorrect_initial_position',0)} time_calc={cr.get('time_calculation_violations',0)}")

# Simulate unified_constraint_repair loop (without the full cascade) to test the kick
report("INITIAL")
_recalculate_all_times(sol, data, alns, C, v)
for rnd in range(50):
    total = _unified_total_violations(sol, data, C)
    if total == 0:
        print(f"  converged at round {rnd}")
        break
    progressed = False
    if _ensure_locked_initial_positions(sol, data):
        progressed = True
    if _unified_total_violations(sol, data, C) and _place_unassigned(sol, data, alns, C, v):
        progressed = True
    if _detect_stacking_violations(sol, C):
        if _resolve_c24(sol, data, alns, C, v):
            progressed = True
    _fix_c23_by_position(sol, data, alns, C, v)
    _fix_same_l_n1_c23(sol, data, alns, C, v)
    _enforce_position_uniqueness(sol, data, alns, C, v)
    # also try global reassign (with kick fallback) each round
    if _detect_stacking_violations(sol, C):
        if _global_c24_reassign(sol, data, alns, C, v):
            progressed = True
    total2 = _unified_total_violations(sol, data, C)
    if rnd % 5 == 0 or total2 == 0:
        report(f"R{rnd}")
    if total2 >= total and not progressed:
        print(f"  no progress at round {rnd}, total={total2}")
        break
report("FINAL")
# full constraint check
chk = ConstraintChecker(data); chk.check_all_constraints(sol)
print("\nFULL ConstraintChecker results:")
for k, val in sorted(chk.constraint_results.items()):
    if val not in (0, None) and val != 0:
        print(f"  {k}: {val}")
print("\nDONE")
