# -*- coding: utf-8 -*-
"""Aggregate verified runs into per_run_summary.csv without modifying any run evidence."""
import csv
import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

COLS = ["run_id", "phase", "algo", "instance", "seed", "code_version", "params_hash",
        "budget_sec", "elapsed_sec", "D", "F", "feasible", "C21", "C23", "C24",
        "unassigned", "formula_fail", "init_mismatch", "verify_status"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-root", default=str(C.RUNS))
    ap.add_argument("--out", default=str(C.REPORTS / "per_run_summary.csv"))
    args = ap.parse_args()
    root = Path(args.runs_root)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for vf in sorted(root.rglob("verify.json")):
        v = C.read_json(vf, {})
        mf = C.read_json(vf.parent / "run_manifest.json", {})
        if not v or not mf:
            continue
        six = v.get("six_metrics", {}) or {}
        row = {
            "run_id": mf.get("run_id"),
            "phase": mf.get("phase"),
            "algo": mf.get("algo"),
            "instance": mf.get("instance"),
            "seed": mf.get("seed"),
            "code_version": mf.get("code_version"),
            "params_hash": C.sha256(vf.parent / "run_manifest.json"),
            "budget_sec": (mf.get("params") or {}).get("budget_sec"),
            "elapsed_sec": mf.get("elapsed_sec"),
            "D": v.get("D"),
            "F": v.get("F"),
            "feasible": v.get("feasible"),
            "C21": six.get("C21"), "C23": six.get("C23"), "C24": six.get("C24"),
            "unassigned": six.get("unassigned"),
            "formula_fail": six.get("formula_fail"),
            "init_mismatch": six.get("init_mismatch"),
            "verify_status": v.get("status"),
        }
        rows.append(row)
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"WROTE {out} rows={len(rows)}")


if __name__ == "__main__":
    main()
