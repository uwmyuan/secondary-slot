# -*- coding: utf-8 -*-
"""对比 CALFIX 校准的「报告重建 LS」与 EQFINAL 的「内存直接 LS」两条路径。只读。"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PPO = HERE.parent / "ppo_v1_patched"
sys.path.insert(0, str(PPO))

import _local_search as LS  # noqa: E402
from ppo_data import DataLoader  # noqa: E402
from _objective_check import rollout, total_distance  # noqa: E402
from _local_search import local_search, SIX_KEYS  # noqa: E402

TRIAL = (HERE.parent.parent / "04_runs" / "calibration_calfix" / "ppo"
         / "c1_i3_s380812_20261209T143345Z_35256")
DAT = HERE.parent.parent / "02_instances" / "calibration" / "CAL-S03.dat"


def show(tag, env):
    six = env.six_metrics()
    print(tag, "six=", {k: six.get(k) for k in SIX_KEYS},
          "D=", round(total_distance(env), 1), "F=", env._compute_F6())


def main():
    # 路径 A：EQFINAL 所用，内存 env 直接局部搜索
    data = DataLoader().load_example6C(str(DAT))
    env_a = rollout(data, 380812)
    show("A_rollout", env_a)
    env_a = local_search(env_a, max_pass=57, log=lambda *a, **kw: None)
    show("A_after_LS", env_a)

    # 路径 B：CAL/CALFIX 校准所用，从 ppo_result.txt 重建 env 后局部搜索
    report = TRIAL / "rollout" / "result" / "ppo_result.txt"
    entries = LS.parse_result(str(report))
    env_b = LS.build_env(str(DAT.resolve()), entries)
    show("B_rebuilt", env_b)
    env_b = local_search(env_b, max_pass=57, log=lambda *a, **kw: None)
    show("B_after_LS", env_b)


if __name__ == "__main__":
    main()
