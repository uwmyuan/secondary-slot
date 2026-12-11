# -*- coding: utf-8 -*-
"""Run one (algorithm, instance, seed) unit with manifest, lock, checkpoint and no-overwrite."""
import os
import sys
import time
import shutil
import argparse
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

ALGOS = ("alns", "ga", "dqn", "ppo", "ppo_ls", "gurobi", "cplex")


def build_command(args, run_dir, dat_path):
    py = C.PY
    entry = C.ALGO_ENTRY[args.algo]
    if args.algo == "alns":
        cmd = [py, str(entry), "--data", str(dat_path), "--iterations", str(args.iterations)]
        if args.no_gurobi:
            cmd.append("--no_gurobi")
        return cmd
    if args.algo == "ga":
        return [py, str(entry), "--data", str(dat_path), "--iterations", str(args.iterations),
                "--pop", str(args.pop), "--seed", str(args.seed)]
    if args.algo == "dqn":
        return [py, str(entry), "--data", str(dat_path), "--episodes", str(args.episodes),
                "--seed", str(args.seed)]
    if args.algo == "ppo":
        return [py, str(entry), "--data", str(dat_path), "--seed", str(args.seed),
                "--out-root", str(run_dir)]
    if args.algo == "ppo_ls":
        if not args.src_result:
            raise SystemExit("SRC_RESULT_REQUIRED: --src-result is required for ppo_ls")
        cmd = [py, str(entry), "--src-result", str(Path(args.src_result).resolve()),
               "--data", str(dat_path), "--seed", str(args.seed), "--out-root", str(run_dir)]
        if args.ls_f_weight is not None:
            cmd += ["--ls-f-weight", str(args.ls_f_weight)]
        if args.ls_hard_penalty is not None:
            cmd += ["--ls-hard-penalty", str(args.ls_hard_penalty)]
        return cmd
    if args.algo == "cplex":
        copied = run_dir / (Path(dat_path).stem + "_for_cplex.dat")
        if not copied.exists():
            shutil.copy2(dat_path, copied)
        model = Path(args.model).resolve() if args.model else C.CPLEX_MODEL
        return [py, str(entry), str(model), str(copied), str(args.budget or 300)]
    if args.algo == "gurobi":
        copied = run_dir / (Path(dat_path).stem + "_for_gurobi.dat")
        if not copied.exists():
            shutil.copy2(dat_path, copied)
        model = Path(args.model).resolve() if args.model else C.GUROBI_MODEL
        return [py, str(entry), str(model), str(copied), str(args.budget or 300)]
    raise ValueError(args.algo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="REPRO")
    ap.add_argument("--algo", choices=ALGOS, required=True)
    ap.add_argument("--inst", required=True, help="absolute path to .dat instance")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--budget", type=float, default=0.0, help="wall-clock timeout seconds; 0 = no limit")
    ap.add_argument("--out-root", default=str(C.RUNS))
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--no-gurobi", action="store_true")
    ap.add_argument("--iterations", type=int, default=500)
    ap.add_argument("--episodes", type=int, default=150)
    ap.add_argument("--pop", type=int, default=80)
    ap.add_argument("--src-result", default=None, help="frozen ppo_result.txt for ppo_ls")
    ap.add_argument("--ls-f-weight", type=float, default=None, help="historical ppo_ls F6 weight")
    ap.add_argument("--ls-hard-penalty", type=float, default=None, help="historical ppo_ls hard penalty")
    ap.add_argument("--model", default=None, help="exact model .py for cplex/gurobi; default modelbig.py")
    ap.add_argument("--solver-time-fraction", type=float, default=0.9,
                    help="CPLEX internal timelimit as a fraction of external budget")
    ap.add_argument("--cplex-threads", default="1", help="CPLEX threads setting (0 = auto)")
    args = ap.parse_args()

    if args.algo == "cplex" and not (0.0 < args.solver_time_fraction < 1.0):
        raise SystemExit("SOLVER_TIME_FRACTION_INVALID: must be strictly between 0 and 1")

    dat = Path(args.inst).resolve()
    if not dat.is_file():
        raise SystemExit(f"INSTANCE_MISSING: {dat}")

    key = f"{args.phase}__{args.algo}__{dat.stem}__s{args.seed:03d}"
    existing = None
    if args.fresh:
        st = C.STATE / "pipeline_state.json"
        data = C.read_json(st, {"runs": {}})
        old = data.get("runs", {}).get(key, {}).get("run_id")
        if old and (Path(args.out_root) / old).exists():
            stamp = C.now_utc().replace(":", "").replace("-", "")
            shutil.move(str(Path(args.out_root) / old), str(Path(args.out_root) / (old + ".archive." + stamp)))
    elif args.resume:
        st = C.STATE / "pipeline_state.json"
        data = C.read_json(st, {"runs": {}})
        existing = data.get("runs", {}).get(key, {}).get("run_id")

    run_id = existing if existing else C.make_run_id(args.phase, args.algo, dat, args.seed)
    run_dir = C.ensure_run_dir(args.out_root, run_id, resume=args.resume)

    lock = C.Lock(run_dir)
    lock.acquire()
    t0 = time.time()
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.exists():
        manifest = {
            "run_id": run_id,
            "phase": args.phase,
            "algo": args.algo,
            "instance": str(dat),
            "instance_sha256": C.sha256(dat),
            "seed": args.seed,
            "params": {
                "iterations": args.iterations if args.algo in ("alns", "ga") else None,
                "episodes": args.episodes if args.algo == "dqn" else None,
                "pop": args.pop if args.algo == "ga" else None,
                "no_gurobi": args.no_gurobi if args.algo == "alns" else None,
                "src_result": str(Path(args.src_result).resolve()) if args.algo == "ppo_ls" else None,
                "ls_f_weight": args.ls_f_weight if args.algo == "ppo_ls" else None,
                "ls_hard_penalty": args.ls_hard_penalty if args.algo == "ppo_ls" else None,
                "exact_model": str(Path(args.model).resolve()) if args.model else None,
                "solver_time_fraction": args.solver_time_fraction if args.algo == "cplex" else None,
                "cplex_threads": args.cplex_threads if args.algo == "cplex" else None,
                "budget_sec": args.budget,
            },
            "python": C.PY,
            "code_version": args.algo + "_v1_patched",
            "started_at": C.now_utc(),
            "ended_at": None,
            "exit_code": None,
            "status": "RUNNING",
        }
        C.atomic_write_json(manifest_path, manifest)
    else:
        manifest = C.read_json(manifest_path)

    cp_path = run_dir / "checkpoint.json"
    cp = C.read_json(cp_path, {
        "run_id": run_id,
        "completed_units": [],
        "pending_units": [key],
        "elapsed_sec": 0.0,
        "last_checkpoint_at": C.now_utc(),
        "rng_state": {"python": None, "numpy": None, "torch": None},
        "note": "最小恢复单元为 (算法, 实例, seed)；种子固定，中断后以相同种子重启该单元。",
    })
    if key in cp.get("completed_units", []):
        print("ALREADY_DONE", key, run_dir)
        lock.release()
        return

    env = os.environ.copy()
    env["PYTHONHASHSEED"] = "0"
    env["ALNS_SEED"] = str(args.seed)
    env["RUN_OUTPUT_ROOT"] = str(run_dir)
    if args.algo == "cplex":
        env["CPLEX_SOLVER_TIME_FRACTION"] = str(args.solver_time_fraction)
        env["CPLEX_THREADS"] = str(args.cplex_threads)
    solver_bin = C.CPLEX_BIN if args.algo == "cplex" else C.GUROBI_BIN
    env["PATH"] = solver_bin + os.pathsep + env.get("PATH", "")
    cmd = build_command(args, run_dir, dat)
    manifest["command"] = " ".join(str(x) for x in cmd)
    manifest["cwd"] = str(run_dir)
    C.atomic_write_json(manifest_path, manifest)

    log = run_dir / "run.log"
    C.append_text(log, f"\n=== RUN {C.now_utc()} ===\nCMD: {manifest['command']}\n")
    exit_code = None
    status = "DONE"
    try:
        with open(log, "a", encoding="utf-8", newline="\n") as fh:
            if args.budget > 0:
                p = subprocess.run(cmd, cwd=str(run_dir), env=env, stdout=fh,
                                   stderr=subprocess.STDOUT, timeout=args.budget)
            else:
                p = subprocess.run(cmd, cwd=str(run_dir), env=env, stdout=fh,
                                   stderr=subprocess.STDOUT)
            exit_code = p.returncode
    except subprocess.TimeoutExpired:
        status = "TIMEOUT"
        C.append_text(log, f"TIMEOUT after {args.budget}s\n")
    except Exception as exc:
        status = "ERROR"
        C.append_text(log, f"ERROR {type(exc).__name__}: {exc}\n")

    elapsed = time.time() - t0
    report = C.find_report(run_dir, args.algo)
    if status == "DONE" and report is None and exit_code not in (None, 0):
        status = "ERROR"
    try:
        if args.algo == "gurobi" and report:
            metrics = C.parse_gurobi_yml(report)
        elif args.algo == "cplex" and report:
            metrics = C.parse_cplex_yml(report)
        elif args.algo == "ppo_ls":
            metrics = C.parse_ppo_ls(run_dir)
        elif report:
            metrics = C.parse_report(report.read_text(encoding="utf-8", errors="replace"))
        else:
            metrics = {"D": None, "F": None, "feasible": None, "total_violations": None,
                       "six_metrics": {}, "verify_note": "未找到结果报告。"}
    except Exception as exc:
        metrics = {"D": None, "F": None, "feasible": None, "total_violations": None,
                   "six_metrics": {}, "verify_note": f"PARSE_ERROR {type(exc).__name__}: {exc}"}
        if status == "DONE":
            status = "ERROR"

    verify = {
        "run_id": run_id,
        "key": key,
        "status": status,
        "elapsed_sec": round(elapsed, 3),
        "report": str(report) if report else None,
        "D": metrics["D"],
        "F": metrics["F"],
        "feasible": metrics["feasible"],
        "total_violations": metrics["total_violations"],
        "six_metrics": metrics["six_metrics"],
        "verify_note": metrics.get("verify_note", ""),
        "verified_at": C.now_utc(),
    }
    C.atomic_write_json(run_dir / "verify.json", verify)

    manifest.update({
        "ended_at": C.now_utc(),
        "exit_code": exit_code,
        "elapsed_sec": round(elapsed, 3),
        "status": status,
        "report": str(report) if report else None,
    })
    C.atomic_write_json(manifest_path, manifest)

    if status == "DONE":
        cp["completed_units"] = list(set(cp.get("completed_units", []) + [key]))
        cp["pending_units"] = [u for u in cp.get("pending_units", []) if u != key]
    cp["elapsed_sec"] = round(elapsed, 3)
    cp["last_checkpoint_at"] = C.now_utc()
    C.atomic_write_json(cp_path, cp)
    C.update_pipeline_state(key, run_id, status)

    # no-overwrite hash manifest for this run
    rows = []
    for p in run_dir.rglob("*"):
        if p.is_file() and p.name not in ("SHA256SUMS.txt", ".lock"):
            rows.append((str(p.relative_to(run_dir)).replace("\\", "/"), C.sha256(p)))
    with open(run_dir / "SHA256SUMS.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"run {run_id}\n")
        for rel, h in sorted(rows):
            fh.write(f"{h}  {rel}\n")

    print(run_id)
    print(f"STATUS={status} D={verify['D']} F={verify['F']} feasible={verify['feasible']} elapsed={elapsed:.1f}s")
    print(f"RUN_DIR={run_dir}")
    lock.release()


if __name__ == "__main__":
    main()
