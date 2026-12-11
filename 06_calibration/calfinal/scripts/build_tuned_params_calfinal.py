# -*- coding: utf-8 -*-
"""生成 TUNED_PARAMS_CALFINAL.json；不覆盖 CAL/CALFIX 精英参数。"""
import csv
import json
import re
from pathlib import Path

EV = Path(__file__).resolve().parents[2]
CFG = EV / "03_configs"
STDOUT = CFG / "crace" / "ppo_calfinal" / "formal_stdout.txt"
TRIALS = CFG / "calibration_trials_calfinal.csv"
SPACE = CFG / "TUNING_SPACE.json"
DEST = CFG / "TUNED_PARAMS_CALFINAL.json"


def main():
    if DEST.exists():
        raise SystemExit(f"REFUSED_EXISTING: {DEST}")
    text = STDOUT.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"Description of the final best configuration.*?:\s*\n(.*?)(?:\n\n|\Z)",
                  text, re.S)
    block = m.group(1) if m else ""
    switches = {k: v for k, v in re.findall(r"--([A-Za-z0-9_-]+)\s+([0-9.eE+-]+)", block)}
    mean = None
    for line in text.splitlines():
        if "mean value of the final best configuration" in line and "instances:" in line:
            m2 = re.match(r"[0-9.]+", line.split("instances:", 1)[1].strip())
            if m2:
                mean = float(m2.group(0))
                break
    exp = re.search(r"experimentsUsedSoFar:\s*(\d+)", text)
    experiments = int(exp.group(1)) if exp else None

    space = json.loads(SPACE.read_text(encoding="utf-8"))
    smap = {p["switch"].strip(): p for p in space["algorithms"]["ppo"]["params"]}
    params, boundary = {}, []
    for sw, val in switches.items():
        spec = smap.get("--" + sw)
        name = spec["name"] if spec else sw
        params[name] = val
        if spec and (float(val) <= spec["range"][0] or float(val) >= spec["range"][1]):
            boundary.append(name)

    rows = list(csv.DictReader(open(TRIALS, encoding="utf-8")))
    capped = sum(1 for r in rows if str(r["capped"]).lower() == "true")
    failed = sum(1 for r in rows if str(r["failed"]).lower() == "true")
    real = [float(r["objective"]) for r in rows
            if str(r["capped"]).lower() != "true" and r["objective"]]

    note = ("CALFINAL uses the EQFINAL in-memory multi-start path (60 s) with no report-to-env "
            "reconstruction; original CAL/CALFIX retained. ")
    note += ("No trial hit the 1e9 penalty." if not capped
             else f"{capped}/30 trials still hit the 1e9 penalty and are reported as-is.")
    if mean is not None and mean > 1e7:
        note += " Elite mean is penalty-dominated; do not quote as tuned quality."

    out = {
        "schema": "cal_tuned_params_v1",
        "phase": "CALFINAL",
        "tool": "crace 1.4.1",
        "objective": "D + 20*F",
        "source": "03_configs/crace/ppo_calfinal/formal_stdout.txt",
        "search_path": "run_ppo_multistart_seed.py, in-memory env, 60 s, no report rebuild",
        "algorithms": {
            "ppo": {
                "status": "DONE" if switches else "NO_ELITE",
                "params": params,
                "elite_mean_objective": mean,
                "experiments_used": experiments,
                "boundary_hits": boundary,
                "capped_trials": capped,
                "failed_trials": failed,
                "real_objective_min": min(real) if real else None,
                "real_objective_max": max(real) if real else None,
                "note": note,
                "eqfinal_relation": ("EQFINAL pre-registered max_pass=57 is not changed by CALFINAL; "
                                 "a different elite only justifies a separately pre-registered sensitivity run."),
            }
        },
    }
    DEST.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {DEST}")
    print(json.dumps(out["algorithms"]["ppo"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
