#!/usr/bin/env python
"""Parse Gurobi YML solutions - extract key metrics for comparison"""

import re, os, json

base = r"c:\Users\admin\WorkBuddy\container\alns0610new\mod0610"
files = [
    "bigD+20F=4080+20X0=4080.yml",
    "bigD+20F=4098+20X0=4098.yml",
    "bigD+20F=4104+20X0=4104.yml",
    "bigD+20F=4134+20X0=4134 (2).yml",
    "bigD+20F=4236+20X0=4236 (2).yml",
]

def parse_vars(path):
    """Parse var names -> values"""
    v = {}
    cur = None
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            m = re.match(r'    (\S+):', line)
            if m:
                cur = m.group(1)
                continue
            m = re.match(r'      Value: (\S+)', line)
            if m and cur:
                v[cur] = float(m.group(1))
                cur = None
    return v

# For each file, extract key variables
results = {}
for fname in files:
    path = os.path.join(base, fname)
    v = parse_vars(path)
    
    # D
    D = v.get('D', 0)
    Fmax = v.get('Fmax', 0)
    Fmin = v.get('Fmin', 0)
    F1 = v.get('F1', 0)
    F2 = v.get('F2', 0)
    
    # Count second positions from D2* variables
    d2_keys = [k for k in v if k.startswith('D2') and v[k] > 0]
    n_second = len(d2_keys)
    
    # Classify second positions
    m1_second = len([k for k in d2_keys if k.startswith('D2m1')])
    m2_second = len([k for k in d2_keys if k.startswith('D2m2')])
    n1_second = len([k for k in d2_keys if k.startswith('D2n1')])
    n2_second = len([k for k in d2_keys if k.startswith('D2n2')])
    
    # Get second position times (t2* variables)
    t2m_imp_ar = {k: v[k] for k in v if k.startswith('t2m_imp_ar[')}
    t2m_imp_le = {k: v[k] for k in v if k.startswith('t2m_imp_le[')}
    t2m_exp_ar = {k: v[k] for k in v if k.startswith('t2m_exp_ar[')}
    t2m_exp_le = {k: v[k] for k in v if k.startswith('t2m_exp_le[')}
    
    # Get first position times
    t1n_imp_ar = {k: v[k] for k in v if k.startswith('t1n_imp_ar[')}
    t1n_imp_le = {k: v[k] for k in v if k.startswith('t1n_imp_le[')}
    t1n_exp_ar = {k: v[k] for k in v if k.startswith('t1n_exp_ar[')}
    t1n_exp_le = {k: v[k] for k in v if k.startswith('t1n_exp_le[')}
    t1m_imp_le = {k: v[k] for k in v if k.startswith('t1m_imp_le[')}
    t1m_exp_le = {k: v[k] for k in v if k.startswith('t1m_exp_le[')}
    
    # Get position assignments from w1/x1/y1/z1 variables
    # w1 = first position binary, x1 = time, y1 = yard, z1 = stack/tier
    w1_let_p = {k: v[k] for k in v if k.startswith('w1_let_p[')}
    w1_let_r = {k: v[k] for k in v if k.startswith('w1_let_r[')}
    y1_ar_p = {k: v[k] for k in v if k.startswith('y1_ar_p[')}
    y1_ar_r = {k: v[k] for k in v if k.startswith('y1_ar_r[')}
    z1_let_p = {k: v[k] for k in v if k.startswith('z1_let_p[')}
    z1_let_r = {k: v[k] for k in v if k.startswith('z1_let_r[')}
    x1_ar_p = {k: v[k] for k in v if k.startswith('x1_ar_p[')}
    x1_ar_r = {k: v[k] for k in v if k.startswith('x1_ar_r[')}
    x1_art_p = {k: v[k] for k in v if k.startswith('x1_art_p[')}
    x1_art_r = {k: v[k] for k in v if k.startswith('x1_art_r[')}
    x1_let_p = {k: v[k] for k in v if k.startswith('x1_let_p[')}
    x1_let_r = {k: v[k] for k in v if k.startswith('x1_let_r[')}
    
    # Count N1/N2 in port vs rail
    # w1_let_p[n1_oid] = container oid in port, w1_let_r[n1_oid] = in rail
    n1_in_port = sum(1 for k, val in w1_let_p.items() if 'n1' in k.lower() and val > 0.5)
    n1_in_rail = sum(1 for k, val in w1_let_r.items() if 'n1' in k.lower() and val > 0.5)
    n2_in_port = sum(1 for k, val in w1_let_p.items() if 'n2' in k.lower() and val > 0.5)
    n2_in_rail = sum(1 for k, val in w1_let_r.items() if 'n2' in k.lower() and val > 0.5)
    m1_in_port = sum(1 for k, val in w1_let_p.items() if 'm1' in k.lower() and val > 0.5)
    m1_in_rail = sum(1 for k, val in w1_let_r.items() if 'm1' in k.lower() and val > 0.5)
    m2_in_port = sum(1 for k, val in w1_let_p.items() if 'm2' in k.lower() and val > 0.5)
    m2_in_rail = sum(1 for k, val in w1_let_r.items() if 'm2' in k.lower() and val > 0.5)
    
    results[fname] = {
        'D': D, 'Fmax': Fmax, 'Fmin': Fmin,
        'F1': F1, 'F2': F2,
        'n_second': n_second,
        'm1_second': m1_second, 'm2_second': m2_second,
        'n1_second': n1_second, 'n2_second': n2_second,
        'n1_in_port': n1_in_port, 'n1_in_rail': n1_in_rail,
        'n2_in_port': n2_in_port, 'n2_in_rail': n2_in_rail,
        'm1_in_port': m1_in_port, 'm1_in_rail': m1_in_rail,
        'm2_in_port': m2_in_port, 'm2_in_rail': m2_in_rail,
        'n1_second_containers': [k for k in v if k.startswith('D2n1[') and v[k] > 0],
        'n2_second_containers': [k for k in v if k.startswith('D2n2[') and v[k] > 0],
    }

# Print comparison
sep = '=' * 100
print(sep)
print("GUROBI OPTIMAL SOLUTIONS COMPARISON (example_bigger2.dat)")
print(sep)

header = f"{'Metric':<35} {'4080':<12} {'4098':<12} {'4104':<12} {'4134':<12} {'4236':<12}"
print(header)
print('-' * len(header))

rows = [
    ('D (Total Distance)', lambda r: f"{r['D']:.0f}"),
    ('Fmax (Max Yard Load)', lambda r: f"{r['Fmax']:.0f}"),
    ('Fmin (Min Yard Load)', lambda r: f"{r['Fmin']:.0f}"),
    ('F1 (Port Yard Load)', lambda r: f"{r['F1']:.0f}"),
    ('F2 (Rail Yard Load)', lambda r: f"{r['F2']:.0f}"),
    ('Total Second Positions', lambda r: f"{r['n_second']}"),
    ('  M1 Second Positions', lambda r: f"{r['m1_second']}"),
    ('  M2 Second Positions', lambda r: f"{r['m2_second']}"),
    ('  N1 Second Positions', lambda r: f"{r['n1_second']}"),
    ('  N2 Second Positions', lambda r: f"{r['n2_second']}"),
    ('N1 in Port', lambda r: f"{r['n1_in_port']}"),
    ('N1 in Rail', lambda r: f"{r['n1_in_rail']}"),
    ('N2 in Port', lambda r: f"{r['n2_in_port']}"),
    ('N2 in Rail', lambda r: f"{r['n2_in_rail']}"),
    ('M1 in Port', lambda r: f"{r['m1_in_port']}"),
    ('M1 in Rail', lambda r: f"{r['m1_in_rail']}"),
    ('M2 in Port', lambda r: f"{r['m2_in_port']}"),
    ('M2 in Rail', lambda r: f"{r['m2_in_rail']}"),
]

for label, fn in rows:
    vals = [fn(results[f]) for f in files]
    print(f"{label:<35} {vals[0]:<12} {vals[1]:<12} {vals[2]:<12} {vals[3]:<12} {vals[4]:<12}")

# Detailed second position analysis
print()
print(sep)
print("DETAILED SECOND POSITION ANALYSIS")
print(sep)

# N1 second position containers
print()
print("N1 containers with SECOND positions:")
for fname in files:
    n1_sec = results[fname]['n1_second_containers']
    if n1_sec:
        oids = sorted([int(re.search(r'\d+', k).group()) for k in n1_sec])
        print(f"  {fname}: N1 oids = {oids}")

print()
print("N2 containers with SECOND positions:")
for fname in files:
    n2_sec = results[fname]['n2_second_containers']
    if n2_sec:
        oids = sorted([int(re.search(r'\d+', k).group()) for k in n2_sec])
        print(f"  {fname}: N2 oids = {oids}")

# M-type rail distribution analysis
print()
print(sep)
print("M-TYPE POSITION DISTRIBUTION")
print(sep)
for fname in files:
    r = results[fname]
    m1_total = r['m1_in_port'] + r['m1_in_rail']
    m2_total = r['m2_in_port'] + r['m2_in_rail']
    print(f"  {fname}:")
    print(f"    M1: port={r['m1_in_port']}, rail={r['m1_in_rail']} (total {m1_total})")
    print(f"    M2: port={r['m2_in_port']}, rail={r['m2_in_rail']} (total {m2_total})")
