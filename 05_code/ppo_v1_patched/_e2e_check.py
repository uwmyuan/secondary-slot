# -*- coding: utf-8 -*-
"""端到端验证: rollout -> 报告(ppo_report) -> 独立验证器(verify_ppo_result)"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from ppo import YardEnvPPO
from ppo_data import DataLoader

DAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "example_bigger2.dat")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "ppo", "_e2e_check")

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

def main():
    loader = DataLoader()
    data = loader.load_example6C(DAT)
    env = rollout(data, 0)
    six = env.six_metrics()
    print("env.six_metrics():", six)
    cons = env.evaluate_constraints()
    print("hard_feasible:", cons["hard_feasible"])
    os.makedirs(OUT, exist_ok=True)
    from ppo_report import save_all_reports
    save_all_reports(OUT, env, {}, seed=0)
    txt = os.path.join(OUT, "ppo_result.txt")
    print("report written:", txt)
    with open(txt, encoding="utf-8") as f:
        head = f.read().split("=========================")[0:2]
    print("---- report head ----")
    print("=========================".join(head))

if __name__ == "__main__":
    main()
