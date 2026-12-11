"""Reconstruct a Gurobi (modelbig.py) solution from its alns_result.txt and run the
REAL ConstraintChecker to reveal the exact hard-constraint violations.

Usage: python _diag_gurobi_check.py "<folder containing alns_result.txt + example_bigger2.dat>"
The instance data is identical to the workspace example_bigger2.dat (verified by MD5).
"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data_loader import DataLoader
from solution import Solution
from constraints import ConstraintChecker

TYPE = {'待分配进口': 'N1', '待分配出口': 'N2', '已堆存进口': 'M1', '已堆存出口': 'M2'}

def _pos(region, i, j, k):
    i, j, k = int(i), int(j), int(k)
    return (i, j, k) if region == '港口堆场' else (i + 4, j, k)

FIRST = re.compile(r'(待分配进口|待分配出口|已堆存进口|已堆存出口)集装箱(\d+)：初始箱位\s*(港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s*([\d.]+)\s*\|\s*离开时刻\s*([\d.]+)')
SECOND = re.compile(r'第二箱位\s*(港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\)\s*\|\s*到达时刻\s*([\d.]+)\s*\|\s*离开时刻\s*([\d.]+)')

def parse(folder):
    path = os.path.join(folder, 'alns_result.txt')
    with open(path, 'rb') as f:
        raw = f.read()
    for enc in ('utf-8', 'gb18030', 'gbk'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode('utf-8', errors='replace')
    lines = text.split('\n')
    recs = []
    for idx, ln in enumerate(lines):
        m = FIRST.search(ln)
        if not m:
            continue
        ctype = TYPE[m.group(1)]
        cid = (ctype, int(m.group(2)))
        fp = _pos(m.group(3), m.group(4), m.group(5), m.group(6))
        arr = float(m.group(7)); dep = float(m.group(8))
        sp = sarr = sdep = None
        # second position is on the next line
        if idx + 1 < len(lines):
            sm = SECOND.search(lines[idx + 1])
            if sm:
                sp = _pos(sm.group(1), sm.group(2), sm.group(3), sm.group(4))
                sarr = float(sm.group(5)); sdep = float(sm.group(6))
        recs.append((cid, fp, arr, dep, sp, sarr, sdep))
    return recs

def build(folder):
    data = DataLoader(os.path.join(folder, 'example_bigger2.dat')).data
    sol = Solution(data)
    for i in range(1, 23):
        sol.container_type_map[('N1', i)] = {'original_id': i, 'type': 'N1'}
        sol.container_type_map[('N2', i)] = {'original_id': i, 'type': 'N2'}
    for i in range(1, 13):
        sol.container_type_map[('M1', i)] = {'original_id': i, 'type': 'M1'}
        sol.container_type_map[('M2', i)] = {'original_id': i, 'type': 'M2'}
    recs = parse(folder)
    for cid, fp, arr, dep, sp, sarr, sdep in recs:
        sol.first_position[cid] = fp
        sol.arrival_time[cid] = arr
        sol.departure_time[cid] = dep
        if sp is not None:
            sol.second_position[cid] = sp
            sol.second_arrival_time[cid] = sarr
            sol.second_departure_time[cid] = sdep
    return sol, data, len(recs)

def main():
    folder = sys.argv[1]
    sol, data, n = build(folder)
    chk = ConstraintChecker(data)
    chk.check_all_constraints(sol)
    print(f"parsed containers: {n} (expect 68)")
    print("=" * 60)
    for key in ('time_calculation', 'position_state'):
        msgs = chk.violation_details.get(key, [])
        print(f"\n### {key}: {len(msgs)} violation message(s)")
        for m in msgs:
            print("   -", m)

if __name__ == '__main__':
    main()
