# -*- coding: utf-8 -*-
"""EQFINAL 全量等时重跑驱动（PPO 加载口径修复后）。

与原 EQ 完全隔离：阶段标识 EQFINAL、进度 04_state/eqfinal_progress.jsonl、
run 目录前缀 EQFINAL__。原 EQ 证据只读不改。

最小恢复单元 (算法, 实例, seed)。启动时同时读取进度文件和 run 目录
verify.json 地面真相，中断后重启不会重复已完成的单元。--fresh 只归档进度文件。

用法:
  python run_eqfinal_driver.py [--workers 6] [--max-units N] [--fresh]
                           [--algos alns,ga,dqn,ppo_ms] [--external-extra 25]
"""
import csv
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
EVIDENCE = CODE.parent
PY = r"C:\ProgramData\anaconda3\python.exe"
RUN_ONE = HERE / "run_one.py"
BUDGETS = EVIDENCE / "03_configs" / "BUDGETS.csv"
PROGRESS = EVIDENCE / "05_state" / "eqfinal_progress.jsonl"
RUNS = EVIDENCE / "04_runs"
PHASE = "EQFINAL"
ALGOS_DEFAULT = ("alns", "ga", "dqn", "ppo_ms")


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def key_of(algo, inst, seed):
    return f"{PHASE}__{algo}__{inst}__s{int(seed):03d}"


def load_progress():
    done = {}
    if not PROGRESS.is_file():
        return done
    for line in PROGRESS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        done[rec["key"]] = rec
    return done


def scan_runs():
    """一次遍历 run 目录，按 verify.json 地面真相收集已完成单元。"""
    found = {}
    if not RUNS.is_dir():
        return found
    for d in RUNS.iterdir():
        if not d.is_dir() or not d.name.startswith(PHASE + "__"):
            continue
        parts = d.name.split("__")
        if len(parts) < 4:
            continue
        key = "__".join(parts[:4])
        vf = d / "verify.json"
        if not vf.is_file():
            continue
        try:
            v = json.loads(vf.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if (v.get("status") == "DONE" and v.get("D") is not None
                and (d / "SHA256SUMS.txt").is_file()):
            found[key] = d.name
    return found


def append_progress(rec):
    with open(PROGRESS, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fh.flush()


def run_unit(algo, inst, seed, budget, external):
    dat = EVIDENCE / "02_instances" / "test" / f"{inst}.dat"
    if not dat.is_file():
        raise RuntimeError(f"INSTANCE_MISSING {dat}")
    cmd = [PY, str(RUN_ONE), "--phase", PHASE, "--algo", algo,
           "--inst", str(dat), "--seed", str(seed),
           "--time-limit", str(budget), "--budget", str(external),
           "--out-root", str(RUNS)]
    if algo == "alns":
        cmd += ["--no-gurobi", "--iterations", "20000"]
    elif algo == "ga":
        cmd += ["--iterations", "2000"]
    elif algo == "dqn":
        cmd += ["--episodes", "600"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    tail = " | ".join(proc.stdout.strip().splitlines()[-3:])
    return proc.returncode, tail


def main():
    algos = list(ALGOS_DEFAULT)
    max_units = None
    fresh = False
    workers = 6
    external_extra = 25.0
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        if argv[i] == "--algos":
            algos = [a.strip() for a in argv[i + 1].split(",") if a.strip()]
            i += 2
        elif argv[i] == "--max-units":
            max_units = int(argv[i + 1])
            i += 2
        elif argv[i] == "--workers":
            workers = int(argv[i + 1])
            i += 2
        elif argv[i] == "--external-extra":
            external_extra = float(argv[i + 1])
            i += 2
        elif argv[i] == "--fresh":
            fresh = True
            i += 1
        else:
            raise SystemExit(f"UNKNOWN_ARG {argv[i]}")

    if fresh and PROGRESS.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive = PROGRESS.with_name(f"eqfinal_progress.archive.{stamp}.jsonl")
        shutil.move(str(PROGRESS), str(archive))
        print(f"ARCHIVED {PROGRESS.name} -> {archive.name}", flush=True)

    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    done_recs = load_progress()
    done_runs = scan_runs()
    done = {k for k, v in done_recs.items() if v.get("status") == "DONE"} | set(done_runs)

    with open(BUDGETS, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    planned = [(algo, r) for r in rows for algo in algos]
    todo = []
    n_done = 0
    for algo, r in planned:
        key = key_of(algo, r["instance"], r["seed"])
        if key in done:
            n_done += 1
            continue
        todo.append((key, algo, r))
    batch = todo if max_units is None else todo[:max_units]

    print(f"PLANNED={len(planned)} DONE={n_done} TODO={len(batch)} "
          f"WORKERS={workers} ALGOS={','.join(algos)}", flush=True)

    def work(item):
        key, algo, r = item
        t0 = time.monotonic()
        try:
            rc, tail = run_unit(algo, r["instance"], int(r["seed"]),
                                float(r["budget_sec"]),
                                float(r["external_budget_sec"]) + external_extra)
            cands = sorted(RUNS.glob(key + "__*"))
            status, run_id = "FAILED", (cands[-1].name if cands else "NO_RUN_DIR")
            for d in reversed(cands):
                vf = d / "verify.json"
                if not vf.is_file():
                    continue
                try:
                    v = json.loads(vf.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    continue
                if (v.get("status") == "DONE" and v.get("D") is not None
                        and (d / "SHA256SUMS.txt").is_file()):
                    status, run_id = "DONE", d.name
                    break
        except Exception as exc:
            rc, tail, status, run_id = -1, f"{type(exc).__name__}: {exc}", "FAILED", "NO_RUN_DIR"
        return {
            "key": key, "algo": algo, "instance": r["instance"],
            "seed": int(r["seed"]), "run_id": run_id,
            "budget_sec": float(r["budget_sec"]),
            "status": status, "returncode": rc,
            "elapsed_sec": round(time.monotonic() - t0, 2),
            "tail": tail, "at": now_utc(),
        }

    n_ok = n_fail = 0
    t_batch = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(work, item): item[0] for item in batch}
        for idx, fut in enumerate(as_completed(futures), 1):
            rec = fut.result()
            append_progress(rec)
            if rec["status"] == "DONE":
                n_ok += 1
            else:
                n_fail += 1
            print(f"[{idx}/{len(batch)}] {rec['key']} {rec['status']} "
                  f"{rec['elapsed_sec']:.1f}s", flush=True)

    print(f"BATCH_END ok={n_ok} fail={n_fail} "
          f"total_sec={time.monotonic() - t_batch:.1f}", flush=True)


if __name__ == "__main__":
    main()
