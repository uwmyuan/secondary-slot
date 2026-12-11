#!/usr/bin/env python
"""
Step 1: Convert Gurobi YML solution to ALNS text format (alns_result compatible).

Usage:
  python tools/gurobi_yml_to_text.py [yml_path] [dat_path] [-o output.txt]
"""

import re, sys, os
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def parse_yml(yml_path):
    """Parse all non-zero variable values from Gurobi YML."""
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
                if abs(val) > 0.5:
                    values[current_var] = val
                current_var = None
    return values


def parse_idx(var_str):
    m = re.match(r'^([a-zA-Z0-9_]+)\[(.+)\]$', var_str)
    if not m: return None, []
    return m.group(1), [int(x.strip()) for x in m.group(2).split(',')]


def yard_str(p):
    """Convert (yard, j, k) to readable string."""
    if p[0] <= 4:
        return f"港口堆场({p[0]},{p[1]},{p[2]})"
    else:
        return f"铁路堆场({p[0]-4},{p[1]},{p[2]})"


def extract_solution(values, dat_path):
    """Extract all container positions and times from Gurobi YML values."""
    from data_loader import DataLoader
    data = DataLoader(dat_path).data
    ip = data.get('initial_positions', {})

    # ===== N1 FIRST POSITIONS =====
    n1_first = {}  # cid -> (yard, j, k)
    for key in values:
        name, idx = parse_idx(key)
        if name == 'x1_ar_p' and len(idx) == 4:
            n1_first[idx[0]] = (idx[1], idx[2], idx[3])
        elif name == 'x1_ar_r' and len(idx) == 4:
            n1_first[idx[0]] = (idx[1] + 4, idx[2], idx[3])

    # ===== N2 FIRST POSITIONS =====
    n2_first = {}
    for key in values:
        name, idx = parse_idx(key)
        if name == 'y1_ar_p' and len(idx) == 4:
            n2_first[idx[0]] = (idx[1], idx[2], idx[3])
        elif name == 'y1_ar_r' and len(idx) == 4:
            n2_first[idx[0]] = (idx[1] + 4, idx[2], idx[3])

    # ===== M1/M2 FIRST POSITIONS (from .dat) =====
    m1_first = {}
    m2_first = {}
    for (ctype, cid), pos in ip.items():
        if ctype == 'M1':
            m1_first[cid] = pos
        elif ctype == 'M2':
            m2_first[cid] = pos

    # ===== TIMES =====
    n1_arr = {}; n1_dep = {}
    n2_arr = {}; n2_dep = {}
    m1_dep = {}; m2_dep = {}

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

    # ===== BUILD CONTAINER RECORDS =====
    # Format: list of (type, cid, first_pos, arr, dep, second_pos, sarr, sdep)
    containers = []

    # N1
    for cid in range(1, 23):
        fp = n1_first.get(cid)
        arr = n1_arr.get(cid, 0)
        dep = n1_dep.get(cid, 100)
        containers.append(('N1', cid, fp, arr, dep, None, None, None))

    # N2
    for cid in range(1, 23):
        fp = n2_first.get(cid)
        arr = n2_arr.get(cid, 0)
        dep = n2_dep.get(cid, 100)
        containers.append(('N2', cid, fp, arr, dep, None, None, None))

    # M1
    for cid in range(1, 13):
        fp = m1_first.get(cid)
        dep = m1_dep.get(cid, 100)
        containers.append(('M1', cid, fp, 0.0, dep, None, None, None))

    # M2
    for cid in range(1, 13):
        fp = m2_first.get(cid)
        dep = m2_dep.get(cid, 100)
        containers.append(('M2', cid, fp, 0.0, dep, None, None, None))

    return containers


def write_text(containers, out_path):
    """Write container records in ALNS result text format."""
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write("=" * 60 + "\n")
        f.write("Gurobi 最优解 (D=4080 F=0) - ALNS 兼容格式\n")
        f.write("=" * 60 + "\n\n")

        # N1
        f.write("--- 待分配进口集装箱(N1) ---\n")
        for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
            if ctype != 'N1': continue
            f.write(f"待分配进口集装箱{cid}：初始箱位 {yard_str(fp)} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}\n")
            if sp:
                f.write(f"          第二箱位 {yard_str(sp)} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}\n")
                f.write(f"          从初始箱位到第二箱位的距离：0.00 | 从第二箱位到列车的距离：0.00\n")
            else:
                f.write(f"          第二箱位 None\n")
            f.write("\n")

        # N2
        f.write("--- 待分配出口集装箱(N2) ---\n")
        for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
            if ctype != 'N2': continue
            f.write(f"待分配出口集装箱{cid}：初始箱位 {yard_str(fp)} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}\n")
            if sp:
                f.write(f"          第二箱位 {yard_str(sp)} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}\n")
            else:
                f.write(f"          第二箱位 None\n")
            f.write("\n")

        # M1
        f.write("--- 已堆存进口集装箱(M1) ---\n")
        for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
            if ctype != 'M1': continue
            f.write(f"已堆存进口集装箱{cid}：初始箱位 {yard_str(fp)} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}\n")
            if sp:
                f.write(f"          第二箱位 {yard_str(sp)} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}\n")
            else:
                f.write(f"          第二箱位 None\n")
            f.write("\n")

        # M2
        f.write("--- 已堆存出口集装箱(M2) ---\n")
        for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
            if ctype != 'M2': continue
            f.write(f"已堆存出口集装箱{cid}：初始箱位 {yard_str(fp)} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}\n")
            if sp:
                f.write(f"          第二箱位 {yard_str(sp)} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}\n")
            else:
                f.write(f"          第二箱位 None\n")
            f.write("\n")

    print(f"Text solution written to {out_path}")


def main():
    yml_path = sys.argv[1] if len(sys.argv) > 1 else 'mod0610/bigD+20F=4080+20X0=4080.yml'
    dat_path = sys.argv[2] if len(sys.argv) > 2 else 'mod0610/example_bigger2.dat'
    out_path = sys.argv[3] if len(sys.argv) > 3 else 'mod0610/gurobi_solution.txt'

    print(f"Parsing {yml_path}...")
    values = parse_yml(yml_path)
    print(f"  {len(values)} non-zero variables")

    print("Extracting solution...")
    containers = extract_solution(values, dat_path)
    print(f"  {len(containers)} containers")

    # Stats
    n1 = sum(1 for c in containers if c[0] == 'N1')
    n2 = sum(1 for c in containers if c[0] == 'N2')
    m1 = sum(1 for c in containers if c[0] == 'M1')
    m2 = sum(1 for c in containers if c[0] == 'M2')
    n1_rail = sum(1 for c in containers if c[0] == 'N1' and c[2] and c[2][0] > 4)
    n2_port = sum(1 for c in containers if c[0] == 'N2' and c[2] and c[2][0] <= 4)
    with_second = sum(1 for c in containers if c[5])
    print(f"  N1={n1} (rail={n1_rail}), N2={n2} (port={n2_port}), M1={m1}, M2={m2}")
    print(f"  With second: {with_second}")

    write_text(containers, out_path)


if __name__ == '__main__':
    main()
