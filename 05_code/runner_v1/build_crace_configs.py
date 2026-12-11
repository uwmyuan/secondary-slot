# -*- coding: utf-8 -*-
"""Build one crace scenario directory per algorithm for CAL calibration.

Refuses to overwrite any existing config directory. Parameters come verbatim
from 03_configs/TUNING_SPACE.json. Budget is fixed here (pre-registered) and
uses maxExperiments only, since maxTime would require a second stdout value
from the target runner that we intentionally do not emit.
"""
import json
import sys
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2]
CONFIGS = EVIDENCE / "03_configs"
CRACE = CONFIGS / "crace"
PY = r"C:\ProgramData\anaconda3\python.exe"

# Pre-registered budgets (maxExperiments). See PRE_REGISTRATION.md.
BUDGET = {"alns": 80, "ga": 40, "dqn": 40, "ppo": 30}
SEED = 20261205


def fmt_switch(p):
    return p["switch"]


def fmt_type(p):
    t = p["type"]
    lo, hi = p["range"]
    if t == "i":
        rng = f"({int(lo)}, {int(hi)})"
    elif t == "r,log":
        rng = f"({lo}, {hi})"
        t = "r,log"
    else:
        rng = f"({lo}, {hi})"
    return t, rng


def write(path, text):
    if path.exists():
        raise SystemExit(f"REFUSED_EXISTING: {path}")
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    space = json.loads((CONFIGS / "TUNING_SPACE.json").read_text(encoding="utf-8"))
    for algo in ("alns", "ga", "dqn", "ppo"):
        cfg = CRACE / algo
        if cfg.exists():
            raise SystemExit(f"REFUSED_EXISTING: {cfg}")
        (cfg / "exec").mkdir(parents=True, exist_ok=False)
        (cfg / "logs").mkdir(parents=False, exist_ok=False)

        params = space["algorithms"][algo]["params"]
        plines = [
            "## CAL calibration parameters for " + algo,
            "## Generated from TUNING_SPACE.json; type/range frozen before runs.",
            "## 1:name 2:switch 3:type 4:range",
            "",
        ]
        for p in params:
            t, rng = fmt_type(p)
            plines.append(f"{p['name']:<16} \"{fmt_switch(p)}\"  {t:<6} {rng}")
        write(cfg / "parameters.txt", "\n".join(plines) + "\n")

        insts = CONFIGS.parent / "02_instances" / "calibration"
        ilines = [
            "## CAL calibration instances (absolute paths, trainInstancesDir empty).",
            "## Format: <instance path> [instance-specific args]",
            "",
        ]
        for sid in ("CAL-S01", "CAL-S02", "CAL-S03"):
            ilines.append(str(insts / f"{sid}.dat"))
        write(cfg / "instances-list.txt", "\n".join(ilines) + "\n")

        runner = CRACE / f"target_{algo}.py"
        s = f"""############################################################################
## crace scenario for CAL calibration - {algo}
## Generated from TUNING_SPACE.json; budget fixed before runs.
############################################################################
debugLevel = 0
logLevel = 1
execDir = "{cfg / 'exec'}"
logDir = "{cfg / 'logs'}"
parameterFile = "{cfg / 'parameters.txt'}"
trainInstancesDir = ""
trainInstancesFile = "{cfg / 'instances-list.txt'}"
sampleInstances = 0
targetRunner = "{runner}"
targetRunnerLauncher = "{PY} {runner}"
maxExperiments = {BUDGET[algo]}
maxTime = 0
seed = {SEED}
parallel = 0
firstTest = 3
eachTest = 1
confidence = 0.95
"""
        write(cfg / "scenario.txt", s)
        print(f"BUILT {cfg}")


if __name__ == "__main__":
    main()
