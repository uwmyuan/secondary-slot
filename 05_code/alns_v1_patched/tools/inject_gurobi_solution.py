#!/usr/bin/env python
"""Inject Gurobi YML solution into ALNS as initial solution pickle.

Usage:
  python tools/inject_gurobi_solution.py [yml_path] [--output results/gurobi_init.pkl]
"""

import pickle
import re
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def parse_yml(yml_path):
    """Parse Gurobi YML and return dict of variable_name -> value."""
    values = {}
    current_var = None
    with open(yml_path, 'r', encoding='utf-8') as f:
        for line in f:
            line_stripped = line.rstrip()
            m = re.match(r'^    ([a-zA-Z0-9_]+\[.+\]):\s*$', line_stripped)
            if m:
                current_var = m.group(1)
                continue
            m_val = re.match(r'^\s+Value:\s*([\d.]+)', line_stripped)
            if m_val and current_var:
                val = float(m_val.group(1))
                if val > 0:
                    values[current_var] = val
                current_var = None
    return values


def parse_index(var_str):
    """Extract name and integer indices from variable string."""
    m = re.match(r'^([a-zA-Z0-9_]+)\[(.+)\]$', var_str)
    if not m:
        return None, []
    name = m.group(1)
    indices = [int(x.strip()) for x in m.group(2).split(',')]
    return name, indices


def load_data(dat_path):
    """Load data from .dat file same way ALNS does."""
    from data_loader import DataLoader
    loader = DataLoader(dat_path)
    data = loader.data
    return data


def build_first_positions(values):
    """Build first position dict from Gurobi variables."""
    positions = {}  # (type, cid) -> (yard, stack, tier)
    arrivals = {}   # (type, cid) -> arrival_time
    departures = {} # (type, cid) -> departure_time

    # ===== N1 =====
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'x1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            if 1 <= cid <= 22:
                positions[('N1', cid)] = (yi, j, k)
        elif name == 'x1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            if 1 <= cid <= 22:
                positions[('N1', cid)] = (ri + 4, j, k)
        elif name == 't1n_imp_ar' and len(idx) == 1:
            arrivals[('N1', idx[0])] = val
        elif name == 't1n_imp_le' and len(idx) == 1:
            departures[('N1', idx[0])] = val

    # ===== N2 =====
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'y1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            if 1 <= cid <= 22:
                positions[('N2', cid)] = (yi, j, k)
        elif name == 'y1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            if 1 <= cid <= 22:
                positions[('N2', cid)] = (ri + 4, j, k)
        elif name == 't1n_exp_ar' and len(idx) == 1:
            arrivals[('N2', idx[0])] = val
        elif name == 't1n_exp_le' and len(idx) == 1:
            departures[('N2', idx[0])] = val

    return positions, arrivals, departures


def build_m_positions(data):
    """Get M1/M2 first positions from .dat file initial_positions."""
    positions = {}  # (type, cid) -> (yard, stack, tier)
    
    ip = data.get('initial_positions', {})
    for (ctype, cid), pos in ip.items():
        positions[(ctype, cid)] = pos
    
    return positions


def build_second_positions(values, data):
    """Build second position dict from Gurobi period 2 variables.
    
    Key approach: match by looking at period 2 ar/let variables.
    The let_p/r variables use time-indexed format [time, yi, j, k, subpos].
    """
    seconds = {}  # (type, cid) -> (second_position, sarr, sdep)
    
    # M1 period 2 (rail): w2_ar_r, w2_let_r
    # Format: w2_ar_r[sarr, ri, j, k], w2_let_r[sdep, ri, j, k, subpos]
    m1_second_rail = []  # (sarr, ri, j, k, sdep)
    m1_arrs = {}
    m1_deps = {}
    
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'w2_ar_r' and len(idx) == 4:
            sarr, ri, j, k = idx
            key_pos = (ri, j, k)
            m1_arrs[key_pos] = sarr
        elif name == 'w2_let_r' and len(idx) == 5:
            sdep, ri, j, k, subpos = idx
            key_pos = (ri, j, k)
            m1_deps[key_pos] = sdep
    
    # Match arrivals and departures by position
    for pos, sarr in m1_arrs.items():
        if pos in m1_deps:
            ri, j, k = pos
            m1_second_rail.append((sarr, ri, j, k, m1_deps[pos]))
    
    # Map M1 second positions to containers
    # M1 second at rail: any M1 at port could get this
    # For now, assign to M1 containers in order
    m1_count = 12
    m1_second_assigned = 0
    for (sarr, ri, j, k, sdep) in sorted(m1_second_rail):
        if m1_second_assigned < m1_count:
            cid = m1_second_assigned + 1
            seconds[('M1', cid)] = ((ri + 4, j, k), sarr, sdep)
            m1_second_assigned += 1

    # M2 period 2 (port): z2_ar_p, z2_let_p
    # Format: z2_ar_p[sarr, yi, j, k], z2_let_p[sdep, yi, j, k]
    m2_second_port = []
    m2_arrs = {}
    m2_deps = {}
    
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'z2_ar_p' and len(idx) == 4:
            sarr, yi, j, k = idx
            m2_arrs[(yi, j, k)] = sarr
        elif name == 'z2_let_p' and len(idx) == 5:
            sdep, yi, j, k, subpos = idx
            m2_deps[(yi, j, k)] = sdep
    
    for pos, sarr in m2_arrs.items():
        if pos in m2_deps:
            yi, j, k = pos
            m2_second_port.append((sarr, yi, j, k, m2_deps[pos]))
    
    # Assign M2 second positions
    # M2 at rail (from .dat initial positions) can get port second (C5)
    ip = data.get('initial_positions', {})
    m2_at_rail = []
    for (ctype, cid), pos in ip.items():
        if ctype == 'M2' and pos[0] > 4:
            m2_at_rail.append(cid)
    
    for i, (sarr, yi, j, k, sdep) in enumerate(sorted(m2_second_port)):
        if i < len(m2_at_rail):
            cid = m2_at_rail[i]
            seconds[('M2', cid)] = ((yi, j, k), sarr, sdep)
    
    # N1 period 2 going (port→rail): x2_ar_p, x2_let_p
    # N1 at port can get rail second (C3)
    n1_first_port = []  # from positions dict
    # (filled from build_first_positions result)

    # N2 period 2 returning (rail→port): y2_ar_r, y2_let_r  
    # N2 at rail can get port second (C5)

    return seconds


def create_solution(positions, arrivals, departures, seconds, data):
    """Create ALNS Solution object from extracted data."""
    from solution import Solution as SolClass
    
    sol = SolClass(data)
    
    # Set container_type_map for all 68 containers
    container_type_map = {}
    for cid in range(1, 13):
        container_type_map[('M1', cid)] = {'type': 'M1', 'original_id': cid}
        container_type_map[('M2', cid)] = {'type': 'M2', 'original_id': cid}
    for cid in range(1, 23):
        container_type_map[('N1', cid)] = {'type': 'N1', 'original_id': cid}
        container_type_map[('N2', cid)] = {'type': 'N2', 'original_id': cid}
    
    # Add locked_first for M1/M2
    ip = data.get('initial_positions', {})
    for key in container_type_map:
        container_type_map[key]['locked_first'] = key in ip
    
    sol.container_type_map = container_type_map
    
    # Set first positions and times
    for key, pos in positions.items():
        sol.first_position[key] = pos
        sol.arrival_time[key] = arrivals.get(key, 0.0)
        sol.departure_time[key] = departures.get(key, 100.0)
    
    # Set second positions
    for key, (sp, sarr, sdep) in seconds.items():
        sol.second_position[key] = sp
        sol.second_arrival_time[key] = float(sarr)
        sol.second_departure_time[key] = float(sdep)
        # Adjust first dep to match second arrival
        if key in sol.departure_time:
            sol.departure_time[key] = float(sarr) - 1.0
    
    return sol


def main():
    yml_path = sys.argv[1] if len(sys.argv) > 1 else \
        os.path.join(os.path.dirname(__file__), '..', 'mod0610', 'bigD+20F=4080+20X0=4080.yml')
    dat_path = sys.argv[2] if len(sys.argv) > 2 else \
        os.path.join(os.path.dirname(__file__), '..', 'mod0610', 'example_bigger2.dat')
    output = sys.argv[3] if len(sys.argv) > 3 else \
        os.path.join(os.path.dirname(__file__), '..', 'mod0610', 'gurobi_init_sol.pkl')
    
    print(f"Parsing {yml_path}...")
    values = parse_yml(yml_path)
    print(f"Loaded {len(values)} non-zero variables")
    
    print(f"Loading data from {dat_path}...")
    data = load_data(dat_path)
    
    print("Building first positions...")
    positions, arrivals, departures = build_first_positions(values)
    m_positions = build_m_positions(data)
    positions.update(m_positions)
    
    # Add M-type times
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 't1m_imp_le' and len(idx) == 1:
            arrivals[('M1', idx[0])] = 0.0
            departures[('M1', idx[0])] = val
        elif name == 't1m_exp_le' and len(idx) == 1:
            arrivals[('M2', idx[0])] = 0.0
            departures[('M2', idx[0])] = val
    
    print(f"Total first positions: {len(positions)}")
    print(f"  N1: {sum(1 for k in positions if k[0]=='N1')}")
    print(f"  N2: {sum(1 for k in positions if k[0]=='N2')}")
    print(f"  M1: {sum(1 for k in positions if k[0]=='M1')}")
    print(f"  M2: {sum(1 for k in positions if k[0]=='M2')}")
    
    print("Building second positions...")
    seconds = build_second_positions(values, data)
    print(f"Second positions: {len(seconds)}")
    for key in sorted(seconds):
        sp, sarr, sdep = seconds[key]
        print(f"  {key}: second={sp}, sarr={sarr}, sdep={sdep}")
    
    print("Creating solution...")
    sol = create_solution(positions, arrivals, departures, seconds, data)
    
    print(f"Saving to {output}...")
    with open(output, 'wb') as f:
        pickle.dump(sol, f)
    
    print(f"\nDone! Solution saved to {output}")
    print(f"Total containers: {len(sol.first_position)}")
    print(f"With second: {len(sol.second_position)}")


if __name__ == '__main__':
    main()
