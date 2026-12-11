"""Probe actual POST-repair state for stack (1,1) C24 analysis."""
import os, sys, subprocess, pickle as _pk
sys.path.insert(0, '.')
import main; main.ConstraintChecker._print = lambda s, m: None

env = dict(os.environ); env['PYTHONHASHSEED'] = '0'; env['ALNS_SEED'] = '0'
env['DUMP_POSTREP'] = '1'
r = subprocess.run([sys.executable, 'main.py', '--data', 'example_bigger2.dat',
                '--iterations', '30', '--no_gurobi'], env=env,
               capture_output=True, text=True)
for line in r.stdout.splitlines():
    if 'hard=' in line or 'DUMP' in line:
        print(line)

sol, data, alns = _pk.load(open('sol_post_repair.pkl', 'rb'))
chk = main.ConstraintChecker(data)
chk.verbose = False; chk.check_all_constraints(sol)
print("stacking_violations =", chk.constraint_results.get('stacking_violations', '?'))

# Occupancy at (1,1,*) 
print("\n=== Stack (1,1) occupancy ===")
for tier in [1, 2, 3]:
    pos = (1, 1, tier)
    intervals = []
    for c, p in sol.first_position.items():
        if p == pos:
            intervals.append((sol.arrival_time.get(c,0), sol.departure_time.get(c,999), c, 'F'))
    for c, p in sol.second_position.items():
        if p == pos:
            intervals.append((sol.second_arrival_time.get(c,0), sol.second_departure_time.get(c,999), c, 'S'))
    intervals.sort()
    print(f"  Tier {tier}: {intervals}")

# Report's悬空 check at tier-3
print("\n=== Report-like悬空 check ===")
for c, fp in sol.first_position.items():
    if not isinstance(fp, tuple) or fp[2] <= 1: continue
    below = (fp[0], fp[1], fp[2] - 1)
    below_iv = []
    for cc, pp in sol.first_position.items():
        if pp == below:
            below_iv.append((sol.arrival_time.get(cc,0), sol.departure_time.get(cc,999), cc))
    for cc, pp in sol.second_position.items():
        if pp == below:
            below_iv.append((sol.second_arrival_time.get(cc,0), sol.second_departure_time.get(cc,999), cc))
    below_iv.sort()
    merged = []
    for a, b, _ in below_iv:
        if merged and a <= merged[-1][1] + 1.0:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    arr = sol.arrival_time.get(c, 0)
    dep = sol.departure_time.get(c, 999)
    covered = any(a <= arr + 1.0 and b >= dep for a, b in merged)
    print(f"  {c} {fp} [{arr},{dep}]  below={below} raw={below_iv} merged={merged} covered={covered}")
    if not covered:
        print(f"    => 悬空!")
