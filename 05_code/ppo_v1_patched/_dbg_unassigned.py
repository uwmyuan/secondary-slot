"""诊断: 未分配 N 箱为何无法补插(直插/驱逐均失败)。"""
import os, sys, datetime, random
import numpy as np
import torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppo_train
from ppo_data import DataLoader
from ppo import YardEnvPPO

DAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "example_bigger2.dat"))
SEED = 0

def main():
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(
        DAT, episodes=80, search=False, logdir="results/ppo/_dbg_unassigned_tb",
        first_ratio=0.2, alpha_schedule=(0.1, 0.4),
        curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)
    best_sol = hist.get("best_solution")
    if best_sol is not None:
        env = best_sol[3]
    env.post_repair()
    print("MANUAL: 直接调用 _repair_unassigned_joint")
    env._repair_unassigned_joint()
    print("MANUAL: 之后 unassigned =", env.six_metrics()["unassigned"])
    six = env.six_metrics()
    print("六项硬指标:", six)
    n_idx = [i for i, c in enumerate(env.containers) if c.get("type") in ("N1", "N2")]
    un = [i for i in n_idx if (i, 1) not in env.assignments]
    print(f"未分配 N 索引: {un}")
    for idx in un:
        c = env.containers[idx]
        print(f"\n=== 未分配箱 idx={idx} type={c.get('type')} A={c.get('A')} L={c.get('L')} ===")
        # 统计可行候选与阻碍构成
        free = 0
        n_block = 0
        m_block = 0
        for p in env._all_positions():
            t_ar, t_le = env._compute_times(c, p)
            if not env._time_feasible(c, t_ar, t_le):
                continue
            blk = env._blockers_at(p, t_ar, t_le)
            if blk is None:
                m_block += 1
                continue
            if not blk:
                free += 1
                continue
            types = [env.containers[b].get("type") for b, _ in blk]
            if any(t in ("M1", "M2") for t in types):
                m_block += 1
            else:
                n_block += 1
        print(f"  时间可行候选中: 全空槽(free)={free}, 阻碍含M(不可驱逐)={m_block}, 阻碍全N(可驱逐)={n_block}")
        # 直接再调一次 evict 修复, 看返回值与是否真被放置
        res = env._reinsert_first_evict(idx, c)
        print(f"  >> _reinsert_first_evict({idx}) 返回={res}; 放置后 (idx,1)存在? {(idx,1) in env.assignments}")
        # 手动完整模拟: 将 idx=28 放到其首个全N候选位, 看驱逐+重插哪步失败
        for p in env._all_positions():
            t_ar, t_le = env._compute_times(c, p)
            if not env._time_feasible(c, t_ar, t_le):
                continue
            blk = env._blockers_at(p, t_ar, t_le)
            all_n = bool(blk) and all(env.containers[b].get("type") in ("N1", "N2") for b, _ in blk)
            if all_n and p[3] == 1:
                print(f"    手动模拟 idx={idx} -> 候选 {p} t=[{t_ar},{t_le}] 阻碍={blk}")
                saved = {}
                for b, ph in blk:
                    saved[(b, ph)] = env._remove_assignment(b, ph)
                print(f"      驱逐后_state_valid={env._state_valid(p, t_ar, t_le)}")
                env.assignments[(idx, 1)] = (p, t_ar, t_le)
                env._apply_occupancy(p, t_ar, t_le)
                env._update_workload6(p)
                env._assign_list.append((idx, 1, p, t_ar, t_le))
                for b, ph in blk:
                    bc = env.containers[b]
                    r = env._reinsert_first_evict(b, bc, 1, 4)
                    print(f"      重插被驱逐箱 {b} -> {r}; 现 (b,1)存在? {(b, 1) in env.assignments}")
                # 还原(调试用)
                env._remove_assignment(idx, 1)
                for (b, ph), rec in saved.items():
                    if rec is not None:
                        env.assignments[(b, ph)] = (rec[0], rec[1], rec[2])
                        env._apply_occupancy(rec[0], rec[1], rec[2])
                break
    return 0

if __name__ == "__main__":
    sys.exit(main())
