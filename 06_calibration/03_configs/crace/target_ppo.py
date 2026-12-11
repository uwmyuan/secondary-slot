# -*- coding: utf-8 -*-
"""crace target runner for PPO (two-stage rollout + local search). Delegates to runner_v1/crace_target_common."""
import sys
from pathlib import Path

runner_dir = Path(__file__).resolve().parents[2] / "01_code" / "runner_v1"
sys.path.insert(0, str(runner_dir))
from crace_target_common import main  # noqa: E402

if __name__ == "__main__":
    main("ppo")
