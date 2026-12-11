#!/usr/bin/env python
"""解析Gurobi YML解文件，提取关键对比数据"""

import re
import os

files = [
    "bigD+20F=4080+20X0=4080.yml",
    "bigD+20F=4098+20X0=4098.yml",
    "bigD+20F=4104+20X0=4104.yml",
    "bigD+20F=4134+20X0=4134 (2).yml",
    "bigD+20F=4236+20X0=4236 (2).yml",
]

base = os.path.dirname(os.path.abspath(__file__))


def parse_yml(path):
    """Parse YML solution file into variable dict"""
    data = {}
    current_var = None
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            # Variable name: "    D1n1[1]:"
            m = re.match(r'    ([A-Za-z0-9_]+(\[[^\]]*\])?):', line)
            if m:
                current_var = m.group(1)
                continue
            m = re.match(r'      Value: ([\d.]+)', line)
            if m and current_var:
                data[current_var] = float(m.group(1))
                current_var = None
    return data


def get_position(vars, container_type, oid):
    """Extract position for a container: returns (i,j,k) or None"""
    y_key = "y[%s%d]" % (container_type, oid)
    x_key = "x[%s%d]" % (container_type, oid)
    k_key = "k[%s%d]" % (container_type, oid)
    if y_key in vars and x_key in vars and k_key in vars:
        return (int(vars[y_key]), int(vars[x_key]), int(vars[k_key]))
    return None


def get_second_position(vars, container_type, oid):
    """Extract second position"""
    y2_key = "y2[%s%d]" % (container_type, oid)
    x2_key = "x2[%s%d]" % (container_type, oid)
    k2_key = "k2[%s%d]" % (container_type, oid)
    if y2_key in vars and x2_key in vars and k2_key in vars:
        return (int(vars[y2_key]), int(vars[x2_key]), int(vars[k2_key]))
    return None


def count_yard_balance(vars, all_containers):
    """Count containers per yard-block for balance analysis"""
    yard_counts = {}
    for ctype, oid in all_containers:
        pos = get_position(vars, ctype, oid)
        if pos:
            yard = pos[0]
            block_key = f"{'P' if yard <= 4 else 'R'}-{yard if yard <= 4 else yard - 4}"
            yard_counts[block_key] = yard_counts.get(block_key, 0) + 1
        sp = get_second_position(vars, ctype, oid)
        if sp:
            yard = sp[0]
            block_key = f"{'P' if yard <= 4 else 'R'}-{yard if yard <= 4 else yard - 4}"
            yard_counts[block_key] = yard_counts.get(block_key, 0) + 1

    if yard_counts:
        fmax = max(yard_counts.values())
        fmin = min(yard_counts.values())
        yard_counts['Fmax'] = fmax
        yard_counts['Fmin'] = fmin
        yard_counts['F_range'] = fmax - fmin
    return yard_counts


# All containers
all_containers = []
for ctype in ['N1', 'N2', 'M1', 'M2']:
    count = 12 if ctype in ('M1', 'M2') else 22
    for oid in range(1, count + 1):
        all_containers.append((ctype, oid))


print("=" * 90)
print("Gurobi最优解对比分析")
print("=" * 90)
print()

for fname in files:
    path = os.path.join(base, fname)
    if not os.path.exists(path):
        print(f"[跳过] {fname} 不存在")
        continue

    vars = parse_yml(path)
    D = vars.get('D', 'N/A')
    Fmax = vars.get('Fmax', 'N/A')

    # Count second positions
    n_second = 0
    m_second = {ctype: 0 for ctype in ['M1', 'M2', 'N1', 'N2']}
    for ctype, oid in all_containers:
        sp = get_second_position(vars, ctype, oid)
        if sp:
            n_second += 1
            m_second[ctype] += 1

    # Yard balance
    yb = count_yard_balance(vars, all_containers)

    # Container position summary
    n_failed = 0
    port_n1 = 0
    rail_n1 = 0
    port_n2 = 0
    rail_n2 = 0
    m_type_tier_2 = 0

    for ctype, oid in all_containers:
        pos = get_position(vars, ctype, oid)
        if pos is None:
            n_failed += 1
            continue
        if ctype == 'N1':
            if pos[0] <= 4:
                port_n1 += 1
            else:
                rail_n1 += 1
        elif ctype == 'N2':
            if pos[0] <= 4:
                port_n2 += 1
            else:
                rail_n2 += 1
        if ctype in ('M1', 'M2') and pos[2] == 2:
            m_type_tier_2 += 1

    short_name = fname.replace('bigD+20F=', '').replace('+20X0=4080.yml', '')
    print(f"\n{'='*90}")
    print(f"[Analysis] {fname}")
    print(f"{'='*90}")
    print(f"  总距离 D = {D}")
    print(f"  Fmax = {Fmax}")
    print(f"  N1比例: 铁路{rail_n1}/港口{port_n1} = {rail_n1/max(port_n1,1):.2f}")
    print(f"  N2比例: 港口{port_n2}/铁路{rail_n2} = {port_n2/max(rail_n2,1):.2f}")
    print(f"  第二箱位: {n_second}个 (M1:{m_second['M1']} M2:{m_second['M2']} N1:{m_second['N1']} N2:{m_second['N2']})")
    print(f"  M型tier-2占比: {m_type_tier_2}/24")
    print(f"  箱区均衡: {yb}")

    # Show second position details for M type
    print(f"\n  M型第二箱位详情:")
    for ctype, oid in all_containers:
        if ctype not in ('M1', 'M2'):
            continue
        fp = get_position(vars, ctype, oid)
        sp = get_second_position(vars, ctype, oid)
        if sp:
            print(f"    {ctype}[{oid}]: 首位置 {fp} → 第二箱位 {sp}")
        # Also show M type that DON'T have second but maybe should
        # M2 in rail without second
        if ctype == 'M2' and not sp and fp and fp[0] > 4:
            print(f"    {ctype}[{oid}]: 铁路区无第二箱位 {fp}")

    # Show N1/N2 with second positions
    if m_second['N1'] + m_second['N2'] > 0:
        print(f"\n  N型第二箱位详情:")
        for ctype, oid in all_containers:
            if ctype not in ('N1', 'N2'):
                continue
            sp = get_second_position(vars, ctype, oid)
            if sp:
                fp = get_position(vars, ctype, oid)
                print(f"    {ctype}[{oid}]: 首位置 {fp} → 第二箱位 {sp}")

print()
print("=" * 90)
print("关键差异总结")
print("=" * 90)

# Compute differences
all_data = {}
for fname in files:
    path = os.path.join(base, fname)
    if not os.path.exists(path):
        continue
    all_data[fname] = parse_yml(path)
    print(f"\n  {fname}: D={all_data[fname].get('D','N/A')}, Fmax={all_data[fname].get('Fmax','N/A')}")
