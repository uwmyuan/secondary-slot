"""Debug script to check M-class Phase 2 time calculation"""
from ppo import YardEnvPPO
from ppo_data import DataLoader

e = YardEnvPPO()
d = DataLoader().load_example6C('example6C.dat')
e.reset(d)

print('=' * 60)
print('M-class Phase 2 Time Calculation Debug')
print('=' * 60)

positions = e._all_positions()

# Focus on M1 in Port (should be able to go to Railway)
for idx, c in enumerate(e.containers):
    ctype = c.get('type')
    if ctype != 'M1':
        continue
    
    first = e.assignments.get((idx, 1))
    if first and first[0][0] == 'P':  # M1 in Port
        first_pos, t_ar_first, t_le_first = first
        e.current_first = first
        
        print(f"\n{ctype}[{idx+1}] @ {first_pos}")
        print(f"  first_leave (t_le from assignment): {t_le_first}")
        print(f"  c.get('L') (departure time): {c.get('L')}")
        print(f"  v (speed): {e.v}")
        print(f"  C (constant): {e.C}")
        
        # Try a railway position
        for p in positions:
            if p[0] != 'R':
                continue
            
            # Calculate time
            t_ar, t_le = e._compute_times_m_second(c, p)
            feasible = e._time_feasible_second(c, t_ar, t_le)
            state_valid = e._state_valid(p, t_ar, t_le)
            
            print(f"\n  Testing position {p} (Zone: {e._get_zone_key(p)})")
            print(f"    t_ar = {t_ar}, t_le = {t_le}")
            print(f"    Time feasible (t_le >= t_ar + C): {feasible}")
            print(f"    State valid: {state_valid}")
            if t_le < t_ar + e.C:
                print(f"    ** FAILED: need t_le={t_ar + e.C}, but got {t_le}")
            break
        break  # Just test first M1 in Port

# Focus on M2 in Railway (should be able to go to Port)
print("\n" + "=" * 60)
for idx, c in enumerate(e.containers):
    ctype = c.get('type')
    if ctype != 'M2':
        continue
    
    first = e.assignments.get((idx, 1))
    if first and first[0][0] == 'R':  # M2 in Railway
        first_pos, t_ar_first, t_le_first = first
        e.current_first = first
        
        print(f"\n{ctype}[{idx+1}] @ {first_pos}")
        print(f"  first_leave (t_le from assignment): {t_le_first}")
        print(f"  c.get('L') (departure time): {c.get('L')}")
        
        # Try a port position
        for p in positions:
            if p[0] != 'P':
                continue
            
            # Calculate time
            t_ar, t_le = e._compute_times_m_second(c, p)
            feasible = e._time_feasible_second(c, t_ar, t_le)
            state_valid = e._state_valid(p, t_ar, t_le)
            
            print(f"\n  Testing position {p} (Zone: {e._get_zone_key(p)})")
            print(f"    t_ar = {t_ar}, t_le = {t_le}")
            print(f"    Time feasible (t_le >= t_ar + C): {feasible}")
            print(f"    State valid: {state_valid}")
            if t_le < t_ar + e.C:
                print(f"    ** FAILED: need t_le={t_ar + e.C}, but got {t_le}")
            break
        break
