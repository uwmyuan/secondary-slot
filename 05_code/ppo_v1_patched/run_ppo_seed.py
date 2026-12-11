# -*- coding: utf-8 -*-
"""Single-seed PPO runner with explicit output root and no-overwrite behaviour."""
import os
import sys
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _objective_check import rollout, total_distance, DAT  # noqa: E402
from ppo_data import DataLoader  # noqa: E402
from ppo_report import save_all_reports  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DAT))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--episodes", type=int, default=0,
                    help="reserved for trained-policy path; 0 means current rollout+repair path")
    args = ap.parse_args()

    out_root = Path(args.out_root).resolve()
    result_dir = out_root / "result"
    if result_dir.exists():
        raise SystemExit(f"REFUSED_EXISTING: {result_dir}")
    result_dir.mkdir(parents=True, exist_ok=False)

    loader = DataLoader()
    data = loader.load_example6C(args.data)
    env = rollout(data, args.seed)
    six = env.six_metrics()
    hard = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
    feasible = all(six.get(k, 0) == 0 for k in hard)
    D = total_distance(env)
    F = env._compute_F6()
    save_all_reports(str(result_dir), env, {}, seed=args.seed)
    with open(result_dir / "ppo_result.txt", "a", encoding="utf-8") as fh:
        fh.write(f"\nRUNNER_SUMMARY seed={args.seed} D={D:.1f} F={F} feasible={feasible}\n")
        fh.write("SIX_METRICS " + " ".join(f"{k}={six.get(k, 0)}" for k in hard) + "\n")
    print(f"seed={args.seed} D={D:.1f} F={F} feasible={feasible} -> {result_dir}")


if __name__ == "__main__":
    main()
