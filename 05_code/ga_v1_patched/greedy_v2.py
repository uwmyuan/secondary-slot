#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
轻量级贪心求解器 v2 —— 新版时间公式，排除均衡和比例约束
直接解析.dat文件，不依赖Pyomo。优先级调度+堆叠约束+位置冲突检查。
"""

import re
import sys
import random
from collections import defaultdict


def parse_dat(path):
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    def parse_set(name):
        m = re.search(rf'^\s*set {name}\s*:=\s*([^;]+);', text, re.MULTILINE)
        if not m:
            m2 = re.search(rf'set {name}\s*=\s*([^\n]+);?', text)
            if m2:
                parts = m2.group(1).strip()
                usets = re.findall(r'(\w+)', parts)
                result = []
                for us in usets:
                    sm = re.search(rf'set {us}\s*:=\s*([^;]+);', text)
                    if sm:
                        result.extend(map(int, sm.group(1).split()))
                return result
            return []
        return list(map(int, m.group(1).split()))

    def parse_param1(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m: return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 2):
                if i+1 < len(parts):
                    result[int(parts[i])] = int(parts[i+1])
        return result

    def parse_param2(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m: return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 3):
                if i+2 < len(parts):
                    result[(int(parts[i]), int(parts[i+1]))] = int(parts[i+2])
        return result

    def parse_param4(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m: return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 5):
                if i+4 < len(parts):
                    result[(int(parts[i]),int(parts[i+1]),int(parts[i+2]),int(parts[i+3]))] = int(parts[i+4])
        return result

    data = {
        'N1': parse_set('N1'), 'N2': parse_set('N2'),
        'M1': parse_set('M1'), 'M2': parse_set('M2'),
        'I1': parse_set('I1'), 'I2': parse_set('I2'),
        'J1coast': parse_set('J1coast'), 'J1notcoast': parse_set('J1notcoast'),
        'J2': parse_set('J2'),
        'K1': parse_set('K1'), 'K2': parse_set('K2'),
        'B1': parse_set('B1'), 'B2': parse_set('B2'),
        'Aimp': parse_param1('Aimp'), 'Limp_n': parse_param1('Limp_n'),
        'Aexp': parse_param1('Aexp'), 'Lexp_n': parse_param1('Lexp_n'),
        'Limp_m': parse_param1('Limp_m'), 'Lexp_m': parse_param1('Lexp_m'),
        'Dship_to_p': parse_param2('Dship_to_p'), 'Dship_to_r': parse_param2('Dship_to_r'),
        'Dtrain_to_p': parse_param2('Dtrain_to_p'), 'Dp_to_ship': parse_param2('Dp_to_ship'),
        'Dp_to_train': parse_param2('Dp_to_train'), 'Dr_to_ship': parse_param2('Dr_to_ship'),
        'Dp_to_r': parse_param4('Dp_to_r'), 'Dr_to_p': parse_param4('Dr_to_p'),
    }

    # M型初始位
    data['w1_liein_p'] = {}
    data['w1_liein_r'] = {}
    data['z1_liein_p'] = {}
    data['z1_liein_r'] = {}

    for pname in ['w1_liein_p', 'w1_liein_r', 'z1_liein_p', 'z1_liein_r']:
        m = re.search(rf'param {pname}\s*:=\s*([\s\S]*?)\s*;', text)
        store = pname
        if m:
            for line in m.group(1).strip().split('\n'):
                parts = line.split()
                if len(parts) >= 5:
                    key = (int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]))
                    data[store][key] = 1
    return data


def get_m_initial(data):
    m1_info = {}
    m2_info = {}
    j1_all = data['J1coast'] + data['J1notcoast']
    for m1 in data['M1']:
        for i in data['I1']:
            for j in j1_all:
                for k in data['K1']:
                    if data['w1_liein_p'].get((0, m1, i, j, k), 0) > 0:
                        m1_info[m1] = {'pos': (i, j, k), 'is_port': True, 'L': data['Limp_m'][m1]}
        for i in data['I2']:
            for j in data['J2']:
                for k in data['K2']:
                    if data['w1_liein_r'].get((0, m1, i, j, k), 0) > 0:
                        m1_info[m1] = {'pos': (i, j, k), 'is_port': False, 'L': data['Limp_m'][m1]}
    for m2 in data['M2']:
        for i in data['I1']:
            for j in j1_all:
                for k in data['K1']:
                    if data['z1_liein_p'].get((0, m2, i, j, k), 0) > 0:
                        m2_info[m2] = {'pos': (i, j, k), 'is_port': True, 'L': data['Lexp_m'][m2]}
        for i in data['I2']:
            for j in data['J2']:
                for k in data['K2']:
                    if data['z1_liein_r'].get((0, m2, i, j, k), 0) > 0:
                        m2_info[m2] = {'pos': (i, j, k), 'is_port': False, 'L': data['Lexp_m'][m2]}
    return m1_info, m2_info


class SolverV2:
    def __init__(self, data):
        self.data = data
        self.m1_info, self.m2_info = get_m_initial(data)
        self.j1_all = data['J1coast'] + data['J1notcoast']
        self.max_k1 = max(data['K1'])
        self.max_k2 = max(data['K2'])
        self.port_pos = [(i, j, k) for i in data['I1'] for j in self.j1_all for k in data['K1']]
        self.rail_pos = [(i, j, k) for i in data['I2'] for j in data['J2'] for k in data['K2']]

    def solve(self, seed=42):
        random.seed(seed)
        # 占用表: (i,j,k) -> [(occ_start, occ_end)] 用checker t+1模型
        # arr at t -> occupancy [t+1, dep+1)
        p_occ = defaultdict(list)
        r_occ = defaultdict(list)

        def add_occ(occ_dict, pos, arr, dep):
            """添加占用，arr和dep是原始时间，占用区间[arr+1, dep+1)"""
            occ_dict[pos].append((arr + 1, dep + 1))

        def has_conflict(occ_dict, pos, arr, dep):
            """检查[arr+1, dep+1)是否与已有占用冲突"""
            s, e = arr + 1, dep + 1
            for os, oe in occ_dict[pos]:
                if s < oe and os < e:
                    return True
            return False

        def stacking_ok(occ_dict, pos, arr, dep):
            """检查如果放在pos(i,j,k)且k>1，下层(i,j,k-1)全程支撑"""
            i, j, k = pos
            if k <= min(self.data['K1'] if occ_dict is p_occ else self.data['K2']):
                return True
            lower = (i, j, k - 1)
            s, e = arr + 1, dep + 1
            # 下层必须在此区间内被覆盖
            lower_occ = occ_dict.get(lower, [])
            # 检查是否有某段覆盖 [s,e)
            for os, oe in lower_occ:
                if os <= s and oe >= e:
                    return True
            # 也允许多段组合
            intervals = [(os, oe) for os, oe in lower_occ if os < e and oe > s]
            if not intervals:
                return False
            intervals.sort()
            cur = s
            for os, oe in intervals:
                if os > cur:
                    return False
                cur = max(cur, oe)
            return cur >= e

        # 1. 放入M型初始位
        for m1, info in self.m1_info.items():
            L = info['L']
            dep = L - 2
            occ = p_occ if info['is_port'] else r_occ
            add_occ(occ, info['pos'], 0, dep)

        for m2, info in self.m2_info.items():
            L = info['L']
            dep = L - 2
            occ = p_occ if info['is_port'] else r_occ
            add_occ(occ, info['pos'], 0, dep)

        solution = []

        # 2. 分配所有N1和N2（按到达时间排序）
        tasks = []
        for n1 in self.data['N1']:
            tasks.append(('N1', n1, self.data['Aimp'][n1]))
        for n2 in self.data['N2']:
            tasks.append(('N2', n2, self.data['Aexp'][n2]))
        tasks.sort(key=lambda x: x[2])

        for ctype, cid, A in tasks:
            if ctype == 'N1':
                L = self.data['Limp_n'][cid]
                arr = A + 1
                dep = L - 2  # 无二位

                candidates = []
                for pos in self.port_pos:
                    occ = p_occ
                    if not has_conflict(occ, pos, arr, dep) and stacking_ok(occ, pos, arr, dep):
                        d = self.data['Dship_to_p'].get((pos[0], pos[1]), 999) + \
                            self.data['Dp_to_train'].get((pos[0], pos[1]), 999)
                        candidates.append((d, pos, True, occ))
                for pos in self.rail_pos:
                    occ = r_occ
                    if not has_conflict(occ, pos, arr, dep) and stacking_ok(occ, pos, arr, dep):
                        d = self.data['Dship_to_r'].get((pos[0], pos[1]), 999) + 0
                        candidates.append((d, pos, False, occ))

            elif ctype == 'N2':
                L = self.data['Lexp_n'][cid]
                arr = A + 1
                dep = L - 2

                candidates = []
                for pos in self.rail_pos:
                    occ = r_occ
                    if not has_conflict(occ, pos, arr, dep) and stacking_ok(occ, pos, arr, dep):
                        d = 0 + self.data['Dr_to_ship'].get((pos[0], pos[1]), 999)
                        candidates.append((d, pos, False, occ))
                for pos in self.port_pos:
                    occ = p_occ
                    if not has_conflict(occ, pos, arr, dep) and stacking_ok(occ, pos, arr, dep):
                        d = self.data['Dtrain_to_p'].get((pos[0], pos[1]), 999) + \
                            self.data['Dp_to_ship'].get((pos[0], pos[1]), 999)
                        candidates.append((d, pos, True, occ))

            if not candidates:
                # 降级：找冲突最少的位置
                print(f"  [WARN] {ctype}[{cid}] 无无冲突位置，寻找最小冲突位")
                best_pos = None
                best_overlap = float('inf')
                for pos in (self.rail_pos if ctype == 'N2' else self.port_pos + self.rail_pos):
                    occ = p_occ if (ctype == 'N1' and pos in self.port_pos) or (ctype == 'N2' and pos in self.port_pos) else r_occ
                    # 简化：检查重叠时间量
                    overlap = 0
                    s, e = arr + 1, dep + 1
                    for os, oe in occ[pos]:
                        o_start = max(s, os)
                        o_end = min(e, oe)
                        if o_start < o_end:
                            overlap += o_end - o_start
                    if overlap < best_overlap:
                        best_overlap = overlap
                        best_pos = pos

                if best_pos is None:
                    # 真的没位置了，随机选
                    all_pos = self.port_pos + self.rail_pos
                    best_pos = random.choice(all_pos)

                is_port = best_pos in self.port_pos
                occ = p_occ if is_port else r_occ
                add_occ(occ, best_pos, arr, dep)
                times = {'arr': arr, 'dep': dep, 'sarr': None, 'sdep': None}
                dist = self._calc_dist(cid, ctype, best_pos, is_port, False, None, None)
                solution.append((cid, ctype, best_pos, is_port, times, False, None, None, dist))
                continue

            # 选距离最小且有位置支撑的候选
            candidates.sort(key=lambda x: x[0])
            d, pos, is_port, occ = candidates[0]
            add_occ(occ, pos, arr, dep)
            times = {'arr': arr, 'dep': dep, 'sarr': None, 'sdep': None}
            dist = self._calc_dist(cid, ctype, pos, is_port, False, None, None)
            solution.append((cid, ctype, pos, is_port, times, False, None, None, dist))

        # 3. M型
        for m1, info in self.m1_info.items():
            L = info['L']
            dep = L - 2
            times = {'arr': 0, 'dep': dep, 'sarr': None, 'sdep': None}
            dist = self._calc_dist(m1, 'M1', info['pos'], info['is_port'], False, None, None)
            solution.append((m1, 'M1', info['pos'], info['is_port'], times, False, None, None, dist))

        for m2, info in self.m2_info.items():
            L = info['L']
            dep = L - 2
            times = {'arr': 0, 'dep': dep, 'sarr': None, 'sdep': None}
            dist = self._calc_dist(m2, 'M2', info['pos'], info['is_port'], False, None, None)
            solution.append((m2, 'M2', info['pos'], info['is_port'], times, False, None, None, dist))

        return solution, p_occ, r_occ

    def _calc_dist(self, cid, ctype, pos, is_port, has_second, second_pos, second_is_port):
        d = 0
        if ctype == 'N1':
            if is_port:
                d += self.data['Dship_to_p'].get((pos[0], pos[1]), 0)
                d += self.data['Dp_to_train'].get((pos[0], pos[1]), 0)
            else:
                d += self.data['Dship_to_r'].get((pos[0], pos[1]), 0)
        elif ctype == 'N2':
            if is_port:
                d += self.data['Dtrain_to_p'].get((pos[0], pos[1]), 0)
                d += self.data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                d += self.data['Dr_to_ship'].get((pos[0], pos[1]), 0)
        elif ctype == 'M1':
            if is_port:
                d += self.data['Dp_to_train'].get((pos[0], pos[1]), 0)
        elif ctype == 'M2':
            if is_port:
                d += self.data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                d += self.data['Dr_to_ship'].get((pos[0], pos[1]), 0)
        return d


def validate(solution, data, p_occ, r_occ):
    violations = []
    max_k1 = max(data['K1'])
    max_k2 = max(data['K2'])

    # 位置冲突
    for occ_dict, name in [(p_occ, "港口"), (r_occ, "铁路")]:
        for pos, occs in occ_dict.items():
            for i in range(len(occs)):
                for j in range(i+1, len(occs)):
                    s1, e1 = occs[i]
                    s2, e2 = occs[j]
                    if s1 < e2 and s2 < e1:
                        overlap = min(e1, e2) - max(s1, s2)
                        violations.append(f"{name}{pos} 冲突 [{s1},{e1})vs[{s2},{e2}) overlap={overlap}")

    # 堆叠
    for occ_dict, name, max_k in [(p_occ, "港口", max_k1), (r_occ, "铁路", max_k2)]:
        for pos, occs in occ_dict.items():
            i, j, k = pos
            if k >= 2:
                lower = (i, j, k-1)
                lower_occ = occ_dict.get(lower, [])
                for s, e in occs:
                    covered = False
                    for ls, le in lower_occ:
                        if ls <= s and le >= e:
                            covered = True
                            break
                    if not covered:
                        # 组合覆盖
                        intervals = [(ls, le) for ls, le in lower_occ if ls < e and le > s]
                        if intervals:
                            intervals.sort()
                            cur = s
                            for ls, le in intervals:
                                if ls > cur:
                                    break
                                cur = max(cur, le)
                            if cur >= e:
                                covered = True
                    if not covered:
                        violations.append(f"{name}{pos} 堆叠悬空 占用[{s},{e})")

    # 时间公式
    for cid, ctype, pos, is_port, times, has_second, sp, sip, dist in solution:
        if ctype == 'N1':
            A, L = data['Aimp'][cid], data['Limp_n'][cid]
            if times['arr'] != A + 1:
                violations.append(f"N1[{cid}] arr={times['arr']}!=A+1={A+1}")
            if not has_second and times['dep'] != L - 2:
                violations.append(f"N1[{cid}] dep={times['dep']}!=L-2={L-2}")
        elif ctype == 'N2':
            A, L = data['Aexp'][cid], data['Lexp_n'][cid]
            if times['arr'] != A + 1:
                violations.append(f"N2[{cid}] arr={times['arr']}!=A+1={A+1}")
            if not has_second and times['dep'] != L - 2:
                violations.append(f"N2[{cid}] dep={times['dep']}!=L-2={L-2}")
        elif ctype == 'M1':
            L = data['Limp_m'][cid]
            if not has_second and times['dep'] != L - 2:
                violations.append(f"M1[{cid}] dep={times['dep']}!=L-2={L-2}")
        elif ctype == 'M2':
            L = data['Lexp_m'][cid]
            if not has_second and times['dep'] != L - 2:
                violations.append(f"M2[{cid}] dep={times['dep']}!=L-2={L-2}")

    return violations


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else 'example_bigger2.dat'
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42

    data = parse_dat(data_path)
    print(f"N1={len(data['N1'])} N2={len(data['N2'])} M1={len(data['M1'])} M2={len(data['M2'])}")
    print(f"港口 4x4x{max(data['K1'])} 铁路 4x2x{max(data['K2'])}")

    solver = SolverV2(data)
    best_sol = None
    best_viol = None
    best_dist = float('inf')
    best_seed = None

    for s in range(seed, seed + 200):
        sol, p_occ, r_occ = solver.solve(seed=s)
        viol = validate(sol, data, p_occ, r_occ)
        total_d = sum(item[8] for item in sol)

        if len(viol) == 0:
            print(f"\nseed={s}: 可行解! D={total_d}")
            best_sol = sol
            best_dist = total_d
            best_viol = viol
            best_seed = s
            break
        else:
            nv = len(viol)
            if best_viol is None or nv < len(best_viol):
                best_sol = sol
                best_dist = total_d
                best_viol = viol
                best_seed = s
            if s % 20 == seed % 20:
                print(f"  seed={s}: {nv} violations, D={total_d}")

    print(f"\n{'='*60}")
    print(f"最终结果 seed={best_seed}")
    print(f"总距离: {best_dist}")
    print(f"违反数: {len(best_viol)}")

    if len(best_viol) == 0:
        print(f"\n>>> 可行解（排除均衡和比例约束） <<<")
    else:
        print(f"\n违反详情:")
        for v in best_viol:
            print(f"  {v}")

    print(f"\n详细方案:")
    for cid, ctype, pos, is_port, times, hs, sp, sip, dist in sorted(best_sol, key=lambda x: (x[1], x[0])):
        area = "港口" if is_port else "铁路"
        L_val = data.get(f'L{ctype.lower()[:3]}_n', data.get(f'L{ctype.lower()[:3]}_m', {})).get(cid, '?')
        print(f"  {ctype}[{cid}] {area}{pos} arr={times['arr']} dep={times['dep']} L={L_val} D={dist}")

    # 箱区统计
    block = defaultdict(int)
    for cid, ctype, pos, is_port, times, hs, sp, sip, dist in best_sol:
        if is_port:
            i, j = pos[0], pos[1]
            if 1<=i<=2 and j<=2: block['P-1'] += 1
            elif 3<=i<=4 and j<=2: block['P-2'] += 1
            elif 1<=i<=2 and j>=3: block['P-3'] += 1
            else: block['P-4'] += 1
        else:
            i = pos[0]
            if i<=2: block['R-1'] += 1
            else: block['R-2'] += 1
    print(f"\n箱区: {dict(sorted(block.items()))}")
    if block:
        vals = list(block.values())
        print(f"  Fmax={max(vals)} Fmin={min(vals)} 极差={max(vals)-min(vals)} (已忽略)")

if __name__ == '__main__':
    main()
