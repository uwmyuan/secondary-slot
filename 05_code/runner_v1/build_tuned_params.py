# -*- coding: utf-8 -*-
"""Derive TUNED_PARAMS.json from crace final logs + calibration_trials.csv.

Parses the 'Description of the final best configuration' block in each
algorithm's formal_stdout.txt, maps switches back to parameter names via
TUNING_SPACE.json, records the elite mean value, and flags boundary hits.
Does not modify any crace output; writes TUNED_PARAMS.json only if absent.
"""
import json
import re
import sys
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2]
CONFIGS = EVIDENCE / "03_configs"
CRACE = CONFIGS / "crace"


def parse_switches(text):
    """Extract '--name value' pairs from the final-best description block."""
    m = re.search(r"Description of the final best configuration.*?:\s*\n(.*?)(?:\n\n|\Z)",
                  text, re.S)
    block = m.group(1) if m else ""
    pairs = re.findall(r"--([A-Za-z0-9_-]+)\s+([0-9.eE+-]+)", block)
    return {k: v for k, v in pairs}


def main():
    space = json.loads((CONFIGS / "TUNING_SPACE.json").read_text(encoding="utf-8"))
    out = {
        "schema": "cal_tuned_params_v1",
        "tool": "crace 1.4.1",
        "objective": "D + 20*F",
        "source": "final best configuration per algorithm from formal crace stdout",
        "algorithms": {},
    }
    
    for algo in ("alns", "ga", "dqn", "ppo"):
        stdout = CRACE / algo / "formal_stdout.txt"
        if not stdout.is_file():
            out["algorithms"][algo] = {"status": "NOT_RUN", "note": "formal_stdout.txt missing"}
            continue
        text = stdout.read_text(encoding="utf-8", errors="replace")
        switches = parse_switches(text)
        mean = None
        for line in text.splitlines():
            if "mean value of the final best configuration" in line and "instances:" in line:
                tail = line.split("instances:", 1)[1].strip()
                m2 = re.match(r"[0-9.]+", tail)
                if m2:
                    mean = float(m2.group(0))
                    break
        exp_m = re.search(r"experimentsUsedSoFar:\s*(\d+)", text)
        experiments = int(exp_m.group(1)) if exp_m else None

        switch_to_name = {p["switch"].strip(): p["name"] for p in space["algorithms"][algo]["params"]}
        params = {}
        boundary = []
        for sw, val in switches.items():
            key = "--" + sw
            name = switch_to_name.get(key, sw)
            params[name] = val
            for p in space["algorithms"][algo]["params"]:
                if p["name"] == name:
                    lo, hi = p["range"]
                    if float(val) <= lo or float(val) >= hi:
                        boundary.append(name)

        note = ("elite on range boundary; per PRE_REGISTRATION expand range "
                "and rerun in a new directory" if boundary else "")
        if mean is not None and mean > 1e7:
            note = ("WEAK EVIDENCE: elite mean is dominated by the 1e9 hard-metric "
                    "penalty; nominal crace elite mean is not a clean objective; "
                    "do not quote it as a tuned quality value. " + note).strip()

        out["algorithms"][algo] = {
            "status": "DONE" if switches else "NO_ELITE",
            "params": params,
            "elite_mean_objective": mean,
            "experiments_used": experiments,
            "boundary_hits": boundary,
            "note": note,
        }

    dest = CONFIGS / "TUNED_PARAMS.json"
    if dest.exists():
        raise SystemExit(f"REFUSED_EXISTING: {dest}")
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {dest}")
    for algo, d in out["algorithms"].items():
        print(algo, d["status"], d.get("params"), "mean=", d.get("elite_mean_objective"),
              "boundary=", d.get("boundary_hits"))


if __name__ == "__main__":
    main()
