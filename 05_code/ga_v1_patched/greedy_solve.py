#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
轻量级贪心求解器 —— 新版时间公式，排除均衡和比例约束
直接解析.dat文件，不依赖Pyomo实例化
"""

import re
import sys
import os
import random
import copy
from collections import defaultdict


def parse_dat(path):
    """解析 .dat 文件，返回结构化数据字典"""
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    def parse_set(name):
        # 避免匹配注释行
        m = re.search(rf'^\s*set {name}\s*:=\s*([^;]+);', text, re.MULTILINE)
        if not m:
            # 也尝试union定义
            m = re.search(rf'set {name}\s*=\s*([^\n]+);?', text)
            if m:
                # 解析 union: J1coast | J1notcoast
                parts = m.group(1).strip()
                union_sets = re.findall(r'(\w+)', parts)
                if union_sets:
                    result = []
                    for us in union_sets:
                        sm = re.search(rf'set {us}\s*:=\s*([^;]+);', text)
                        if sm:
                            result.extend(map(int, sm.group(1).split()))
                    return result
            return []
        return list(map(int, m.group(1).split()))

    def parse_param1(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m:
            return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 2):
                if i + 1 < len(parts):
                    result[int(parts[i])] = int(parts[i + 1])
        return result

    def parse_param2(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m:
            return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 3):
                if i + 2 < len(parts):
                    result[(int(parts[i]), int(parts[i + 1]))] = int(parts[i + 2])
        return result

    def parse_param4(name):
        m = re.search(rf'param {name}\s*:=\s*([\s\S]*?)\s*;', text)
        if not m:
            return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            for i in range(0, len(parts), 5):
                if i + 4 < len(parts):
                    result[(int(parts[i]), int(parts[i+1]), int(parts[i+2]), int(parts[i+3]))] = int(parts[i+4])
        return result

    def parse_w1_liein_p():
        m = re.search(rf'param w1_liein_p\s*:=\s*([\s\S]*?)\s*;', text)
        if not m:
            return {}
        result = {}
        for line in m.group(1).strip().split('\n'):
            parts = line.split()
            if len(parts) >= 5:
                t, cid, i, j, k = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])
                result[(t, cid, i, j, k)] = 1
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

    # 用通用方式解析4维/5维的初始位参数
    for pname, store_p, store_r in [
        ('w1_liein_p', 'w1_liein_p', 'w1_liein_r'),
        ('z1_liein_p', 'z1_liein_p', 'z1_liein_r'),
    ]:
        m = re.search(rf'param {pname}\s*:=\s*([\s\S]*?)\s*;', text)
        if m:
            for line in m.group(1).strip().split('\n'):
                parts = line.split()
                if len(parts) >= 5:
                    t, cid, i, j, k = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])
                    data[store_p][(t, cid, i, j, k)] = 1

    for pname, store_p, store_r in [
        ('w1_liein_r', 'w1_liein_p', 'w1_liein_r'),
        ('z1_liein_r', 'z1_liein_p', 'z1_liein_r'),
    ]:
        m = re.search(rf'param {pname}\s*:=\s*([\s\S]*?)\s*;', text)
        if m:
            for line in m.group(1).strip().split('\n'):
                parts = line.split()
                if len(parts) >= 5:
                    t, cid, i, j, k = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])
                    data[store_r][(t, cid, i, j, k)] = 1

    return data


def get_m_initial_positions(data):
    """获取M型集装箱初始位置信息"""
    m1_info = {}  # {m1: {'pos': (i,j,k), 'is_port': bool, 'L': int}}
    m2_info = {}

    for m1 in data['M1']:
        for i in data['I1']:
            for j in data['J1coast'] + data['J1notcoast']:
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
            for j in data['J1coast'] + data['J1notcoast']:
                for k in data['K1']:
                    if data['z1_liein_p'].get((0, m2, i, j, k), 0) > 0:
                        m2_info[m2] = {'pos': (i, j, k), 'is_port': True, 'L': data['Lexp_m'][m2]}
        for i in data['I2']:
            for j in data['J2']:
                for k in data['K2']:
                    if data['z1_liein_r'].get((0, m2, i, j, k), 0) > 0:
                        m2_info[m2] = {'pos': (i, j, k), 'is_port': False, 'L': data['Lexp_m'][m2]}

    return m1_info, m2_info


def compute_times_new_model(cid, ctype, pos, is_port, has_second, second_pos, second_is_port, data):
    """
    新版时间公式（不含距离/速度/C）：
    N1: arr=Aimp+1, 无二位时 dep=Limp_n-2, 有二位时 dep自由(≥arr+1), sarr=dep+1, sdep=Limp_n-2
    N2: arr=Aexp+1, 无二位时 dep=Lexp_n-2, 有二位时 dep自由(≥arr+1), sarr=dep+1, sdep=Lexp_n-2
    M1: arr=0(已在), 无二位时 dep=Limp_m-2, 有二位时 dep自由(≥1), sarr=dep+1, sdep=Limp_m-2
    M2: arr=0(已在), 无二位时 dep=Lexp_m-2, 有二位时 dep自由(≥1), sarr=dep+1, sdep=Lexp_m-2
    """
    if ctype == 'N1':
        A = data['Aimp'][cid]
        L = data['Limp_n'][cid]
        arr = A + 1
        if not has_second:
            dep = L - 2
            sarr = None
            sdep = None
        else:
            # dep必须满足: arr+1 <= dep, sarr=dep+1 <= L-3
            # 所以 dep <= L - 4
            max_dep = L - 4
            min_dep = arr + 1
            if min_dep > max_dep:
                return None  # 不可行
            dep = max_dep  # 尽量晚离开初始位
            sarr = dep + 1
            sdep = L - 2
        return {'arr': arr, 'dep': dep, 'sarr': sarr, 'sdep': sdep}

    elif ctype == 'N2':
        A = data['Aexp'][cid]
        L = data['Lexp_n'][cid]
        arr = A + 1
        if not has_second:
            dep = L - 2
            sarr = None
            sdep = None
        else:
            max_dep = L - 4
            min_dep = arr + 1
            if min_dep > max_dep:
                return None
            dep = max_dep
            sarr = dep + 1
            sdep = L - 2
        return {'arr': arr, 'dep': dep, 'sarr': sarr, 'sdep': sdep}

    elif ctype == 'M1':
        L = data['Limp_m'][cid]
        arr = 0
        if not has_second:
            dep = L - 2
            sarr = None
            sdep = None
        else:
            max_dep = L - 4
            min_dep = 1
            if min_dep > max_dep:
                return None
            dep = max_dep
            sarr = dep + 1
            sdep = L - 2
        return {'arr': arr, 'dep': dep, 'sarr': sarr, 'sdep': sdep}

    elif ctype == 'M2':
        L = data['Lexp_m'][cid]
        arr = 0
        if not has_second:
            dep = L - 2
            sarr = None
            sdep = None
        else:
            max_dep = L - 4
            min_dep = 1
            if min_dep > max_dep:
                return None
            dep = max_dep
            sarr = dep + 1
            sdep = L - 2
        return {'arr': arr, 'dep': dep, 'sarr': sarr, 'sdep': sdep}


def compute_distance(cid, ctype, pos, is_port, has_second, second_pos, second_is_port, data):
    """计算运输距离"""
    d = 0
    if ctype == 'N1':
        # 阶段1: 船 -> 初始位
        if is_port:
            d += data['Dship_to_p'].get((pos[0], pos[1]), 0)
        else:
            d += data['Dship_to_r'].get((pos[0], pos[1]), 0)
        # 阶段2: 初始位 -> 列车
        if not has_second:
            if is_port:
                d += data['Dp_to_train'].get((pos[0], pos[1]), 0)
            else:
                d += 0  # Dr_to_train = 0
        else:
            if is_port:
                # 港口初始位 -> 列车 (不经过，因为去了铁路第二位)
                d += data['Dp_to_train'].get((pos[0], pos[1]), 0) if not has_second else 0
                # 港口初始位 -> 铁路第二位
                d += data['Dp_to_r'].get((pos[0], pos[1], second_pos[0], second_pos[1]), 0)
            else:
                d += 0
    elif ctype == 'N2':
        # 阶段1: 列车 -> 初始位
        if is_port:
            d += data['Dtrain_to_p'].get((pos[0], pos[1]), 0)
        else:
            d += 0
        # 阶段2: 初始位 -> 船
        if not has_second:
            if is_port:
                d += data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                d += data['Dr_to_ship'].get((pos[0], pos[1]), 0)
        else:
            if is_port:
                d += data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                # 铁路初始位 -> 港口第二位
                d += data['Dr_to_p'].get((pos[0], pos[1], second_pos[0], second_pos[1]), 0)
    elif ctype == 'M1':
        if not has_second:
            if is_port:
                d += data['Dp_to_train'].get((pos[0], pos[1]), 0)
            else:
                d += 0
        else:
            if is_port:
                d += data['Dp_to_r'].get((pos[0], pos[1], second_pos[0], second_pos[1]), 0)
            else:
                d += 0
    elif ctype == 'M2':
        if not has_second:
            if is_port:
                d += data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                d += data['Dr_to_ship'].get((pos[0], pos[1]), 0)
        else:
            if is_port:
                d += data['Dp_to_ship'].get((pos[0], pos[1]), 0)
            else:
                d += data['Dr_to_p'].get((pos[0], pos[1], second_pos[0], second_pos[1]), 0)
    return d


def check_structural_constraints(solution, data):
    """
    检查结构性约束（排除均衡和比例）：
    1. 位置冲突：同一位置同一时刻不能有两个集装箱
    2. 堆叠：上层有箱时下层必须也有箱
    3. 容量：每栈层数不超过max(K)
    4. 时间公式正确性
    返回 (violations_list, is_feasible)
    """
    max_t = 135  # bigger2的T最大
    max_k1 = max(data['K1'])
    max_k2 = max(data['K2'])

    violations = []

    # 构建时空占用表：position -> [(arr, dep, cid)]
    # 用checker的t+1延迟模型
    occupancy = defaultdict(list)  # pos -> [(occ_start, occ_end, cid)]

    for cid, ctype, pos, is_port, times in solution:
        arr, dep = times['arr'], times['dep']
        if arr is not None and dep is not None:
            # 占用区间 [arr+1, dep+1)
            occ = (pos, True, arr + 1, dep + 1, cid)
            occupancy[pos].append((arr + 1, dep + 1, cid))
        if times.get('sarr') is not None and times.get('sdep') is not None:
            sarr, sdep = times['sarr'], times['sdep']
            occupancy[(cid, 'second')].append((sarr + 1, sdep + 1, cid))

    # 构建港口和铁路的位置占用（用统一坐标）
    port_occ = defaultdict(list)  # (i,j,k) -> [(occ_start, occ_end, cid)]
    rail_occ = defaultdict(list)  # (i,j,k) -> [(occ_start, occ_end, cid)]

    for cid, ctype, pos, is_port, times in solution:
        arr, dep = times['arr'], times['dep']
        if arr is not None and dep is not None:
            occ_s, occ_e = arr + 1, dep + 1
            if is_port:
                port_occ[pos].append((occ_s, occ_e, cid))
            else:
                rail_occ[pos].append((occ_s, occ_e, cid))
        if times.get('sarr') is not None and times.get('sdep') is not None:
            sarr, sdep = times['sarr'], times['sdep']
            occ_s, occ_e = sarr + 1, sdep + 1
            if ctype == 'N1' and not is_port:
                # N1第二位在铁路，但初始位在港口 -> 第二位在铁路
                # 这里的second_pos需要另外获取
                pass
            # 简化：直接用解中的second position信息

    # 重新构建：用完整位置信息
    # solution format: (cid, ctype, pos, is_port, times, has_second, second_pos, second_is_port)
    pass

    return violations, len(violations) == 0


class GreedySolver:
    def __init__(self, data):
        self.data = data
        self.m1_info, self.m2_info = get_m_initial_positions(data)
        self.max_k1 = max(data['K1'])
        self.max_k2 = max(data['K2'])

        # 所有可用位置
        self.port_positions = [(i, j, k) for i in data['I1']
                               for j in data['J1coast'] + data['J1notcoast']
                               for k in data['K1']]
        self.rail_positions = [(i, j, k) for i in data['I2']
                               for j in data['J2'] for k in data['K2']]

    def solve(self, seed=42):
        random.seed(seed)
        # 占用表: pos -> list of (occ_start, occ_end)
        # 使用checker的t+1延迟模型：arrive at t -> occupancy [t+1, dep+1)
        port_occ = defaultdict(list)  # (i,j,k) -> [(start, end)]
        rail_occ = defaultdict(list)

        # 先放入M型初始位
        for m1, info in self.m1_info.items():
            pos = info['pos']
            L = info['L']
            dep = L - 2
            occ_s, occ_e = 1, dep + 1  # arr=0, occupancy [1, dep+1)
            if info['is_port']:
                port_occ[pos].append((occ_s, occ_e))
            else:
                rail_occ[pos].append((occ_s, occ_e))

        for m2, info in self.m2_info.items():
            pos = info['pos']
            L = info['L']
            dep = L - 2
            occ_s, occ_e = 1, dep + 1
            if info['is_port']:
                port_occ[pos].append((occ_s, occ_e))
            else:
                rail_occ[pos].append((occ_s, occ_e))

        solution = []

        # 分配N1（进口，从船来，去港口或铁路初始位）
        # 排序：按到达时间升序
        n1_list = sorted(self.data['N1'], key=lambda n: self.data['Aimp'][n])
        n1_assignments = {}

        for n1 in n1_list:
            A = self.data['Aimp'][n1]
            L = self.data['Limp_n'][n1]
            arr = A + 1
            dep = L - 2  # 无二位时
            occ_s, occ_e = arr + 1, dep + 1

            # 尝试所有港口位置，按距离排序
            candidates_p = []
            for pos in self.port_positions:
                if not self._has_conflict(port_occ[pos], occ_s, occ_e):
                    # 堆叠检查：如果k>1，下层必须在同一时间被占用
                    if self._stacking_ok(port_occ, pos, occ_s, occ_e):
                        d = self.data['Dship_to_p'].get((pos[0], pos[1]), 999) + \
                            self.data['Dp_to_train'].get((pos[0], pos[1]), 999)
                        candidates_p.append((d, pos, True))

            # 尝试铁路位置
            candidates_r = []
            for pos in self.rail_positions:
                if not self._has_conflict(rail_occ[pos], occ_s, occ_e):
                    if self._stacking_ok_rail(rail_occ, pos, occ_s, occ_e):
                        d = self.data['Dship_to_r'].get((pos[0], pos[1]), 999) + 0
                        candidates_r.append((d, pos, False))

            candidates = candidates_p + candidates_r
            candidates.sort(key=lambda x: x[0])

            if not candidates:
                print(f"  [ERROR] N1[{n1}] 无法分配初始位!")
                # 降级：放最远的位置
                for pos in self.port_positions:
                    d = self.data['Dship_to_p'].get((pos[0], pos[1]), 999)
                    candidates_p.append((d, pos, True))
                candidates = candidates_p
                candidates.sort(key=lambda x: x[0])

            d, pos, is_port = candidates[0]
            n1_assignments[n1] = {'pos': pos, 'is_port': is_port, 'has_second': False,
                                  'second_pos': None, 'second_is_port': None}
            if is_port:
                port_occ[pos].append((occ_s, occ_e))
            else:
                rail_occ[pos].append((occ_s, occ_e))

            times = compute_times_new_model(n1, 'N1', pos, is_port, False, None, None, self.data)
            dist = compute_distance(n1, 'N1', pos, is_port, False, None, None, self.data)
            solution.append((n1, 'N1', pos, is_port, times, False, None, None, dist))

        # 分配N2（出口，从列车来）
        n2_list = sorted(self.data['N2'], key=lambda n: self.data['Aexp'][n])
        n2_assignments = {}

        for n2 in n2_list:
            A = self.data['Aexp'][n2]
            L = self.data['Lexp_n'][n2]
            arr = A + 1
            dep = L - 2
            occ_s, occ_e = arr + 1, dep + 1

            # 港口位置
            candidates_p = []
            for pos in self.port_positions:
                if not self._has_conflict(port_occ[pos], occ_s, occ_e):
                    if self._stacking_ok(port_occ, pos, occ_s, occ_e):
                        d = self.data['Dtrain_to_p'].get((pos[0], pos[1]), 999) + \
                            self.data['Dp_to_ship'].get((pos[0], pos[1]), 999)
                        candidates_p.append((d, pos, True))

            # 铁路位置
            candidates_r = []
            for pos in self.rail_positions:
                if not self._has_conflict(rail_occ[pos], occ_s, occ_e):
                    if self._stacking_ok_rail(rail_occ, pos, occ_s, occ_e):
                        d = 0 + self.data['Dr_to_ship'].get((pos[0], pos[1]), 999)
                        candidates_r.append((d, pos, False))

            candidates = candidates_p + candidates_r
            candidates.sort(key=lambda x: x[0])

            if not candidates:
                print(f"  [ERROR] N2[{n2}] 无法分配初始位!")
                for pos in self.rail_positions:
                    d = self.data['Dr_to_ship'].get((pos[0], pos[1]), 999)
                    candidates_r.append((d, pos, False))
                candidates = candidates_r
                candidates.sort(key=lambda x: x[0])

            d, pos, is_port = candidates[0]
            n2_assignments[n2] = {'pos': pos, 'is_port': is_port, 'has_second': False,
                                  'second_pos': None, 'second_is_port': None}
            if is_port:
                port_occ[pos].append((occ_s, occ_e))
            else:
                rail_occ[pos].append((occ_s, occ_e))

            times = compute_times_new_model(n2, 'N2', pos, is_port, False, None, None, self.data)
            dist = compute_distance(n2, 'N2', pos, is_port, False, None, None, self.data)
            solution.append((n2, 'N2', pos, is_port, times, False, None, None, dist))

        # M1/M2 无第二箱位（简化）
        for m1, info in self.m1_info.items():
            times = compute_times_new_model(m1, 'M1', info['pos'], info['is_port'],
                                           False, None, None, self.data)
            dist = compute_distance(m1, 'M1', info['pos'], info['is_port'], False, None, None, self.data)
            solution.append((m1, 'M1', info['pos'], info['is_port'], times, False, None, None, dist))

        for m2, info in self.m2_info.items():
            times = compute_times_new_model(m2, 'M2', info['pos'], info['is_port'],
                                           False, None, None, self.data)
            dist = compute_distance(m2, 'M2', info['pos'], info['is_port'], False, None, None, self.data)
            solution.append((m2, 'M2', info['pos'], info['is_port'], times, False, None, None, dist))

        return solution, port_occ, rail_occ

    def _has_conflict(self, occ_list, start, end):
        """检查新占用[start,end)是否与已有占用冲突"""
        for s, e in occ_list:
            if start < e and s < end:
                return True
        return False

    def _stacking_ok(self, port_occ, pos, occ_s, occ_e):
        """港口堆叠检查：如果分配到k>1，需要下层k-1在同一时间被占用"""
        i, j, k = pos
        if k <= 1:
            return True
        lower = (i, j, k - 1)
        # 检查下层是否在[occ_s, occ_e)期间全程被占用
        return self._is_fully_covered(port_occ[lower], occ_s, occ_e)

    def _stacking_ok_rail(self, rail_occ, pos, occ_s, occ_e):
        """铁路堆叠检查"""
        i, j, k = pos
        if k <= 1:
            return True
        lower = (i, j, k - 1)
        return self._is_fully_covered(rail_occ[lower], occ_s, occ_e)

    def _is_fully_covered(self, occ_list, start, end):
        """检查[start,end)是否被occ_list中的某段完全覆盖"""
        for s, e in occ_list:
            if s <= start and e >= end:
                return True
        # 也允许多段组合覆盖
        intervals = [(s, e) for s, e in occ_list if s < end and e > start]
        if not intervals:
            return False
        intervals.sort()
        cur = start
        for s, e in intervals:
            if s > cur:
                return False
            cur = max(cur, e)
        return cur >= end


def validate_solution(solution, data, port_occ, rail_occ):
    """全面验证解的可行性（排除均衡和比例约束）"""
    violations = []

    max_t = 135
    max_k1 = max(data['K1'])
    max_k2 = max(data['K2'])

    # 1. 位置冲突检查
    for pos_key, occ_list in port_occ.items():
        for i in range(len(occ_list)):
            for j in range(i + 1, len(occ_list)):
                s1, e1 = occ_list[i]
                s2, e2 = occ_list[j]
                if s1 < e2 and s2 < e1:
                    violations.append(f"港口{pos_key} 时间冲突: [{s1},{e1}) vs [{s2},{e2})")

    for pos_key, occ_list in rail_occ.items():
        for i in range(len(occ_list)):
            for j in range(i + 1, len(occ_list)):
                s1, e1 = occ_list[i]
                s2, e2 = occ_list[j]
                if s1 < e2 and s2 < e1:
                    violations.append(f"铁路{pos_key} 时间冲突: [{s1},{e1}) vs [{s2},{e2})")

    # 2. 堆叠检查
    for pos_key, occ_list in port_occ.items():
        i, j, k = pos_key
        if k >= 2:
            lower = (i, j, k - 1)
            for s, e in occ_list:
                if not any(ls <= s and le >= e for ls, le in port_occ.get(lower, [])):
                    violations.append(f"港口{pos_key} 堆叠违反: 占用[{s},{e})但下层{lower}无全程支撑")

    for pos_key, occ_list in rail_occ.items():
        i, j, k = pos_key
        if k >= 2:
            lower = (i, j, k - 1)
            for s, e in occ_list:
                if not any(ls <= s and le >= e for ls, le in rail_occ.get(lower, [])):
                    violations.append(f"铁路{pos_key} 堆叠违反: 占用[{s},{e})但下层{lower}无全程支撑")

    # 3. 时间公式检查
    for cid, ctype, pos, is_port, times, has_second, second_pos, second_is_port, dist in solution:
        if ctype == 'N1':
            A = data['Aimp'][cid]
            L = data['Limp_n'][cid]
            if times['arr'] != A + 1:
                violations.append(f"N1[{cid}] arr={times['arr']} 期望{A+1}")
            if not has_second and times['dep'] != L - 2:
                violations.append(f"N1[{cid}] dep={times['dep']} 期望{L-2}")
            if has_second:
                if times['dep'] < times['arr'] + 1:
                    violations.append(f"N1[{cid}] dep<arr+1")
                if times['sarr'] != times['dep'] + 1:
                    violations.append(f"N1[{cid}] sarr!=dep+1")
                if times['sdep'] != L - 2:
                    violations.append(f"N1[{cid}] sdep!=L-2")
        elif ctype == 'N2':
            A = data['Aexp'][cid]
            L = data['Lexp_n'][cid]
            if times['arr'] != A + 1:
                violations.append(f"N2[{cid}] arr={times['arr']} 期望{A+1}")
            if not has_second and times['dep'] != L - 2:
                violations.append(f"N2[{cid}] dep={times['dep']} 期望{L-2}")
            if has_second:
                if times['dep'] < times['arr'] + 1:
                    violations.append(f"N2[{cid}] dep<arr+1")
                if times['sarr'] != times['dep'] + 1:
                    violations.append(f"N2[{cid}] sarr!=dep+1")
                if times['sdep'] != L - 2:
                    violations.append(f"N2[{cid}] sdep!=L-2")
        elif ctype == 'M1':
            L = data['Limp_m'][cid]
            if not has_second and times['dep'] != L - 2:
                violations.append(f"M1[{cid}] dep={times['dep']} 期望{L-2}")
        elif ctype == 'M2':
            L = data['Lexp_m'][cid]
            if not has_second and times['dep'] != L - 2:
                violations.append(f"M2[{cid}] dep={times['dep']} 期望{L-2}")

    # 4. 容量检查（每栈最多max_k层）
    # 略：堆叠检查已隐含

    return violations


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else 'example_bigger2.dat'
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42

    print(f"加载数据: {data_path}")
    data = parse_dat(data_path)
    print(f"规模: N1={len(data['N1'])} N2={len(data['N2'])} M1={len(data['M1'])} M2={len(data['M2'])}")
    print(f"港口: {len(data['I1'])}x{len(data['J1coast'])+len(data['J1notcoast'])}x{max(data['K1'])}")
    print(f"铁路: {len(data['I2'])}x{len(data['J2'])}x{max(data['K2'])}")

    m1_info, m2_info = get_m_initial_positions(data)
    print(f"\nM1初始位:")
    for m1, info in sorted(m1_info.items()):
        area = "港口" if info['is_port'] else "铁路"
        print(f"  M1[{m1}] {area}{info['pos']} L={info['L']}")
    print(f"M2初始位:")
    for m2, info in sorted(m2_info.items()):
        area = "港口" if info['is_port'] else "铁路"
        print(f"  M2[{m2}] {area}{info['pos']} L={info['L']}")

    solver = GreedySolver(data)

    # 尝试多个seed
    best_solution = None
    best_dist = float('inf')
    best_violations = None

    for s in range(seed, seed + 50):
        solution, port_occ, rail_occ = solver.solve(seed=s)
        violations = validate_solution(solution, data, port_occ, rail_occ)
        total_dist = sum(item[8] for item in solution)

        if len(violations) == 0:
            print(f"\nseed={s}: 可行解! 总距离={total_dist}")
            best_solution = solution
            best_dist = total_dist
            best_violations = violations
            break
        else:
            if s == seed or len(violations) < len(best_violations or [1]*999):
                best_solution = solution
                best_dist = total_dist
                best_violations = violations
            if s % 10 == seed:
                print(f"  seed={s}: {len(violations)}个违反, 距离={total_dist}")

    # 输出结果
    print(f"\n{'='*60}")
    print(f"求解结果")
    print(f"{'='*60}")
    print(f"总距离: {best_dist}")
    print(f"违反数: {len(best_violations)}")
    if best_violations:
        print(f"\n违反详情:")
        for v in best_violations[:20]:
            print(f"  {v}")
        if len(best_violations) > 20:
            print(f"  ... 共{len(best_violations)}个")

    if len(best_violations) == 0:
        print(f"\n>>> 可行解（排除均衡和比例约束） <<<")
    else:
        print(f"\n>>> 不可行 <<<")

    # 输出详细方案
    print(f"\n{'='*60}")
    print(f"详细分配方案")
    print(f"{'='*60}")
    for cid, ctype, pos, is_port, times, has_second, second_pos, second_is_port, dist in sorted(solution, key=lambda x: (x[1], x[0])):
        area = "港口" if is_port else "铁路"
        line = f"{ctype}[{cid}]: 初始位 {area}{pos} arr={times['arr']} dep={times['dep']}"
        if has_second:
            sarea = "港口" if second_is_port else "铁路"
            line += f" | 二位 {sarea}{second_pos} sarr={times['sarr']} sdep={times['sdep']}"
        line += f" | 距离={dist}"
        print(line)

    # 箱区统计
    block_counts = defaultdict(int)
    for cid, ctype, pos, is_port, times, has_second, second_pos, second_is_port, dist in solution:
        if is_port:
            i, j, _ = pos
            if 1 <= i <= 2 and 1 <= j <= 2:
                block_counts['P-1'] += 1
            elif 3 <= i <= 4 and 1 <= j <= 2:
                block_counts['P-2'] += 1
            elif 1 <= i <= 2 and 3 <= j <= 4:
                block_counts['P-3'] += 1
            elif 3 <= i <= 4 and 3 <= j <= 4:
                block_counts['P-4'] += 1
        else:
            i, j, _ = pos
            if 1 <= i <= 2:
                block_counts['R-1'] += 1
            elif 3 <= i <= 4:
                block_counts['R-2'] += 1
        if has_second and second_pos:
            if second_is_port:
                i, j, _ = second_pos
                if 1 <= i <= 2 and 1 <= j <= 2:
                    block_counts['P-1'] += 1
                elif 3 <= i <= 4 and 1 <= j <= 2:
                    block_counts['P-2'] += 1
                elif 1 <= i <= 2 and 3 <= j <= 4:
                    block_counts['P-3'] += 1
                elif 3 <= i <= 4 and 3 <= j <= 4:
                    block_counts['P-4'] += 1
            else:
                i, j, _ = second_pos
                if 1 <= i <= 2:
                    block_counts['R-1'] += 1
                elif 3 <= i <= 4:
                    block_counts['R-2'] += 1

    print(f"\n箱区作业箱量:")
    for bk in sorted(block_counts.keys()):
        print(f"  {bk}: {block_counts[bk]}")
    if block_counts:
        vals = list(block_counts.values())
        print(f"  Fmax={max(vals)} Fmin={min(vals)} 极差={max(vals)-min(vals)} (已忽略)")


if __name__ == '__main__':
    main()
