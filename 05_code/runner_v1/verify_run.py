# -*- coding: utf-8 -*-
"""Re-verify a completed run directory and refresh verify.json without changing the report."""
import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    args = ap.parse_args()
    rd = Path(args.run_dir).resolve()
    manifest = C.read_json(rd / "run_manifest.json")
    if not manifest:
        raise SystemExit(f"NO_MANIFEST: {rd}")
    algo = manifest["algo"]
    report = C.find_report(rd, algo)
    if report is None:
        raise SystemExit(f"NO_REPORT: {rd}")
    if algo == "gurobi":
        metrics = C.parse_gurobi_yml(report)
    elif algo == "cplex":
        metrics = C.parse_cplex_yml(report)
    elif algo == "ppo_ls":
        metrics = C.parse_ppo_ls(rd)
    else:
        metrics = C.parse_report(report.read_text(encoding="utf-8", errors="replace"))
    verify = C.read_json(rd / "verify.json", {})
    verify.update({
        "status": verify.get("status", "UNKNOWN"),
        "report": str(report),
        "D": metrics["D"],
        "F": metrics["F"],
        "feasible": metrics["feasible"],
        "total_violations": metrics["total_violations"],
        "six_metrics": metrics["six_metrics"],
        "verify_note": metrics.get("verify_note", ""),
        "verified_at": C.now_utc(),
    })
    C.atomic_write_json(rd / "verify.json", verify)
    print(f"VERIFY {rd.name} D={verify['D']} F={verify['F']} feasible={verify['feasible']}")


if __name__ == "__main__":
    main()
