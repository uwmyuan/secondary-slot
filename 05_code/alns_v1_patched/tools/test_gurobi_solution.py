#!/usr/bin/env python
"""Load Gurobi solution pickle and verify with ALNS constraint checker."""

import pickle
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    pkl_path = sys.argv[1] if len(sys.argv) > 1 else 'mod0610/gurobi_init_sol.pkl'
    dat_path = sys.argv[2] if len(sys.argv) > 2 else 'mod0610/example_bigger2.dat'
    
    from data_loader import DataLoader
    from constraints import ConstraintChecker
    from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
    
    # Load data
    print(f"Loading data from {dat_path}...")
    loader = DataLoader(dat_path)
    data = loader.data
    
    # Load solution
    print(f"Loading solution from {pkl_path}...")
    with open(pkl_path, 'rb') as f:
        sol = pickle.load(f)
    
    print(f"Solution: {len(sol.first_position)} containers, {len(sol.second_position)} with second positions")
    
    # Run full constraint check
    print("\n=== Running constraint checker ===")
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    
    # Report results
    cr = checker.constraint_results
    print(f"\n=== Results ===")
    print(f"C21 (position conflicts): {cr.get('position_conflicts', 'N/A')}")
    print(f"C21 (position_state): {cr.get('position_state_violations', 0)}")
    print(f"C23 (simultaneous ops): {cr.get('simultaneous_ops_violations', 'N/A')}")
    print(f"C23 (grouped_stack): {cr.get('grouped_simultaneous_ops_violations', 0)}")
    print(f"C24 (stacking): summing position_state...")
    print(f"")
    print(f"incorrect_initial_position: {cr.get('incorrect_initial_position', 0)}")
    print(f"missing_first_position: {cr.get('missing_first_position', 0)}")
    print(f"import_ratio_violation: {cr.get('import_ratio_violation', 0)}")
    print(f"export_ratio_violation: {cr.get('export_ratio_violation', 0)}")
    print(f"yard_balance_violations: {cr.get('yard_balance_violations', 0)}")
    print(f"time_calculation_violations: {cr.get('time_calculation_violations', 0)}")
    print(f"time_window_violations: {cr.get('time_window_violations', 0)}")
    
    # Structural violations
    structural_keys = ['position_state_violations', 'time_window_violations',
                       'time_calculation_violations', 'position_conflicts',
                       'second_position_violations', 'missing_first_position',
                       'incorrect_initial_position', 'port_capacity_violations',
                       'rail_capacity_violations', 'grouped_simultaneous_ops_violations',
                       'import_second_position_violations', 'export_second_position_violations']
    structural_v = sum(cr.get(k, 0) for k in structural_keys)
    
    # Total
    total_v = (structural_v + 
               cr.get('import_ratio_violation', 0) +
               cr.get('export_ratio_violation', 0) +
               cr.get('yard_balance_violations', 0))
    
    print(f"\n结构性违反: {structural_v}")
    print(f"总违反: {total_v}")
    
    # Calculate transport distances
    alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0)
    alns._calculate_transport_distances(sol)
    d = sum(sol.transport_distance.values())
    print(f"总距离 D: {d}")
    
    if total_v == 0:
        print("\n✅ 可行解!")
    else:
        print(f"\n❌ {total_v} 违反")
    
    # Show violation details
    for key in checker.violation_details:
        details = checker.violation_details[key]
        if details:
            print(f"\n[{key}]:")
            for d in details[:10]:
                print(f"  {d}")


if __name__ == '__main__':
    main()
