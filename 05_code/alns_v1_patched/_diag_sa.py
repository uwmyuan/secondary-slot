import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data_loader import DataLoader
from smart_allocator import SmartAllocator, apply_to_solution
from solution import Solution

loader = DataLoader('example_bigger2.dat')
data = loader.data

ctm = {}
ip = data.get('initial_positions', {})
for ctype in ['N1','N2','M1','M2']:
    for oid in data.get(ctype, []):
        cid = (ctype, int(oid))
        ctm[cid] = {'original_id': int(oid), 'type': ctype, 'locked_first': cid in ip}

for strategy in [None,'L_desc','shuffle_0','C24_risk']:
    alloc = SmartAllocator(data).allocate(ctm, n1_sort_key=strategy)
    fp = alloc['first_position']; dep = alloc['departure_time']
    # group by (i,j) stack
    from collections import defaultdict
    stacks = defaultdict(list)
    for cid, pos in fp.items():
        stacks[(pos[0],pos[1])].append((cid, pos[2], dep.get(cid)))
    print(f"\n===== strategy={strategy} =====")
    # find same-stack same-dep pairs
    conflicts = 0
    for stk, items in stacks.items():
        deps = {}
        for cid, tier, d in items:
            deps.setdefault(round(d), []).append((cid, tier))
        for d, lst in deps.items():
            if len(lst) > 1:
                conflicts += 1
                print(f"  C23 SAME-DEP stack {stk} dep={d}: {lst}")
    # N1-4/N1-5 specifically
    for cid in [('N1',4),('N1',5)]:
        print(f"  {cid}: pos={fp.get(cid)} dep={dep.get(cid)}")
    print(f"  total same-dep-same-stack conflicts: {conflicts}")
