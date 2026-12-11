#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
统一指标核验器 —— 对 ganew 结果目录输出六项硬指标：
  1. C21 违反数（箱位时间窗重叠 / 位置唯一性）
  2. C23 违反数（同栈同时刻多操作互斥）
  3. C24 违反数（垂直堆叠覆盖：上层驻留期间下层必须有支撑）
  4. 箱未分配数（缺少首箱位）
  5. 公式不通过数（时间公式核验 failed 数）
  6. 初始箱位与 dat 输入不符数（M 型首箱位 vs w1_liein/z1_liein）

用法:
    python verify_metrics.py --data example_bigger2.dat --result results/<ts>/ga_result.txt
"""

import argparse
import re
import sys
import os
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ---------------- ga_result.txt 解析 ----------------

TYPE_MAP = {
    '已堆存进口集装箱': 'M1',
    '已堆存出口集装箱': 'M2',
    '待分配进口集装箱': 'N1',
    '待分配出口集装箱': 'N2',
}


def parse_result(path):
    """解析 ga_result.txt -> sol_dict（兼容 ganew 当前格式与旧 ga 格式）"""
    sol = {
        'first_position': {}, 'second_position': {},
        'arrival_time': {}, 'departure_time': {},
        'second_arrival_time': {}, 'second_departure_time': {},
        'transport_distance': {}, 'container_type_map': {},
    }
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()

    def unify(yard, i, j, k):
        return (int(i) + (0 if yard == '港口堆场' else 4), int(j), int(k))

    # ---- 格式A（ganew 当前）: 单行容器 + 后续第二箱位行 ----
    pat_a = re.compile(
        r'(已堆存进口集装箱|已堆存出口集装箱|待分配进口集装箱|待分配出口集装箱)(\d+)：初始箱位 '
        r'(港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\) \| 到达时刻 ([\d.]+) \| 离开时刻 ([\d.]+)')
    pat_a_sec = re.compile(
        r'第二箱位 (港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\) \| 到达时刻 ([\d.]+) \| 离开时刻 ([\d.]+)')
    pat_a_unassigned = re.compile(
        r'(待分配进口集装箱|待分配出口集装箱)(\d+)：初始箱位 None')

    lines = text.splitlines()
    cur_cid = None
    fmt_a_found = False
    for ln in lines:
        m = pat_a.search(ln)
        if m:
            fmt_a_found = True
            ct = TYPE_MAP[m.group(1)]
            oid = int(m.group(2))
            cid = (ct, oid)
            cur_cid = cid
            sol['container_type_map'][cid] = {'original_id': oid, 'type': ct}
            sol['first_position'][cid] = unify(m.group(3), m.group(4), m.group(5), m.group(6))
            sol['arrival_time'][cid] = float(m.group(7))
            sol['departure_time'][cid] = float(m.group(8))
            continue
        mu = pat_a_unassigned.search(ln)
        if mu:
            fmt_a_found = True
            ct = TYPE_MAP[mu.group(1)]
            oid = int(mu.group(2))
            cid = (ct, oid)
            cur_cid = cid
            sol['container_type_map'][cid] = {'original_id': oid, 'type': ct}
            continue
        ms = pat_a_sec.search(ln)
        if ms and cur_cid is not None:
            sol['second_position'][cur_cid] = unify(ms.group(1), ms.group(2), ms.group(3), ms.group(4))
            sol['second_arrival_time'][cur_cid] = float(ms.group(5))
            sol['second_departure_time'][cur_cid] = float(ms.group(6))
            continue
    if fmt_a_found:
        return sol

    # ---- 格式B（旧 ga 项目）: 块状 "M1[n]:" ----
    blocks = re.split(r'\n(?=(?:已堆存|待分配)[进出]口集装箱 )', text)
    for blk in blocks:
        m = re.match(r'(已堆存进口集装箱|已堆存出口集装箱|待分配进口集装箱|待分配出口集装箱) [MN][12]\[(\d+)\]:', blk)
        if not m:
            continue
        ct = TYPE_MAP[m.group(1)]
        oid = int(m.group(2))
        cid = (ct, oid)
        sol['container_type_map'][cid] = {'original_id': oid, 'type': ct}

        pm = re.search(r'(?:初始位置|首次位置): (港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\)', blk)
        if pm:
            sol['first_position'][cid] = unify(pm.group(1), pm.group(2), pm.group(3), pm.group(4))

        tm = re.search(r'到达: ([\d.]+), 离开: ([\d.]+)', blk)
        if tm:
            sol['arrival_time'][cid] = float(tm.group(1))
            sol['departure_time'][cid] = float(tm.group(2))

        sm = re.search(r'第二箱位: \((\d+),(\d+),(\d+)\)', blk)
        if sm:
            sol['second_position'][cid] = (int(sm.group(1)), int(sm.group(2)), int(sm.group(3)))
            st = re.search(r'第二到达: ([\d.]+), 第二离开: ([\d.]+)', blk)
            if st:
                sol['second_arrival_time'][cid] = float(st.group(1))
                sol['second_departure_time'][cid] = float(st.group(2))
    return sol


# ---------------- dat 初始位解析 ----------------

def parse_dat_init(path):
    """从 .dat 读取 M 型初始箱位: {('M1', id): (unified_i, j, k), ...}"""
    init = {}
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()
    # param 块: w1_liein_p / w1_liein_r / z1_liein_p / z1_liein_r
    for pname, ct, off in (('w1_liein_p', 'M1', 0), ('w1_liein_r', 'M1', 4),
                           ('z1_liein_p', 'M2', 0), ('z1_liein_r', 'M2', 4)):
        m = re.search(r'param %s\s*:=(.*?);' % pname, text, re.S)
        if not m:
            continue
        for line in m.group(1).strip().splitlines():
            parts = line.split()
            if len(parts) >= 6:
                # 格式: t m i j k value
                _, mid, i, j, k, val = parts[:6]
                if float(val) > 0.5:
                    init[(ct, int(mid))] = (int(i) + off, int(j), int(k))
    return init


# ---------------- 指标计算 ----------------

def occupancy_entries(sol):
    """收集所有 (pos, arr, dep, cid, ptype)"""
    ent = []
    for cid in sol['container_type_map']:
        fp = sol['first_position'].get(cid)
        if fp:
            ent.append((fp, sol['arrival_time'].get(cid, 0),
                        sol['departure_time'].get(cid, 0), cid, 'first'))
        sp = sol['second_position'].get(cid)
        if sp:
            ent.append((sp, sol['second_arrival_time'].get(cid, 0),
                        sol['second_departure_time'].get(cid, 0), cid, 'second'))
    return ent


def count_c21(sol):
    """C21: 同一箱位时间窗重叠（对齐 ALNS _check_position_uniqueness 语义：
    同刻 depart 先于 arrive 处理，即 [arr, dep) 区间重叠判定）"""
    by_pos = defaultdict(list)
    for pos, a, d, cid, pt in occupancy_entries(sol):
        by_pos[pos].append((a, d, cid, pt))
    v = 0
    details = []
    for pos, occs in by_pos.items():
        for i in range(len(occs)):
            for j in range(i + 1, len(occs)):
                a1, d1, c1, inst = occs[i]
                a2, d2, c2, cal = occs[j]
                if a1 < d2 and a2 < d1:
                    v += 1
                    details.append(f"C21: 箱位{pos} {c1}({inst})[{a1},{d1}) 与 {c2}({cal})[{a2},{d2}) 重叠")
    return v, details


def count_c23(sol):
    """C23: 同一栈位 (yard,i,j) 同一时刻多个操作（到达/离开）。
    对齐 ALNS 参考 checker：t=0 且全部为到达事件（初始状态/约束27）不计入。"""
    stack_events = defaultdict(lambda: defaultdict(list))
    for pos, a, d, cid, pt in occupancy_entries(sol):
        stk = (pos[0], pos[1])
        stack_events[stk][round(a)].append((cid, pt, 'arr', pos))
        stack_events[stk][round(d)].append((cid, pt, 'dep', pos))
    v = 0
    details = []
    for stk, tmap in stack_events.items():
        for t, evts in tmap.items():
            if len(evts) > 1:
                # t=0 全到达 → 初始状态豁免
                if t == 0 and all(et == 'arr' for _, _, et, _ in evts):
                    continue
                v += 1
                details.append(f"C23: 栈{stk} 时刻{t} 同时{len(evts)}个操作: "
                               + ", ".join(f"{c}{'' if pt=='first' else '(二)'}{et}" for c, pt, et, _ in evts))
    return v, details


def count_c24(sol):
    """C24: 上层驻留期间下层必须有支撑（延迟模型：占用到 dep+1）"""
    stack_occ = defaultdict(list)  # (yard,i,j) -> [(tier, arr, dep, cid, pt)]
    for pos, a, d, cid, pt in occupancy_entries(sol):
        stack_occ[(pos[0], pos[1])].append((pos[2], a, d, cid, pt))
    v = 0
    details = []
    for stk, evts in stack_occ.items():
        for tier, a, d, cid, pt in evts:
            if tier <= 1:
                continue
            lower = [(la, ld) for lt, la, ld, _, _ in evts if lt == tier - 1]
            # 检查 [a, d] 整数时刻的支撑（对齐 checkers.py 语义）
            gap_t = None
            for t in range(int(a), int(d) + 1):
                if not any(la <= t < ld for la, ld in lower):
                    gap_t = t
                    break
            if gap_t is not None:
                v += 1
                details.append(f"C24: 栈{stk} tier{tier} {cid}({pt})[{a},{d}] 在时刻{gap_t}下层无支撑")
    return v, details


def count_unassigned(sol):
    miss = [cid for cid in sol['container_type_map'] if cid not in sol['first_position']]
    return len(miss), [f"未分配: {cid}" for cid in miss]


def count_formula(sol, data_path):
    """复用 output.checkers.verify_formulas；data_dict 从 dat 解析 A/L 参数"""
    data_dict = {}
    with open(data_path, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()
    for pname in ('Aimp', 'Aexp', 'Limp_n', 'Limp_m', 'Lexp_n', 'Lexp_m'):
        m = re.search(r'param %s\s*:=(.*?);' % pname, text, re.S)
        d = {}
        if m:
            for line in m.group(1).strip().splitlines():
                parts = line.split()
                # 单行可能有多组 "id value"
                for i in range(0, len(parts) - 1, 2):
                    try:
                        d[int(parts[i])] = float(parts[i + 1])
                    except ValueError:
                        pass
        data_dict[pname] = d
    from output.checkers import verify_formulas
    res = verify_formulas(sol, data_dict, 0, 1)
    fails = [x for x in res['details'] if '不通过' in x]
    return res['failed'], fails


def count_init_mismatch(sol, dat_init):
    v = 0
    details = []
    for cid, pos in dat_init.items():
        actual = sol['first_position'].get(cid)
        if actual != pos:
            v += 1
            details.append(f"初始箱位不符: {cid} dat={pos} 实际={actual}")
    return v, details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--result', required=True, help='ga_result.txt 路径')
    ap.add_argument('--verbose', action='store_true')
    args = ap.parse_args()

    sol = parse_result(args.result)
    dat_init = parse_dat_init(args.data)

    c21, d21 = count_c21(sol)
    c23, d23 = count_c23(sol)
    c24, d24 = count_c24(sol)
    miss, dm = count_unassigned(sol)
    formula, df = count_formula(sol, args.data)
    init, di = count_init_mismatch(sol, dat_init)

    print("=" * 60)
    print("硬指标核验结果（C29/C2 作为软约束忽略）")
    print("=" * 60)
    print(f"容器总数           : {len(sol['container_type_map'])}")
    print(f"C21 违反 (位置唯一) : {c21}")
    print(f"C23 违反 (同栈同刻) : {c23}")
    print(f"C24 违反 (堆叠覆盖) : {c24}")
    print(f"箱未分配数          : {miss}")
    print(f"公式不通过数        : {formula}")
    print(f"初始箱位不符数      : {init}")
    total = c21 + c23 + c24 + miss + formula + init
    print("-" * 60)
    print(f"硬违反总计          : {total}  {'【全零可行】' if total == 0 else '【不可行】'}")

    if args.verbose or total > 0:
        for name, dets in (('C21', d21), ('C23', d23), ('C24', d24),
                           ('未分配', dm), ('公式', df), ('初始箱位', di)):
            if dets:
                print(f"\n--- {name} 明细 ({len(dets)}) ---")
                for x in dets[:30]:
                    print(" ", x)
    return 0 if total == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
