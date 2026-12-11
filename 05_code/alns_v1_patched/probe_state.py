import os, sys, pickle as _pk
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import _recalculate_all_times
with open('sol_before_repair.pkl', 'rb') as f:
    sol, data, alns = _pk.load(f)
C, v = 0.0, 1.0
_recalculate_all_times(sol, data, alns, C, v)

for c in [('N1',4),('N1',5),('N1',3),('N2',4),('N2',3),('M2',11)]:
    fp = sol.first_position.get(c, 'NONE')
    sp = sol.second_position.get(c, 'NONE')
    a = sol.arrival_time.get(c, '?')
    d = sol.departure_time.get(c, '?')
    locked = sol.container_type_map.get(c, {}).get('locked_first', '?')
    print(f"{c}: fp={fp} sp={sp} arr={a} dep={d} locked={locked}")

print("\n--- initial_positions (M-type locked) ---")
ip = data.get('initial_positions', {})
for k,vv in sorted(ip.items())[:30]:
    print(f"  {k}: {vv}")
print(f"  total initial_positions: {len(ip)}")
# is M2[11] in initial_positions?
print(f"  M2 11 in initial?: {('M2',11) in ip or 11 in ip}")
