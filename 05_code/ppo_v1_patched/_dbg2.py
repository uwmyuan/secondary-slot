"""诊断2: 缓存训练后的 env, 精确剖析未分配 N 箱的候选空间。"""
import os, sys, pickle, random, datetime
import numpy as np
import torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
DAT = os.path.abspath(os.path.join(HERE, "..", "example_bigger2.dat"))
CACHE = os.path.join(HERE, "_dbg_env.pkl")
SEED = 0


def build_env():
    import ppo_train
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(
        DAT, episodes=80, search=False, logdir="results/ppo/_dbg_unassigned_tb",
        first_ratio=0.2, alpha_schedule=(0.1, 0.4),
        curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)
    best_sol = hist.get("best_solution")
    if best_sol is not None:
        env = best_sol[3]
    return env


def get_env(force=False):
    if not force and os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            return pickle.load(f)
    env = build_env()
    try:
        with open(CACHE, "wb") as f:
            pickle.dump(env, f)
        print(f"[cache] 已写入 {CACHE}")
    except Exception as e:
        print(f"[cache] 写入失败(不影响本次): {e}")
    return env


def main():
    force = "--fresh" in sys.argv
    env = get_env(force)
    print("post_repair 前 unassigned =",
          sum(1 for i, c in enumerate(env.containers)
              if c.get("type") in ("N1", "N2") and (i, 1) not in env.assignments))
    env.post_repair()
    six = env.six_metrics()
    print("post_repair 后 六项:", six)

    un = [i for i, c in enumerate(env.containers)
          if c.get("type") in ("N1", "N2") and (i, 1) not in env.assignments]
    print("未分配 N:", un)

    allp = env._all_positions()
    print(f"位置总数 = {len(allp)}")

    for idx in un:
        c = env.containers[idx]
        print(f"\n===== idx={idx} type={c.get('type')} A={c.get('A')} L={c.get('L')} "
              f"require_second={c.get('require_second')} =====")
        tf = 0
        stats = {"free": 0, "Mfirst": 0, "blk": 0, "toomany": 0}
        detail = []
        for p in allp:
            t_ar, t_le = env._compute_times(c, p)
            if not env._time_feasible(c, t_ar, t_le):
                continue
            tf += 1
            blk = env._blockers_at(p, t_ar, t_le)
            if blk is None:
                stats["Mfirst"] += 1
                continue
            if not blk:
                stats["free"] += 1
                detail.append((p, t_ar, t_le, "FREE",
                               env._state_valid(p, t_ar, t_le)))
                continue
            stats["blk"] += 1
            if len(detail) < 40:
                sig = [(b, bp, env.containers[b].get("type")) for b, bp in blk]
                detail.append((p, t_ar, t_le, sig, None))
        print(f"  时间可行位置数 = {tf} / {len(allp)}; 统计 = {stats}")
        print(f"  样例(前 25):")
        for d in detail[:25]:
            print("   ", d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
