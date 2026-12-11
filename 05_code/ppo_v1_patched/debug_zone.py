"""Debug script to check Zone division consistency"""
from ppo import YardEnvPPO
from ppo_data import DataLoader

e = YardEnvPPO()
d = DataLoader().load_example6C('example6C.dat')
e.reset(d)

print('=' * 60)
print('M-class Initial Positions and Zone Attribution')
print('=' * 60)
print(f"M-occupancy: {e.m_occupancy}")
print(f"Workload6 after M-init: {e.workload6}")
print()

print("M-class positions detail:")
for idx, c in enumerate(e.containers):
    if c.get('type') in ('M1', 'M2'):
        pos = c.get('initial_pos')
        if pos:
            zone = e._get_zone_key(pos)
            # Check railway i2 distribution
            if pos[0] == 'R':
                i2 = pos[1]
                r_zone = 'R-1' if i2 <= 2 else 'R-2'
                print(f"  {c.get('type')}[{idx+1}]: pos={pos}, i2={i2} -> {r_zone} (zone_key={zone})")
            else:
                print(f"  {c.get('type')}[{idx+1}]: pos={pos} -> {zone}")

print()
print('=' * 60)
print('Railway Position i2 Distribution')  
print('=' * 60)

# Get all railway positions
positions = e._all_positions()
rail_positions = [p for p in positions if p[0] == 'R']
print(f"Total railway positions: {len(rail_positions)}")

rail_i2_1 = [p for p in rail_positions if p[1] == 1]
rail_i2_2 = [p for p in rail_positions if p[1] == 2]
rail_i2_3 = [p for p in rail_positions if p[1] == 3]
rail_i2_4 = [p for p in rail_positions if p[1] == 4]

print(f"  i2=1 (R-1): {len(rail_i2_1)} positions")
print(f"  i2=2 (R-1): {len(rail_i2_2)} positions")
print(f"  i2=3 (R-2): {len(rail_i2_3)} positions")
print(f"  i2=4 (R-2): {len(rail_i2_4)} positions")
print()
print(f"R-1 total: {len(rail_i2_1) + len(rail_i2_2)}")
print(f"R-2 total: {len(rail_i2_3) + len(rail_i2_4)}")
