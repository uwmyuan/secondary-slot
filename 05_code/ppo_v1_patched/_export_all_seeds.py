# -*- coding: utf-8 -*-
"""批量导出: 对所有种子 rollout -> 生成完整报告到 results/ppo/bigger2_seed{seed}/ 并写汇总"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _objective_check import rollout, total_distance, DAT
from ppo_data import DataLoader
from ppo_report import save_all_reports

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "ppo")
SEEDS = (0, 1, 2, 42, 123)

def main():
    loader = DataLoader()
    data = loader.load_example6C(DAT)
    rows = []
    for seed in SEEDS:
        env = rollout(data, seed)
        six = env.six_metrics()
        feas = all(six[k] == 0 for k in ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch"))
        D = total_distance(env)
        f6 = env._compute_F6()
        out_dir = os.path.join(RESULTS, f"bigger2_seed{seed}")
        os.makedirs(out_dir, exist_ok=True)
        save_all_reports(out_dir, env, {}, seed=seed)
        rows.append((seed, D, f6, feas, six, out_dir))
        print(f"seed={seed}: D={D:.1f} F6={f6} feasible={feas} -> {out_dir}")

    summary = os.path.join(RESULTS, "bigger2_seed_summary.txt")
    with open(summary, "w", encoding="utf-8") as f:
        f.write("bigger2 各种子结果汇总 (随机rollout + post_repair)\n")
        f.write(f"数据文件: {os.path.abspath(DAT)}\n\n")
        f.write(f"{'seed':>6} {'D':>8} {'F6':>4} {'可行':>4}  C21 C23 C24 未分配 公式不通过 初始不符\n")
        for seed, D, f6, feas, six, _ in rows:
            f.write(f"{seed:>6} {D:>8.1f} {f6:>4} {'是' if feas else '否':>4}  "
                    f"{six['C21']:>3} {six['C23']:>3} {six['C24']:>3} "
                    f"{six['unassigned']:>5} {six['formula_fail']:>9} {six['init_mismatch']:>7}\n")
        f.write("\n各种子报告目录:\n")
        for seed, _, _, _, _, out_dir in rows:
            f.write(f"  seed={seed}: {out_dir}\n")
    print(f"汇总已写入: {summary}")

if __name__ == "__main__":
    main()
