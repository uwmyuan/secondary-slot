#!/usr/bin/env python
"""
Strategic comparison of Gurobi optimal solutions for example_bigger2.dat.
Focus: extractable metrics for ALNS strategy analysis.
"""
import re, os

base = r"c:\Users\admin\WorkBuddy\container\alns0610new\mod0610"
files = [
    ("4080", "bigD+20F=4080+20X0=4080.yml"),
    ("4098", "bigD+20F=4098+20X0=4098.yml"),
    ("4104", "bigD+20F=4104+20X0=4104.yml"),
    ("4134", "bigD+20F=4134+20X0=4134 (2).yml"),
    ("4236", "bigD+20F=4236+20X0=4236 (2).yml"),
]

def parse(path):
    v = {}
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'    (\S+):$', line)
        if m:
            var = m.group(1)
            if i+1 < len(lines) and 'Value:' in lines[i+1]:
                vm = re.match(r'      Value: (\S+)', lines[i+1])
                if vm:
                    v[var] = float(vm.group(1))
                    i += 2
                    continue
        i += 1
    return v

# === D2 (second position distance) based analysis ===
# D2m1[n], D2m2[n], D2n1[n], D2n2[n] > 0 means second position exists

print("=" * 100)
print("GUROBI vs ALNS STRATEGY ANALYSIS")
print("=" * 100)

results = {}
for label, fname in files:
    path = os.path.join(base, fname)
    v = parse(path)
    D = int(v.get('D', 0))
    
    # Extract second position containers from D2* variables
    d2m1 = sorted([int(re.search(r'\d+', k).group()) for k in v if k.startswith('D2m1[') and v[k] > 0])
    d2m2 = sorted([int(re.search(r'\d+', k).group()) for k in v if k.startswith('D2m2[') and v[k] > 0])
    d2n1 = sorted([int(re.search(r'\d+', k).group()) for k in v if k.startswith('D2n1[') and v[k] > 0])
    d2n2 = sorted([int(re.search(r'\d+', k).group()) for k in v if k.startswith('D2n2[') and v[k] > 0])
    
    # M1 second: raw OID from D2m1[n] where n is M1 oid (1-12)
    # M2 second: raw OID from D2m2[n] where n is M2 oid (1-12)
    # N1 second: raw OID from D2n1[n] where n = N1_oid (1-22)
    # N2 second: raw OID from D2n2[n] where n = N2_oid (1-22)
    
    # Get departure times for M-type
    t1m_imp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1m_imp_le[')}
    t1m_exp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1m_exp_le[')}
    
    # Get arrival times for N-type
    t1n_imp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1n_imp_ar[')}
    t1n_imp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1n_imp_le[')}
    t1n_exp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1n_exp_ar[')}
    t1n_exp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t1n_exp_le[')}
    
    # Get second position times
    t2m_imp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2m_imp_le[')}
    t2m_imp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2m_imp_ar[')}
    t2m_exp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2m_exp_le[')}
    t2m_exp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2m_exp_ar[')}
    t2n_imp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2n_imp_le[')}
    t2n_imp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2n_imp_ar[')}
    t2n_exp_le = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2n_exp_le[')}
    t2n_exp_ar = {int(re.search(r'\d+', k).group()): v[k] for k in v if k.startswith('t2n_exp_ar[')}
    
    # Calculate D contributions
    d1n1 = sum(v[k] for k in v if k.startswith('D1n1['))
    d1n2 = sum(v[k] for k in v if k.startswith('D1n2['))
    d2_total = sum(v[k] for k in v if k.startswith('D2') and v[k] > 0)
    d3_total = sum(v[k] for k in v if k.startswith('D3') and v[k] > 0)
    d_m1 = sum(v[k] for k in v if k.startswith('Dm1['))
    d_m2 = sum(v[k] for k in v if k.startswith('Dm2['))
    d_n1 = sum(v[k] for k in v if k.startswith('Dn1['))
    d_n2 = sum(v[k] for k in v if k.startswith('Dn2['))
    
    # Check D = D1 + D2 + D3 + D_m + D_n verification
    d_calc = d1n1 + d1n2 + d2_total + d3_total + d_m1 + d_m2 + d_n1 + d_n2
    
    results[label] = {
        'D': D,
        'd1n1': d1n1, 'd1n2': d1n2,
        'd2_total': d2_total, 'd3_total': d3_total,
        'd_m': d_m1 + d_m2, 'd_n': d_n1 + d_n2,
        'd_calc': d_calc,
        'm1_sec': d2m1, 'm2_sec': d2m2,
        'n1_sec': d2n1, 'n2_sec': d2n2,
        'n_second_total': len(d2m1)+len(d2m2)+len(d2n1)+len(d2n2),
        't1m_imp_le': t1m_imp_le,
        't1m_exp_le': t1m_exp_le,
        't1n_imp_ar': t1n_imp_ar,
        't1n_imp_le': t1n_imp_le,
        't1n_exp_ar': t1n_exp_ar,
        't1n_exp_le': t1n_exp_le,
    }

# Print D component comparison
print(f"\n{'Component':<30}", end='')
for label, _ in files:
    print(f"{'D='+label:<20}", end='')
print()
print('-' * 100)

d_rows = [
    ('D (Total)', lambda r: f"{r['D']:.0f}"),
    ('D1n1 (N1 1st)', lambda r: f"{r['d1n1']:.0f}"),
    ('D1n2 (N2 1st)', lambda r: f"{r['d1n2']:.0f}"),
    ('D2 (2nd pos)', lambda r: f"{r['d2_total']:.0f}"),
    ('D3 (3rd leg)', lambda r: f"{r['d3_total']:.0f}"),
    ('Dm (M 1st)', lambda r: f"{r['d_m']:.0f}"),
    ('Dn (N first leg)', lambda r: f"{r['d_n']:.0f}"),
    ('Verify sum', lambda r: f"{r['d_calc']:.0f}"),
    ('', None),
    ('Total 2nd pos', lambda r: f"{r['n_second_total']}"),
    ('  M1 second', lambda r: f"{len(r['m1_sec'])} ({','.join(map(str,r['m1_sec']))})"),
    ('  M2 second', lambda r: f"{len(r['m2_sec'])} ({','.join(map(str,r['m2_sec']))})"),
    ('  N1 second', lambda r: f"{len(r['n1_sec'])} (oids {','.join(map(str,r['n1_sec']))})"),
    ('  N2 second', lambda r: f"{len(r['n2_sec'])} (oids {','.join(map(str,r['n2_sec']))})"),
]
for label, fn in d_rows:
    if fn is None:
        print()
        continue
    vals = [fn(results[lab]) for lab, _ in files]
    print(f"{label:<30} ", end='')
    for v in vals:
        print(f"{v:<20}", end='')
    print()

# === ANALYSIS OF M1 departure times (with vs without second) ===
print()
print("=" * 100)
print("M-TYPE DEPARTURE TIME ANALYSIS")
print("=" * 100)
print()

for label, fname in files:
    r = results[label]
    print(f"\n--- D={label} ---")
    
    # M1 departure times
    print("  M1 dep times (t1m_imp_le):")
    for oid in range(1, 13):
        dep = r['t1m_imp_le'].get(oid, None)
        has_sec = oid in r['m1_sec']
        dep_str = f"{dep:.0f}" if dep is not None else "N/A"
        print(f"    M1[{oid}]: dep={dep_str}{' [2nd]' if has_sec else ''}")
    
    # M2 departure times
    print("  M2 dep times (t1m_exp_le):")
    for oid in range(1, 13):
        dep = r['t1m_exp_le'].get(oid, None)
        has_sec = oid in r['m2_sec']
        dep_str = f"{dep:.0f}" if dep is not None else "N/A"
        print(f"    M2[{oid}]: dep={dep_str}{' [2nd]' if has_sec else ''}")

print()
print("=" * 100)
print("N-TYPE SECOND POSITION PATTERN ANALYSIS")
print("=" * 100)
print()

# Which N1/N2 consistently have/not have second positions across all solutions
n1_all_sec = set.intersection(*[set(r['n1_sec']) for r in results.values()])
n1_none_sec = set(range(1,23)) - set.intersection(*[set(r['n1_sec']) for r in results.values()])
n2_all_sec = set.intersection(*[set(r['n2_sec']) for r in results.values()])
n2_none_sec = set(range(1,23)) - set.intersection(*[set(r['n2_sec']) for r in results.values()])

print(f"N1 containers with second position in ALL solutions:")
print(f"  oids = {sorted(n1_all_sec)}")
print(f"N1 containers WITHOUT second in ANY solution:")
print(f"  oids = {sorted(n1_none_sec)}")
print()
print(f"N2 containers with second position in ALL solutions:")
print(f"  oids = {sorted(n2_all_sec)}")
print(f"  (all 22 N2 have second positions in all solutions)")
print()
print(f"N1 second position COUNT per solution:")
for label, fname in files:
    r = results[label]
    print(f"  D={label}: {len(r['n1_sec'])} N1 second positions ({','.join(map(str,r['n1_sec']))})")

# === N1 ARRIVAL/DEPARTURE TIME ANALYSIS ===
print()
print("=" * 100)
print("N1 ARRIVAL/DEPARTURE CORRELATION WITH SECOND POSITION")
print("=" * 100)
print()

for label, fname in files:
    r = results[label]
    print(f"\n--- D={label} ---")
    print(f"  {'OID':<5} {'Arrival':<10} {'Departure':<12} {'Has 2nd':<10} {'Dep-Arr':<10}")
    for oid in range(1, 23):
        arr = r['t1n_imp_ar'].get(oid, None)
        dep = r['t1n_imp_le'].get(oid, None)
        has_sec = oid in r['n1_sec']
        if arr and dep:
            gap = dep - arr
            print(f"  {oid:<5} {arr:<10.0f} {dep:<12.0f} {'YES' if has_sec else 'no':<10} {gap:<10.0f}")
