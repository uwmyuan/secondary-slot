# -*- coding: utf-8 -*-
"""CALFINAL crace target runner: same in-memory multi-start path as EQFINAL.

Calls run_ppo_multistart_seed.py with a fixed 60 s wall-clock budget and the
crace-suggested --max-pass. The report is parsed in memory via common.parse_ppo_ms;
no report-to-env reconstruction is involved. Outputs are isolated from CAL/CALFIX.
"""
import os
import sys
import time
from pathlib import Path

CRACE_DIR = Path(__file__).resolve().parent
EVIDENCE = CRACE_DIR.parents[1]
RUNNER_DIR = EVIDENCE / "01_code" / "runner_v1"
sys.path.insert(0, str(RUNNER_DIR))

import common as C  # noqa: E402
import crace_target_common as shared  # noqa: E402

TRIALS_CSV = EVIDENCE / "03_configs" / "calibration_trials_calfinal.csv"
TRIAL_ROOT = EVIDENCE / "04_runs" / "calibration_calfinal"
shared.TRIAL_ROOT = TRIAL_ROOT  # make_trial_dir appends the algorithm name
PENALTY = 1e9
SEED_MOD = 40000  # keeps seed*100003+k inside numpy's 32-bit legacy seed range
TIME_LIMIT = 60.0


def main():
    failed = False
    note = ""
    meta = None
    trial_dir = None
    cost = PENALTY
    t0 = time.time()
    try:
        meta = shared.parse_trial_args("ppo", sys.argv[1:])
        dat = Path(meta["instance_path"])
        if not dat.is_file():
            raise FileNotFoundError(f"instance missing: {dat}")
        if "max_pass" not in meta["params"]:
            raise ValueError("missing max_pass parameter")
        safe_seed = int(meta["seed"]) % SEED_MOD
        note += f"SEED_MAPPED={meta['seed']}->{safe_seed} "
        trial_dir = shared.make_trial_dir("ppo", meta)
        env = shared.environment(trial_dir, meta["seed"])
        env["RUN_OUTPUT_ROOT"] = str(trial_dir)
        cmd = [
            C.PY,
            str(C.ALGO_ENTRY["ppo_ms"]),
            "--data", str(dat),
            "--seed", str(safe_seed),
            "--out-root", str(trial_dir),
            "--time-limit", str(TIME_LIMIT),
            "--max-pass", meta["params"]["max_pass"],
        ]
        rc = shared.run_subprocess(cmd, trial_dir, env, trial_dir / "runner.log", timeout=180)
        if rc != 0:
            note += f"SUBPROCESS_RC={rc} "
        metrics = C.parse_ppo_ms(trial_dir)
        D, F = metrics.get("D"), metrics.get("F")
        six = metrics.get("six_metrics", {}) or {}
        hard_bad = any(int(v) != 0 for v in six.values() if str(v).lstrip("-").isdigit())
        if D is None or F is None or hard_bad:
            note += f"PARSE_OR_HARD_FAIL D={D} F={F} six={six} "
            cost = PENALTY
        else:
            cost = float(D) + 20.0 * float(F)
    except Exception as exc:
        failed = True
        note += f"{type(exc).__name__}: {exc} "
        if trial_dir is None:
            trial_dir = TRIAL_ROOT / "FAILED_BOOTSTRAP"
            trial_dir.mkdir(parents=True, exist_ok=True)
            (trial_dir / "runner_error.txt").write_text(note, encoding="utf-8")

    metrics = C.parse_ppo_ms(trial_dir) if trial_dir else {}
    row = {
        "tool": "crace", "tool_version": "1.4.1", "algorithm": "ppo_calfinal",
        "config_id": meta["config_id"] if meta else "",
        "instance_id": meta["instance_id"] if meta else "",
        "instance_path": meta["instance_path"] if meta else "",
        "instance_sha256": C.sha256(Path(meta["instance_path"])) if meta and Path(meta["instance_path"]).is_file() else "",
        "seed": meta["seed"] if meta else "",
        "params": ";".join(f"{k}={v}" for k, v in sorted((meta or {}).get("params", {}).items())),
        "D": metrics.get("D") or "",
        "F": metrics.get("F") or "",
        "objective": cost,
        "elapsed_sec": round(time.time() - t0, 3),
        "failed": failed,
        "capped": cost >= PENALTY,
        "note": note.strip(),
        "trial_dir": str(trial_dir) if trial_dir else "",
    }
    try:
        shared.write_sha(trial_dir)
    except Exception:
        pass
    import csv
    new_csv = not TRIALS_CSV.exists()
    TRIALS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(TRIALS_CSV, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if new_csv:
            w.writeheader()
        w.writerow(row)
    print(f"{cost:.6f}")


if __name__ == "__main__":
    main()
