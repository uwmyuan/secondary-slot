#!/usr/bin/env python
"""Run ALNS pipeline starting from Gurobi initial solution.

Usage:
  python run_gurobi_init.py [--iterations N] [--data example_bigger2.dat]
"""

import sys, os, argparse, pickle

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from solution import Solution


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=str, default='mod0610/example_bigger2.dat')
    parser.add_argument('--iterations', type=int, default=0)
    parser.add_argument('--init-sol', type=str, default='mod0610/gurobi_init_sol.pkl')
    parser.add_argument('--no-alns', action='store_true', help='skip ALNS, verify only')
    args = parser.parse_args()

    # Load data
    print(f"Loading data: {args.data}")
    loader = DataLoader(args.data)
    data = loader.data
    
    # Load Gurobi solution
    print(f"Loading Gurobi solution: {args.init_sol}")
    with open(args.init_sol, 'rb') as f:
        sol = pickle.load(f)
    
    # Reassign data reference
    safe_attrs = ['first_position', 'second_position', 'arrival_time', 'departure_time',
                  'second_arrival_time', 'second_departure_time', 'container_type_map',
                  'transport_distance', 'data']
    
    for attr in safe_attrs:
        if hasattr(sol, attr):
            setattr(sol, attr, getattr(sol, attr))
    
    sol.data = data
    
    print(f"Containers: {len(sol.first_position)}, with second: {len(sol.second_position)}")
    
    # Build ALNS
    from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
    alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0,
                        enable_adaptive=False, enable_violation_aware=False)
    
    # Import all needed functions from main.py
    # (these are the key pipeline functions)
    import main as mn
    
    # Step 1: Recalculate times
    print("\n[1] Recalculating times...")
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    
    # Step 2: Assign second positions
    print("[2] Assigning second positions...")
    mn._assign_m1_m2_second_positions(sol, data, alns, 0, 1)
    mn._assign_n1_n2_second_positions(sol, data, alns, 0, 1)
    
    # Step 3: Enforce feasibility
    print("[3] Enforcing feasibility...")
    mn._enforce_feasibility(sol, data, alns, 0, 1, max_rounds=10)
    mn._enforce_n1_import_ratio(sol, data, alns)
    
    # Step 4: C24 reverse fix
    print("[4] C24 reverse fix...")
    mn._smart_allocator_c24_reverse_fix(sol, data, use_sol_times=True)
    mn._recalculate_all_times(sol, data, alns, 0, 1)
    
    # Step 5: D13 C24 gap fix
    print("[5] D13 C24 gap fix...")
    # These are the C24/C23 stack fixing loops
    # (call the D13 function if it exists)
    if hasattr(mn, '_detect_c24_gaps'):
        mn._detect_c24_gaps(sol)
    
    # Step 6: C23 fix
    print("[6] C23 fix...")
    if hasattr(mn, '_fix_c23_cascade_relocation'):
        mn._fix_c23_cascade_relocation(sol, data, alns)
    
    # Calculate distance
    alns._calculate_transport_distances(sol)
    d = sum(sol.transport_distance.values())
    
    # Final check
    print("\n=== Final Check ===")
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr = checker.constraint_results
    
    structural_keys = ['position_state_violations', 'time_window_violations',
                       'time_calculation_violations', 'position_conflicts',
                       'second_position_violations', 'missing_first_position',
                       'incorrect_initial_position', 'grouped_simultaneous_ops_violations']
    structural_v = sum(cr.get(k, 0) for k in structural_keys)
    
    total_v = structural_v + cr.get('import_ratio_violation', 0) + \
              cr.get('export_ratio_violation', 0) + cr.get('yard_balance_violations', 0)
    
    print(f"C21: {cr.get('position_conflicts', 0)}")
    print(f"C23: {cr.get('grouped_simultaneous_ops_violations', 0)}")
    print(f"C24 (position_state): {cr.get('position_state_violations', 0)}")
    print(f"incorrect_initial: {cr.get('incorrect_initial_position', 0)}")
    print(f"missing_first: {cr.get('missing_first_position', 0)}")
    print(f"import_ratio: {cr.get('import_ratio_violation', 0)}")
    print(f"export_ratio: {cr.get('export_ratio_violation', 0)}")
    print(f"yard_balance: {cr.get('yard_balance_violations', 0)}")
    print(f"time_calc: {cr.get('time_calculation_violations', 0)}")
    print(f"structural: {structural_v}")
    print(f"Total violations: {total_v}")
    print(f"Distance: {d:.0f}")
    print(f"Second positions: {len(sol.second_position)}")
    
    if total_v == 0:
        print("\n*** FEASIBLE SOLUTION FOUND! ***")
    
    # Run formula checker
    print("\n=== Formula Check ===")
    mn.verify_formulas(sol, data, 0, 1)


if __name__ == '__main__':
    main()
