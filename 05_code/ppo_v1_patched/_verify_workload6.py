"""验证 workload6 口径 B: 除 M1/M2 首箱位外, N1/N2 首位+二次位 与 M1/M2 二次位 均计入。
跑短训练后, 比对 env.workload6 与从 assignments 重算的口径 B, 两者必须完全一致。
同时打印各箱区作业量, 供人眼核对。"""
import os, sys, datetime, random
import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppo_train
from ppo_data import DataLoader
from ppo import YardEnvPPO, F_WEIGHT

DAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "example_bigger2.dat"))
SEED = 0


def recompute_workload6(env):
    """从 env.assignments 重算口径 B 的 workload6, 作为基准。"""
    wl = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}
    for idx, c in enumerate(env.containers):
        t = c.get("type")
        f = env.assignments.get((idx, 1))
        s = env.assignments.get((idx, 2))
        if t in ("N1", "N2"):
            if f:
                wl[env._get_zone_key(f[0])] += 1
            if s:
                wl[env._get_zone_key(s[0])] += 1
        else:  # M1/M2: 仅二次位计入
            if s:
                wl[env._get_zone_key(s[0])] += 1
    return wl


def run_verify(seed, base_out):
    """对单个随机种子跑完整训练+深档验收, 返回 (all_zero, six, env, out_dir, obj)。"""
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    out_dir = os.path.join(base_out, "seed%d" % seed)
    os.makedirs(out_dir, exist_ok=True)

    print(f"\n[verify seed={seed}] dat={DAT} out={out_dir}")
    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(
        DAT, episodes=80, search=False, logdir=os.path.join(out_dir, "tb"),
        first_ratio=0.2, alpha_schedule=(0.1, 0.4),
        curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)

    best_sol = hist.get("best_solution")
    if best_sol is not None:
        env = best_sol[3]

    import copy as _copy
    candidates = [("final", env)] + [("close%d" % i, e) for i, e in enumerate(hist.get("close_envs", []) or [])]
    chosen = None
    for tag, cand in candidates:
        ce = _copy.deepcopy(cand)
        try:
            ce.post_repair(deep=True)
        except Exception as _e:
            print(f"[verify seed={seed}] 候选 {tag} 深档修复异常: {_e}")
            continue
        s = ce.six_metrics()
        HARD = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
        if all(s[k] == 0 for k in HARD):
            from _objective_check import total_distance
            Dc = total_distance(ce); f6c = ce._compute_F6()
            obj = Dc + F_WEIGHT * f6c
            print(f"[verify seed={seed}] 候选 {tag} 深档 -> 六指标全0 (D={Dc:.1f} F6={f6c})")
            if chosen is None or obj < chosen[0]:
                chosen = (obj, ce, tag)
        else:
            print(f"[verify seed={seed}] 候选 {tag} 深档 -> un={s['unassigned']} C21={s['C21']} C23={s['C23']} C24={s['C24']} f={s['formula_fail']} init={s['init_mismatch']}")

    if chosen is not None:
        env = chosen[1]
        print(f"[verify seed={seed}] 选定验收解来源: {chosen[2]}")
    else:
        env.post_repair(deep=True)

    six = env.six_metrics()
    HARD = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
    all_zero = all(six[k] == 0 for k in HARD)
    print(f"[verify seed={seed}] 六项硬指标: {six} 全0={all_zero}")
    return all_zero, six, env, out_dir


def main():
    import pickle as _pkl
    seeds = [int(x) for x in sys.argv[1:]] or [0]
    base_out = os.path.join("results", "ppo", "verify_wl6_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base_out, exist_ok=True)
    print(f"[verify] seeds={seeds} base_out={base_out}")

    best = None      # (unassigned, obj, env, out_dir, seed)
    for seed in seeds:
        all_zero, six, env, out_dir = run_verify(seed, base_out)
        from _objective_check import total_distance
        obj = total_distance(env) + F_WEIGHT * env._compute_F6()
        key = (six["unassigned"], obj)
        if best is None or key < best[0]:
            best = (key, env, out_dir, seed)
        if all_zero:
            print(f"[verify] seed={seed} 已达成 unassigned=0, 提前结束多种子搜索。")
            break

    _, env, out_dir, seed = best
    print(f"[verify] 全局最优验收解: seed={seed} out={out_dir}")
    _pkl.dump(env, open(os.path.join(base_out, "best_env.pkl"), "wb"))

    wl_env = dict(env.workload6)
    wl_ref = recompute_workload6(env)

    print("\n========== workload6 口径 B 验证 ==========")
    print(f"  env.workload6 (运行时累加): {wl_env}")
    print(f"  从 assignments 重算 (基准): {wl_ref}")
    arr_env = [wl_env["P-1"],wl_env["P-2"],wl_env["P-3"],wl_env["P-4"],wl_env["R-1"],wl_env["R-2"]]
    arr_ref = [wl_ref["P-1"],wl_ref["P-2"],wl_ref["P-3"],wl_ref["P-4"],wl_ref["R-1"],wl_ref["R-2"]]
    print(f"  各箱区作业量 env: {arr_env}")
    print(f"  各箱区作业量 ref: {arr_ref}")
    f6_env = max(arr_env) - min(arr_env)
    f6_ref = max(arr_ref) - min(arr_ref)
    print(f"  F6 env={f6_env} ref={f6_ref}")

    ok = (wl_env == wl_ref)
    print(f"\n  一致性: {'PASS' if ok else 'FAIL'}")
    if not ok:
        for k in wl_env:
            if wl_env[k] != wl_ref[k]:
                print(f"    {k}: env={wl_env[k]} ref={wl_ref[k]} (diff={wl_env[k]-wl_ref[k]})")

    # 二次位是否被计入 (验证口径 B 的关键)
    n_second = sum(1 for (idx, ph) in env.assignments if ph == 2)
    print(f"\n  二次位分配数(总): {n_second}")
    # 按 M/N 分类统计二次位
    n_second_N = sum(1 for (idx, ph) in env.assignments if ph == 2 and env.containers[idx].get("type") in ("N1","N2"))
    n_second_M = sum(1 for (idx, ph) in env.assignments if ph == 2 and env.containers[idx].get("type") in ("M1","M2"))
    print(f"    其中 N1/N2 二次位: {n_second_N}, M1/M2 二次位: {n_second_M}")
    sum_first_N = sum(1 for (idx, ph) in env.assignments if ph == 1 and env.containers[idx].get("type") in ("N1","N2"))
    print(f"  N1/N2 首位分配数: {sum_first_N}")
    print(f"  workload6 聚合总量: {sum(arr_ref)} (应 = {sum_first_N + n_second_N + n_second_M})")
    assert sum(arr_ref) == sum_first_N + n_second_N + n_second_M, "聚合总量与口径B不符"

    # 生成报告供人眼核对
    from ppo_report import save_all_reports
    total_D, f6 = save_all_reports(out_dir, env, {}, seed=seed)
    print(f"\n[verify] 报告已生成: {out_dir}")
    print(f"[verify] D={total_D} F6={f6}")

    with open(os.path.join(out_dir, "ppo_result.txt"), encoding="utf-8") as f:
        txt = f.read()
    # 提取报告里的"各箱区作业量"
    import re
    m = re.search(r"各箱区作业箱量:\s*\[([^\]]+)\]", txt)
    if m:
        print(f"\n[报告字段] 各箱区作业箱量: [{m.group(1)}]")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
