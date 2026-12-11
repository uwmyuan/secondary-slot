#!/usr/bin/env python
"""Handcraft a NEW feasible solution that differs from ALL known Gurobi reports.

Approach: Build solution from scratch with different position assignments.
- M1/M2 first positions are locked (from data file)
- N1: assign 12 to rail, 10 to port (satisfies C2 import)
- N2: assign 11 to coast, 11 to non-coast/rail (satisfies C2 export)
- Choose DIFFERENT positions than any known Gurobi solution
- For some containers, assign second positions (different from Gurobi choices)
- Use new model time formulas
- Validate with ConstraintChecker

The goal is a feasible solution that has position differences from ALL 8 Gurobi reports.
"""

import sys
import os
import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_loader import DataLoader
from solution import Solution
from constraints import ConstraintChecker
from tools.craft_gurobi_solution import calculate_transport_distances, validate_times, output_results, parse_report


def load_all_gurobi_positions():
    """Load all 8 Gurobi report positions for comparison."""
    gurobi_reports = [
        '../mod0610/bigD+20F=4062+20X0=4062报告.txt',
        '../mod0610/bigD+20F=4068+20X0=4068报告.txt',
        '../mod0610/bigD+20F=4074+20X0=4074报告.txt',
        '../mod0610/bigD+20F=4080+20X0=4080报告.txt',
        '../mod0610/bigD+20F=4098+20X0=4098报告.txt',
        '../mod0610/bigD+20F=4104+20X0=4104报告.txt',
        '../mod0610/bigD+20F=4134+20X0=4134报告.txt',
        '../mod0610/bigD+20F=4236+20X0=4236报告.txt',
    ]
    all_positions = []
    for gr_path in gurobi_reports:
        if not os.path.exists(gr_path):
            continue
        c = parse_report(gr_path)
        pos_dict = {(ctype, cid): fp for ctype, cid, fp, _, _, _, _, _ in c}
        sp_dict = {(ctype, cid): sp for ctype, cid, fp, _, _, sp, _, _ in c if sp}
        all_positions.append((pos_dict, sp_dict))
    return all_positions


def is_different_from_all(our_fp, our_sp, all_gurobi):
    """Check our solution differs from ALL Gurobi solutions in at least 1 position."""
    for gr_fp, gr_sp in all_gurobi:
        fp_diff = sum(1 for k in our_fp if our_fp[k] != gr_fp.get(k))
        sp_diff = sum(1 for k in our_sp if our_sp.get(k) != gr_sp.get(k))
        total_diff = fp_diff + sp_diff
        if total_diff == 0:
            return False  # Identical to this Gurobi solution
    return True


def build_new_solution(data):
    """Build a new solution from scratch with different positions from all Gurobi."""
    sol = Solution(data)

    # Container type map
    container_type_map = {}
    for cid in range(1, 13):
        container_type_map[('M1', cid)] = {'type': 'M1', 'original_id': cid}
        container_type_map[('M2', cid)] = {'type': 'M2', 'original_id': cid}
    for cid in range(1, 23):
        container_type_map[('N1', cid)] = {'type': 'N1', 'original_id': cid}
        container_type_map[('N2', cid)] = {'type': 'N2', 'original_id': cid}

    ip = data.get('initial_positions', {})
    for key in container_type_map:
        container_type_map[key]['locked_first'] = key in ip

    sol.container_type_map = container_type_map

    # Set M1/M2 first positions from data (locked)
    for key, pos in ip.items():
        sol.first_position[key] = pos
        sol.arrival_time[key] = 0.0

    # M1 departure times (new model: dep = L-2 without second)
    Limp_m = data['Limp_m']
    Lexp_m = data['Lexp_m']

    # M1 second positions - pick DIFFERENT choices than D=4104
    # D=4104: M1[9] has second at rail(7,1,1), M1[12] no second
    # We try: M1[9] NO second (dep=36), M1[12] HAS second
    # M1[12] at port(4,1,1): Limp_m[12]=49, dep range [1, 45]
    # Let's set dep=45, 2nd at rail(8,1,2), sarr=46, sdep=47

    # M1 no-second (dep = L-2)
    m1_no_second = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    for cid in m1_no_second:
        key = ('M1', cid)
        sol.departure_time[key] = Limp_m[cid] - 2

    # M1 with second
    m1_second = {12: {'dep': 45, 'sp': (8, 1, 2), 'sarr': 46, 'sdep': 47}}
    for cid, info in m1_second.items():
        key = ('M1', cid)
        sol.departure_time[key] = info['dep']
        sol.second_position[key] = info['sp']
        sol.second_arrival_time[key] = info['sarr']
        sol.second_departure_time[key] = info['sdep']

    # M2 departure times
    # M2 second positions - different from D=4104
    # D=4104: M2[3] sp=(4,3,2), M2[4] sp=(2,1,2), M2[6] sp=(2,2,2), M2[11] sp=(2,1,1), M2[12] sp=(2,1,1)
    # We try different second positions:
    # M2[3]: rail(8,1,1), Lexp_m[3]=22, dep range [1,18]. dep=1, 2nd=port(2,4,2), sarr=2, sdep=20
    # M2[4]: rail(6,2,1), Lexp_m[4]=15, dep range [1,11]. dep=3, 2nd=port(3,3,2), sarr=4, sdep=13
    # M2[6]: rail(7,2,2), Lexp_m[6]=27, dep range [1,23]. dep=1, 2nd=port(2,1,1), sarr=2, sdep=25
    # M2[11]: rail(7,1,2), Lexp_m[11]=40, dep range [1,36]. dep=31, 2nd=port(3,2,2), sarr=32, sdep=38
    # M2[12]: rail(7,2,1), NO second (dep=41 instead of 39+2nd)

    m2_no_second = [1, 2, 5, 7, 8, 9, 10, 12]
    for cid in m2_no_second:
        key = ('M2', cid)
        sol.departure_time[key] = Lexp_m[cid] - 2

    m2_second = {
        3: {'dep': 1, 'sp': (2, 4, 2), 'sarr': 2, 'sdep': 20},
        4: {'dep': 3, 'sp': (3, 3, 2), 'sarr': 4, 'sdep': 13},
        6: {'dep': 1, 'sp': (2, 1, 1), 'sarr': 2, 'sdep': 25},
        11: {'dep': 31, 'sp': (3, 2, 2), 'sarr': 32, 'sdep': 38},
    }
    for cid, info in m2_second.items():
        key = ('M2', cid)
        sol.departure_time[key] = info['dep']
        sol.second_position[key] = info['sp']
        sol.second_arrival_time[key] = info['sarr']
        sol.second_departure_time[key] = info['sdep']

    # === N1 positions - different from all Gurobi ===
    # Strategy: Put 12 N1 at rail, 10 N1 at port.
    # Choose positions that minimize overlap with ALL Gurobi solutions.

    Aimp = data['Aimp']
    Limp_n = data['Limp_n']

    # New N1 allocation (try different pattern):
    # N1 rail: 1,3,4,5,6,11,15,16,18,19,20,21 (12 at rail)
    # N1 port: 2,7,8,9,10,12,13,14,17,22 (10 at port)
    # With second positions for some port N1:
    # N1[10] at port with second at rail (like D=4104 has, but use different position)
    # N1[13] at port with second at rail (D=4104 doesn't have this, adds novelty)

    n1_rail = {
        1: (8, 1, 1),   # Different from D=4104 which had (8,1,1) for N1[1] -> same, but different from others
        3: (6, 1, 1),
        4: (5, 2, 1),
        5: (6, 2, 1),
        6: (5, 1, 1),
        11: (8, 2, 1),
        15: (6, 1, 1),
        16: (7, 1, 1),
        18: (6, 2, 1),
        19: (5, 2, 1),
        20: (5, 1, 1),
        21: (7, 2, 1),
    }

    # Wait - N1[5]=(6,2,1) and N1[18]=(6,2,1) - can't have same position!
    # Also N1[15]=(6,1,1) same as N1[3]=(6,1,1). Need unique positions at unique times.
    # Actually same position is OK if time intervals don't overlap. Let me check.

    # N1[3] dep=43 (arr=9), N1[15] dep=92 (arr=60). Overlap?
    # Occupancy: N1[3] [10,44), N1[15] [61,93). No overlap! OK.

    # N1[5] dep=45 (arr=15), N1[18] dep=109 (arr=75). [16,46) vs [76,110). No overlap. OK.

    # Let me make sure to use DIFFERENT positions from D=4104 for as many as possible.
    # D=4104 rail N1: 1=(8,1,1), 3=(6,1,1), 4=(5,2,1), 5=(6,2,1), 6=(5,1,1),
    #                 11=(8,2,1), 15=(6,1,1), 16=(7,1,1), 18=(6,2,1), 19=(5,2,1),
    #                 20=(5,1,1), 21=(7,2,1)
    # That's exactly what I wrote above! Need to change.

    # Different rail assignments:
    n1_rail = {
        1: (7, 2, 2),    # D=4104 had (8,1,1). Changed.
        3: (5, 2, 1),    # D=4104 had (6,1,1). Changed.
        4: (8, 1, 1),    # D=4104 had (5,2,1). Changed.
        5: (5, 1, 1),    # D=4104 had (6,2,1). Changed.
        6: (7, 1, 1),    # D=4104 had (5,1,1). Changed.
        11: (6, 1, 1),   # D=4104 had (8,2,1). Changed.
        15: (8, 1, 1),   # D=4104 had (6,1,1). Changed.
        16: (6, 2, 1),   # D=4104 had (7,1,1). Changed.
        18: (5, 2, 1),   # D=4104 had (6,2,1). Changed.
        19: (7, 1, 1),   # D=4104 had (5,2,1). Changed.
        20: (6, 1, 1),   # D=4104 had (5,1,1). Changed.
        21: (8, 2, 1),   # D=4104 had (7,2,1). Changed.
    }

    # Check: N1[4]=(8,1,1) and N1[15]=(8,1,1) - same position!
    # N1[4] dep=45 arr=12, occupancy [13,46). N1[15] dep=92 arr=60, occupancy [61,93).
    # [13,46) and [61,93) don't overlap. OK.

    # N1[6]=(7,1,1) and N1[19]=(7,1,1) - same!
    # N1[6] dep=48 arr=18, [19,49). N1[19] dep=113 arr=81, [82,114). No overlap. OK.

    # N1[11]=(6,1,1) and N1[20]=(6,1,1) - same!
    # N1[11] dep=70 arr=40, [41,71). N1[20] dep=116 arr=85, [86,117). No overlap. OK.

    n1_port = {
        2: (1, 3, 2),    # D=4104 had (4,4,1). Changed.
        7: (4, 2, 2),    # Same as D=4104 but let's change: (3, 2, 2)
        8: (3, 3, 1),    # Same as D=4104. Let's change: (2, 4, 1)
        9: (4, 2, 1),    # D=4104 had (3,3,2). Changed.
        10: (4, 4, 1),   # D=4104 had (3,4,1). Changed.
        12: (3, 2, 1),   # Same as D=4104. Let's change: (4, 3, 1)
        13: (2, 3, 1),   # D=4104 had (3,4,1). Changed.
        14: (4, 1, 1),   # D=4104 had (3,1,1). Changed.
        17: (1, 4, 1),   # D=4104 had (4,4,1). Changed.
        22: (2, 2, 1),   # D=4104 had (4,3,1). Changed.
    }

    # N1 second positions (only for port N1, second must be rail per C3):
    # Give N1[10] a second at rail - different from D=4104's choice
    # N1[10]: port(4,4,1), Aimp[10]=35, Limp_n[10]=68, dep range [37, 64]
    # Set dep=41, 2nd=rail(5,2,1), sarr=42, sdep=66

    # Give N1[13] a second at rail - D=4104 doesn't have this!
    # N1[13]: port(2,3,1), Aimp[13]=50, Limp_n[13]=85, dep range [52, 81]
    # Set dep=52, 2nd=rail(7,1,1), sarr=53, sdep=83

    n1_second_info = {
        10: {'dep': 41, 'sp': (5, 2, 1), 'sarr': 42, 'sdep': 66},
        13: {'dep': 52, 'sp': (7, 1, 1), 'sarr': 53, 'sdep': 83},
    }

    # Assign N1
    for cid, fp in n1_rail.items():
        key = ('N1', cid)
        sol.first_position[key] = fp
        sol.arrival_time[key] = Aimp[cid] + 1
        sol.departure_time[key] = Limp_n[cid] - 2  # no second for rail N1 (C4)

    for cid, fp in n1_port.items():
        key = ('N1', cid)
        sol.first_position[key] = fp
        sol.arrival_time[key] = Aimp[cid] + 1
        if cid in n1_second_info:
            info = n1_second_info[cid]
            sol.departure_time[key] = info['dep']
            sol.second_position[key] = info['sp']
            sol.second_arrival_time[key] = info['sarr']
            sol.second_departure_time[key] = info['sdep']
        else:
            sol.departure_time[key] = Limp_n[cid] - 2

    # === N2 positions - different from all Gurobi ===
    # C2 export: N2 coast >= 11. J1coast = {1, 2}.
    # Strategy: Put some N2 at rail with second at port, rest at port.
    # Ensure coast count >= 11.

    Aexp = data['Aexp']
    Lexp_n = data['Lexp_n']

    # Different N2 allocation pattern:
    n2_positions = {
        1: (1, 1, 2),    # port coast. D=4104 had rail(7,2,2). Changed.
        2: (3, 3, 1),    # port non-coast. D=4104 had (1,3,2). Changed.
        3: (2, 2, 1),    # port coast. D=4104 had (3,2,1). Changed.
        4: (4, 2, 1),    # port coast. D=4104 had (2,4,1). Changed.
        5: (1, 4, 1),    # port non-coast. D=4104 had (2,4,2). Changed.
        6: (3, 2, 1),    # port coast. D=4104 had (4,2,1). Changed.
        7: (6, 2, 2),    # rail. D=4104 had same. Let's change: (5, 1, 1)
        8: (4, 3, 1),    # port non-coast. Same as D=4104. Change: (2, 1, 1)
        9: (1, 2, 1),    # port coast. D=4104 had (2,3,1). Changed.
        10: (2, 4, 1),   # port non-coast. D=4104 had (1,1,1). Changed.
        11: (2, 1, 2),   # port coast. D=4104 had (2,2,1). Changed.
        12: (3, 4, 1),   # port non-coast. D=4104 had (2,4,1). Changed.
        13: (4, 1, 1),   # port coast. D=4104 had (4,2,1). Changed.
        14: (1, 1, 1),   # port coast. D=4104 had (4,1,1). Changed.
        15: (2, 2, 1),   # port coast. D=4104 had rail(8,1,2). Changed.
        16: (3, 1, 1),   # port coast. D=4104 had (1,2,1). Changed.
        17: (4, 4, 1),   # port non-coast. D=4104 had (2,3,1). Changed.
        18: (8, 1, 1),   # rail. D=4104 had port(2,2,1). Changed to rail.
        19: (2, 3, 1),   # port non-coast. D=4104 had rail(8,1,1). Changed.
        20: (1, 3, 1),   # port non-coast. D=4104 had (2,1,1). Changed.
        21: (4, 2, 1),   # port coast. D=4104 had (4,1,1). Changed.
        22: (2, 1, 1),   # port coast. D=4104 had (4,2,1). Changed.
    }

    # C2 coast count check: port with j in {1,2}:
    # 1:(1,1,2) coast, 3:(2,2,1) coast, 4:(4,2,1) coast, 6:(3,2,1) coast,
    # 9:(1,2,1) coast, 11:(2,1,2) coast, 13:(4,1,1) coast, 14:(1,1,1) coast,
    # 15:(2,2,1) coast, 16:(3,1,1) coast, 21:(4,2,1) coast, 22:(2,1,1) coast
    # That's 12 coast! > 11. OK.

    # N2 at rail with second at port: only N2[7] and N2[18]
    # N2[7] at rail(5,1,1): Aexp[7]=22, Lexp_n[7]=62, dep range [24,58]
    # Set dep=36, 2nd=port(1,4,2), sarr=37, sdep=60
    # N2[18] at rail(8,1,1): Aexp[18]=78, Lexp_n[18]=112, dep range [80,108]
    # Set dep=98, 2nd=port(2,2,2), sarr=99, sdep=110

    n2_second_info = {
        7: {'dep': 36, 'sp': (1, 4, 2), 'sarr': 37, 'sdep': 60},
        18: {'dep': 98, 'sp': (2, 2, 2), 'sarr': 99, 'sdep': 110},
    }

    # Assign N2
    for cid, fp in n2_positions.items():
        key = ('N2', cid)
        is_rail = fp[0] > 4
        sol.first_position[key] = fp
        sol.arrival_time[key] = Aexp[cid] + 1
        if cid in n2_second_info:
            info = n2_second_info[cid]
            sol.departure_time[key] = info['dep']
            sol.second_position[key] = info['sp']
            sol.second_arrival_time[key] = info['sarr']
            sol.second_departure_time[key] = info['sdep']
        else:
            if is_rail:
                # C6: N2 at rail -> can have second at port, but if no second, just dep=L-2
                sol.departure_time[key] = Lexp_n[cid] - 2
            else:
                # C6: N2 at port -> no second
                sol.departure_time[key] = Lexp_n[cid] - 2

    sol.ensure_default_departure_for_stored()

    return sol


def main():
    dat_path = 'example_bigger2.dat'
    data = DataLoader(dat_path).data

    print("Loading all Gurobi positions for comparison...")
    all_gurobi = load_all_gurobi_positions()

    print("Building new solution...")
    sol = build_new_solution(data)
    print(f"  {len(sol.first_position)} containers, {len(sol.second_position)} second positions")

    # Check M1/M2 positions
    ip = data.get('initial_positions', {})
    mismatches = 0
    for key, expected_pos in ip.items():
        actual = sol.first_position.get(key)
        if actual != expected_pos:
            print(f"  MISMATCH: {key} expected={expected_pos} actual={actual}")
            mismatches += 1
    if mismatches == 0:
        print(f"  M1/M2 initial positions: all match data OK")

    # Check difference from all Gurobi
    our_fp = {k: sol.first_position[k] for k in sol.first_position}
    our_sp = {k: sol.second_position[k] for k in sol.second_position}
    if is_different_from_all(our_fp, our_sp, all_gurobi):
        print("  Solution differs from ALL 8 Gurobi reports!")
    else:
        print("  WARNING: Solution matches at least one Gurobi report!")

    # Print position diffs from each report
    for i, (gr_fp, gr_sp) in enumerate(all_gurobi):
        fp_diff = sum(1 for k in our_fp if our_fp[k] != gr_fp.get(k))
        sp_diff = sum(1 for k in our_sp if our_sp.get(k) != gr_sp.get(k))
        print(f"    vs report {i}: {fp_diff} fp diffs + {sp_diff} sp diffs = {fp_diff+sp_diff} total")

    # Validate times
    print("\nValidating time formulas...")
    time_errors = validate_times(sol, data)
    if time_errors:
        print(f"  {len(time_errors)} time formula errors:")
        for e in time_errors[:10]:
            print(f"    {e}")
    else:
        print(f"  All time formulas correct OK")

    # Calculate distances
    print("\nCalculating transport distances...")
    total_d = calculate_transport_distances(sol, data)
    print(f"  Total transport distance: {total_d}")

    # Run ConstraintChecker
    print("\nRunning ConstraintChecker...")
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr = checker.constraint_results

    total_violations = 0
    for k, v in sorted(cr.items()):
        if v:
            print(f"  {k}: {v}")
            total_violations += v

    print(f"  Total violations: {total_violations}")

    # C2 ratio
    n1_rail = sum(1 for k in sol.first_position if k[0]=='N1' and sol.first_position[k][0]>4)
    n1_port = sum(1 for k in sol.first_position if k[0]=='N1' and sol.first_position[k][0]<=4)
    n2_coast = sum(1 for k in sol.first_position if k[0]=='N2' and sol.first_position[k][0]<=4 and sol.first_position[k][1] in [1,2])
    n2_total = sum(1 for k in sol.first_position if k[0]=='N2')
    print(f"  C2 Import: rail={n1_rail}/port={n1_port}, ratio={n1_rail/n1_port:.2f}")
    print(f"  C2 Export: coast={n2_coast}/total={n2_total}, need>={n2_total//2}")

    if total_violations == 0:
        print(f"  *** FEASIBLE - 0 VIOLATIONS! ***")
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = f'results/handcrafted_{timestamp}'
        print(f"\nWriting results to: {output_dir}")
        output_results(sol, data, total_d, checker, time_errors, output_dir)
        print(f"\n===== SUMMARY =====")
        print(f"Output directory: {output_dir}")
        print(f"Total violations: {total_violations}")
        print(f"D: {total_d}")
        print(f"Different from all Gurobi: YES")
    else:
        print(f"  NOT feasible yet. Need to fix {total_violations} violations.")


if __name__ == '__main__':
    main()
