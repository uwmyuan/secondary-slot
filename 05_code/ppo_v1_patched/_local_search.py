# -*- coding: utf-8 -*-
"""BEST 快照局部搜索: 解析已核验的 ppo_result.txt, 重建 env 解,
在六项硬指标(C21/C23/C24/unassigned/formula_fail/init_mismatch)守门下,
对每个箱做 移首位/移二位/新增转运/取消转运 邻域下降, 目标 obj = D + F_WEIGHT*F6.
用法: python -X utf8 _local_search.py <result_dir>  →  输出 <result_dir>_ls
"""
import os, re, sys, io, copy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppo import YardEnvPPO, F_WEIGHT
from ppo_data import DataLoader
from _objective_check import total_distance

# PATCH 2026-12-02: 历史配置重建用权重可通过环境变量覆盖；默认行为不变。
F_WEIGHT = float(os.environ.get("PPO_LS_F_WEIGHT", str(F_WEIGHT)))

SIX_KEYS = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
POS_RE = re.compile(r"(港口堆场|铁路堆场)\((\d+),\s*(\d+),\s*(\d+)\)\s*\|?\s*到达时刻\s*([\-\d\.]+)\s*\|\s*离开时刻\s*([\-\d\.]+)")
HEAD_RE = re.compile(r"^(待分配进口集装箱|待分配出口集装箱|已堆存进口集装箱|已堆存出口集装箱)(\d+)：")
TYPE_MAP = {"待分配进口集装箱": "N1", "待分配出口集装箱": "N2",
            "已堆存进口集装箱": "M1", "已堆存出口集装箱": "M2"}


def parse_result(path):
    """解析报告详细分配段 → {(type, ordinal): [(pos,ar,le), ...]} (首位在前, 二位在后)"""
    entries = {}
    cur = None
    for line in io.open(path, encoding="utf-8"):
        m = HEAD_RE.match(line.strip())
        if m:
            cur = (TYPE_MAP[m.group(1)], int(m.group(2)))
            entries[cur] = []
        if cur is None:
            continue
        if HEAD_RE.match(line.strip()) or "第二箱位" in line:
            for ym in POS_RE.finditer(line):
                yard = "P" if ym.group(1) == "港口堆场" else "R"
                pos = (yard, int(ym.group(2)), int(ym.group(3)), int(ym.group(4)))
                entries[cur].append((pos, float(ym.group(5)), float(ym.group(6))))
    return entries


def build_env(dat_path, entries):
    loader = DataLoader()
    data = loader.load_example6C(dat_path)
    env = YardEnvPPO()
    env.reset(data)
    env.tolerance = 0
    # 建立 (type, ordinal) → 全局 idx 映射 (与 ppo_report 写出顺序一致)
    key2idx = {}
    counters = {"N1": 0, "N2": 0}
    m_ord = {"M1": 0, "M2": 0}
    for idx, c in enumerate(env.containers):
        t = c.get("type")
        if t in ("N1", "N2"):
            counters[t] += 1
            key2idx[(t, counters[t])] = idx
        else:
            m_ord[t] += 1
            key2idx[(t, c.get("m_id", m_ord[t]))] = idx
    env.assignments = {}
    for key, recs in entries.items():
        if key not in key2idx or not recs:
            continue
        idx = key2idx[key]
        inst = recs[0][0]
        cal = recs[1][0] if len(recs) > 1 else None
        fle = recs[0][2]
        # 用简化时间模型重算时刻(位置来自解析结果, 时刻按 到港+1/离港-2 重算)
        ts = compute_times(env, idx, inst, cal, fle)
        if ts is None:
            # 方向/时间不可行时回退到解析时刻, 交由后续局部搜索修正
            env.assignments[(idx, 1)] = recs[0]
            if len(recs) > 1:
                env.assignments[(idx, 2)] = recs[1]
            continue
        ar1, le1, ar2, le2 = ts
        env.assignments[(idx, 1)] = (inst, ar1, le1)
        if cal is not None:
            env.assignments[(idx, 2)] = (cal, ar2, le2)
    rebuild(env)
    return env


def rebuild(env):
    """从 assignments 重建 occupancy/_assign_list/workload6 (六项硬指标与报告的共同依据)"""
    env.occupancy = {}
    env._assign_list = []
    for (idx, ph), (pos, ar, le) in sorted(env.assignments.items()):
        env._apply_occupancy(pos, ar, le)
        env._assign_list.append((idx, ph, pos, ar, le))
    for z in env.workload6:
        env.workload6[z] = 0
    # 箱区工作量口径(简化模型): 不含 M 类首箱位(初始箱位, 数据锁定);
    # 统计 N1/N2 的首箱位 + 二次位, 以及 M1/M2 的二次位。
    for idx, c in enumerate(env.containers):
        t = c.get("type")
        f = env.assignments.get((idx, 1))
        s = env.assignments.get((idx, 2))
        if t in ("N1", "N2"):
            if f:
                env.workload6[env._get_zone_key(f[0])] += 1
            if s:
                env.workload6[env._get_zone_key(s[0])] += 1
        else:  # M1/M2: 仅二次位计入
            if s:
                env.workload6[env._get_zone_key(s[0])] += 1


def compute_times(env, idx, inst, cal, keep_fle):
    """简化时间模型: 到港+1 / 离港-2, 不依赖距离。
    规则(用户验收口径):
      (1) 待分配首位到达 = 到港时刻 + 1
      (2) 有二次位时 首位离开 ≥ 首位到达 + 1
      (3) 二次位到达 = 首位离开 + 1
      (4) 二次位离开 = 离港时刻 - 2
      (5) 无二次位时 首位离开 = 离港时刻 - 2
    M 类首位到达 = 0 (已在位)。返回 (ar1,le1,ar2,le2) 或 None(非法方向/时间不可行)。"""
    c = env.containers[idx]
    t = c.get("type")
    A, L = c.get("A", 0), c.get("L", 0)
    # 位置方向可行性 (C4/C5): N1 首位须港口、二次位须铁路; N2 首位须铁路、二次位须港口;
    # M1 首位须港口、二次位须铁路; M2 首位须铁路、二次位须港口。
    if cal is not None:
        if t == "N1" and (inst[0] != "P" or cal[0] != "R"):
            return None
        if t == "N2" and (inst[0] != "R" or cal[0] != "P"):
            return None
        if t == "M1" and (inst[0] != "P" or cal[0] != "R"):
            return None
        if t == "M2" and (inst[0] != "R" or cal[0] != "P"):
            return None
    ar1 = 0.0 if t in ("M1", "M2") else (A + 1)
    if cal is None:
        le1 = L - 2
        if t in ("N1", "N2") and le1 < ar1 + 1:   # 最短停留 ≥ 1
            return None
        return ar1, le1, None, None
    # 有二次位
    le1 = ar1 + 1                       # 规则(2): 首位离开 ≥ 首位到达 + 1 (取最小)
    ar2 = le1 + 1                       # 规则(3)
    le2 = L - 2                         # 规则(4)
    if le2 < ar2 + 1:
        return None
    return ar1, le1, ar2, le2


def try_candidate(env, idx, inst, cal, keep_fle):
    """构造该箱新的 (idx,1)/(idx,2) 记录; 时间不可行返回 None"""
    ts = compute_times(env, idx, inst, cal, keep_fle)
    if ts is None:
        return None
    ar1, le1, ar2, le2 = ts
    recs = {(idx, 1): (inst, ar1, le1)}
    if cal is not None:
        recs[(idx, 2)] = (cal, ar2, le2)
    return recs


def local_search(env, max_pass=60, log=print):
    all_pos = env._all_positions()
    rebuild(env)
    W_HARD = float(os.environ.get("PPO_LS_HARD_PENALTY", "1000000"))  # 默认仍优先压零硬指标
    hard0 = sum(env.six_metrics()[k] for k in SIX_KEYS)
    best_obj = total_distance(env) + F_WEIGHT * env._compute_F6() + W_HARD * hard0
    log(f"[init] D={total_distance(env):.1f} F6={env._compute_F6()} hard={hard0} obj={best_obj:.1f}")
    for pas in range(max_pass):
        improved = False
        for idx, c in enumerate(env.containers):
            t = c.get("type")
            first = env.assignments.get((idx, 1))
            if first is None:
                continue
            second = env.assignments.get((idx, 2))
            cands = []   # (inst, cal, keep_fle): keep_fle=None 表示新增转运取尽早离开
            fle = first[2]
            if t in ("N1", "N2"):
                for p in all_pos:   # 移首位 (保留原二位)
                    if p == first[0]:
                        continue
                    cands.append((p, second[0] if second else None, fle if second else None))
                if second is not None:
                    cands.append((first[0], None, None))     # 取消转运
                    for cal in all_pos:                       # 移二位
                        if cal != second[0]:
                            cands.append((first[0], cal, fle))
                else:
                    for cal in all_pos:                       # 新增转运
                        cands.append((first[0], cal, None))
            else:   # M 类首位固定(init_mismatch 守门), 只动二位
                if second is not None:
                    cands.append((first[0], None, None))
                    for cal in all_pos:
                        if cal != second[0]:
                            cands.append((first[0], cal, fle))
                else:
                    for cal in all_pos:
                        cands.append((first[0], cal, None))
            # 逐个候选: 应用→守门→评估→接受或回滚
            saved = {k: env.assignments[k] for k in ((idx, 1), (idx, 2)) if k in env.assignments}
            for (inst, cal, kf) in cands:
                recs = try_candidate(env, idx, inst, cal, kf)
                if recs is None:
                    continue
                if (idx, 2) in env.assignments:
                    del env.assignments[(idx, 2)]
                env.assignments.update(recs)
                rebuild(env)
                six = env.six_metrics()
                hard = sum(six[k] for k in SIX_KEYS)
                obj = total_distance(env) + F_WEIGHT * env._compute_F6() + W_HARD * hard
                if obj < best_obj - 1e-9:
                    best_obj = obj
                    first = env.assignments[(idx, 1)]
                    second = env.assignments.get((idx, 2))
                    fle = first[2]
                    saved = {k: env.assignments[k] for k in ((idx, 1), (idx, 2)) if k in env.assignments}
                    improved = True
                    log(f"[pass{pas+1}] 箱{idx}({t}) → {inst}/{cal}  hard={hard} D={total_distance(env):.1f} F6={env._compute_F6()}")
                    continue
                # 回滚
                if (idx, 2) in env.assignments:
                    del env.assignments[(idx, 2)]
                env.assignments.update(saved)
                rebuild(env)
        if not improved:
            log(f"[pass{pas+1}] 无改进, 收敛")
            break
    rebuild(env)
    return env


def main():
    src_dir = sys.argv[1]
    dat_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "example_bigger2.dat")
    res_txt = os.path.join(src_dir, "ppo_result.txt")
    txt = io.open(res_txt, encoding="utf-8").read()
    m = re.search(r"随机种子 \(Seed\): (\d+)", txt)
    seed = int(m.group(1)) if m else 0
    entries = parse_result(res_txt)
    env = build_env(os.path.abspath(dat_path), entries)
    # 重建正确性 sanity: 新时间模型下原布局可能不再可行(时刻被压缩), 转为以压减硬指标为目标重新优化
    six = env.six_metrics()
    print(f"重建 sanity: six={six} D={total_distance(env):.1f} F6={env._compute_F6()}")
    if any(six[k] != 0 for k in SIX_KEYS):
        print("[warn] 重建后六项硬指标非零(切换简化时间模型所致), 局部搜索将优先压减硬指标并重新优化布局")

    env = local_search(env)
    six = env.six_metrics()
    D, f6 = total_distance(env), env._compute_F6()
    print(f"[final] D={D:.1f} F6={f6} hard={sum(six[k] for k in SIX_KEYS)} obj={D + F_WEIGHT*f6:.1f}")

    # PATCH 2026-12-02: 优先写入 runner 注入的独立 run 目录；目录已存在即拒绝，禁止覆盖历史结果。
    out_root = os.environ.get("RUN_OUTPUT_ROOT")
    out_dir = os.path.join(out_root, "result") if out_root else src_dir.rstrip("\\/") + "_ls"
    if os.path.exists(out_dir):
        raise FileExistsError(f"REFUSED_EXISTING: {out_dir}")
    os.makedirs(out_dir, exist_ok=False)
    from ppo_report import save_all_reports
    save_all_reports(out_dir, env, {}, seed=seed)
    print(f"报告已生成: {out_dir}")


if __name__ == "__main__":
    main()
