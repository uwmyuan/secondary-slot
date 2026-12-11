import os, sys, pickle as _pk
from contextlib import redirect_stdout
dn = open(os.devnull, 'w')
sys.path.insert(0, '.')
import c23_resolver as R
import main
main.ConstraintChecker._print = lambda s, m: None
from main import unified_constraint_repair

sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

def hard():
    return R._counts(sol, data)

print('BEFORE unified_constraint_repair:', hard())
unified_constraint_repair(sol, data, alns, C, v)
print('AFTER  unified_constraint_repair:', hard())

# detailed
chk = main.ConstraintChecker(data); chk.check_all_constraints(sol)
print('checker results:')
for k in ['grouped_simultaneous_ops_violations', 'stacking_violations', 'position_conflicts',
          'second_position_violations', 'import_second_position_violations', 'export_second_position_violations',
          'missing_first_position', 'incorrect_initial_position', 'time_calculation_violations',
          'position_state_violations']:
    print('  ', k, '=', chk.constraint_results.get(k, 0))
print('C23 conflicts:')
for cf in R._detect_c23(sol):
    print('  ', cf)
print('C24 gaps (real checker):')
for cf in chk.violation_messages:
    if '为空' in str(cf) if False else '为空' in str(cf):
        pass
# print stacking violation messages
for m in chk.violation_messages:
    if '空' in str(m) or '同时' in str(m):
        print('  MSG:', m)
