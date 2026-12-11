# -*- coding: utf-8 -*-
"""统计各种子可行解的目标函数分量: 距离成本 D 与箱区极差 F6 (与报告口径一致)"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from ppo import YardEnvPPO
from ppo_data import DataLoader

DAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "example_bigger2.dat")

def rollout(data, seed):
    random.seed(seed); np.random.seed(seed)
    env = YardEnvPPO()
    env.reset(data)
    steps = 0
    while env.idx < len(env.containers) and steps < 5000:
        mask = env.compute_action_mask(env.state)
        legal = np.flatnonzero(mask)
        if legal.size == 0:
            env.phase = 1; env.idx += 1
            env.state = env._build_state()
            steps += 1
            continue
        a = int(random.choice(legal.tolist()))
        env.step(a)
        steps += 1
    env.post_repair()
    return env

def total_distance(env):
    data = env.data
    D = 0.0
    for idx, c in enumerate(env.containers):
        t = c.get("type")
        first = env.assignments.get((idx, 1))
        second = env.assignments.get((idx, 2))
        if first is None:
            continue
        inst = first[0]
        cal = second[0] if second else None
        d_first = d_mid = d_final = 0.0
        if t == "N1":
            d_first = env._lookup_distance(data["Dship_to_p" if inst[0]=="P" else "Dship_to_r"], inst)
        elif t == "N2":
            d_first = env._lookup_distance(data["Dtrain_to_p" if inst[0]=="P" else "Dtrain_to_r"], inst)
        # M 类第一段为已在位, 无入场距离
        if cal is not None:
            if inst[0] == "P" and cal[0] == "R":
                d_mid = float(data.get("Dp_to_r", {}).get((inst[1],inst[2],cal[1],cal[2]), 0.0))
            elif inst[0] == "R" and cal[0] == "P":
                d_mid = float(data.get("Dr_to_p", {}).get((inst[1],inst[2],cal[1],cal[2]), 0.0))
        last = cal if cal is not None else inst
        if t in ("N1", "M1"):
            d_final = env._lookup_distance(data["Dp_to_train" if last[0]=="P" else "Dr_to_train"], last)
        else:
            d_final = env._lookup_distance(data["Dp_to_ship" if last[0]=="P" else "Dr_to_ship"], last)
        D += d_first + d_mid + d_final
    return D

def main():
    loader = DataLoader()
    data = loader.load_example6C(DAT)
    for seed in (0, 1, 2, 42, 123):
        env = rollout(data, seed)
        six = env.six_metrics()
        feas = all(six[k] == 0 for k in ("C21","C23","C24","unassigned","formula_fail","init_mismatch"))
        D = total_distance(env)
        f6 = env._compute_F6()
        print(f"seed={seed}: D={D:.1f} F6={f6} feasible={feas}")

if __name__ == "__main__":
    main()
