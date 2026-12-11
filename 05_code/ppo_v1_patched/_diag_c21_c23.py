"""诊断 C21(同箱位时间冲突) 与 C23(同栈时序违反) 的具体违反对。
跑短训(seed=0) 复现 C21=2, C23=2, dump 详列以定位根因。"""
import os, sys, random
import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppo_train

DAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "example_bigger2.dat"))
SEED = 0
EPS = 1e-6


def collect_slots(env):
    """slot_key -> [(t_arr, t_dep, ckey, phase)]"""
    slots = {}
    for (idx, ph), (pos, t_ar, t_le) in env.assignments.items():
        c = env.containers[idx]
        key = (pos, idx, ph)
        slots.setdefault((pos[0], pos[1], pos[2], pos[3]), []).append((t_ar, t_le, f"{c.get('type')}[{idx}]/p{ph}"))
    return slots


def find_c21(slots):
    """同箱位相邻区间: 后箱到达 < 前箱离开 - eps (旧判定) AND == 前箱离开 (issue0810#1)"""
    out_strict, out_equal = [], []
    for s_key, ivs in slots.items():
        ivs = sorted(ivs, key=lambda x: x[0])
        for i in range(len(ivs) - 1):
            a_prev, l_prev, k_prev = ivs[i]
            a_next, l_next, k_next = ivs[i+1]
            if a_next < l_prev - EPS:
                out_strict.append((s_key, ivs[i], ivs[i+1]))
            elif abs(a_next - l_prev) < EPS:
                out_equal.append((s_key, ivs[i], ivs[i+1]))
    return out_strict, out_equal


def find_c23(env):
    """C23: 上层箱必须严格先于覆盖它的下层箱离开 (ul < ll strict)
    违反: 同 (yard,i,j), k>1 的上层 vs k-1 下层, 区间有重叠时 ul >= ll - eps"""
    out = []
    by_col = {}
    for (idx, ph), (pos, t_ar, t_le) in env.assignments.items():
        c = env.containers[idx]
        by_col.setdefault((pos[0], pos[1], pos[2]), {1: [], 2: [], 3: [], 4: []})[pos[3]].append((t_ar, t_le, f"{c.get('type')}[{idx}]/p{ph}", idx, ph, pos))
    for col, layers in by_col.items():
        for k in sorted(layers.keys()):
            if k <= 1: continue
            for ua, ul, uck, uidx, uph, upos in layers[k]:
                # 找覆盖此上层的下层箱
                for la, ll, lck, lidx, lph, lpos in layers.get(k-1, []):
                    if la <= ua + EPS and ll >= ul - EPS:
                        # 覆盖关系成立, 检查 C23: 上层必须严格先于下层离开
                        if not (ul < ll - EPS):
                            out.append((col, k, (ua, ul, uck), (la, ll, lck)))
    return out


def main():
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)

    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(
        DAT, episodes=80, search=False, logdir="runs/diag",
        first_ratio=0.2, alpha_schedule=(0.1,0.4),
        curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)
    best_sol = hist.get("best_solution")
    if best_sol is not None:
        env = best_sol[3]
    env.post_repair()

    six = env.six_metrics()
    print(f"[diag] six_metrics: {six}")

    slots = collect_slots(env)
    strict, equal = find_c21(slots)
    print(f"\n=== C21 严格重叠 (<): {len(strict)} 个 ===")
    for s_key, iv1, iv2 in strict[:20]:
        print(f"  {s_key}: {iv1}  vs  {iv2}")
    print(f"\n=== C21 同时刻 (==, issue0810#1): {len(equal)} 个 ===")
    for s_key, iv1, iv2 in equal[:20]:
        print(f"  {s_key}: 前箱离开={iv1[1]} 后箱到达={iv2[0]} | {iv1} -> {iv2}")

    c23 = find_c23(env)
    print(f"\n=== C23 栈时序违反: {len(c23)} 个 ===")
    for col, k, upper, lower in c23[:20]:
        print(f"  col={col} k={k}: upper={upper}  lower={lower}")

    # 特殊检查: M 类在 t=0 离开(issue0810#2)
    print(f"\n=== M 类首位 t_ar/t_le 检查 (issue0810#2) ===")
    for idx, c in enumerate(env.containers):
        if c.get("type") not in ("M1", "M2"): continue
        f = env.assignments.get((idx, 1))
        if not f: continue
        pos, t_ar, t_le = f
        if t_ar == 0 or t_le <= 1:
            print(f"  {c['type']}[{idx}] pos={pos} t_ar={t_ar} t_le={t_le} A={c.get('A',0)} L={c.get('L',0)}")


if __name__ == "__main__":
    main()
