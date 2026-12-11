# -*- coding: utf-8 -*-
"""CAL calibration instance generation with no-overwrite + manifest + hash.

Uses the frozen generator (generator_v1/generate_feasible_input.py) verbatim.
Refuses to overwrite any existing .dat. Writes INSTANCE_MANIFEST.csv and a
FAILURE note if any generation fails. Follows plan section 6.2 gate: the
instance itself is admitted by generator feasibility; the six-hard-metric
gate is evaluated later by the target runners, not by this script.
"""
import os
import sys
import csv
import subprocess
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

GEN = C.CODE / "generator_v1_patched" / "generate_feasible_input.py"
OUT_ROOT = C.EVIDENCE / "02_instances" / "calibration"


def run_one(row):
    """row has: id, preset|custom, seed, extra args string."""
    inst_id = row["id"]
    dest = OUT_ROOT / f"{inst_id}.dat"
    if dest.exists():
        raise SystemExit(f"REFUSED_EXISTING: {dest}")
    cmd = [C.PY, str(GEN)]
    if row.get("preset"):
        cmd += ["--preset", row["preset"]]
    else:
        for k in ("n1", "n2", "m1", "m2", "k1", "k2"):
            if row.get(k) is not None:
                cmd += [f"--{k}", str(row[k])]
    cmd += ["--seed", str(row["seed"]), "--output", str(dest)]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = "0"
    log = OUT_ROOT / f"{inst_id}.gen.log"
    if log.exists():
        raise SystemExit(f"REFUSED_EXISTING: {log}")
    with open(log, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("CMD: " + " ".join(cmd) + "\n")
        p = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    if not dest.is_file() or p.returncode != 0:
        raise SystemExit(f"GENERATION_FAILED {inst_id} rc={p.returncode} log={log}")
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True, help="CSV with columns id,preset,seed,n1,n2,m1,m2,k1,k2")
    args = ap.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    manifest = OUT_ROOT / "INSTANCE_MANIFEST.csv"
    if manifest.exists():
        raise SystemExit(f"REFUSED_EXISTING: {manifest}")

    with open(args.plan, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))

    generated = []
    for row in rows:
        row = {k: (v if v not in ("", None) else None) for k, v in row.items()}
        dest = run_one(row)
        generated.append((row, dest))

    cols = ["instance_id", "path", "preset", "seed", "n1", "n2", "m1", "m2",
            "k1", "k2", "bytes", "sha256", "generator", "gen_log"]
    with open(manifest, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for row, dest in generated:
            w.writerow([
                row["id"], str(dest), row.get("preset") or "", row["seed"],
                row.get("n1") or "", row.get("n2") or "", row.get("m1") or "",
                row.get("m2") or "", row.get("k1") or "", row.get("k2") or "",
                dest.stat().st_size, C.sha256(dest), str(GEN),
                str(OUT_ROOT / f"{row['id']}.gen.log"),
            ])

    print(f"GENERATED={len(generated)}")
    print(f"MANIFEST={manifest}")


if __name__ == "__main__":
    main()
