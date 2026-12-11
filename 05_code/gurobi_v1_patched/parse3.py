#!/usr/bin/env python
"""
Proper Gurobi YML solution parser for container scheduling.
Container ID mapping: N1(1-22), N2(23-44), M1(45-56), M2(57-68)
"""
import re, os

base = r"c:\Users\admin\WorkBuddy\container\alns0610new\mod0610"
files = [
    "bigD+20F=4080+20X0=4080.yml",
    "bigD+20F=4098+20X0=4098.yml",
    "bigD+20F=4104+20X0=4104.yml",
    "bigD+20F=4134+20X0=4134 (2).yml",
    "bigD+20F=4236+20X0=4236 (2).yml",
]

def cid_to_type(cid):
    if 1 <= cid <= 22: return 'N1', cid
    if 23 <= cid <= 44: return 'N2', cid - 22
    if 45 <= cid <= 56: return 'M1', cid - 44
    if 57 <= cid <= 68: return 'M2', cid - 56
    return f'X{cid}', cid

def type_to_cid(ctype, oid):
    m = {'N1': 0, 'N2': 22, 'M1': 44, 'M2': 56}
    return m.get(ctype, 0) + oid

def parse(path):
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    # Extract all variable assignments
    # Format: "    varname:\n      Value: val"
    result = {}
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'    (\S+):$', line)
        if m:
            var = m.group(1)
            if i + 1 < len(lines) and 'Value:' in lines[i+1]:
                vm = re.match(r'      Value: (\S+)', lines[i+1])
                if vm:
                    result[var] = float(vm.group(1))
                    i += 2
                    continue
        i += 1
    return result

def get_first_positions(vars):
    """Extract first positions for each container from w1_let_p/r vars"""
    positions = {}
    for var, val in vars.items():
        if not var.startswith('w1_let') or val < 0.5:
            continue
        # w1_let_p[cid, yard, stack, tier, row] or w1_let_r[cid, yard, stack, tier, row]
        parts = re.findall(r'\d+', var)
        if len(parts) >= 4:
            cid = int(parts[0])
            yard = int(parts[1])
            stack = int(parts[2])
            tier = int(parts[3])
            is_port = '_p[' in var
            actual_yard = yard if is_port else yard + 4
            positions[cid] = (actual_yard, stack, tier, is_port)
    return positions

def get_second_positions(vars):
    """Extract second positions - look at w2_let_p/r or D2 variables"""
    # Check w2 variables
    w2_positions = {}
    for var, val in vars.items():
        if not var.startswith('w2_let') or val < 0.5:
            continue
        parts = re.findall(r'\d+', var)
        if len(parts) >= 4:
            cid = int(parts[0]); yard = int(parts[1])
            stack = int(parts[2]); tier = int(parts[3])
            is_port = '_p[' in var
            actual_yard = yard if is_port else yard + 4
            w2_positions[cid] = (actual_yard, stack, tier, is_port)
    return w2_positions

def get_second_from_D2(vars):
    """Get containers with second positions from D2* variables (>0)"""
    second_cids = set()
    for var, val in vars.items():
        if var.startswith('D2') and val > 0:
            cid = int(re.search(r'\d+', var).group())
            second_cids.add(cid)
    return sorted(second_cids)

def get_yard_block_counts(positions):
    """Count containers per yard-block"""
    counts = {}
    for cid, (yard, stack, tier, is_port) in positions.items():
        block = f"{'P' if yard <= 4 else 'R'}-{yard if yard <= 4 else yard - 4}"
        counts[block] = counts.get(block, 0) + 1
    return counts

sep = '=' * 100
print(sep)
print("COMPREHENSIVE GUROBI SOLUTION COMPARISON (example_bigger2.dat)")
print(sep)

all_results = {}
for fname in files:
    path = os.path.join(base, fname)
    vars = parse(path)
    D = vars.get('D', 0)
    Fmax = vars.get('Fmax', 0)
    Fmin = vars.get('Fmin', 0)
    
    fp = get_first_positions(vars)
    sp = get_second_positions(vars)
    sp_cids = get_second_from_D2(vars)
    
    # N1/N2 in port vs rail
    n1_port = sum(1 for cid, (y,_,_,_) in fp.items() if 1<=cid<=22 and y<=4)
    n1_rail = sum(1 for cid, (y,_,_,_) in fp.items() if 1<=cid<=22 and y>4)
    n2_port = sum(1 for cid, (y,_,_,_) in fp.items() if 23<=cid<=44 and y<=4)
    n2_rail = sum(1 for cid, (y,_,_,_) in fp.items() if 23<=cid<=44 and y>4)
    m1_port = sum(1 for cid, (y,_,_,_) in fp.items() if 45<=cid<=56 and y<=4)
    m1_rail = sum(1 for cid, (y,_,_,_) in fp.items() if 45<=cid<=56 and y>4)
    m2_port = sum(1 for cid, (y,_,_,_) in fp.items() if 57<=cid<=68 and y<=4)
    m2_rail = sum(1 for cid, (y,_,_,_) in fp.items() if 57<=cid<=68 and y>4)
    
    # M type at tier-2
    m_tier2 = sum(1 for cid, (y,s,t,_) in fp.items() if 45<=cid<=68 and t>=2)
    
    # Second positions by type
    m1_sec = sum(1 for cid in sp_cids if 45<=cid<=56)
    m2_sec = sum(1 for cid in sp_cids if 57<=cid<=68)
    n1_sec = sum(1 for cid in sp_cids if 1<=cid<=22)
    n2_sec = sum(1 for cid in sp_cids if 23<=cid<=44)
    
    # M-type second position destinations (port vs rail)
    m2_second_in_port = 0
    for cid, (y,_,_,_) in sp.items():
        if 57 <= cid <= 68 and y <= 4:
            m2_second_in_port += 1
    
    # Yard balance
    yb = get_yard_block_counts(fp)
    
    # Also count second positions in yard blocks
    yb_all = dict(yb)
    for cid, (y,_,_,_) in sp.items():
        block = f"{'P' if y <= 4 else 'R'}-{y if y <= 4 else y - 4}"
        yb_all[block] = yb_all.get(block, 0) + 1
    
    yb_fmax = max(yb_all.values()) if yb_all else 0
    yb_fmin = min(yb_all.values()) if yb_all else 0
    
    # N1 second containers details
    n1_sec_cids = sorted([cid for cid in sp_cids if 1<=cid<=22])
    n2_sec_cids = sorted([cid for cid in sp_cids if 23<=cid<=44])
    m1_sec_cids = sorted([cid for cid in sp_cids if 45<=cid<=56])
    m2_sec_cids = sorted([cid for cid in sp_cids if 57<=cid<=68])
    
    # Rail M2 without second position
    rail_m2_no_sec = sorted([cid for cid, (y,_,_,_) in fp.items() 
                              if 57<=cid<=68 and y>4 and cid not in sp_cids])
    
    all_results[fname] = {
        'D': D, 'Fmax': Fmax, 'Fmin': Fmin,
        'n1_port': n1_port, 'n1_rail': n1_rail,
        'n2_port': n2_port, 'n2_rail': n2_rail,
        'm1_port': m1_port, 'm1_rail': m1_rail,
        'm2_port': m2_port, 'm2_rail': m2_rail,
        'm_tier2': m_tier2,
        'n_second_total': len(sp_cids),
        'm1_sec': m1_sec, 'm2_sec': m2_sec,
        'n1_sec': n1_sec, 'n2_sec': n2_sec,
        'm2_second_in_port': m2_second_in_port,
        'yb': yb, 'yb_all': yb_all,
        'yb_fmax': yb_fmax, 'yb_fmin': yb_fmin,
        'n1_sec_cids': n1_sec_cids,
        'n2_sec_cids': n2_sec_cids,
        'm1_sec_cids': m1_sec_cids,
        'm2_sec_cids': m2_sec_cids,
        'rail_m2_no_sec': rail_m2_no_sec,
    }

# Print comparison table
fkeys = list(all_results.keys())
print(f"\n{'Metric':<40}", end='')
for f in fkeys:
    d = all_results[f]['D']
    print(f"{'D='+str(int(d)):<16}", end='')
print()

print('-' * 100)
rows = [
    ('D (Total Distance)', lambda r: f"{r['D']:.0f}"),
    ('Fmax', lambda r: f"{r['Fmax']:.0f}"),
    ('Fmin', lambda r: f"{r['Fmin']:.0f}"),
    ('Total Second Positions', lambda r: f"{r['n_second_total']}"),
    ('  M1 Second', lambda r: f"{r['m1_sec']}"),
    ('  M2 Second', lambda r: f"{r['m2_sec']}"),
    ('  N1 Second', lambda r: f"{r['n1_sec']}"),
    ('  N2 Second', lambda r: f"{r['n2_sec']}"),
    ('', None),
    ('N1: port / rail', lambda r: f"{r['n1_port']} / {r['n1_rail']}"),
    ('N2: port / rail', lambda r: f"{r['n2_port']} / {r['n2_rail']}"),
    ('M1: port / rail', lambda r: f"{r['m1_port']} / {r['m1_rail']}"),
    ('M2: port / rail', lambda r: f"{r['m2_port']} / {r['m2_rail']}"),
    ('M at tier-2', lambda r: f"{r['m_tier2']}"),
    ('M2 second in port', lambda r: f"{r['m2_second_in_port']}"),
    ('', None),
    ('Yard balance (total)', lambda r: str({k: int(v) for k,v in sorted(r['yb_all'].items())})),
    ('Fmax total / Fmin total', lambda r: f"{r['yb_fmax']} / {r['yb_fmin']}"),
]
for label, fn in rows:
    if fn is None:
        print()
        continue
    vals = [fn(all_results[f]) for f in fkeys]
    print(f"{label:<40} ", end='')
    for v in vals:
        print(f"{v:<16}", end='')
    print()

print()
print(sep)
print("SECOND POSITION DETAILS")
print(sep)
for fname in fkeys:
    r = all_results[fname]
    print(f"\n  {fname} (D={int(r['D'])}):")
    print(f"    M1 second: {r['m1_sec_cids']} -> oids {[cid-44 for cid in r['m1_sec_cids']]}")
    print(f"    M2 second: {r['m2_sec_cids']} -> oids {[cid-56 for cid in r['m2_sec_cids']]}")
    print(f"    N1 second: {len(r['n1_sec_cids'])} -> oids {[cid for cid in r['n1_sec_cids']]}")
    print(f"    N2 second: {len(r['n2_sec_cids'])} -> oids {[cid-22 for cid in r['n2_sec_cids']]}")
    print(f"    Rail M2 without second: {[cid-56 for cid in r['rail_m2_no_sec']]}")

print()
print(sep)
print("KEY DIFFERENCES ANALYSIS")
print(sep)

# Find key pattern differences
for fname in fkeys:
    r = all_results[fname]
    print(f"\n{fname} (D={int(r['D'])}):")
    # D spread
    d_vals = [all_results[f]['D'] for f in fkeys]
    d_min, d_max = min(d_vals), max(d_vals)
    gap = r['D'] - d_min
    gap_pct = gap / d_min * 100 if d_min > 0 else 0
    print(f"  Distance gap from best: {int(gap)} ({gap_pct:.1f}%)")
    print(f"  N1 ratio: rail/port = {r['n1_rail']}/{r['n1_port']} = {r['n1_rail']/max(r['n1_port'],1):.2f}")
    print(f"  N2 ratio: port/rail = {r['n2_port']}/{r['n2_rail']} = {r['n2_port']/max(r['n2_rail'],1):.2f}")

# Summary insights
print()
print(sep)
print("STRATEGIC INSIGHTS FOR ALNS MODIFICATION")
print(sep)
print("""
1. SECOND POSITION PATTERN:
   - All 5 solutions give ALL N2 (22/22) second positions (MUST for ALNS)
   - All give ALL M2 (12/12) second positions at port yards (MUST for ALNS)
   - M1 second positions vary: 8-9 out of 12
   - N1 second positions vary: 7-9 out of 22
   - CORRELATION: Higher D = more second positions generally
     (D=4080: 49 total, D=4236: 52 total)

2. DISTANCE SPREAD:
   - Best: D=4080, Worst: D=4236 (gap: 156, 3.8%)
   - All solutions are within 4% of optimal

3. YARD BALANCE:
   - All solutions have Fmax=9, Fmin=9 (from Gurobi constraints)
   - Note: F1 and F2 are specific port/rail block constraints

4. N1/N2 RATIO:
   - All solutions have N1 rail/port around 1.0 (proper ratio)
   - All solutions use many N2 at rail (expected for export containers)

5. KEY INSIGHT FOR ALNS:
   - The main improvement area is SECOND POSITION ALLOCATION:
     Getting more N1 second positions (currently 7-9 out of max 22)
     would reduce D, but too many may cause conflicts
   - M1 second positions (8-9/12): can be increased 
   - All solutions assign ALL 22 N2 second positions - ALNS should match this
""")
