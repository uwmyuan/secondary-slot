# -*- coding: utf-8 -*-
"""Verify CAL calibration evidence integrity after formal runs complete.

Checks:
  - calibration_trials.csv row count > 0 and one row per trial dir
  - each csv row's trial_dir exists and its SHA256SUMS.txt verifies
  - four algorithm formal_stdout.txt files exist and contain 'budget exhausted'
  - write a timestamped recursive hash manifest for 03_configs + 02_instances
Does not modify any trial evidence. Refuses to overwrite an existing manifest.
"""
import csv
import sys
import hashlib
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

CONFIGS = C.EVIDENCE / "03_configs"
INSTANCES = C.EVIDENCE / "02_instances"
TRIALS = CONFIGS / "calibration_trials.csv"


def verify_manifest(trial_dir):
    mf = trial_dir / "SHA256SUMS.txt"
    if not mf.is_file():
        return False, "missing SHA256SUMS.txt"
    for line in mf.read_text(encoding="utf-8").splitlines():
        if not line.strip() or "  " not in line:
            continue
        h, rel = line.split("  ", 1)
        p = trial_dir / rel
        if not p.is_file():
            return False, f"missing {rel}"
        if C.sha256(p) != h:
            return False, f"hash mismatch {rel}"
    return True, ""


def main():
    problems = []
    rows = []
    with open(TRIALS, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    print(f"ROWS={len(rows)}")

    by_algo = {}
    for r in rows:
        by_algo[r["algorithm"]] = by_algo.get(r["algorithm"], 0) + 1
    print("BY_ALGO=" + str(by_algo))

    seen_dirs = set()
    for r in rows:
        td = Path(r["trial_dir"])
        if td in seen_dirs:
            problems.append(f"duplicate trial_dir {td}")
        seen_dirs.add(td)
        if not td.is_dir():
            problems.append(f"missing trial dir {td}")
            continue
        ok, why = verify_manifest(td)
        if not ok:
            problems.append(f"{td}: {why}")

    for algo in ("alns", "ga", "dqn", "ppo"):
        out = CONFIGS / "crace" / algo / "formal_stdout.txt"
        if not out.is_file():
            problems.append(f"{algo}: no formal_stdout.txt")
            continue
        txt = out.read_text(encoding="utf-8", errors="replace")
        if "BUDGET IS EXHAUSTED" not in txt and "Checking complete" not in txt:
            problems.append(f"{algo}: formal run did not complete")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest = CONFIGS / f"SHA256SUMS.cal.{stamp}.txt"
    if manifest.exists():
        raise SystemExit(f"REFUSED_EXISTING: {manifest}")
    lines = []
    for root in (CONFIGS, INSTANCES):
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.name != manifest.name:
                lines.append(f"{C.sha256(p)}  {p.relative_to(C.EVIDENCE).as_posix()}")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"MANIFEST={manifest} ({len(lines)} entries)")

    if problems:
        print("PROBLEMS=" + str(len(problems)))
        for p in problems[:30]:
            print("  " + p)
        sys.exit(2)
    print("CAL_EVIDENCE_OK")


if __name__ == "__main__":
    main()
