import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _resolve_c24, _global_c24_reassign,
                 _unified_total_violations, ConstraintChecker, _recalculate_all_times,
                 _fix_c23_by_position, _fix_same_l_n1_c23, _enforce_position_uniqueness)

with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0

def report(tag):
    g = _detect_stacking_violations(sol, C)
    chk = ConstraintChecker(data); chk.check_all_constraints(sol)
    cr = chk.constraint_results
    print(f"[{tag}] C24_gaps={len(g)} C23_grouped={cr.get('grouped_simultaneous_ops_violations',0)} "
          f"pos_state={cr.get('position_state_violations',0)} missing={cr.get('missing_first_position',0)} "
          f"init_mis={cr.get('incorrect_initial_position',0)} time_calc={cr.get('time_calculation_violations',0)}")

report("INITIAL")
_resolve_c24(sol, data, alns, C, v)
report("AFTER_resolve_c24")
_global_c24_reassign(sol, data, alns, C, v)
report("AFTER_global_reassign")
# also try running c23 fixes + another round
for _ in range(3):
    _fix_c23_by_position(sol, data, alns, C, v)
    _fix_same_l_n1_c23(sol, data, alns, C, v)
    _enforce_position_uniqueness(sol, data, alns, C, v)
    _global_c24_reassign(sol, data, alns, C, v)
report("AFTER_c23+global")
print("DONE")
