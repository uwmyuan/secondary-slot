#!/usr/bin/env python
"""
Step 2: Parse ALNS text format solution → build ALNS Solution pickle.
Then inject and verify with ALNS pipeline.

Usage:
  python tools/text_to_alns_solution.py [text_file] [dat_file] [-o output.pkl] [--verify]
"""

import re, sys, os, pickle

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def parse_position(s):
    """Parse '港口堆场(1,2,3)' or '铁路堆场(4,1,2)' -> (yard, j, k)."""
    m = re.search(r'(港口|铁路)堆场\((\d+),(\d+),(\d+)\)', s)
    if not m:
        return None
    is_rail = m.group(1) == '铁路'
    block = int(m.group(2))
    j = int(m.group(3))
    k = int(m.group(4))
    if is_rail:
        return (block + 4, j, k)
    return (block, j, k)


def parse_text(text_path):
    """Parse ALNS text format into container records."""
    with open(text_path, 'r', encoding='utf-8') as f:
        content = f.read()

    containers = []

    # Parse each section
    sections = [
        (r'待分配进口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N1'),
        (r'待分配出口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'N2'),
        (r'已堆存进口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M1'),
        (r'已堆存出口集装箱(\d+)：初始箱位\s+(港口|铁路)堆场\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s+(\d+(?:\.\d+)?)\s*\|\s*离开时刻\s+(\d+(?:\.\d+)?)', 'M2'),
    ]

    for pattern, ctype in sections:
        for m in re.finditer(pattern, content):
            cid = int(m.group(1))
            is_rail = m.group(2) == '铁路'
            block = int(m.group(3))
            j = int(m.group(4))
            k = int(m.group(5))
            arr = float(m.group(6))
            dep = float(m.group(7))
            yard = block + 4 if is_rail else block
            fp = (yard, j, k)

            # Look for second position (next few lines)
            end_pos = m.end()
            next_lines = content[end_pos:end_pos + 300]

            sp = None; sarr = None; sdep = None
            sp_m = re.search(r'第二箱位\s+(港口|铁路)堆场\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', next_lines)
            if sp_m:
                sp_is_rail = sp_m.group(1) == '铁路'
                sp_block = int(sp_m.group(2))
                sp_j = int(sp_m.group(3))
                sp_k = int(sp_m.group(4))
                sp_sarr = float(sp_m.group(5))
                sp_sdep = float(sp_m.group(6))
                sp_yard = sp_block + 4 if sp_is_rail else sp_block
                sp = (sp_yard, sp_j, sp_k)
                sarr = sp_sarr
                sdep = sp_sdep

            containers.append((ctype, cid, fp, arr, dep, sp, sarr, sdep))

    return containers


def build_solution(containers, dat_path):
    """Build ALNS Solution from container records."""
    from data_loader import DataLoader
    from solution import Solution

    data = DataLoader(dat_path).data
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

    # Assign positions and times
    for ctype, cid, fp, arr, dep, sp, sarr, sdep in containers:
        key = (ctype, cid)
        sol.first_position[key] = fp
        sol.arrival_time[key] = float(arr)
        sol.departure_time[key] = float(dep)
        if sp:
            sol.second_position[key] = sp
            sol.second_arrival_time[key] = float(sarr)
            sol.second_departure_time[key] = float(sdep)

    return sol, data


def main():
    text_path = sys.argv[1] if len(sys.argv) > 1 else 'mod0610/gurobi_solution.txt'
    dat_path = sys.argv[2] if len(sys.argv) > 2 else 'mod0610/example_bigger2.dat'
    out_path = sys.argv[3] if len(sys.argv) > 3 else 'mod0610/gurobi_text_sol.pkl'
    verify = '--verify' in sys.argv

    print(f"Parsing {text_path}...")
    containers = parse_text(text_path)
    print(f"  {len(containers)} containers parsed")

    n1 = sum(1 for c in containers if c[0] == 'N1')
    n2 = sum(1 for c in containers if c[0] == 'N2')
    m1 = sum(1 for c in containers if c[0] == 'M1')
    m2 = sum(1 for c in containers if c[0] == 'M2')
    with_sp = sum(1 for c in containers if c[5])
    print(f"  N1={n1}, N2={n2}, M1={m1}, M2={m2}, with_second={with_sp}")

    print(f"Building solution...")
    sol, data = build_solution(containers, dat_path)
    print(f"  Total: {len(sol.first_position)} containers, {len(sol.second_position)} seconds")

    with open(out_path, 'wb') as f:
        pickle.dump(sol, f)
    print(f"Saved to {out_path}")

    if verify:
        print("\n=== Verification ===")
        from constraints import ConstraintChecker
        checker = ConstraintChecker(data)
        checker.check_all_constraints(sol)
        cr = checker.constraint_results

        tv = 0
        for k, v in sorted(cr.items()):
            if v:
                print(f"  {k}: {v}")
                tv += v

        print(f"\n  Total violations: {tv}")
        if tv == 0:
            print("  *** FEASIBLE! ***")


if __name__ == '__main__':
    main()
