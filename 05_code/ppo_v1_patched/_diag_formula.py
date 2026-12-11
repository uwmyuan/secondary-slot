"""诊断新结果的 formula_fail: 打印每个不通过的公式项, 定位根因。"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppo_train
from ppo_data import DataLoader

DAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "example_bigger2.dat"))
SEED = 0

def main():
    import random, numpy as np, torch
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)

    # 重跑短训练得到 env (与 verify 相同种子, 复现 best_sol)
    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(
        DAT, episodes=80, search=False, logdir="runs/diag",
        first_ratio=0.2, alpha_schedule=(0.1,0.4),
        curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)
    best_sol = hist.get("best_solution")
    if best_sol is not None:
        env = best_sol[3]
    env.post_repair()

    eps = 1e-6; C = env.C; v = env.v
    print("=== formula_fail 逐项诊断 ===")
    fail_examples = []
    for (idx, phase), (pos, t_ar, t_le) in sorted(env.assignments.items()):
        c = env.containers[idx]; t = c.get("type")
        A = c.get("A", 0); L = c.get("L", 0)
        has_second = (idx, 2) in env.assignments
        if phase == 1:
            exp_ar = 0.0 if t in ("M1","M2") else (A + 1)
            if abs(t_ar - exp_ar) > 1e-4:
                fail_examples.append(("1st-ar", idx, t, pos, t_ar, exp_ar, A, L, has_second))
            if not has_second:
                exp_le = L - 2
                if abs(t_le - exp_le) > 1e-4:
                    fail_examples.append(("1st-le-no2nd", idx, t, pos, t_ar, t_le, exp_ar, exp_le, A, L))
            else:
                if t_le < t_ar + 1 - 1e-4:
                    fail_examples.append(("1st-le-has2nd", idx, t, pos, t_ar, t_le, A, L))
        else:
            first = env.assignments.get((idx, 1))
            if first:
                f_le = first[2]
                exp_ar = f_le + 1
                exp_le = L - 2
                if abs(t_ar - exp_ar) > 1e-4:
                    fail_examples.append(("2nd-ar", idx, t, pos, t_ar, exp_ar, f_le, A, L))
                if abs(t_le - exp_le) > 1e-4:
                    fail_examples.append(("2nd-le", idx, t, pos, t_ar, t_le, exp_ar, exp_le, f_le, A, L))

    print(f"总失败项: {len(fail_examples)}")
    for kind, idx, t, pos, *vals in fail_examples[:30]:
        print(f"  [{kind}] {t}[{idx}] pos={pos} " + " ".join(str(v) for v in vals))

    # 同时打印 env._compute_times 的输出 vs 简化模型
    print("\n=== _compute_times vs 简化模型 (前5个 N1/N2 首位) ===")
    cnt = 0
    for idx, c in enumerate(env.containers):
        if c.get("type") not in ("N1","N2"):
            continue
        first = env.assignments.get((idx, 1))
        if not first:
            continue
        pos, t_ar_env, t_le_env = first
        t_ar_comp, t_le_comp = env._compute_times(c, pos)
        A = c.get("A",0); L = c.get("L",0)
        print(f"  {c['type']}[{idx}] pos={pos} A={A} L={L} | env_t_ar={t_ar_env} comp_t_ar={t_ar_comp} A+1={A+1} | env_t_le={t_le_env} comp_t_le={t_le_comp} L-2={L-2}")
        cnt += 1
        if cnt >= 8:
            break

if __name__ == "__main__":
    main()
