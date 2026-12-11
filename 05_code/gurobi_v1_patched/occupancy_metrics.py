#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Derive slot occupancy / peak yard utilization metrics from the instance .dat
files, and identify which formula reproduces the known 86.1% for the 68-TEU case."""
import re, sys

def parse_dat(path):
    txt = open(path, encoding='utf-8', errors='replace').read()
    d = {}
    def set1(name):
        m = re.search(r'set\s+' + name + r'\s*:=([^;]*);', txt)
        return [int(x) for x in m.group(1).split()] if m else []
    def param1(name):
        m = re.search(r'param\s+' + name + r'\s*:=([^;]*);', txt, re.S)
        out = {}
        for line in m.group(1).strip().splitlines():
            parts = line.split()
            if len(parts) == 2:
                out[int(parts[0])] = int(parts[1])
        return out
    def param_liein(name):
        # rows: t m1 i j k val  -> list of (m,i,j,k) with val=1
        m = re.search(r'param\s+' + name + r'\s*:=([^;]*);', txt, re.S)
        rows = []
        for line in m.group(1).strip().splitlines():
            p = line.split()
            if len(p) == 6 and int(p[5]) == 1:
                rows.append((int(p[1]), int(p[2]), int(p[3]), int(p[4])))
        return rows
    d['T'] = len(set1('Tother'))
    d['N1'] = set1('N1'); d['N2'] = set1('N2'); d['M1'] = set1('M1'); d['M2'] = set1('M2')
    d['Aimp'] = param1('Aimp'); d['Limp_n'] = param1('Limp_n')
    d['Aexp'] = param1('Aexp'); d['Lexp_n'] = param1('Lexp_n')
    d['Limp_m'] = param1('Limp_m'); d['Lexp_m'] = param1('Lexp_m')
    d['K1'] = len(set1('K1')); d['K2'] = len(set1('K2'))
    d['J1'] = len(set1('J1coast')) + len(set1('J1notcoast')); d['J2'] = len(set1('J2'))
    d['I1'] = len(set1('I1')); d['I2'] = len(set1('I2'))
    d['liein'] = {
        'M1_p': param_liein('w1_liein_p'), 'M1_r': param_liein('w1_liein_r'),
        'M2_p': param_liein('z1_liein_p'), 'M2_r': param_liein('z1_liein_r'),
    }
    return d

def windows(dat):
    """mandatory yard-presence windows per container (upper envelope: latest dep = L-2)."""
    w = []  # (yard_class, t_arr, t_dep)  yard_class in {'M','N1','N2'}
    for m in dat['M1']:
        w.append(('M', 0, dat['Limp_m'][m] - 2))
    for m in dat['M2']:
        w.append(('M', 0, dat['Lexp_m'][m] - 2))
    for n in dat['N1']:
        w.append(('N1', dat['Aimp'][n] + 1, dat['Limp_n'][n] - 2))
    for n in dat['N2']:
        w.append(('N2', dat['Aexp'][n] + 1, dat['Lexp_n'][n] - 2))
    return w

def peak_over_t(intervals, Tmax):
    cnt = [0] * (Tmax + 1)
    for a, b in intervals:
        for t in range(a, b + 1):
            cnt[t] += 1
    return max(cnt), cnt

def analyze(name, dat):
    T = dat['T']
    port_slots = dat['I1'] * dat['J1'] * dat['K1']
    rail_slots = dat['I2'] * dat['J2'] * dat['K2']
    total_slots = port_slots + rail_slots
    n_cont = len(dat['N1']) + len(dat['N2']) + len(dat['M1']) + len(dat['M2'])
    print(f"===== {name} =====")
    print(f"T={T}  containers={n_cont}  port={port_slots}  rail={rail_slots}  total={total_slots}")
    print(f"  static containers/slots = {n_cont}/{total_slots} = {n_cont/total_slots:.1%}")
    print(f"  liein: M1_p={len(dat['liein']['M1_p'])} M1_r={len(dat['liein']['M1_r'])} "
          f"M2_p={len(dat['liein']['M2_p'])} M2_r={len(dat['liein']['M2_r'])}")

    w = windows(dat)
    # overall peak
    tot_int = [(a, b) for _, a, b in w]
    pk, cnt = peak_over_t(tot_int, T)
    print(f"  [A] peak simultaneous yard containers = {pk} -> {pk}/{total_slots} = {pk/total_slots:.1%}")
    # time-average
    avg = sum(cnt) / (total_slots * (T + 1))
    print(f"  [B] time-averaged occupancy = {avg:.1%}")

    # per-yard, first-position envelopes:
    # port first-position set: M1 liein_p, M2 liein_p, N1 (ship->port->train)
    # rail first-position set: M1 liein_r, M2 liein_r, N2 (train->rail->ship)
    port_int = [(0, dat['Limp_m'][m] - 2) for m, *_ in dat['liein']['M1_p']] + \
               [(0, dat['Lexp_m'][m] - 2) for m, *_ in dat['liein']['M2_p']] + \
               [(dat['Aimp'][n] + 1, dat['Limp_n'][n] - 2) for n in dat['N1']]
    rail_int = [(0, dat['Limp_m'][m] - 2) for m, *_ in dat['liein']['M1_r']] + \
               [(0, dat['Lexp_m'][m] - 2) for m, *_ in dat['liein']['M2_r']] + \
               [(dat['Aexp'][n] + 1, dat['Lexp_n'][n] - 2) for n in dat['N2']]
    pkp, _ = peak_over_t(port_int, T)
    pkr, _ = peak_over_t(rail_int, T)
    print(f"  [C] peak port (first-position envelope) = {pkp}/{port_slots} = {pkp/port_slots:.1%}")
    print(f"  [D] peak rail (first-position envelope) = {pkr}/{rail_slots} = {pkr/rail_slots:.1%}")

    # variant: include cross-zone second positions at their latest windows (upper envelope)
    # M1 second in rail: [deinst+1 .. Limp_m-2] unknown deinst -> skip (optional)
    # N1 second in rail: [deinst+1 .. Limp_n-2]; N2 second in port similarly -> optional, skip
    # per-yard time-averaged
    pkp_cnt = [0]*(T+1); pkr_cnt = [0]*(T+1)
    for a,b in port_int:
        for t in range(a,b+1): pkp_cnt[t]+=1
    for a,b in rail_int:
        for t in range(a,b+1): pkr_cnt[t]+=1
    print(f"  [E] time-avg port = {sum(pkp_cnt)/(port_slots*(T+1)):.1%}   "
          f"time-avg rail = {sum(pkr_cnt)/(rail_slots*(T+1)):.1%}")
    # static initial occupancy at t=0
    print(f"  [F] t=0 occupancy: total={len(dat['liein']['M1_p'])+len(dat['liein']['M1_r'])+len(dat['liein']['M2_p'])+len(dat['liein']['M2_r'])}/{total_slots}"
          f"  port={len(dat['liein']['M1_p'])+len(dat['liein']['M2_p'])}/{port_slots}"
          f"  rail={len(dat['liein']['M1_r'])+len(dat['liein']['M2_r'])}/{rail_slots}")
    print()

small = parse_dat(r"C:\Users\admin\WorkBuddy\container\mod0610\example_small2.dat")
big = parse_dat(r"C:\Users\admin\WorkBuddy\container\mod0610\example_bigger2.dat")
analyze("24-TEU (example_small2)", small)
analyze("68-TEU (example_bigger2)", big)
