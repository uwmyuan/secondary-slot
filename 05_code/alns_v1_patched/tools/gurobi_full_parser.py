#!/usr/bin/env python
"""Complete Gurobi YML parser — extracts ALL positions + second positions.

Key insight: Gurobi uses periods. Period 1 = first position. Period 2 = second position.
For M-type: Period 1 `let` gives first position, Period 2 `ar/let` gives second.
For N-type: Period 1 `ar` gives first position, `art/let` from period 1 (with times) gives second.
"""

import re, sys, os, pickle
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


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
                if val > 0 and abs(val) > 0.5:
                    values[current_var] = int(val)
                current_var = None
    return values


def parse_idx(var_str):
    m = re.match(r'^([a-zA-Z0-9_]+)\[(.+)\]$', var_str)
    if not m: return None, []
    return m.group(1), [int(x.strip()) for x in m.group(2).split(',')]


def main():
    yml_path = sys.argv[1] if len(sys.argv) > 1 else 'mod0610/bigD+20F=4080+20X0=4080.yml'
    dat_path = sys.argv[2] if len(sys.argv) > 2 else 'mod0610/example_bigger2.dat'
    out_path = sys.argv[3] if len(sys.argv) > 3 else 'mod0610/gurobi_full_sol.pkl'
    
    from data_loader import DataLoader
    from solution import Solution
    
    values = parse_yml(yml_path)
    print(f"Parsed {len(values)} non-zero variables")
    
    loader = DataLoader(dat_path)
    data = loader.data
    
    sol = Solution(data)
    
    # ===== BUILD CONTAINER TYPE MAP =====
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
    
    # ===== N1 FIRST POSITIONS =====
    n1_first = {}  # cid -> (yard, j, k)
    for key in values:
        name, idx = parse_idx(key)
        if name == 'x1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            n1_first[cid] = (yi, j, k)
        elif name == 'x1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            n1_first[cid] = (ri + 4, j, k)
    
    # ===== N2 FIRST POSITIONS =====
    n2_first = {}
    for key in values:
        name, idx = parse_idx(key)
        if name == 'y1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            n2_first[cid] = (yi, j, k)
        elif name == 'y1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            n2_first[cid] = (ri + 4, j, k)
    
    # ===== M1 FIRST POSITIONS (from .dat) =====
    m1_positions = {}
    for (ctype, cid), pos in ip.items():
        if ctype == 'M1':
            m1_positions[cid] = pos
    
    # ===== M2 FIRST POSITIONS (from .dat) =====
    m2_positions = {}
    for (ctype, cid), pos in ip.items():
        if ctype == 'M2':
            m2_positions[cid] = pos
    
    # ===== TIMES =====
    n1_arr = {}
    n1_dep = {}
    n2_arr = {}
    n2_dep = {}
    m1_dep = {}
    m2_dep = {}
    
    for key in values:
        name, idx = parse_idx(key)
        if name == 't1n_imp_ar' and len(idx) == 1:
            n1_arr[idx[0]] = values[key]
        elif name == 't1n_imp_le' and len(idx) == 1:
            n1_dep[idx[0]] = values[key]
        elif name == 't1n_exp_ar' and len(idx) == 1:
            n2_arr[idx[0]] = values[key]
        elif name == 't1n_exp_le' and len(idx) == 1:
            n2_dep[idx[0]] = values[key]
        elif name == 't1m_imp_le' and len(idx) == 1:
            m1_dep[idx[0]] = values[key]
        elif name == 't1m_exp_le' and len(idx) == 1:
            m2_dep[idx[0]] = values[key]
    
    # ===== ASSIGN FIRST POSITIONS + TIMES =====
    # N1
    for cid in range(1, 23):
        pos = n1_first.get(cid)
        if pos:
            sol.first_position[('N1', cid)] = pos
            sol.arrival_time[('N1', cid)] = float(n1_arr.get(cid, 0))
            sol.departure_time[('N1', cid)] = float(n1_dep.get(cid, 100))
    
    # N2
    for cid in range(1, 23):
        pos = n2_first.get(cid)
        if pos:
            sol.first_position[('N2', cid)] = pos
            sol.arrival_time[('N2', cid)] = float(n2_arr.get(cid, 0))
            sol.departure_time[('N2', cid)] = float(n2_dep.get(cid, 100))
    
    # M1
    for cid in range(1, 13):
        if cid in m1_positions:
            sol.first_position[('M1', cid)] = m1_positions[cid]
        sol.arrival_time[('M1', cid)] = 0.0
        sol.departure_time[('M1', cid)] = float(m1_dep.get(cid, 100))
    
    # M2
    for cid in range(1, 13):
        if cid in m2_positions:
            sol.first_position[('M2', cid)] = m2_positions[cid]
        sol.arrival_time[('M2', cid)] = 0.0
        sol.departure_time[('M2', cid)] = float(m2_dep.get(cid, 100))
    
    # ===== SECOND POSITIONS =====
    #
    # N1 period 1 art/let: x1_art_r[cid, ri, j, k, pos] (rail second)
    #   x1_let_r[cid, ri, j, k, pos] (leave from rail second)
    #   
    # The art/let indices: [sequence_id, yi/ri, j, k, subpos]
    # We match by (j,k) position and assign to the container that needs it.
    
    # N2 period 1 art/let: y1_art_p[cid, yi, j, k, pos] (port second for N2 at rail)
    # M1 period 2: w2_ar_r[time, ri, j, k], w2_let_r[time, ri, j, k, pos]
    # M2 period 2: z2_ar_p[time, yi, j, k], z2_let_p[time, yi, j, k, pos]
    
    # For N1: N1 at port -> rail second (C3)
    # x1_art_r gives N1 second at rail
    n1_second_rails = []  # (sarr, ri, j, k, sdep)
    n1_rail_arrivals = {}
    n1_rail_deps = {}
    
    for key in values:
        name, idx = parse_idx(key)
        if name == 'x1_art_r' and len(idx) >= 4:
            sarr, ri, j, k = idx[:4]
            n1_rail_arrivals[(ri, j, k)] = sarr
        elif name == 'x1_let_r' and len(idx) >= 4:
            sdep, ri, j, k = idx[:4]
            n1_rail_deps[(ri, j, k)] = sdep
    
    for pos, sarr in n1_rail_arrivals.items():
        if pos in n1_rail_deps:
            ri, j, k = pos
            sdep = n1_rail_deps[pos]
            n1_second_rails.append((sarr, ri, j, k, sdep))
    
    # Assign N1 rail seconds to N1 at port (in order of cid)
    n1_port_cids = [cid for cid in range(1, 23) if n1_first.get(cid, (0,))[0] <= 4]
    for i, (sarr, ri, j, k, sdep) in enumerate(sorted(n1_second_rails)):
        if i < len(n1_port_cids):
            cid = n1_port_cids[i]
            sol.second_position[('N1', cid)] = (ri + 4, j, k)
            sol.second_arrival_time[('N1', cid)] = float(sarr)
            sol.second_departure_time[('N1', cid)] = float(sdep)
            # Adjust first dep to match second arrival
            if ('N1', cid) in sol.departure_time:
                sol.departure_time[('N1', cid)] = float(sarr) - 1.0
    
    # N2: N2 at rail -> port second (C5)
    n2_second_ports = []
    n2_port_arrivals = {}
    n2_port_deps = {}
    
    for key in values:
        name, idx = parse_idx(key)
        if name == 'y1_art_p' and len(idx) >= 4:
            sarr, yi, j, k = idx[:4]
            n2_port_arrivals[(yi, j, k)] = sarr
        elif name == 'y1_let_p' and len(idx) >= 4:
            sdep, yi, j, k = idx[:4]
            n2_port_deps[(yi, j, k)] = sdep
    
    for pos, sarr in n2_port_arrivals.items():
        if pos in n2_port_deps:
            yi, j, k = pos
            sdep = n2_port_deps[pos]
            n2_second_ports.append((sarr, yi, j, k, sdep))
    
    n2_rail_cids = [cid for cid in range(1, 23) if n2_first.get(cid, (0,))[0] > 4]
    for i, (sarr, yi, j, k, sdep) in enumerate(sorted(n2_second_ports)):
        if i < len(n2_rail_cids):
            cid = n2_rail_cids[i]
            sol.second_position[('N2', cid)] = (yi, j, k)
            sol.second_arrival_time[('N2', cid)] = float(sarr)
            sol.second_departure_time[('N2', cid)] = float(sdep)
            if ('N2', cid) in sol.departure_time:
                sol.departure_time[('N2', cid)] = float(sarr) - 1.0
    
    # M2 at rail -> port second (C5): z2_ar_p[sarr, yi, j, k], z2_let_p[sdep, yi, j, k, pos]
    m2_second_ports = []
    m2_p_arrs = {}
    m2_p_deps = {}
    
    for key in values:
        name, idx = parse_idx(key)
        if name == 'z2_ar_p' and len(idx) >= 4:
            sarr, yi, j, k = idx[:4]
            m2_p_arrs[(yi, j, k)] = sarr
        elif name == 'z2_let_p' and len(idx) >= 4:
            sdep, yi, j, k = idx[:4]
            m2_p_deps[(yi, j, k)] = sdep
    
    for pos, sarr in m2_p_arrs.items():
        if pos in m2_p_deps:
            yi, j, k = pos
            sdep = m2_p_deps[pos]
            m2_second_ports.append((sarr, yi, j, k, sdep))
    
    m2_rail_m = [cid for cid in range(1, 13) if m2_positions.get(cid, (0,))[0] > 4]
    for i, (sarr, yi, j, k, sdep) in enumerate(sorted(m2_second_ports)):
        if i < len(m2_rail_m):
            cid = m2_rail_m[i]
            sol.second_position[('M2', cid)] = (yi, j, k)
            sol.second_arrival_time[('M2', cid)] = float(sarr)
            sol.second_departure_time[('M2', cid)] = float(sdep)
            if ('M2', cid) in sol.departure_time:
                sol.departure_time[('M2', cid)] = float(sarr) - 1.0
    
    # M1 at port -> rail second (C3): w2_ar_r[sarr, ri, j, k], w2_let_r[sdep, ri, j, k, pos]
    m1_second_rails = []
    m1_r_arrs = {}
    m1_r_deps = {}
    
    for key in values:
        name, idx = parse_idx(key)
        if name == 'w2_ar_r' and len(idx) >= 4:
            sarr, ri, j, k = idx[:4]
            m1_r_arrs[(ri, j, k)] = sarr
        elif name == 'w2_let_r' and len(idx) >= 4:
            sdep, ri, j, k = idx[:4]
            m1_r_deps[(ri, j, k)] = sdep
    
    for pos, sarr in m1_r_arrs.items():
        if pos in m1_r_deps:
            ri, j, k = pos
            sdep = m1_r_deps[pos]
            m1_second_rails.append((sarr, ri, j, k, sdep))
    
    m1_port_m = [cid for cid in range(1, 13) if m1_positions.get(cid, (0,))[0] <= 4]
    for i, (sarr, ri, j, k, sdep) in enumerate(sorted(m1_second_rails)):
        if i < len(m1_port_m):
            cid = m1_port_m[i]
            sol.second_position[('M1', cid)] = (ri + 4, j, k)
            sol.second_arrival_time[('M1', cid)] = float(sarr)
            sol.second_departure_time[('M1', cid)] = float(sdep)
            if ('M1', cid) in sol.departure_time:
                sol.departure_time[('M1', cid)] = float(sarr) - 1.0
    
    # ===== SAVE =====
    with open(out_path, 'wb') as f:
        pickle.dump(sol, f)
    
    print(f"\n=== Solution Summary ===")
    print(f"Total containers: {len(sol.first_position)}")
    print(f"With second: {len(sol.second_position)}")
    for key in sorted(sol.second_position):
        sp = sol.second_position[key]
        sarr = sol.second_arrival_time[key]
        sdep = sol.second_departure_time[key]
        print(f"  {key}: second={sp}, sarr={sarr}, sdep={sdep}")
    
    # Quick verify
    from constraints import ConstraintChecker
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    cr = checker.constraint_results
    tv = sum(v for v in cr.values())
    print(f"\nTotal violations (raw): {tv}")
    print(f"  C24 (position_state): {cr.get('position_state_violations',0)}")
    print(f"  C23 (grouped): {cr.get('grouped_simultaneous_ops_violations',0)}")
    print(f"  C21 (conflicts): {cr.get('position_conflicts',0)}")
    print(f"  import_ratio: {cr.get('import_ratio_violation',0)}")
    print(f"  export_ratio: {cr.get('export_ratio_violation',0)}")
    print(f"  incorrect_initial: {cr.get('incorrect_initial_position',0)}")
    print(f"  missing_first: {cr.get('missing_first_position',0)}")
    print(f"Saved to {out_path}")


if __name__ == '__main__':
    main()
