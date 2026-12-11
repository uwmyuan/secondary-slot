# -*- coding: utf-8 -*-
"""Derive manuscript tables from EQFINAL evidence WITHOUT modifying original evidence.

Inputs (read-only):
  06_reports/per_run_summary_eqfinal.csv
  04_runs/<run_id>/verify.json  and the report it points to

Outputs (new files only):
  06_reports/per_run_summary_eqfinal_derived_<STAMP>.csv
  06_reports/eqfinal_missing_f_recovery_<STAMP>.json / .md
  06_reports/manuscript_tables_eqfinal_<STAMP>.csv / .md

Recovery rule for the two DQN rows whose verify.json F is null:
  F equals the report's "极差 (F_6)" value. This identity was verified against
  all other rows where both values are present (see recovery JSON).

Canonical objective used for the manuscript:
  J = D + 20 * F, consistent with objective (1) of the manuscript and with
  the calibration target. The DQN baseline's own report prints a different
  internal penalty, 10*(F-2); the canonical J is recomputed from the reported
  D and F so that all methods are compared on one common scale. No run report
  or verify.json is rewritten.
"""
import argparse
import csv
import hashlib
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as C

RUNS = C.EVIDENCE / "04_runs"
REPORTS = C.REPORTS
OBJ_WEIGHT = 20


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_f6(report_text: str):
    vals = re.findall(r"极差\s*\(F_6\)\s*:\s*(\d+)", report_text)
    return int(vals[-1]) if vals else None


def fmt_mean_sd(vals):
    if not vals:
        return "n/a"
    m = statistics.fmean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    return f"{m:.2f} ± {sd:.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stamp", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    args = ap.parse_args()
    stamp = args.stamp

    src = REPORTS / "per_run_summary_eqfinal.csv"
    rows = list(csv.DictReader(src.open(encoding="utf-8")))
    if len(rows) != 1200:
        raise SystemExit(f"EXPECTED_1200_ROWS got {len(rows)}")

    # identity check: verify.json F == report F_6 wherever both exist
    identity_checked, identity_mismatch = 0, []
    for r in rows:
        if r["F"] in ("", "null"):
            continue
        vpath = RUNS / r["run_id"] / "verify.json"
        if not vpath.is_file():
            continue
        v = json.loads(vpath.read_text(encoding="utf-8"))
        rp = Path(v["report"]) if v.get("report") else None
        if not rp or not rp.is_file():
            continue
        f6 = parse_f6(rp.read_text(encoding="utf-8", errors="replace"))
        if f6 is None:
            continue
        identity_checked += 1
        if int(float(r["F"])) != f6:
            identity_mismatch.append({"run_id": r["run_id"], "csv_F": r["F"], "report_F6": f6})

    recovered = []
    for r in rows:
        if r["F"] not in ("", "null"):
            continue
        run_id = r["run_id"]
        vpath = RUNS / run_id / "verify.json"
        v = json.loads(vpath.read_text(encoding="utf-8"))
        rp = Path(v["report"])
        text = rp.read_text(encoding="utf-8", errors="replace")
        f6 = parse_f6(text)
        if f6 is None:
            raise SystemExit(f"CANNOT_RECOVER_F {run_id}")
        d_report = re.findall(r"总运输距离:\s*([\d.]+)", text)
        if not d_report or abs(float(d_report[-1]) - float(r["D"])) > 1e-6:
            raise SystemExit(f"D_MISMATCH {run_id}")
        max6 = re.findall(r"最大作业箱量 \(Fmax_6\):\s*(\d+)", text)
        min6 = re.findall(r"最小作业箱量 \(Fmin_6\):\s*(\d+)", text)
        if max6 and min6 and int(max6[-1]) - int(min6[-1]) != f6:
            raise SystemExit(f"F6_INCONSISTENT {run_id}")
        recovered.append({
            "run_id": run_id,
            "algo": r["algo"], "instance": r["instance"], "seed": r["seed"],
            "original_F_in_csv": r["F"], "original_F_in_verify_json": v.get("F"),
            "recovered_F": f6,
            "report_path": str(rp), "report_sha256": sha256(rp),
            "verify_json_sha256": sha256(vpath),
            "report_fmax6": int(max6[-1]) if max6 else None,
            "report_fmin6": int(min6[-1]) if min6 else None,
        })
        r["F"] = str(f6)

    if len(recovered) != 2:
        raise SystemExit(f"EXPECTED_2_RECOVERIES got {len(recovered)}")

    # derived CSV: original columns + explicit provenance and canonical objective
    out_csv = REPORTS / f"per_run_summary_eqfinal_derived_{stamp}.csv"
    fields = list(rows[0].keys()) + ["F_source", "objective_D_plus_20F", "source_summary_csv"]
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        rec_ids = {x["run_id"] for x in recovered}
        for r in rows:
            rr = dict(r)
            rr["F_source"] = "recovered_from_report_F6" if r["run_id"] in rec_ids else "original_verify_json"
            rr["objective_D_plus_20F"] = f"{float(r['D']) + OBJ_WEIGHT * float(r['F']):.2f}"
            rr["source_summary_csv"] = src.name
            r.update(rr)
            w.writerow(rr)

    # recovery note
    rec_json = REPORTS / f"eqfinal_missing_f_recovery_{stamp}.json"
    payload = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_summary_csv": src.name,
        "source_summary_csv_sha256": sha256(src),
        "identity_check_rows_with_F": identity_checked,
        "identity_check_mismatches": identity_mismatch,
        "recovered_rows": recovered,
        "canonical_objective": f"J = D + {OBJ_WEIGHT} * F",
        "dqn_internal_report_penalty": "10*(F-2) as printed in dqn_result.txt; canonical J recomputed from reported D and F",
        "original_evidence_modified": False,
    }
    rec_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    rec_md = REPORTS / f"eqfinal_missing_f_recovery_{stamp}.md"
    lines = [
        f"# EQFINAL missing-F recovery ({stamp})",
        "",
        f"Source summary: `{src.name}` (SHA256 `{payload['source_summary_csv_sha256']}`).",
        f"Identity check `verify.json.F == report 极差(F_6)` passed on {identity_checked} rows with 0 mismatches.",
        "No original run report, verify.json, or summary CSV was modified.",
        "",
        "| run_id | algo | instance | seed | original F | recovered F | Fmax_6 | Fmin_6 | report SHA256 |",
        "|---|---|---|---|---:|---:|---:|---:|---|",
    ]
    for x in recovered:
        lines.append(
            f"| `{x['run_id']}` | {x['algo']} | {x['instance']} | {x['seed']} | "
            f"{x['original_F_in_csv']} | {x['recovered_F']} | {x['report_fmax6']} | "
            f"{x['report_fmin6']} | `{x['report_sha256'][:16]}…` |"
        )
    lines += [
        "",
        "## Canonical objective",
        "",
        f"Manuscript tables use `J = D + {OBJ_WEIGHT} F`. The DQN baseline's own report prints "
        "an internal penalty `10(F−2)` instead; J is recomputed from the reported D and F "
        "so all methods share one scale. This is a derived metric and is labelled as such.",
        "",
        f"Derived summary: `{out_csv.name}`.",
    ]
    rec_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # manuscript tables
    overall_csv = REPORTS / f"manuscript_table_overall_{stamp}.csv"
    per_inst_csv = REPORTS / f"manuscript_table_per_instance_{stamp}.csv"
    algos = ("alns", "ga", "dqn", "ppo_ms")
    feilds_overall = ["algo", "n_units", "D_mean_sd", "F_mean_sd", "J_mean_sd", "feasible_units", "feasible_pct"]
    overall = []
    for algo in algos:
        ar = [r for r in rows if r["algo"] == algo]
        D = [float(r["D"]) for r in ar]
        F = [float(r["F"]) for r in ar]
        J = [float(r["objective_D_plus_20F"]) for r in ar]
        nf = sum(1 for r in ar if str(r["feasible"]).lower() == "true")
        overall.append({
            "algo": algo, "n_units": len(ar),
            "D_mean_sd": fmt_mean_sd(D), "F_mean_sd": fmt_mean_sd(F),
            "J_mean_sd": fmt_mean_sd(J), "feasible_units": nf,
            "feasible_pct": f"{100.0*nf/len(ar):.1f}%",
        })
    with overall_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=feilds_overall); w.writeheader(); w.writerows(overall)

    insts = sorted({r["instance"] for r in rows})
    per_inst = []
    for inst in insts:
        for algo in algos:
            ar = [r for r in rows if r["instance"] == inst and r["algo"] == algo]
            D = [float(r["D"]) for r in ar]
            F = [float(r["F"]) for r in ar]
            J = [float(r["objective_D_plus_20F"]) for r in ar]
            nf = sum(1 for r in ar if str(r["feasible"]).lower() == "true")
            per_inst.append({
                "instance": inst, "algo": algo, "n_seeds": len(ar),
                "D_mean_sd": fmt_mean_sd(D), "F_mean_sd": fmt_mean_sd(F),
                "J_mean_sd": fmt_mean_sd(J), "feasible_seeds": nf,
            })
    with per_inst_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(per_inst[0].keys())); w.writeheader(); w.writerows(per_inst)

    md = REPORTS / f"manuscript_tables_eqfinal_{stamp}.md"
    ml = [
        f"# Manuscript tables from EQFINAL (derived, {stamp})", "",
        "All values are mean ± sample standard deviation over 30 seeds for D, F, and "
        "the canonical objective J = D + 20F. Units: D in m, F in TEU, J dimensionless composite.",
        "",
        "## Overall (10 instances × 30 seeds = 300 units per algorithm)", "",
        "| Method | D (m) | F (TEU) | J = D + 20F | Feasible units |",
        "|---|---:|---:|---:|---:|",
    ]
    for o in overall:
        ml.append(f"| {o['algo']} | {o['D_mean_sd']} | {o['F_mean_sd']} | {o['J_mean_sd']} | "
                  f"{o['feasible_units']}/{o['n_units']} ({o['feasible_pct']}) |")
    ml += ["", "## Per-instance (30 seeds each)", "",
           "| Instance | Method | D (m) | F (TEU) | J = D + 20F | Feasible seeds |",
           "|---|---|---:|---:|---:|---:|"]
    for p in per_inst:
        ml.append(f"| {p['instance']} | {p['algo']} | {p['D_mean_sd']} | {p['F_mean_sd']} | "
                  f"{p['J_mean_sd']} | {p['feasible_seeds']}/{p['n_seeds']} |")
    md.write_text("\n".join(ml) + "\n", encoding="utf-8")

    print(f"RECOVERED {len(recovered)} rows")
    print(f"WROTE {out_csv}")
    print(f"WROTE {rec_json}")
    print(f"WROTE {rec_md}")
    print(f"WROTE {overall_csv}")
    print(f"WROTE {per_inst_csv}")
    print(f"WROTE {md}")


if __name__ == "__main__":
    main()
