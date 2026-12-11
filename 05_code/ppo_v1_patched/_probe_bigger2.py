# -*- coding: utf-8 -*-
"""
_probe_bigger2.py - 在 example_bigger2.dat 上做纯掩码贪心 rollout 基线探针
统计口径（与用户要求一致）:
  C21 (同箱位时间冲突) / C23 (同堆栈上下层时序) / C24 (垂直堆叠上层非空下层空)
  箱未分配数 / 公式不通过数 / 初始箱位与dat输入不符数
不训练，不改环境代码，仅用现有掩码 + 随机选择合法动作，跑多个种子取统计。
"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# 绕过 ppo.py 中硬编码的 ../alns1118 路径(实际位于 container\alns1118)
sys.path.insert(0, r"c:\Users\admin\WorkBuddy\container\alns1118")
import numpy as np
from ppo import YardEnvPPO
from ppo_data import DataLoader  # 真实训练链路(ppo_train.py)使用的是 ppo_data 版, 含 M 类

DAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "example_bigger2.dat")

def rollout(data, seed):
    random.seed(seed); np.random.seed(seed)
    env = YardEnvPPO()
    env.reset(data)
    steps = 0
    while env.idx < len(env.containers) and steps < 5000:
        mask = env.compute_action_mask(env.state)
        legal = np.flatnonzero(mask)
        if legal.size == 0:
            # 无合法动作: 强制推进(视为跳过)
            env.phase = 1; env.idx += 1
            env.state = env._build_state()
            steps += 1
            continue
        a = int(random.choice(legal.tolist()))
        env.step(a)
        steps += 1
    # INST-4: rollout 结束后确定性兜底修复(仅在存在残余 require_second/未分配时生效)
    unresolved = env.post_repair()
    if unresolved:
        print(f"  [post_repair] seed rollout 仍有 {unresolved} 个未解决冲突箱")
    return env

def count_metrics(env, data):
    C = env.C; v = env.v; eps = 1e-6
    # ---- C21: 同一箱位(含层)时间区间重叠计数 ----
    c21 = 0
    for cal in env.occupancy.values():
        cs = sorted(cal, key=lambda x: x[0])
        for i in range(1, len(cs)):
            a1, l1 = cs[i-1]; a2, l2 = cs[i]
            if not (l1 <= a2 + eps or l2 <= a1 + eps):
                c21 += 1
    # ---- C23/C24: 按 (yard,i,j) 聚合各层区间 ----
    from collections import defaultdict
    by_cell = defaultdict(dict)
    for (yard, i, j, k), cal in env.occupancy.items():
        by_cell[(yard, i, j)].setdefault(k, []).extend(cal)
    c24 = 0  # 上层占用期间下层为空(逐区间判定)
    c23 = 0  # 上层离开时刻晚于等于下层离开时刻(压箱翻倒)
    for cell, layers in by_cell.items():
        ks = sorted(layers.keys())
        for k in ks:
            if k == 1:
                continue
            lower_merged = env._merge_intervals(layers.get(k-1, []))
            for ua, ul in layers.get(k, []):
                covered = any(la <= ua + eps and ll >= ul - eps for la, ll in lower_merged)
                if not covered:
                    c24 += 1
                # C23: 上层必须先于其下方箱离开
                ok23 = any(la <= ua + eps and ll > ul + eps for la, ll in layers.get(k-1, []))
                if not ok23:
                    c23 += 1
    # ---- 未分配: N1/N2 无第一箱位 ----
    n_idx = [i for i, c in enumerate(env.containers) if c.get("type") in ("N1", "N2")]
    unassigned = sum(1 for i in n_idx if (i, 1) not in env.assignments)
    # ---- 公式不通过: 逐分配核对到达/离开公式 ----
    formula_fail = 0; formula_total = 0
    def d2(tbl, pos):
        return env._lookup_distance(tbl, pos)
    for (idx, phase), (pos, t_ar, t_le) in env.assignments.items():
        c = env.containers[idx]; t = c.get("type")
        exp_ar = exp_le = None
        if phase == 1:
            if t == "N1" and pos[0] == "R":
                exp_ar = c["A"] + C + d2(data["Dship_to_r"], pos)/v + C
                exp_le = c["L"] - C - 1 - d2(data["Dr_to_train"], pos)/v
            elif t == "N1" and pos[0] == "P":
                exp_ar = c["A"] + C + d2(data["Dship_to_p"], pos)/v + C
                if (idx, 2) in env.assignments:
                    exp_le = None  # 有二次转运时首位离开由转运决定, 此处仅查有二段时的时刻链
                else:
                    exp_le = c["L"] - C - 1 - d2(data["Dp_to_train"], pos)/v
            elif t == "N2" and pos[0] == "P":
                exp_ar = c["A"] + C + d2(data["Dtrain_to_p"], pos)/v + C
                exp_le = c["L"] - C - 1 - d2(data["Dp_to_ship"], pos)/v
            elif t == "N2" and pos[0] == "R":
                exp_ar = c["A"] + C + d2(data["Dtrain_to_r"], pos)/v + C
                if (idx, 2) not in env.assignments:
                    exp_le = c["L"] - C - 1 - d2(data["Dr_to_ship"], pos)/v
            elif t in ("M1", "M2"):
                exp_ar = 0
        else:
            first = env.assignments.get((idx, 1))
            if first:
                fpos, _, f_le = first
                if fpos[0] == "P" and pos[0] == "R":
                    key = (fpos[1], fpos[2], pos[1], pos[2])
                    exp_ar = f_le + float(data.get("Dp_to_r", {}).get(key, 0.0))/v + C
                elif fpos[0] == "R" and pos[0] == "P":
                    key = (fpos[1], fpos[2], pos[1], pos[2])
                    exp_ar = f_le + float(data.get("Dr_to_p", {}).get(key, 0.0))/v + C
                if t in ("N1", "M1"):
                    exp_le = c["L"] - C - 1 - d2(data["Dr_to_train"], pos)/v
                elif t in ("N2", "M2"):
                    exp_le = c["L"] - C - 1 - d2(data["Dp_to_ship"], pos)/v
        for got, exp in ((t_ar, exp_ar), (t_le, exp_le)):
            if exp is None:
                continue
            formula_total += 1
            if abs(got - exp) > 1e-4:
                formula_fail += 1
    # ---- 初始箱位与dat不符: M 类首箱位必须等于 dat 给定位置 ----
    init_mismatch = 0
    for idx, c in enumerate(env.containers):
        if c.get("type") not in ("M1", "M2"):
            continue
        ip = c.get("initial_pos")
        first = env.assignments.get((idx, 1))
        if ip is None or first is None or tuple(first[0]) != tuple(ip):
            init_mismatch += 1
    return dict(C21=c21, C23=c23, C24=c24, unassigned=unassigned,
                formula_fail=formula_fail, formula_total=formula_total,
                init_mismatch=init_mismatch,
                n_total=len(n_idx),
                pos2_count=sum(1 for (i, p) in env.assignments if p == 2))

def main():
    loader = DataLoader()
    data = loader.load_example6C(DAT)
    print(f"containers={len(data['containers'])} "
          f"N1={sum(1 for c in data['containers'] if c['type']=='N1')} "
          f"N2={sum(1 for c in data['containers'] if c['type']=='N2')} "
          f"M1={sum(1 for c in data['containers'] if c['type']=='M1')} "
          f"M2={sum(1 for c in data['containers'] if c['type']=='M2')}")
    print(f"K1_in_data={data.get('K1')} K2_in_data={data.get('K2')}")
    env0 = YardEnvPPO(); env0.reset(data)
    print(f"positions={len(env0._all_positions())} (K default in _all_positions)")
    # M 类初始位置缺失检查
    m_missing = [ (c['type'], c['m_id']) for c in data['containers']
                  if c['type'] in ('M1','M2') and c.get('initial_pos') is None ]
    print(f"M initial_pos missing: {len(m_missing)} -> {m_missing}")
    for seed in (0, 1, 2, 42, 123):
        env = rollout(data, seed)
        m = count_metrics(env, data)
        print(f"seed={seed}: C21={m['C21']} C23={m['C23']} C24={m['C24']} "
              f"unassigned={m['unassigned']}/{m['n_total']} "
              f"formula_fail={m['formula_fail']}/{m['formula_total']} "
              f"init_mismatch={m['init_mismatch']} pos2={m['pos2_count']}")
        if seed == 0:
            diagnose(env, data)

def diagnose(env, data):
    """定位 seed=0 的 C23/C24 违反单元与公式不通过项"""
    from collections import defaultdict
    eps = 1e-6; C = env.C; v = env.v
    by_cell = defaultdict(dict)
    for (yard, i, j, k), cal in env.occupancy.items():
        by_cell[(yard, i, j)].setdefault(k, []).extend(cal)
    print("---- C23/C24 违反单元 ----")
    for cell, layers in sorted(by_cell.items()):
        for k in sorted(layers):
            if k == 1:
                continue
            lower = layers.get(k-1, [])
            lower_merged = env._merge_intervals(lower)
            for ua, ul in layers[k]:
                cov = any(la <= ua + eps and ll >= ul - eps for la, ll in lower_merged)
                ok23 = any(la <= ua + eps and ll > ul + eps for la, ll in lower)
                if not cov or not ok23:
                    print(f"  cell={cell} k={k} upper=({ua:.2f},{ul:.2f}) lower={lower} cov={cov} ok23={ok23}")
    print("---- 公式不通过明细 ----")
    def d2(tbl, pos):
        return env._lookup_distance(tbl, pos)
    for (idx, phase), (pos, t_ar, t_le) in sorted(env.assignments.items()):
        c = env.containers[idx]; t = c.get("type")
        if phase == 2:
            first = env.assignments.get((idx, 1))
            if first:
                fpos, f_ar, f_le = first
                if fpos[0] == "P" and pos[0] == "R":
                    key = (fpos[1], fpos[2], pos[1], pos[2])
                    exp_ar = f_le + float(data.get("Dp_to_r", {}).get(key, 0.0))/v + C
                elif fpos[0] == "R" and pos[0] == "P":
                    key = (fpos[1], fpos[2], pos[1], pos[2])
                    exp_ar = f_le + float(data.get("Dr_to_p", {}).get(key, 0.0))/v + C
                else:
                    exp_ar = None
                if t in ("N1", "M1"):
                    exp_le = c["L"] - C - 1 - d2(data["Dr_to_train"], pos)/v
                else:
                    exp_le = c["L"] - C - 1 - d2(data["Dp_to_ship"], pos)/v
                bad_ar = exp_ar is not None and abs(t_ar - exp_ar) > 1e-4
                bad_le = abs(t_le - exp_le) > 1e-4
                if bad_ar or bad_le:
                    print(f"  idx={idx} {t} pos2={pos} first={fpos}(f_le={f_le:.2f}) "
                          f"t_ar={t_ar:.2f}(exp={exp_ar}) t_le={t_le:.2f}(exp={exp_le:.2f})")

if __name__ == "__main__":
    main()
