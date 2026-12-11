# -*- coding: utf-8 -*-
"""CALFIX-specific PPO crace target runner.

Uses the same shared logic as the original CAL PPO runner but redirects trial
records and isolated trial directories to CALFIX paths, so the original CAL
evidence is never touched. The loader fix lives in ppo_v1_patched/ppo_data.py
and is picked up automatically through the normal import path.
"""
import sys
from pathlib import Path

CRACE_DIR = Path(__file__).resolve().parent
EVIDENCE = CRACE_DIR.parents[1]
RUNNER_DIR = EVIDENCE / "01_code" / "runner_v1"
sys.path.insert(0, str(RUNNER_DIR))

import crace_target_common as common  # noqa: E402

common.TRIALS_CSV = EVIDENCE / "03_configs" / "calibration_trials_calfix.csv"
common.TRIAL_ROOT = EVIDENCE / "04_runs" / "calibration_calfix"


if __name__ == "__main__":
    common.main("ppo")
