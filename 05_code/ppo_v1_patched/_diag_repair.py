# -*- coding: utf-8 -*-
"""诊断 seed=0 下 post_repair 为何无法修复 require_second 冲突箱"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from ppo import YardEnvPPO
from ppo_data import DataLoader

DAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "example_bigger2.dat")

def rollout_no_repair(data, seed):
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
    return env

def main():
    loader = DataLoader()
    data = loader.load_example6C(DAT)
    env = rollout_no_repair(data, 0)
    pending = [idx for idx, c in enumerate(env.containers)
               if c.get("require_second") and c.get("type") in ("M1", "M2")
               and (idx, 2) not in env.assignments]
    print("pending:", [(i, env.containers[i]["type"], env.containers[i].get("m_id")) for i in pending])
    for idx in pending:
        c = env.containers[idx]
        first = env.assignments.get((idx, 1))
        print(f"idx={idx} type={c['type']} L={c.get('L')} first={first}")
        win = env._leave_window_first(idx)
        print(f"  leave_window_first = {win}")
        fpos = first[0]
        yard, i, j, k = fpos
        print(f"  same-cell occupancy:")
        K_set = env.data.get("K1" if yard == "P" else "K2") or [1, 2]
        for kk in K_set:
            print(f"    k={kk}: {env.occupancy.get((yard, i, j, kk), [])}")
        n_plan_none = n_state_bad = n_block_none = n_block_empty = 0
        examples = []
        for p in env._all_positions():
            plan = env._plan_second(idx, c, p)
            if plan is None:
                if p[0] == ("R" if c["type"] in ("N1", "M1") else "P"):
                    n_plan_none += 1
                continue
            _, t_ar2, t_le2 = plan
            sv = env._state_valid(p, t_ar2, t_le2)
            if sv:
                print(f"  DIRECT OK?! p={p} plan={plan}")
                continue
            n_state_bad += 1
            blockers = env._blockers_at(p, t_ar2, t_le2)
            if blockers is None:
                n_block_none += 1
                if len(examples) < 5:
                    examples.append((p, plan, "blockers=None(M-first)"))
            elif not blockers:
                n_block_empty += 1
                if len(examples) < 5:
                    examples.append((p, plan, "blockers=[] state_invalid"))
            else:
                if len(examples) < 5:
                    examples.append((p, plan, f"blockers={blockers}"))
        print(f"  plan_none(target-yard)={n_plan_none} state_bad={n_state_bad} "
              f"block_none={n_block_none} block_empty={n_block_empty}")
        for p, plan, why in examples:
            print(f"    p={p} t_le1p={plan[0]:.2f} t_ar2={plan[1]:.2f} t_le2={plan[2]:.2f} -> {why}")
            # 细看 state_valid 失败原因
            _, t_ar2, t_le2 = plan
            yard2, i2, j2, k2 = p
            print(f"      cell occ k={k2}: {env.occupancy.get((yard2,i2,j2,k2),[])}")
            if k2 > 1:
                print(f"      cell occ k={k2-1}: {env.occupancy.get((yard2,i2,j2,k2-1),[])}")

if __name__ == "__main__":
    main()
