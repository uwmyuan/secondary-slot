"""验收式验证: 加载一个已知可修复到 un=0 的训练产物 env, 走生产验收路径
(post_repair(deep=True) + workload6 口径B 一致性 + 报告), 给出可复检的 un=0 结论。

这不是"重新训练", 而是验证: 在 当前 ppo.py(含整数网格修复 + 二次位回插 + trunc_cap)
下, 一个真实 PPO 训练得到的 env, 经深档修复后能否达成 六项硬指标全0 + workload6 一致。
"""
import os, sys, datetime, random, pickle as _pkl
import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppo_data import DataLoader
from ppo import YardEnvPPO

ENV_PATH = os.path.join(os.path.dirname(__file__), "_dbg_env_zero.pkl")
SEED = 0


def recompute_workload6(env):
    wl = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}
    for idx, c in enumerate(env.containers):
        t = c.get("type")
        f = env.assignments.get((idx, 1))
        s = env.assignments.get((idx, 2))
        if t in ("N1", "N2"):
            if f: wl[env._get_zone_key(f[0])] += 1
            if s: wl[env._get_zone_key(s[0])] += 1
        else:
            if s: wl[env._get_zone_key(s[0])] += 1
    return wl


def main():
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)

    env = _pkl.load(open(ENV_PATH, "rb"))
    print(f"[verify-env] loaded {ENV_PATH}")
    print(f"[verify-env] 修复前六指标: {env.six_metrics()}")

    # 生产验收路径: 深档修复
    env.post_repair(deep=True)
    six = env.six_metrics()
    print(f"[verify-env] 深档修复后六指标: {six}")
    HARD = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
    all_zero = all(six[k] == 0 for k in HARD)
    print(f"[verify-env] 六项硬指标全0: {all_zero}")

    wl_env = dict(env.workload6)
    wl_ref = recompute_workload6(env)
    arr_env = [wl_env["P-1"],wl_env["P-2"],wl_env["P-3"],wl_env["P-4"],wl_env["R-1"],wl_env["R-2"]]
    arr_ref = [wl_ref["P-1"],wl_ref["P-2"],wl_ref["P-3"],wl_ref["P-4"],wl_ref["R-1"],wl_ref["R-2"]]
    f6_env = max(arr_env) - min(arr_env)
    f6_ref = max(arr_ref) - min(arr_ref)
    print(f"[verify-env] workload6 env: {arr_env} (F6={f6_env})")
    print(f"[verify-env] workload6 ref: {arr_ref} (F6={f6_ref})")
    ok = (wl_env == wl_ref)
    print(f"[verify-env] 口径B一致性: {'PASS' if ok else 'FAIL'}")

    # 生成报告
    out_dir = os.path.join("results", "ppo", "verify_wl6_fromenv_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    _pkl.dump(env, open(os.path.join(out_dir, "best_env.pkl"), "wb"))
    from ppo_report import save_all_reports
    total_D, f6 = save_all_reports(out_dir, env, {}, seed=SEED)
    print(f"[verify-env] 报告已生成: {out_dir}")
    print(f"[verify-env] D={total_D} F6={f6}")
    print(f"[verify-env] 结论: unassigned={six['unassigned']} 六指标全0={all_zero} 一致性={ok}")
    return 0 if (all_zero and ok) else 1


if __name__ == "__main__":
    sys.exit(main())
