#!/usr/bin/env python
"""Parse Gurobi YML solution and extract ALNS-compatible solution pickle."""

import pickle
import re
import sys
import os

def parse_yml(yml_path):
    """Parse Gurobi YML and return dict of variable_name -> value."""
    values = {}
    current_var = None
    with open(yml_path, 'r', encoding='utf-8') as f:
        for line in f:
            line_stripped = line.rstrip()
            # Match variable name with brackets: "    var_name[indices]:"
            m = re.match(r'^    ([a-zA-Z0-9_]+\[.+\]):\s*$', line_stripped)
            if m:
                current_var = m.group(1)
                continue
            # Match value line: "      Value: X"
            m_val = re.match(r'^\s+Value:\s*([\d.]+)', line_stripped)
            if m_val and current_var:
                raw_val = m_val.group(1)
                val = float(raw_val)
                if val > 0:
                    values[current_var] = val
                current_var = None
    return values


def parse_index(var_str):
    """Extract indices from variable string like 'x1_ar_p[1,2,3,4]'"""
    m = re.match(r'^([a-zA-Z0-9_]+)\[(.+)\]$', var_str)
    if not m:
        return None, []
    name = m.group(1)
    indices = [int(x.strip()) for x in m.group(2).split(',')]
    return name, indices


def build_solution(values, dat_path):
    """Build ALNS solution dictionary from parsed Gurobi values."""
    
    # Container counts
    n1_count = 22
    n2_count = 22
    m1_count = 12
    m2_count = 12

    # Port mapping: ALNS yard_id = Gurobi yi (1-4 for port, 5-8 for railway)
    # Gurobi uses ri=1-4 for railway, ALNS uses ri+4
    
    sol = {
        'first_position': {},
        'second_position': {},
        'arrival_time': {},
        'departure_time': {},
        'second_arrival_time': {},
        'second_departure_time': {},
    }
    
    # ===== N1 containers =====
    print("\n=== N1 (Import N-type) ===")
    n1_first = {}  # cid -> (yard, j, k)
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'x1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            if 1 <= cid <= n1_count:
                n1_first[cid] = (yi, j, k)  # port position
                print(f"  N1[{cid}] first=port ({yi},{j},{k})")
        elif name == 'x1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            if 1 <= cid <= n1_count:
                n1_first[cid] = (ri + 4, j, k)  # railway position
                print(f"  N1[{cid}] first=rail ({ri+4},{j},{k})")

    # N1 times
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 't1n_imp_ar' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= n1_count:
                sol['arrival_time'][('N1', cid)] = val
        elif name == 't1n_imp_le' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= n1_count:
                sol['departure_time'][('N1', cid)] = val
    
    # N1 second positions - match by time
    # x1_art_p: [sarr, yi, j, k, pos?] or [cid, yi, j, k, pos]
    # x1_let_p: [sdep, yi, j, k, pos?] or [cid, yi, j, k, pos]
    # Actually, let's try a different approach: the art_p/let_p have indices (time_value, yi, j, k, subpos)
    # Match them by position (yi, j, k)
    
    for cid in range(1, n1_count + 1):
        if cid not in n1_first:
            print(f"  WARNING: N1[{cid}] has no first position!")
            continue
        fp = n1_first[cid]
        sol['first_position'][('N1', cid)] = fp

    # ===== N2 containers =====
    print("\n=== N2 (Export N-type) ===")
    n2_first = {}
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'y1_ar_p' and len(idx) == 4:
            cid, yi, j, k = idx
            if 1 <= cid <= n2_count:
                n2_first[cid] = (yi, j, k)
                print(f"  N2[{cid}] first=port ({yi},{j},{k})")
        elif name == 'y1_ar_r' and len(idx) == 4:
            cid, ri, j, k = idx
            if 1 <= cid <= n2_count:
                n2_first[cid] = (ri + 4, j, k)
                print(f"  N2[{cid}] first=rail ({ri+4},{j},{k})")

    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 't1n_exp_ar' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= n2_count:
                sol['arrival_time'][('N2', cid)] = val
        elif name == 't1n_exp_le' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= n2_count:
                sol['departure_time'][('N2', cid)] = val

    for cid in range(1, n2_count + 1):
        if cid not in n2_first:
            print(f"  WARNING: N2[{cid}] has no first position!")
            continue
        fp = n2_first[cid]
        sol['first_position'][('N2', cid)] = fp

    # ===== M1 containers =====
    print("\n=== M1 (Stored Import) ===")
    # M1 positions are from w1_let_p/r - but these use time-indexed keys
    # Instead, use the .dat file initial positions
    for cid in range(1, m1_count + 1):
        # M1 positions come from .dat file
        sol['arrival_time'][('M1', cid)] = 0.0
    
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 't1m_imp_le' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= m1_count:
                sol['departure_time'][('M1', cid)] = val
                print(f"  M1[{cid}] dep={val}")
    
    # M1 second positions from w2_ar_r (period 2)
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 'w2_ar_r' and len(idx) == 4:
            # w2_ar_r[sarr, ri, j, k] → second at rail
            sarr, ri, j, k = idx
            # Need to identify which M1 this belongs to
            # Match by checking which M1 can have this second position
            # For now, just store and match later
            pass
    
    # ===== M2 containers =====
    print("\n=== M2 (Stored Export) ===")
    for cid in range(1, m2_count + 1):
        sol['arrival_time'][('M2', cid)] = 0.0
    
    for key, val in values.items():
        name, idx = parse_index(key)
        if name == 't1m_exp_le' and len(idx) == 1:
            cid = idx[0]
            if 1 <= cid <= m2_count:
                sol['departure_time'][('M2', cid)] = val
                print(f"  M2[{cid}] dep={val}")

    return sol


def write_solution_pkl(sol, output_path):
    """Write solution dict to pickle file."""
    with open(output_path, 'wb') as f:
        pickle.dump(sol, f)
    print(f"\nSolution saved to {output_path}")


def write_solution_txt(sol, output_path):
    """Write human-readable solution to text file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("=== Gurobi Solution (parsed) ===\n\n")
        for ctype in ['M1', 'M2', 'N1', 'N2']:
            f.write(f"--- {ctype} ---\n")
            for cid in sorted([k[1] for k in sol['first_position'] if k[0] == ctype]):
                key = (ctype, cid)
                fp = sol['first_position'].get(key, '?')
                sp = sol['second_position'].get(key, 'None')
                arr = sol['arrival_time'].get(key, '?')
                dep = sol['departure_time'].get(key, '?')
                sarr = sol['second_arrival_time'].get(key, '-')
                sdep = sol['second_departure_time'].get(key, '-')
                pos_type = "港口" if isinstance(fp, tuple) and fp[0] <= 4 else "铁路"
                f.write(f"  {ctype}[{cid:2d}]: first={fp} ({pos_type}), arr={arr}, dep={dep}")
                if sp != 'None' and isinstance(sp, tuple):
                    sp_type = "港口" if sp[0] <= 4 else "铁路"
                    f.write(f", second={sp} ({sp_type}), sarr={sarr}, sdep={sdep}")
                f.write("\n")
    print(f"Text solution saved to {output_path}")


def main():
    yml_path = sys.argv[1] if len(sys.argv) > 1 else \
        "mod0610/bigD+20F=4080+20X0=4080.yml"
    dat_path = sys.argv[2] if len(sys.argv) > 2 else \
        "mod0610/example_bigger2.dat"
    
    print(f"Parsing {yml_path}...")
    values = parse_yml(yml_path)
    print(f"Loaded {len(values)} non-zero variables")

    print(f"\nBuilding solution...")
    sol = build_solution(values, dat_path)
    
    base = os.path.splitext(os.path.basename(yml_path))[0]
    pkl_path = f"mod0610/{base}_alns.pkl"
    txt_path = f"mod0610/{base}_alns.txt"
    
    write_solution_pkl(sol, pkl_path)
    write_solution_txt(sol, txt_path)

    # Summary
    print(f"\n=== Summary ===")
    print(f"N1: {sum(1 for k in sol['first_position'] if k[0]=='N1')} first positions")
    print(f"N2: {sum(1 for k in sol['first_position'] if k[0]=='N2')} first positions")
    print(f"M1: {sum(1 for k in sol['first_position'] if k[0]=='M1')} first positions")
    print(f"M2: {sum(1 for k in sol['first_position'] if k[0]=='M2')} first positions")


if __name__ == '__main__':
    main()
