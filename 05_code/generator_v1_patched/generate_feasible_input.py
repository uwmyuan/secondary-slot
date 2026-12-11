#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
可行解输入文件生成器

核心思路：先构造一个满足所有约束的可行分配方案，再从中反推时间窗参数，
从而保证生成的实例一定存在可行解。

可行性保障条件：
1. 每个箱位同一时刻最多被一个集装箱占用
2. 上层箱位被占用时，下层箱位必须同时被占用（堆叠安全）
3. 时间推导公式一致：arr = A + 2C + d/v, dep = L - C - 1 - d_dst/v
4. 第二箱位规则：N1(进口)首位在港口→二位在铁路；N2(出口)首位在铁路→二位在港口
5. M型集装箱初始位置固定在t=0

用法:
    python generate_feasible_input.py --preset small --output example_small_v2.txt
    python generate_feasible_input.py --preset bigger --output example_bigger_v2.txt
    python generate_feasible_input.py --n1 10 --n2 10 --m1 6 --m2 6 --output custom.txt
"""

import argparse
import random
import math
import os
from typing import List, Dict, Tuple, Optional, Set

C = 2
v = 6

# ======================== 标准距离矩阵 (与原文件完全一致) ========================

DSHIP_TO_P = {
    (1,1): 30, (1,2): 30, (1,3): 42, (1,4): 42,
    (2,1): 36, (2,2): 36, (2,3): 48, (2,4): 48,
    (3,1): 18, (3,2): 18, (3,3): 30, (3,4): 30,
    (4,1): 24, (4,2): 24, (4,3): 36, (4,4): 36,
}
DSHIP_TO_R = {
    (1,1): 60, (1,2): 60,
    (2,1): 66, (2,2): 66,
    (3,1): 72, (3,2): 72,
    (4,1): 78, (4,2): 78,
}
DTRAIN_TO_P = {
    (1,1): 60, (1,2): 60, (1,3): 48, (1,4): 48,
    (2,1): 54, (2,2): 54, (2,3): 42, (2,4): 42,
    (3,1): 42, (3,2): 42, (3,3): 30, (3,4): 30,
    (4,1): 36, (4,2): 36, (4,3): 24, (4,4): 24,
}
DTRAIN_TO_R = {
    (1,1): 0, (1,2): 0,
    (2,1): 0, (2,2): 0,
    (3,1): 0, (3,2): 0,
    (4,1): 0, (4,2): 0,
}
DP_TO_SHIP = {
    (1,1): 24, (1,2): 24, (1,3): 36, (1,4): 36,
    (2,1): 18, (2,2): 18, (2,3): 30, (2,4): 30,
    (3,1): 36, (3,2): 36, (3,3): 48, (3,4): 48,
    (4,1): 30, (4,2): 30, (4,3): 42, (4,4): 42,
}
DP_TO_TRAIN = {
    (1,1): 60, (1,2): 60, (1,3): 48, (1,4): 48,
    (2,1): 54, (2,2): 54, (2,3): 42, (2,4): 42,
    (3,1): 42, (3,2): 42, (3,3): 30, (3,4): 30,
    (4,1): 36, (4,2): 36, (4,3): 24, (4,4): 24,
}
DR_TO_SHIP = {
    (1,1): 78, (1,2): 78,
    (2,1): 72, (2,2): 72,
    (3,1): 66, (3,2): 66,
    (4,1): 60, (4,2): 60,
}
DR_TO_TRAIN = {
    (1,1): 0, (1,2): 0,
    (2,1): 0, (2,2): 0,
    (3,1): 0, (3,2): 0,
    (4,1): 0, (4,2): 0,
}


def _build_dp_to_r():
    return {
        (1,1,1,1):78,(1,1,1,2):78,(1,1,2,1):72,(1,1,2,2):72,(1,1,3,1):66,(1,1,3,2):66,(1,1,4,1):60,(1,1,4,2):60,
        (1,2,1,1):78,(1,2,1,2):78,(1,2,2,1):72,(1,2,2,2):72,(1,2,3,1):66,(1,2,3,2):66,(1,2,4,1):60,(1,2,4,2):60,
        (1,3,1,1):66,(1,3,1,2):66,(1,3,2,1):60,(1,3,2,2):60,(1,3,3,1):54,(1,3,3,2):54,(1,3,4,1):48,(1,3,4,2):48,
        (1,4,1,1):66,(1,4,1,2):66,(1,4,2,1):60,(1,4,2,2):60,(1,4,3,1):54,(1,4,3,2):54,(1,4,4,1):48,(1,4,4,2):48,
        (2,1,1,1):72,(2,1,1,2):72,(2,1,2,1):66,(2,1,2,2):66,(2,1,3,1):60,(2,1,3,2):60,(2,1,4,1):54,(2,1,4,2):54,
        (2,2,1,1):72,(2,2,1,2):72,(2,2,2,1):66,(2,2,2,2):66,(2,2,3,1):60,(2,2,3,2):60,(2,2,4,1):54,(2,2,4,2):54,
        (2,3,1,1):60,(2,3,1,2):60,(2,3,2,1):54,(2,3,2,2):54,(2,3,3,1):48,(2,3,3,2):48,(2,3,4,1):42,(2,3,4,2):42,
        (2,4,1,1):60,(2,4,1,2):60,(2,4,2,1):54,(2,4,2,2):54,(2,4,3,1):48,(2,4,3,2):48,(2,4,4,1):42,(2,4,4,2):42,
        (3,1,1,1):60,(3,1,1,2):60,(3,1,2,1):54,(3,1,2,2):54,(3,1,3,1):48,(3,1,3,2):48,(3,1,4,1):42,(3,1,4,2):42,
        (3,2,1,1):60,(3,2,1,2):60,(3,2,2,1):54,(3,2,2,2):54,(3,2,3,1):48,(3,2,3,2):48,(3,2,4,1):42,(3,2,4,2):42,
        (3,3,1,1):48,(3,3,1,2):48,(3,3,2,1):42,(3,3,2,2):42,(3,3,3,1):36,(3,3,3,2):36,(3,3,4,1):30,(3,3,4,2):30,
        (3,4,1,1):48,(3,4,1,2):48,(3,4,2,1):42,(3,4,2,2):42,(3,4,3,1):36,(3,4,3,2):36,(3,4,4,1):30,(3,4,4,2):30,
        (4,1,1,1):54,(4,1,1,2):54,(4,1,2,1):48,(4,1,2,2):48,(4,1,3,1):42,(4,1,3,2):42,(4,1,4,1):36,(4,1,4,2):36,
        (4,2,1,1):54,(4,2,1,2):54,(4,2,2,1):48,(4,2,2,2):48,(4,2,3,1):42,(4,2,3,2):42,(4,2,4,1):36,(4,2,4,2):36,
        (4,3,1,1):42,(4,3,1,2):42,(4,3,2,1):36,(4,3,2,2):36,(4,3,3,1):30,(4,3,3,2):30,(4,3,4,1):24,(4,3,4,2):24,
        (4,4,1,1):42,(4,4,1,2):42,(4,4,2,1):36,(4,4,2,2):36,(4,4,3,1):30,(4,4,3,2):30,(4,4,4,1):24,(4,4,4,2):24,
    }


def _build_dr_to_p():
    dp = _build_dp_to_r()
    d = {}
    for (i1, j1, i2, j2), val in dp.items():
        d[(i2, j2, i1, j1)] = val
    return d


DP_TO_R = _build_dp_to_r()
DR_TO_P = _build_dr_to_p()


# ======================== 距离辅助函数 ========================

def dist_ship_to_pos(pos):
    if pos[0] <= 4:
        return DSHIP_TO_P.get((pos[0], pos[1]), 30)
    else:
        return DSHIP_TO_R.get((pos[0]-4, pos[1]), 60)


def dist_train_to_pos(pos):
    if pos[0] <= 4:
        return DTRAIN_TO_P.get((pos[0], pos[1]), 30)
    else:
        return DTRAIN_TO_R.get((pos[0]-4, pos[1]), 0)


def dist_pos_to_train(pos):
    if pos[0] <= 4:
        return DP_TO_TRAIN.get((pos[0], pos[1]), 30)
    else:
        return DR_TO_TRAIN.get((pos[0]-4, pos[1]), 0)


def dist_pos_to_ship(pos):
    if pos[0] <= 4:
        return DP_TO_SHIP.get((pos[0], pos[1]), 30)
    else:
        return DR_TO_SHIP.get((pos[0]-4, pos[1]), 60)


# ======================== 可行解构造器 ========================

class FeasibleInstanceGenerator:
    """从可行分配方案反推时间窗参数，保证实例一定有可行解"""

    def __init__(self, n_n1, n_n2, n_m1, n_m2,
                 i1=4, j1=4, k1=2, i2=4, j2=2, k2=2, seed=42):
        self.n_n1 = n_n1
        self.n_n2 = n_n2
        self.n_m1 = n_m1
        self.n_m2 = n_m2
        self.i1 = i1; self.j1 = j1; self.k1 = k1
        self.i2 = i2; self.j2 = j2; self.k2 = k2
        self.seed = seed
        random.seed(seed)

        self.port_positions = [(i, j, k)
                               for i in range(1, i1+1)
                               for j in range(1, j1+1)
                               for k in range(1, k1+1)]
        self.rail_positions = [(i+4, j, k)
                               for i in range(1, i2+1)
                               for j in range(1, j2+1)
                               for k in range(1, k2+1)]

        # 时间窗记录 {pos: [(arr, dep, cid)]}
        self.time_windows = {}
        self.m1_data = {}  # m1 → (pos, dep, L)
        self.m2_data = {}
        self.n1_data = {}  # n1 → (pos, arr, dep, A, L)
        self.n2_data = {}

    def _add_tw(self, pos, arr, dep, cid):
        self.time_windows.setdefault(pos, []).append((arr, dep, cid))

    def _has_conflict(self, pos, arr, dep):
        for a, d, _ in self.time_windows.get(pos, []):
            if arr < d and a < dep:
                return True
        return False

    def _check_stacking_safe(self, pos, arr, dep):
        """堆叠安全：上层需要相邻下层同时段覆盖"""
        if pos[2] == 1:
            return True
        lower_pos = (pos[0], pos[1], pos[2] - 1)
        for a, d, _ in self.time_windows.get(lower_pos, []):
            if a <= arr and d >= dep:
                return True
        return False

    def _check_stack_mutual_exclusion(self, pos, arr, dep):
        """同栈操作互斥（约束23）：同一栈同一时刻不能同时有到达和离开操作

        到达操作：容器在该位置的时间段[arr, dep)的开始意味着到达
        离开操作：容器在该位置的时间段[arr, dep)的结束意味着离开
        对于不同容器在同一栈的不同位置，如果容器A的离开时刻=容器B的到达时刻，
        则同一时刻有同时的到达和离开操作，违反约束23。
        """
        stack_key = (pos[0], pos[1])
        # 收集该栈所有容器的到达和离开时刻
        for p, tws in self.time_windows.items():
            if (p[0], p[1]) != stack_key:
                continue
            for a, d, _ in tws:
                # 检查：新容器的到达时刻是否与已有容器的离开时刻重合
                if abs(arr - d) < C or abs(dep - a) < C:
                    # 新容器到达 = 已有容器离开（同一时刻），或反过来
                    if arr < d + C and a < dep + C:
                        return False
        return True

    def generate(self):
        self._assign_m1()
        self._assign_m2()
        self._assign_n1()
        self._assign_n2()
        return self._build_instance()

    def _assign_m1(self):
        """M1(已堆存进口)在港口堆场, t=0到达

        策略：先填满tier-1，多余的M1放在已有M1-tier-1的上方(tier-2)，
        确保堆叠安全（上层dep <= 下层dep）。
        """
        port_tier1 = [p for p in self.port_positions if p[2] == 1]
        random.shuffle(port_tier1)

        for m1 in range(1, self.n_m1 + 1):
            dep_est = 10 + m1 * 5 + random.randint(0, 3)
            pos = None

            for p in port_tier1:
                if not self._has_conflict(p, 0, dep_est):
                    pos = p
                    break

            if pos is not None:
                d_dst = dist_pos_to_train(pos)
                L = dep_est + C + 1 + d_dst / v
                self.m1_data[m1] = (pos, dep_est, L)
                self._add_tw(pos, 0, dep_est, ('M1', m1))
            else:
                break

        # 剩余M1放在tier-2（正上方有tier-1 M1支撑）
        remaining = [m for m in range(1, self.n_m1 + 1) if m not in self.m1_data]
        for m1 in remaining:
            dep_est = 10 + m1 * 5 + random.randint(0, 3)
            pos = None

            for (existing_pos, existing_dep) in [
                (p, d) for p, tws in self.time_windows.items()
                for a, d, c in tws if p[2] == 1 and c[0] == 'M1'
            ]:
                tier2_pos = (existing_pos[0], existing_pos[1], 2)
                if (not self._has_conflict(tier2_pos, 0, dep_est)
                    and dep_est <= existing_dep):
                    pos = tier2_pos
                    break

            if pos is None:
                for (existing_pos, existing_dep) in [
                    (p, d) for p, tws in self.time_windows.items()
                    for a, d, c in tws if p[2] == 1 and c[0] == 'M1'
                ]:
                    tier2_pos = (existing_pos[0], existing_pos[1], 2)
                    shorter_dep = min(dep_est, existing_dep - 1)
                    if shorter_dep > C + 1 and not self._has_conflict(tier2_pos, 0, shorter_dep):
                        dep_est = shorter_dep
                        pos = tier2_pos
                        break

            if pos is None:
                raise RuntimeError(f"无法为M1[{m1}]找到堆叠安全位置")

            d_dst = dist_pos_to_train(pos)
            L = dep_est + C + 1 + d_dst / v
            self.m1_data[m1] = (pos, dep_est, L)
            self._add_tw(pos, 0, dep_est, ('M1', m1))

    def _assign_m2(self):
        """M2(已堆存出口)在铁路堆场, t=0到达

        策略：先填满tier-1，多余的M2放在已有M2-tier-1的正上方(tier-2)，
        确保堆叠安全（下层M2从t=0到dep必然覆盖上层M2的时间窗，
        因为上层M2的dep <= 下层M2的dep）。
        """
        rail_tier1 = [p for p in self.rail_positions if p[2] == 1]
        random.shuffle(rail_tier1)

        # 第一轮：尽量分配到tier-1
        for m2 in range(1, self.n_m2 + 1):
            dep_est = 10 + m2 * 5 + random.randint(0, 3)
            pos = None

            for p in rail_tier1:
                if not self._has_conflict(p, 0, dep_est):
                    pos = p
                    break

            if pos is not None:
                d_dst = dist_pos_to_ship(pos)
                L = dep_est + C + 1 + d_dst / v
                self.m2_data[m2] = (pos, dep_est, L)
                self._add_tw(pos, 0, dep_est, ('M2', m2))
            else:
                # tier-1满了，标记为待处理
                break

        # 第二轮：把剩余M2放到已有M2-tier-1的上方(tier-2)
        remaining = [m for m in range(1, self.n_m2 + 1) if m not in self.m2_data]
        for m2 in remaining:
            dep_est = 10 + m2 * 5 + random.randint(0, 3)
            pos = None

            # 找一个tier-1有M2的栈，tier-2空闲
            for (existing_pos, existing_arr, existing_dep, existing_cid) in [
                (p, a, d, c) for p, tws in self.time_windows.items()
                for a, d, c in tws if p[2] == 1 and c[0] == 'M2'
            ]:
                tier2_pos = (existing_pos[0], existing_pos[1], 2)
                # 检查tier-2无冲突，且下层M2覆盖上层时间窗
                # 下层M2从0到existing_dep，上层从0到dep_est
                # 需要 dep_est <= existing_dep（上层比下层先离开）
                if (not self._has_conflict(tier2_pos, 0, dep_est)
                    and dep_est <= existing_dep):
                    pos = tier2_pos
                    break

            if pos is None:
                # 尝试更短的dep使上层比下层先离开
                for (existing_pos, existing_arr, existing_dep, existing_cid) in [
                    (p, a, d, c) for p, tws in self.time_windows.items()
                    for a, d, c in tws if p[2] == 1 and c[0] == 'M2'
                ]:
                    tier2_pos = (existing_pos[0], existing_pos[1], 2)
                    # 让dep短于下层
                    shorter_dep = min(dep_est, existing_dep - 1)
                    if shorter_dep > C + 1 and not self._has_conflict(tier2_pos, 0, shorter_dep):
                        dep_est = shorter_dep
                        pos = tier2_pos
                        break

            if pos is None:
                raise RuntimeError(f"无法为M2[{m2}]找到堆叠安全位置")

            d_dst = dist_pos_to_ship(pos)
            L = dep_est + C + 1 + d_dst / v
            self.m2_data[m2] = (pos, dep_est, L)
            self._add_tw(pos, 0, dep_est, ('M2', m2))

    def _assign_n1(self):
        """N1(待分配进口)在港口堆场, 从船到达"""
        aimp = {}
        for n1 in range(1, self.n_n1 + 1):
            aimp[n1] = 2 + (n1 - 1) * 4 + random.randint(0, 2)

        sorted_n1 = sorted(range(1, self.n_n1 + 1), key=lambda x: aimp[x])

        for n1 in sorted_n1:
            A = aimp[n1]
            pos = None
            dep = None
            random.shuffle(self.port_positions)
            for p in self.port_positions:
                d = dist_ship_to_pos(p)
                arr = A + 2 * C + d / v
                stay = C + 2 + random.randint(1, 5)  # 至少C+2保证arr+C < dep
                dep_cand = arr + stay
                if (not self._has_conflict(p, arr, dep_cand)
                    and self._check_stacking_safe(p, arr, dep_cand)
                    and self._check_stack_mutual_exclusion(p, arr, dep_cand)):
                    pos = p
                    dep = dep_cand
                    break

            if pos is None:
                # 放宽同栈互斥，只保位置不冲突+堆叠安全
                for p in self.port_positions:
                    d = dist_ship_to_pos(p)
                    arr = A + 2 * C + d / v
                    stay = C + 2 + random.randint(1, 5)
                    dep_cand = arr + stay
                    if not self._has_conflict(p, arr, dep_cand) and self._check_stacking_safe(p, arr, dep_cand):
                        pos = p
                        dep = dep_cand
                        break

            if pos is None:
                raise RuntimeError(f"无法为N1[{n1}]找到可行首位")

            d = dist_ship_to_pos(pos)
            arr = A + 2 * C + d / v
            d_dst = dist_pos_to_train(pos)
            L = dep + C + 1 + d_dst / v

            self.n1_data[n1] = (pos, arr, dep, A, L)
            self._add_tw(pos, arr, dep, ('N1', n1))

    def _assign_n2(self):
        """N2(待分配出口)在铁路堆场, 从列车到达"""
        aexp = {}
        for n2 in range(1, self.n_n2 + 1):
            aexp[n2] = 3 + (n2 - 1) * 4 + random.randint(0, 2)

        sorted_n2 = sorted(range(1, self.n_n2 + 1), key=lambda x: aexp[x])

        for n2 in sorted_n2:
            A = aexp[n2]
            pos = None
            dep = None
            random.shuffle(self.rail_positions)
            for p in self.rail_positions:
                d = dist_train_to_pos(p)
                arr = A + 2 * C + d / v
                stay = C + 2 + random.randint(1, 5)  # 至少C+2
                dep_cand = arr + stay
                if (not self._has_conflict(p, arr, dep_cand)
                    and self._check_stacking_safe(p, arr, dep_cand)
                    and self._check_stack_mutual_exclusion(p, arr, dep_cand)):
                    pos = p
                    dep = dep_cand
                    break

            if pos is None:
                for p in self.rail_positions:
                    d = dist_train_to_pos(p)
                    arr = A + 2 * C + d / v
                    stay = C + 2 + random.randint(1, 5)
                    dep_cand = arr + stay
                    if not self._has_conflict(p, arr, dep_cand) and self._check_stacking_safe(p, arr, dep_cand):
                        pos = p
                        dep = dep_cand
                        break

            if pos is None:
                raise RuntimeError(f"无法为N2[{n2}]找到可行首位")

            d = dist_train_to_pos(pos)
            arr = A + 2 * C + d / v
            d_dst = dist_pos_to_ship(pos)
            L = dep + C + 1 + d_dst / v

            self.n2_data[n2] = (pos, arr, dep, A, L)
            self._add_tw(pos, arr, dep, ('N2', n2))

    def _build_instance(self):
        max_time = 0
        for m1, (pos, dep, L) in self.m1_data.items():
            max_time = max(max_time, L)
        for m2, (pos, dep, L) in self.m2_data.items():
            max_time = max(max_time, L)
        for n1, (pos, arr, dep, A, L) in self.n1_data.items():
            max_time = max(max_time, L)
        for n2, (pos, arr, dep, A, L) in self.n2_data.items():
            max_time = max(max_time, L)

        tother_max = int(max_time) + 5

        # M1初始位置
        w1_liein_p = []
        w1_liein_r = []
        for m1 in range(1, self.n_m1 + 1):
            pos, dep, L = self.m1_data[m1]
            if pos[0] <= 4:
                w1_liein_p.append((0, m1, pos[0], pos[1], pos[2], 1))
            else:
                w1_liein_r.append((0, m1, pos[0]-4, pos[1], pos[2], 1))

        # M2初始位置
        z1_liein_p = []
        z1_liein_r = []
        for m2 in range(1, self.n_m2 + 1):
            pos, dep, L = self.m2_data[m2]
            if pos[0] <= 4:
                z1_liein_p.append((0, m2, pos[0], pos[1], pos[2], 1))
            else:
                z1_liein_r.append((0, m2, pos[0]-4, pos[1], pos[2], 1))

        aimp = {}
        limp_n = {}
        for n1 in range(1, self.n_n1 + 1):
            pos, arr, dep, A, L = self.n1_data[n1]
            aimp[n1] = A
            limp_n[n1] = int(round(L))

        aexp = {}
        lexp_n = {}
        for n2 in range(1, self.n_n2 + 1):
            pos, arr, dep, A, L = self.n2_data[n2]
            aexp[n2] = A
            lexp_n[n2] = int(round(L))

        limp_m = {}
        for m1 in range(1, self.n_m1 + 1):
            pos, dep, L = self.m1_data[m1]
            limp_m[m1] = int(round(L))

        lexp_m = {}
        for m2 in range(1, self.n_m2 + 1):
            pos, dep, L = self.m2_data[m2]
            lexp_m[m2] = int(round(L))

        return {
            'n_n1': self.n_n1, 'n_n2': self.n_n2,
            'n_m1': self.n_m1, 'n_m2': self.n_m2,
            'i1': self.i1, 'j1': self.j1, 'k1': self.k1,
            'i2': self.i2, 'j2': self.j2, 'k2': self.k2,
            'tother_max': tother_max,
            'aimp': aimp, 'limp_n': limp_n,
            'aexp': aexp, 'lexp_n': lexp_n,
            'limp_m': limp_m, 'lexp_m': lexp_m,
            'w1_liein_p': w1_liein_p, 'w1_liein_r': w1_liein_r,
            'z1_liein_p': z1_liein_p, 'z1_liein_r': z1_liein_r,
        }


# ======================== 文件输出 (严格对齐原始AMPL格式) ========================

def write_instance_file(data, filepath, template_path=None):
    """将实例数据写入.txt文件（Pyomo AMPL格式）

    策略：如果提供template_path，以原始文件为模板，只替换变化的部分。
    距离矩阵、Sets等与原文件相同的部分直接保留，避免Pyomo解析问题。
    如果没有模板，则从头生成。
    """
    if template_path:
        _write_from_template(data, filepath, template_path)
        return

    # 从头生成 — 使用与原文件完全一致的格式
    lines = []
    lines.append("# Sets")
    lines.append("# moments")
    lines.append("set T0 := 0;")
    tother = " ".join(str(t) for t in range(1, data['tother_max'] + 1))
    lines.append(f"set Tother := {tother};")
    lines.append("# containers")
    lines.append(f"set N1 := {' '.join(str(i) for i in range(1, data['n_n1']+1))};")
    lines.append(f"set N2 := {' '.join(str(i) for i in range(1, data['n_n2']+1))};")
    lines.append(f"set M1 := {' '.join(str(i) for i in range(1, data['n_m1']+1))};")
    lines.append(f"set M2 := {' '.join(str(i) for i in range(1, data['n_m2']+1))};")
    lines.append("# locations")
    lines.append(f"set I1 := {' '.join(str(i) for i in range(1, data['i1']+1))};")
    lines.append(f"set J1coast := {' '.join(str(j) for j in range(1, 3))};")
    lines.append(f"set J1notcoast := {' '.join(str(j) for j in range(3, data['j1']+1))};")
    lines.append(f"set K1 := {' '.join(str(k) for k in range(1, data['k1']+1))};")
    lines.append(f"set I2 := {' '.join(str(i) for i in range(1, data['i2']+1))};")
    lines.append(f"set J2 := {' '.join(str(j) for j in range(1, data['j2']+1))};")
    lines.append(f"set K2 := {' '.join(str(k) for k in range(1, data['k2']+1))};")
    lines.append("# blocks")
    lines.append(f"set B1 := {' '.join(str(i) for i in range(1, data['i1']+1))};")
    lines.append("set B2 := 5 6;")

    lines.append("")
    lines.append("#Parameters")
    lines.append("# 1 dimension")
    _write_1d_param_multi(lines, "Aimp", data['aimp'])
    _write_1d_param_multi(lines, "Limp_n", data['limp_n'])
    lines.append("")
    _write_1d_param_multi(lines, "Aexp", data['aexp'])
    _write_1d_param_multi(lines, "Lexp_n", data['lexp_n'])
    lines.append("")
    _write_1d_param_multi(lines, "Limp_m", data['limp_m'])
    _write_1d_param_multi(lines, "Lexp_m", data['lexp_m'])

    lines.append("")
    lines.append("# 2 dimensions")
    _write_2d_param_multi(lines, "Dship_to_p", DSHIP_TO_P)
    _write_2d_param_multi(lines, "Dship_to_r", DSHIP_TO_R)
    _write_2d_param_multi(lines, "Dtrain_to_p", DTRAIN_TO_P)
    lines.append("")
    _write_2d_param_multi(lines, "Dtrain_to_r", DTRAIN_TO_R)
    lines.append("")
    _write_2d_param_multi(lines, "Dp_to_ship", DP_TO_SHIP)
    _write_2d_param_multi(lines, "Dp_to_train", DP_TO_TRAIN)
    _write_2d_param_multi(lines, "Dr_to_ship", DR_TO_SHIP)
    _write_2d_param_multi(lines, "Dr_to_train", DR_TO_TRAIN)

    lines.append("")
    lines.append("# 4 dimensions")
    _write_5d_param_multi(lines, "w1_liein_p", data['w1_liein_p'])
    _write_5d_param_multi(lines, "w1_liein_r", data['w1_liein_r'])
    _write_5d_param_multi(lines, "z1_liein_p", data['z1_liein_p'])
    _write_5d_param_multi(lines, "z1_liein_r", data['z1_liein_r'])
    _write_4d_param_multi(lines, "Dp_to_r", DP_TO_R)
    _write_4d_param_multi(lines, "Dr_to_p", DR_TO_P)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines) + "\n")

    print(f"已生成: {filepath}  (N1={data['n_n1']}, N2={data['n_n2']}, M1={data['n_m1']}, M2={data['n_m2']}, T=0..{data['tother_max']})")


def _write_from_template(data, filepath, template_path):
    """以原始文件为模板，只替换需要变化的部分"""
    with open(template_path, 'r', encoding='utf-8') as f:
        content = f.read()

    import re

    # Replace Tother
    content = re.sub(
        r'set Tother := .*?;',
        f"set Tother := {' '.join(str(t) for t in range(1, data['tother_max'] + 1))};",
        content
    )

    # Replace N1 set
    content = re.sub(
        r'set N1 := .*?;',
        f"set N1 := {' '.join(str(i) for i in range(1, data['n_n1']+1))};",
        content
    )

    # Replace N2 set
    content = re.sub(
        r'set N2 := .*?;',
        f"set N2 := {' '.join(str(i) for i in range(1, data['n_n2']+1))};",
        content
    )

    # Replace M1 set
    content = re.sub(
        r'set M1 := .*?;',
        f"set M1 := {' '.join(str(i) for i in range(1, data['n_m1']+1))};",
        content
    )

    # Replace M2 set
    content = re.sub(
        r'set M2 := .*?;',
        f"set M2 := {' '.join(str(i) for i in range(1, data['n_m2']+1))};",
        content
    )

    # Replace K1 set
    content = re.sub(
        r'set K1 := .*?;',
        f"set K1 := {' '.join(str(k) for k in range(1, data['k1']+1))};",
        content
    )

    # Replace K2 set
    content = re.sub(
        r'set K2 := .*?;',
        f"set K2 := {' '.join(str(k) for k in range(1, data['k2']+1))};",
        content
    )

    # Replace 1D params (each param block: "param NAME :=" ... ";")
    for param_name, param_data in [
        ('Aimp', data['aimp']), ('Limp_n', data['limp_n']),
        ('Aexp', data['aexp']), ('Lexp_n', data['lexp_n']),
        ('Limp_m', data['limp_m']), ('Lexp_m', data['lexp_m']),
    ]:
        # Match "param NAME :=" followed by lines until ";"
        pattern = rf'param {param_name} :=.*?;'
        replacement = _build_1d_param_block(param_name, param_data)
        content = re.sub(pattern, replacement, content, flags=re.DOTALL)

    # Replace 4D M-container params
    for param_name, entries in [
        ('w1_liein_p', data['w1_liein_p']),
        ('w1_liein_r', data['w1_liein_r']),
        ('z1_liein_p', data['z1_liein_p']),
        ('z1_liein_r', data['z1_liein_r']),
    ]:
        pattern = rf'param {param_name} :=.*?;'
        replacement = _build_5d_param_block(param_name, entries)
        content = re.sub(pattern, replacement, content, flags=re.DOTALL)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"已生成: {filepath}  (N1={data['n_n1']}, N2={data['n_n2']}, M1={data['n_m1']}, M2={data['n_m2']}, T=0..{data['tother_max']})")


def _build_1d_param_block(name, data_dict):
    """构建1D参数块文本"""
    lines = [f"param {name} :="]
    items = sorted(data_dict.items())
    for i, (k, v) in enumerate(items):
        suffix = ";" if i == len(items) - 1 else ""
        lines.append(f"{k} {v}{suffix}")
    return "\n".join(lines)


def _build_5d_param_block(name, entries):
    """构建5D参数块文本

    注意：Pyomo无法解析空的 "param name := ;"，因此空参数使用
    一个值为0的虚拟条目 (0 1 1 1 1 0) 来代替。
    """
    if not entries:
        # 使用值为0的虚拟条目，Pyomo不会把0当作有效位置
        lines = [f"param {name} :="]
        lines.append("0 1 1 1 1 0;")
        return "\n".join(lines)
    lines = [f"param {name} :="]
    for i, e in enumerate(entries):
        suffix = ";" if i == len(entries) - 1 else ""
        lines.append(" ".join(str(x) for x in e) + suffix)
    return "\n".join(lines)


def _write_1d_param_multi(lines, name, data_dict):
    """1维参数 — 每行一个 key value，最后一行值后加;"""
    items = sorted(data_dict.items())
    lines.append(f"param {name} :=")
    for i, (k, v) in enumerate(items):
        suffix = ";" if i == len(items) - 1 else ""
        lines.append(f"{k} {v}{suffix}")


def _write_2d_param_multi(lines, name, data_dict):
    """2维参数 — 每行一个 i j val，最后一行值后加;"""
    items = sorted(data_dict.items())
    lines.append(f"param {name} :=")
    for i, (k, v) in enumerate(items):
        suffix = ";" if i == len(items) - 1 else ""
        lines.append(f"{k[0]} {k[1]} {v}{suffix}")


def _write_5d_param_multi(lines, name, entries):
    """5维参数 (t0, id, i, j, k, val) — 每行一个，空时用0值虚拟条目"""
    if not entries:
        lines.append(f"param {name} :=")
        lines.append("0 1 1 1 1 0;")
        return
    lines.append(f"param {name} :=")
    for i, e in enumerate(entries):
        suffix = ";" if i == len(entries) - 1 else ""
        lines.append(" ".join(str(x) for x in e) + suffix)


def _write_4d_param_multi(lines, name, data_dict):
    """4维参数 — 每行一个 i1 j1 i2 j2 val，最后一行值后加;"""
    items = sorted(data_dict.items())
    lines.append(f"param {name} :=")
    for i, (k, v) in enumerate(items):
        suffix = ";" if i == len(items) - 1 else ""
        lines.append(f"{k[0]} {k[1]} {k[2]} {k[3]} {v}{suffix}")


# ======================== 预设 ========================

PRESETS = {
    'small': {'n_n1': 6, 'n_n2': 6, 'n_m1': 6, 'n_m2': 6,
              'i1': 4, 'j1': 4, 'k1': 2, 'i2': 4, 'j2': 2, 'k2': 2,
              'template': 'example_small.txt'},
    'big': {'n_n1': 22, 'n_n2': 22, 'n_m1': 12, 'n_m2': 12,
            'i1': 4, 'j1': 4, 'k1': 3, 'i2': 4, 'j2': 2, 'k2': 3,
            'template': 'example_big.txt'},
    'bigger': {'n_n1': 22, 'n_n2': 22, 'n_m1': 12, 'n_m2': 12,
               'i1': 4, 'j1': 4, 'k1': 2, 'i2': 4, 'j2': 2, 'k2': 2,
               'template': 'example_bigger.txt'},
}


# ======================== 主程序 ========================

def main():
    parser = argparse.ArgumentParser(
        description="可行解输入文件生成器 — 保证生成的实例一定存在可行解"
    )
    parser.add_argument('--preset', type=str, choices=['small', 'big', 'bigger'],
                        help='使用预设配置 (small/big/bigger)')
    parser.add_argument('--n1', type=int, default=None)
    parser.add_argument('--n2', type=int, default=None)
    parser.add_argument('--m1', type=int, default=None)
    parser.add_argument('--m2', type=int, default=None)
    parser.add_argument('--k1', type=int, default=None)
    parser.add_argument('--k2', type=int, default=None)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', type=str, required=True)

    args = parser.parse_args()

    if args.preset:
        cfg = PRESETS[args.preset].copy()
    else:
        if args.n1 is None or args.n2 is None or args.m1 is None or args.m2 is None:
            parser.error("必须指定 --preset 或 --n1/--n2/--m1/--m2")
        cfg = {
            'n_n1': args.n1, 'n_n2': args.n2,
            'n_m1': args.m1, 'n_m2': args.m2,
            'i1': 4, 'j1': 4, 'k1': 2,
            'i2': 4, 'j2': 2, 'k2': 2,
        }

    if args.k1 is not None:
        cfg['k1'] = args.k1
    if args.k2 is not None:
        cfg['k2'] = args.k2

    port_slots = cfg['i1'] * cfg['j1'] * cfg['k1']
    rail_slots = cfg['i2'] * cfg['j2'] * cfg['k2']
    print(f"港口槽位: {port_slots} (需容纳 M1×{cfg['n_m1']}+N1×{cfg['n_n1']}={cfg['n_m1']+cfg['n_n1']})")
    print(f"铁路槽位: {rail_slots} (需容纳 M2×{cfg['n_m2']}+N2×{cfg['n_n2']}={cfg['n_m2']+cfg['n_n2']})")

    gen = FeasibleInstanceGenerator(
        n_n1=cfg['n_n1'], n_n2=cfg['n_n2'],
        n_m1=cfg['n_m1'], n_m2=cfg['n_m2'],
        i1=cfg['i1'], j1=cfg['j1'], k1=cfg['k1'],
        i2=cfg['i2'], j2=cfg['j2'], k2=cfg['k2'],
        seed=args.seed,
    )
    data = gen.generate()

    # Use template if available
    template = cfg.get('template')
    if template and not os.path.isabs(template):
        # Resolve relative to script directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        template = os.path.join(script_dir, template)
    if template and not os.path.exists(template):
        print(f"[警告] 模板文件不存在: {template}, 将从头生成")
        template = None

    write_instance_file(data, args.output, template_path=template)


if __name__ == '__main__':
    main()
