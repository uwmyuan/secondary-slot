# -*- coding: utf-8 -*-
"""Common utilities for reproducible, resumable, no-overwrite experiment runs."""
import os
import re
import csv
import json
import hashlib
import datetime
import tempfile
import subprocess
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
EVIDENCE = CODE.parent
RUNS = EVIDENCE / "04_runs"
STATE = EVIDENCE / "05_state"
REPORTS = EVIDENCE / "06_reports"

PY = r"C:\ProgramData\anaconda3\python.exe"
GUROBI_BIN = r"C:\gurobi1201\win64\bin"
CPLEX_BIN = r"C:\Program Files\IBM\ILOG\CPLEX_Studio1261\cplex\bin\x64_win64"

ALGO_ENTRY = {
    "alns": CODE / "alns_v1_patched" / "main.py",
    "ga": CODE / "ga_v1_patched" / "main.py",
    "dqn": CODE / "dqn_v1_patched" / "main.py",
    "ppo": CODE / "ppo_v1_patched" / "run_ppo_seed.py",
    "ppo_ls": CODE / "ppo_v1_patched" / "run_ppo_ls_seed.py",
    "gurobi": CODE / "gurobi_v1_patched" / "run_gurobi_solve.py",
    "cplex": CODE / "cplex_v1_patched" / "run_cplex_solve.py",
}
GUROBI_MODEL = CODE / "gurobi_v1_patched" / "exact" / "modelbig.py"
CPLEX_MODEL = CODE / "cplex_v1_patched" / "exact" / "modelbig.py"


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def make_run_id(phase, algo, inst, seed):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{phase}__{algo}__{Path(inst).stem}__s{int(seed):03d}__{stamp}__v1"


def ensure_run_dir(run_root, run_id, resume=False):
    root = Path(run_root)
    root.mkdir(parents=True, exist_ok=True)
    rd = root / run_id
    if rd.exists():
        if not resume:
            raise FileExistsError(f"REFUSED_EXISTING: {rd}")
    else:
        rd.mkdir(parents=True, exist_ok=False)
    return rd


class Lock:
    def __init__(self, run_dir, stale_seconds=900):
        self.path = Path(run_dir) / ".lock"
        self.stale = stale_seconds

    def acquire(self):
        if self.path.exists():
            age = datetime.datetime.now().timestamp() - self.path.stat().st_mtime
            txt = self.path.read_text(encoding="utf-8", errors="replace")
            pid = None
            m = re.search(r"pid=(\d+)", txt)
            if m:
                pid = int(m.group(1))
            alive = False
            if pid and os.name == "nt":
                try:
                    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"],
                                         capture_output=True, text=True, timeout=10).stdout
                    alive = str(pid) in out
                except Exception:
                    alive = age < self.stale
            elif pid:
                try:
                    os.kill(pid, 0)
                    alive = True
                except OSError:
                    alive = False
            if alive and age < self.stale:
                raise RuntimeError(f"LOCK_HELD: {self.path}")
            self.path.unlink()
        with open(self.path, "x", encoding="utf-8") as fh:
            fh.write(f"pid={os.getpid()} acquired={now_utc()}\n")

    def release(self):
        if self.path.exists():
            self.path.unlink()


def _last(patterns, text, cast):
    vals = []
    for pat in patterns:
        vals += [cast(m) for m in re.findall(pat, text)]
    return vals[-1] if vals else None


def parse_report(text):
    """Parse D / F / feasibility from existing algorithm reports. Unknown fields are None."""
    d = {
        "D": _last([r"总运输距离:\s*([\d.]+)", r"距离成本\s*\(?D\)?:\s*([\d.]+)"], text, float),
        "F": _last([r"\[F=(\d+)\]", r"当前差异\s*(\d+)", r"差值=(\d+)"], text, int),
        "feasible": None,
        "total_violations": _last([r"违反约束总数(?:\(六项硬指标\)|\(硬约束\))?:\s*(\d+)"], text, int),
        "six_metrics": {},
        "verify_note": "",
    }
    m = re.search(r"约束检查结果:\s*(可行解|不可行解)", text)
    if m:
        d["feasible"] = m.group(1) == "可行解"
    for key in ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch"):
        m = re.search(rf"{key}[^\n]*?(\d+)", text)
        if m:
            d["six_metrics"][key] = int(m.group(1))
    if d["total_violations"] is not None and d["feasible"] is None:
        d["feasible"] = d["total_violations"] == 0
    if not d["six_metrics"]:
        d["verify_note"] = "报告未逐项给出六项硬指标，仅记录报告口径的总违反数。"
    return d


def parse_ppo_ls(run_dir):
    """Parse a PPO local-search run. D comes from ppo_result.txt, F from report.txt F6."""
    rd = Path(run_dir)
    report = find_report(rd, "ppo_ls")
    if report is None:
        return {"D": None, "F": None, "feasible": None, "total_violations": None,
                "six_metrics": {}, "verify_note": "未找到 PPO 局部搜索结果报告。"}
    metrics = parse_report(report.read_text(encoding="utf-8", errors="replace"))
    rp = report.parent / "report.txt"
    if rp.is_file():
        m = re.search(r"F6=(\d+)", rp.read_text(encoding="utf-8", errors="replace"))
        if m:
            metrics["F"] = int(m.group(1))
            metrics["verify_note"] = (metrics.get("verify_note", "") + " F 取自 report.txt 的 F6。").strip()
    return metrics


def find_report(run_dir, algo):
    rd = Path(run_dir)
    names = {
        "alns": "alns_result.txt",
        "ga": "ga_result.txt",
        "dqn": "dqn_result.txt",
        "ppo": "ppo_result.txt",
        "ppo_ls": "ppo_result.txt",
    }
    if algo == "gurobi":
        cands = list(rd.glob("*.gurobi_solve_tl*.yml"))
        return cands[-1] if cands else None
    if algo == "cplex":
        cands = sorted(rd.glob("*.cplex_solve_tl*.yml"))
        return cands[-1] if cands else None
    target = names.get(algo)
    if not target:
        return None
    # ppo_ls runs keep a frozen source report under source/; never treat it as the run output.
    cands = sorted(p for p in rd.rglob(target) if p.parent.name != "source")
    return cands[-1] if cands else None


def parse_gurobi_yml(path):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
    return {
        "D": float(out.get("D", 0)) if out.get("D") else None,
        "F": int(float(out.get("F", 0))) if out.get("F") else None,
        "feasible": True,
        "total_violations": 0,
        "six_metrics": {},
        "verify_note": "Gurobi yml 不含六项硬指标，按精确模型可行性处理。",
    }


def parse_cplex_yml(path):
    """Parse a CPLEX exact-solver yml, including termination condition."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
    def num(v):
        if v is None or str(v).strip().lower() in ("", "none", "null", "nan"):
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    D = num(out.get("D"))
    Fv = num(out.get("F"))
    F = int(Fv) if Fv is not None else None
    term = out.get("termination_condition", "unknown")
    no_solution = D is None or "no solution" in str(out.get("solver_status", "")).lower()
    return {
        "D": D,
        "F": F,
        "feasible": (D is not None) and ("infeasible" not in term.lower()),
        "total_violations": (0 if D is not None else None),
        "six_metrics": {},
        "verify_note": (
            f"CPLEX 精确模型 yml；termination_condition={term}；"
            + ("无 incumbent（CPLEX 未找到整数解，不产生 yml 解值）。" if no_solution else
               "不含六项硬指标，按 MIP 可行性处理；超时仅记录 incumbent，不记为最优。")
        ),
    }


def update_pipeline_state(key, run_id, status):
    STATE.mkdir(parents=True, exist_ok=True)
    p = STATE / "pipeline_state.json"
    data = read_json(p, {"runs": {}})
    data.setdefault("runs", {})[key] = {"run_id": run_id, "status": status, "updated_at": now_utc()}
    atomic_write_json(p, data)


def append_text(path, text):
    path = Path(path)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
        if not text.endswith("\n"):
            fh.write("\n")
