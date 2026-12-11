#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unpickle the 68-TEU env via a stub class (no torch/numpy needed) and recompute
time-resolved per-yard (P/R) peak slot utilization."""
import os, sys, pickle, types

HERE = os.path.dirname(os.path.abspath(__file__))

# Build a stub 'ppo' module so unpickling finds YardEnvPPO without importing torch.
stub = types.ModuleType("ppo")

# Also stub torch (in case anything references it during unpickling).
torch_stub = types.ModuleType("torch")
sys.modules["torch"] = torch_stub

class YardEnvPPO:
    __module__ = "ppo"
    def post_repair(self):
        pass
    def _all_positions(self):
        # prefer explicit attribute; fall back to reconstruction if needed
        return getattr(self, "positions", None) or getattr(self, "_all_positions_cached", [])
stub.YardEnvPPO = YardEnvPPO
sys.modules["ppo"] = stub

with open(os.path.join(HERE, "_dbg_env.pkl"), "rb") as f:
    env = pickle.load(f)

keys = list(env.__dict__.keys())
print("env attr keys:", keys)

# Locate positions and occupancy
pos_attr = None
for k in keys:
    v = env.__dict__[k]
    if isinstance(v, (list, tuple)) and len(v) and isinstance(v[0], (tuple, list)) and len(v[0]) >= 3:
        # candidate: list of (yard,i,j,k) or (yard,i,j)
        sample = v[0]
        if sample[0] in ("P", "R"):
            pos_attr = k
            print(f"  positions candidate attr={k}, n={len(v)}, sample={v[0]}")
occ = env.__dict__.get("occupancy")
print("occupancy type:", type(occ), "n keys:", len(occ) if occ else 0)

# If _all_positions returned something usable:
all_pos = env._all_positions()
if not all_pos:
    # try to derive positions from occupancy keys
    if occ:
        all_pos = list(occ.keys())
        print("  derived positions from occupancy keys, n=", len(all_pos))
print("all_pos n=", len(all_pos) if all_pos else 0)

P_pos = [p for p in all_pos if p[0] == "P"]
R_pos = [p for p in all_pos if p[0] == "R"]
print(f"总位置={len(all_pos)}  P={len(P_pos)}  R={len(R_pos)}")

def active_count(pos_list, t):
    n = 0
    for p in pos_list:
        for a, l in occ.get(p, []):
            if a <= t < l:
                n += 1
                break
    return n

times = []
for cal in occ.values():
    for a, l in cal:
        times.extend([a, l])
lo, hi = min(times), max(times)
peakP = peakR = 0
peakP_t = peakR_t = None
for t in range(int(lo), int(hi) + 1):
    cp = active_count(P_pos, t)
    cr = active_count(R_pos, t)
    if cp > peakP:
        peakP, peakP_t = cp, t
    if cr > peakR:
        peakR, peakR_t = cr, t

utilP = 100.0 * peakP / len(P_pos) if P_pos else 0
utilR = 100.0 * peakR / len(R_pos) if R_pos else 0
print(f"[按位置 含两层] 港口堆场 P: 峰值 {peakP}/{len(P_pos)} @ t={peakP_t} -> {utilP:.1f}%")
print(f"[按位置 含两层] 铁路堆场 R: 峰值 {peakR}/{len(R_pos)} @ t={peakR_t} -> {utilR:.1f}%")

# Variant B: stack-level (yard,i,j) occupied if layer1 OR layer2 active at t
P_stacks = set((p[0], p[1], p[2]) for p in P_pos)
R_stacks = set((p[0], p[1], p[2]) for p in R_pos)
def active_stacks(stack_set, t):
    n = 0
    for s in stack_set:
        occ_any = False
        for k in (1, 2):
            for a, l in occ.get((s[0], s[1], s[2], k), []):
                if a <= t < l:
                    occ_any = True
                    break
            if occ_any:
                break
        if occ_any:
            n += 1
    return n
pkP = pkR = 0
for t in range(int(lo), int(hi) + 1):
    cp = active_stacks(P_stacks, t)
    cr = active_stacks(R_stacks, t)
    if cp > pkP: pkP = cp
    if cr > pkR: pkR = cr
print(f"[按栈 不分层] 港口 P: 峰值 {pkP}/{len(P_stacks)} -> {100.0*pkP/len(P_stacks):.1f}%")
print(f"[按栈 不分层] 铁路 R: 峰值 {pkR}/{len(R_stacks)} -> {100.0*pkR/len(R_stacks):.1f}%")
print(f"稿件声称: 港口 78.4%, 铁路 65.2%")
