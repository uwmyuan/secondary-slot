#!/usr/bin/env python
"""Create a seeded initial solution using only N1/N2 positions from Gurobi.
M-type containers use .dat initial positions with formula times.
Then run the full ALNS pipeline from this seed.
"""

import sys, os, re, pickle, argparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_loader import DataLoader
from constraints import ConstraintChecker
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS


def parse_yml(yml_path):
    values = {}
    current_var = None
    with open(yml_path, 'r', encoding='utf-8') as f:
        for line in f:
            ls = line.rstrip()
            m = re.match(r'^    ([a-zA-Z0-9_]+\[.+\]):\s*$', ls)
            if m:
                current_var = m.group(1)
                continue
            m_val = re.match(r'^\s+Value:\s*([\d.]+)', ls)
            if m_val and current_var:
                val = float(m_val.group(1))
                if val > 0:
                    values[current_var] = val
                current_var = None
    return values


def parse_idx(var_str):
    m = re.match(r'^([a-zA-Z0-9_]+)\[(.+)\]$', var_str)
    if not m:
        return None, []
    return m.group(1), [int(x.strip()) for x in m.group(2).split(',')]


def build_seed(yml_path, dat_path):
    """Build seed solution: N1/N2 from Gurobi, M1/M2 from .dat"""
    values = parse_yml(yml_path)
    print(f"Parsed {len(values)} Gurobi variables")
    
    loader = DataLoader(dat_path)
    data = loader.data
    
    # Build N1 positions from Gurobi
    n1_positions = {}  # cid -> (yard, j, k)
    for key in values:
        name, idx = parse_idx(key)
        if name == 'x1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            n1_positions[cid] = (yi, j, k)
        elif name == 'x1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            n1_positions[cid] = (ri + 4, j, k)
    
    # Build N2 positions from Gurobi
    n2_positions = {}  # cid -> (yard, j, k)
    for key in values:
        name, idx = parse_idx(key)
        if name == 'y1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            n2_positions[cid] = (yi, j, k)
        elif name == 'y1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            n2_positions[cid] = (ri + 4, j, k)
    
    print(f"N1 positions: {len(n1_positions)}")
    print(f"N2 positions: {len(n2_positions)}")
    
    # Build ALNS-compatible solution
    from solution import Solution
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
    
    # N1 first positions + times
    Aimp = data.get('Aimp', {})
    Limp_n = data.get('Limp_n', {})
    for cid in range(1, 23):
        key = ('N1', cid)
        pos = n1_positions.get(cid)
        if pos:
            sol.first_position[key] = pos
            base_a = float(Aimp.get(cid, 0))
            L = float(Limp_n.get(cid, 100))
            sol.arrival_time[key] = float(int(base_a) + 1)
            sol.departure_time[key] = float(int(L) - 2)
        else:
            print(f"WARNING: N1[{cid}] has no Gurobi position!")
    
    # N2 first positions + times
    Aexp = data.get('Aexp', {})
    Lexp_n = data.get('Lexp_n', {})
    for cid in range(1, 23):
        key = ('N2', cid)
        pos = n2_positions.get(cid)
        if pos:
            sol.first_position[key] = pos
            base_a = float(Aexp.get(cid, 0))
            L = float(Lexp_n.get(cid, 100))
            sol.arrival_time[key] = float(int(base_a) + 1)
            sol.departure_time[key] = float(int(L) - 2)
    
    # M1 from initial_positions
    Limp_m = data.get('Limp_m', {})
    for cid in range(1, 13):
        key = ('M1', cid)
        pos = ip.get(key)
        if pos:
            sol.first_position[key] = pos
            sol.arrival_time[key] = 0.0
            L = float(Limp_m.get(cid, 100))
            sol.departure_time[key] = float(int(L) - 2)
    
    # M2 from initial_positions
    Lexp_m = data.get('Lexp_m', {})
    for cid in range(1, 13):
        key = ('M2', cid)
        pos = ip.get(key)
        if pos:
            sol.first_position[key] = pos
            sol.arrival_time[key] = 0.0
            L = float(Lexp_m.get(cid, 100))
            sol.departure_time[key] = float(int(L) - 2)
    
    print(f"Total containers: {len(sol.first_position)}")
    
    return sol, data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--yml', default='mod0610/bigD+20F=4080+20X0=4080.yml')
    parser.add_argument('--data', default='mod0610/example_bigger2.dat')
    parser.add_argument('--output', default='mod0610/gurobi_seed_sol.pkl')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    
    sol, data = build_seed(args.yml, args.data)
    
    if args.verify:
        print("\n=== Verifying seed solution ===")
        checker = ConstraintChecker(data)
        checker.check_all_constraints(sol)
        cr = checker.constraint_results
        for k, v in sorted(cr.items()):
            if v:
                print(f"  {k}: {v}")
    
    with open(args.output, 'wb') as f:
        pickle.dump(sol, f)
    print(f"\nSeed solution saved to {args.output}")


if __name__ == '__main__':
    main()
