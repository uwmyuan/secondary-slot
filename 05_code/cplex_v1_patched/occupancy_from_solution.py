#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parse the Gurobi solution report and compute yard occupancy over time.
Goal: check whether peak occupancy reproduces the paper's 86.1% (68-TEU),
and obtain peak port-yard / rail-yard utilization for Table 1."""
import re, sys

def parse_report(path):
    txt = open(path, encoding='utf-8').read()
    # split into section blocks
    sections = {}
    cur = None
    for line in txt.splitlines():
        m = re.match(r'【(.+?)】', line)
        if m:
            cur = m.group(1); sections[cur] = []
        elif cur:
            sections[cur].append(line)
    cons = []  # (cls, idx, yard1, a1, d1, yard2, a2, d2)
    pat = re.compile(
        r'^(已堆存进口|已堆存出口|待分配出口|待分配进口)集装箱(\d+)：'
        r'初始箱位 (港口堆场|铁路堆场)（[\d,]+）\| 到达时刻 ([\d.]+) \| 离开时刻 ([\d.]+)'
        r'(?: \| 第二箱位 (港口堆场|铁路堆场)（[\d,]+）\| 到达时刻 ([\d.]+) \| 离开时刻 ([\d.]+)'
        r'| \| 第二箱位 \w*None)?')
    cls_map = {'已堆存进口': 'M1', '已堆存出口': 'M2', '待分配出口': 'N2', '待分配进口': 'N1'}
    for sec, lines in sections.items():
        for line in lines:
            m = pat.match(line.strip())
            if not m:
                continue
            cls = cls_map[m.group(1)]; idx = int(m.group(2))
            y1 = 'P' if m.group(3) == '港口堆场' else 'R'
            a1, d1 = float(m.group(4)), float(m.group(5))
            if m.group(6):
                y2 = 'P' if m.group(6) == '港口堆场' else 'R'
                a2, d2 = float(m.group(7)), float(m.group(8))
            else:
                y2, a2, d2 = None, None, None
            cons.append((cls, idx, y1, a1, d1, y2, a2, d2))
    return cons

def occupancy(cons, T, mode):
    """mode: 'half-open' occupy [a,d), 'closed' occupy [a,d], 'deinst' occupy [a,d+1)"""
    port = [0]*(T+2); rail = [0]*(T+2)
    for cls, idx, y1, a1, d1, y2, a2, d2 in cons:
        for (y, a, d) in [(y1, a1, d1)] + ([(y2, a2, d2)] if y2 else []):
            if mode == 'half-open': lo, hi = int(a), int(d)-1
            elif mode == 'closed':  lo, hi = int(a), int(d)
            else:                   lo, hi = int(a), int(d)
            for t in range(lo, hi+1):
                (port if y == 'P' else rail)[t] += 1
    tot = [port[t]+rail[t] for t in range(T+1)]
    return max(port), max(rail), max(tot)

def main(path, T, slots):
    cons = parse_report(path)
    print(f"{path}: parsed {len(cons)} containers")
    from collections import Counter
    print("  class counts:", Counter(c for c,*_ in cons))
    p, r, tot = slots
    for mode in ['half-open', 'closed']:
        mp, mr, mt = occupancy(cons, T, mode)
        print(f"  [{mode}] peak port={mp}/{p}={mp/p:.1%}  peak rail={mr}/{r}={mr/r:.1%}  peak total={mt}/{p+r}={mt/(p+r):.1%}")
    # detail: peak time and composition
    return cons

if __name__ == '__main__':
    main(r"C:\Users\admin\WorkBuddy\container\mod0610\prt_D+20F=20x1+3930=3950报告.txt",
         135, (48, 24, 72))
