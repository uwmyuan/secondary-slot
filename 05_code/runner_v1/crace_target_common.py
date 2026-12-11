# -*- coding: utf-8 -*-
"""Shared logic for crace target runners (CAL calibration).

crace invokes a target runner as:
    python target_<algo>.py <config_id> <instance_id> <seed> <instance_path> <param switches...>

The runner returns ONE number on stdout: the value to minimize = D + 20*F.
A large penalty (1e9) is returned on parse failure or any nonzero six-hard-metric
count. C29 imbalance is NOT penalized twice because F already carries it.

Every trial writes to a fresh, never-overwritten directory under
04_runs/calibration/<algo>/ and appends one row to calibration_trials.csv.
"""
import os
import sys
import csv
import time
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

PENALTY = 1e9
TRIALS_CSV = C.CODE.parent / "03_configs" / "calibration_trials.csv"
TRIAL_ROOT = C.RUNS / "calibration"

# Which parameter switches each algorithm target runner accepts.
# Values are consumed in any order; unknown switches cause a failed trial.
SWITCHES = {
    "alns": {"--iterations": "iterations", "--destroy-size": "destroy_size"},
    "ga": {"--iterations": "iterations", "--pop": "pop", "--pc": "pc",
           "--pm": "pm", "--penalty": "penalty"},
    "dqn": {"--episodes": "episodes", "--gamma": "gamma", "--epsilon-decay": "epsilon_decay"},
    "ppo": {"--max-pass": "max_pass"},
}

PARAMS = C.CODE.parent / "03_configs" / "TUNING_SPACE.json"


def parse_trial_args(algo, argv):
    """argv = crace's full argument list after the script name."""
    if len(argv) < 4:
        raise ValueError(f"expected at least 4 crace args, got {len(argv)}: {argv}")
    config_id, instance_id, seed, instance_path = argv[0], argv[1], argv[2], argv[3]
    rest = argv[4:]
    table = SWITCHES[algo]
    found = {}
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in table:
            if i + 1 >= len(rest):
                raise ValueError(f"missing value for {tok}")
            found[table[tok]] = rest[i + 1]
            i += 2
        else:
            raise ValueError(f"unknown switch {tok!r} for {algo}; full args={argv}")
    return {
        "config_id": config_id,
        "instance_id": instance_id,
        "seed": int(seed),
        "instance_path": str(Path(instance_path).resolve()),
        "params": found,
    }


def make_trial_dir(algo, meta):
    root = TRIAL_ROOT / algo
    root.mkdir(parents=True, exist_ok=True)
    stamp = C.now_utc().replace(":", "").replace("-", "")
    trial_id = (f"c{meta['config_id']}_i{meta['instance_id']}_s{meta['seed']:03d}_"
                f"{stamp}_{os.getpid()}")
    d = root / trial_id
    if d.exists():
        raise FileExistsError(f"REFUSED_EXISTING: {d}")
    d.mkdir(parents=False, exist_ok=False)
    return d


def environment(trial_dir, seed):
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = "0"
    env["ALNS_SEED"] = str(seed)
    env["RUN_OUTPUT_ROOT"] = str(trial_dir)
    return env


def run_subprocess(cmd, cwd, env, log_path, timeout):
    with open(log_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("CMD: " + " ".join(str(x) for x in cmd) + "\n\n")
        p = subprocess.run(cmd, cwd=str(cwd), env=env, stdout=fh,
                           stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode


def build_command(algo, meta, trial_dir):
    py = C.PY
    dat = meta["instance_path"]
    p = meta["params"]
    if algo == "alns":
        cmd = [py, str(C.ALGO_ENTRY["alns"]), "--data", dat]
        if "iterations" in p:
            cmd += ["--iterations", p["iterations"]]
        if "destroy_size" in p:
            cmd += ["--destroy-size", p["destroy_size"]]
        cmd += ["--no_gurobi"]
        return [(cmd, trial_dir, trial_dir)]
    if algo == "ga":
        cmd = [py, str(C.ALGO_ENTRY["ga"]), "--data", dat]
        for key, flag in (("iterations", "--iterations"), ("pop", "--pop"),
                          ("pc", "--pc"), ("pm", "--pm"), ("penalty", "--penalty")):
            if key in p:
                cmd += [flag, p[key]]
        cmd += ["--seed", str(meta["seed"]), "--quiet"]
        return [(cmd, trial_dir, trial_dir)]
    if algo == "dqn":
        cmd = [py, str(C.ALGO_ENTRY["dqn"]), "--data", dat]
        for key, flag in (("episodes", "--episodes"), ("gamma", "--gamma"),
                          ("epsilon_decay", "--epsilon-decay")):
            if key in p:
                cmd += [flag, p[key]]
        cmd += ["--seed", str(meta["seed"]), "--quiet"]
        return [(cmd, trial_dir, trial_dir)]
    if algo == "ppo":
        rollout_dir = trial_dir / "rollout"
        rollout_dir.mkdir(parents=False, exist_ok=False)
        ls_dir = trial_dir / "ls"
        ls_dir.mkdir(parents=False, exist_ok=False)
        src = [py, str(C.ALGO_ENTRY["ppo"]), "--data", dat,
               "--seed", str(meta["seed"]), "--out-root", str(rollout_dir)]
        src_report = rollout_dir / "result" / "ppo_result.txt"
        ls = [py, str(C.ALGO_ENTRY["ppo_ls"]), "--src-result", str(src_report),
              "--data", dat, "--seed", str(meta["seed"]), "--out-root", str(ls_dir)]
        if "max_pass" in p:
            ls += ["--max-pass", p["max_pass"]]
        # Each stage writes to its own isolated dir via RUN_OUTPUT_ROOT.
        return [(src, rollout_dir, rollout_dir), (ls, ls_dir, ls_dir)]
    raise ValueError(algo)


def extract_metrics(algo, trial_dir):
    if algo == "ppo":
        report = C.find_report(trial_dir / "ls", "ppo_ls")
        return C.parse_ppo_ls(trial_dir / "ls")
    report = C.find_report(trial_dir, algo)
    if report is None:
        return {"D": None, "F": None, "feasible": None, "total_violations": None,
                "six_metrics": {}, "verify_note": "NO_REPORT"}
    return C.parse_report(report.read_text(encoding="utf-8", errors="replace"))


def write_sha(trial_dir):
    rows = []
    for path in trial_dir.rglob("*"):
        if path.is_file() and path.name not in ("SHA256SUMS.txt",):
            rows.append((str(path.relative_to(trial_dir)).replace("\\", "/"), C.sha256(path)))
    with open(trial_dir / "SHA256SUMS.txt", "w", encoding="utf-8", newline="\n") as fh:
        for rel, h in sorted(rows):
            fh.write(f"{h}  {rel}\n")


def append_trial(row):
    TRIALS_CSV.parent.mkdir(parents=True, exist_ok=True)
    new = not TRIALS_CSV.exists()
    with open(TRIALS_CSV, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


def main(algo):
    t0 = time.time()
    failed = False
    meta = None
    trial_dir = None
    cost = PENALTY
    note = ""
    try:
        meta = parse_trial_args(algo, sys.argv[1:])
        dat = Path(meta["instance_path"])
        if not dat.is_file():
            raise FileNotFoundError(f"instance missing: {dat}")
        trial_dir = make_trial_dir(algo, meta)
        env = environment(trial_dir, meta["seed"])
        for cmd, cwd, out_root in build_command(algo, meta, trial_dir):
            stage_env = env.copy()
            stage_env["RUN_OUTPUT_ROOT"] = str(out_root)
            rc = run_subprocess(cmd, cwd, stage_env, cwd / "runner.log", timeout=600)
            if rc != 0:
                note += f"SUBPROCESS_RC={rc} "
        metrics = extract_metrics(algo, trial_dir)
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
            # cannot isolate a trial dir; still emit penalty, no csv row location
            trial_dir = TRIAL_ROOT / algo / "FAILED_BOOTSTRAP"
        try:
            trial_dir.mkdir(parents=True, exist_ok=True)
            with open(trial_dir / "runner_error.txt", "w", encoding="utf-8") as fh:
                fh.write(note)
        except Exception:
            pass

    elapsed = time.time() - t0
    row = {
        "tool": "crace", "tool_version": "1.4.1", "algorithm": algo,
        "config_id": meta["config_id"] if meta else "",
        "instance_id": meta["instance_id"] if meta else "",
        "instance_path": meta["instance_path"] if meta else "",
        "instance_sha256": C.sha256(Path(meta["instance_path"])) if meta and Path(meta["instance_path"]).is_file() else "",
        "seed": meta["seed"] if meta else "",
        "params": ";".join(f"{k}={v}" for k, v in sorted((meta or {}).get("params", {}).items())),
        "D": (extract_metrics(algo, trial_dir).get("D") if trial_dir else None) or "",
        "F": (extract_metrics(algo, trial_dir).get("F") if trial_dir else None) or "",
        "objective": cost, "elapsed_sec": round(elapsed, 3),
        "failed": failed, "capped": cost >= PENALTY,
        "note": note.strip(),
        "trial_dir": str(trial_dir) if trial_dir else "",
    }
    try:
        write_sha(trial_dir)
    except Exception:
        pass
    try:
        append_trial(row)
    except Exception:
        pass
    # crace requires a single numeric line on stdout.
    print(f"{cost:.6f}")
