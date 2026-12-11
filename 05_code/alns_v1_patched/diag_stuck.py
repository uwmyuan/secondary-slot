"""Diagnose the residual stuck state for a hard (N=100) seed after repair."""
import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None

env = dict(os.environ); env['DUMP_PREREP'] = '1'
subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '100', '--no_gurobi'], env=env,
               capture_output=True, text=True)
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
print("BEFORE", U._counts(sol, data))
U.unified_constraint_repair(sol, data, alns, 0.0, 1.0, max_rounds=400)
print("AFTER ", U._counts(sol, data))

chk = main.ConstraintChecker(data); chk.check_all_constraints(sol)
print("\n=== C24 gap stacks ===", sorted(set(U.detect_c24(sol, data))))
print("=== C23 conflict stacks/times ===")
for (s, t, items) in U.detect_c23(sol):
    print(f"  stack {s} @t={t}: {[(c, ptype) for c, p, ptype in items]}")
print("=== C21 conflict groups ===")
for (pos, members) in U.detect_c21(sol):
    print(f"  pos {pos}: {members}")
print("=== SEC violation messages ===")
for m in chk.violation_details.get('second_position', []):
    print("  ", m)
print("=== INIT mismatches (expected vs actual) ===")
ip = data.get('initial_positions', {})
for c, exp in ip.items():
    act = sol.first_position.get(c)
    if act != exp:
        print(f"  {c}: expected {exp} actual {act}")

print("\n=== Can c24 gaps be filled by ANY single free-tier1 move? ===")
# brute: for each c24 gap stack, list upper containers and whether ANY valid dest exists
for stack in sorted(set(U.detect_c24(sol, data))):
    ups = U._upper_containers_at(sol, stack)
    print(f"  stack {stack}: uppers={ups}")
