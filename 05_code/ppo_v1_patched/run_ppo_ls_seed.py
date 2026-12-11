# -*- coding: utf-8 -*-
"""Run the PPO post-hoc local search in an isolated, no-overwrite run directory.

The historical Table 2 PPO value (D=3936, F6=1) came from _local_search.py applied
to the seed-0 report under results/ppo/20260727_215917. This wrapper copies that
source report into the run directory and delegates to the patched _local_search,
which writes only to RUN_OUTPUT_ROOT/result and refuses to overwrite anything.
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _local_search as LS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-result", required=True, help="absolute path to a frozen ppo_result.txt")
    ap.add_argument("--data", required=True, help="absolute path to example_bigger2.dat")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--ls-f-weight", type=float, default=None,
                    help="historical reconstruction: F6 weight in local-search objective")
    ap.add_argument("--ls-hard-penalty", type=float, default=None,
                    help="historical reconstruction: hard-metric penalty in local-search objective")
    args = ap.parse_args()

    if args.ls_f_weight is not None:
        os.environ["PPO_LS_F_WEIGHT"] = str(args.ls_f_weight)
    if args.ls_hard_penalty is not None:
        os.environ["PPO_LS_HARD_PENALTY"] = str(args.ls_hard_penalty)

    src = Path(args.src_result).resolve()
    if not src.is_file():
        raise SystemExit(f"SOURCE_MISSING: {src}")
    dat = Path(args.data).resolve()
    if not dat.is_file():
        raise SystemExit(f"INSTANCE_MISSING: {dat}")
    out_root = Path(args.out_root).resolve()
    if not out_root.is_dir():
        raise SystemExit(f"RUN_DIR_MISSING: {out_root}")

    src_dir = out_root / "source"
    if src_dir.exists():
        raise FileExistsError(f"REFUSED_EXISTING: {src_dir}")
    src_dir.mkdir(parents=False, exist_ok=False)
    shutil.copy2(src, src_dir / "ppo_result.txt")

    saved_argv = sys.argv
    sys.argv = [str(HERE / "_local_search.py"), str(src_dir), str(dat)]
    try:
        LS.main()
    finally:
        sys.argv = saved_argv
    print(f"PPO_LS seed={args.seed} source={src} out_root={out_root}")


if __name__ == "__main__":
    main()
