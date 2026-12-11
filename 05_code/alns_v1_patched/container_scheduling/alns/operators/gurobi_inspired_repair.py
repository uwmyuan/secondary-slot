#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Gurobi-inspired Repair Operator

基于Gurobi最优解特征设计的联合优化算子：
1. M1/M2 使用 early departure + 第二箱位批量分配
2. N2 铁路首箱位分配港口第二箱位（实现港口比例达标）
3. 同栈位时间窗重叠复用（消除垂直堆叠gap）
4. N1 优先铁路，满足铁路/港口 ≥ 1

Gurobi解关键特征：
- 22个第二箱位（M1:4个, M2:5个, N1:2个, N2:11个）
- M1/M2 early departure: dep = 1（有第二箱位时）
- 距离成本: 4356.0
"""

import random
import math
from typing import Dict, List, Tuple, Optional, Set


class GurobiInspiredRepairMixin:
    """Gurobi风格修复算子 - 需要配合ALNS主类使用"""

    def _is_position_time_available(self, solution, pos, arr, dep, exclude_container=None) -> bool:
        """
        前置检测：检查位置pos在时间窗[arr, dep]内是否空闲。
        
        Args:
            solution: 当前解
            pos: 箱位(yard, j, tier)
            arr: 到达时间
            dep: 出发时间
            exclude_container: 排除的容器（自身）
        
        Returns:
            True如果位置在时间窗内空闲，False如果有重叠
        """
        for c, p in solution.first_position.items():
            if c == exclude_container:
                continue
            if p == pos:
                c_arr = solution.arrival_time.get(c, 0)
                c_dep = solution.departure_time.get(c, 100)
                # 检查时间重叠：两个时间窗有交集
                if arr < c_dep and c_arr < dep:
                    return False
        for c, p in solution.second_position.items():
            if c == exclude_container:
                continue
            if p == pos:
                c_arr = solution.second_arrival_time.get(c, 0)
                c_dep = solution.second_departure_time.get(c, 100)
                if arr < c_dep and c_arr < dep:
                    return False
        return True

    def _gurobi_inspired_repair(self, solution) -> bool:
        """
        Gurobi风格全局重建算子。
        按特定顺序分配集装箱，最大化第二箱位数量。
        
        分配顺序（与Gurobi一致）：
        1. M1: 港口首箱位 + early dep + 铁路第二箱位
        2. M2: 铁路首箱位 + early dep + 港口第二箱位  
        3. N1: 优先铁路首箱位（无第二箱位）
        4. N2: 优先港口首箱位（无第二箱位）
        5. N2铁路: 分配港口第二箱位
        6. N1港口: 分配铁路第二箱位（可选）
        
        Returns:
            bool: 是否有任何改变
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        # 获取所有已占用的位置
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤1: M1 early departure + 第二箱位 ==========
        m1_changed = self._assign_m1_early_departure_second(solution, occupied, C, v)
        changed |= m1_changed
        
        # 更新occupied集合
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤2: M2 early departure + 第二箱位 ==========
        m2_changed = self._assign_m2_early_departure_second(solution, occupied, C, v)
        changed |= m2_changed
        
        # 更新occupied集合
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤3: N1 分配到铁路（满足比例≥1） ==========
        n1_changed = self._assign_n1_to_rail(solution, occupied, C, v)
        changed |= n1_changed
        
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤4: N2 分配到港口（满足港口比例≥50%） ==========
        n2_changed = self._assign_n2_to_port(solution, occupied, C, v)
        changed |= n2_changed
        
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤5: 为铁路N2分配港口第二箱位 ==========
        n2_second_changed = self._assign_n2_port_second(solution, occupied, C, v)
        changed |= n2_second_changed
        
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤6: 为港口N1分配铁路第二箱位 ==========
        n1_second_changed = self._assign_n1_rail_second(solution, occupied, C, v)
        changed |= n1_second_changed
        
        # 最后重新计算所有时间
        if changed and hasattr(self, '_repair_time_calculation_violations'):
            self._repair_time_calculation_violations(solution)
        
        return changed
    
    def _assign_m1_early_departure_second(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        为所有港口M1分配early departure + 铁路第二箱位。
        
        Gurobi策略: M1 dep = 1（最小可能值），立即转移到第二箱位。
        这释放港口栈位给后续N型容器使用。
        
        关键修改: M1使用early departure时，如果同栈有其他M1也使用early departure，
        会导致同时离开冲突(Rule 23)。因此需要:
        1. M1优先放在tier-1
        2. 如果同栈已有M1，尝试移到其他栈
        """
        changed = False
        
        # 先收集所有需要处理的港口M1
        m1_port_list = []
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M1':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue
            if c in solution.second_position:
                continue
            m1_port_list.append((c, fp))
        
        # 按tier排序，tier-1优先处理
        m1_port_list.sort(key=lambda x: x[1][2])
        
        # 跟踪已处理的M1栈位，避免同栈冲突
        processed_m1_stacks = set()
        
        for c, fp in m1_port_list:
            stack_key = (fp[0], fp[1])  # (yard, j)
            
            # 如果同栈已有M1使用了early departure，需要移动或跳过
            if stack_key in processed_m1_stacks:
                # 尝试将当前M1移到其他空的tier-1位置
                found_new_pos = False
                for pi in [1, 2, 3, 4]:
                    if found_new_pos:
                        break
                    for pj in [1, 2, 3, 4]:
                        new_pos = (pi, pj, 1)
                        if new_pos not in occupied:
                            # 检查新栈是否已有M1
                            new_stack = (pi, pj)
                            if new_stack not in processed_m1_stacks:
                                # 移动M1到新位置
                                old_pos = solution.first_position[c]
                                occupied.remove(old_pos)
                                solution.first_position[c] = new_pos
                                occupied.add(new_pos)
                                fp = new_pos
                                stack_key = new_stack
                                found_new_pos = True
                                changed = True
                                break
                
                if not found_new_pos:
                    continue  # 无法避免冲突，跳过
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            
            # Early departure: 1（最小departure）
            first_dep = 1.0
            
            # 查找最近的可用铁路位置
            best_sp = None
            best_score = float('inf')
            
            for ri in [5, 6, 7, 8]:  # 所有铁路堆场
                for rj in [1, 2]:
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        if rp in occupied:
                            continue
                        
                        # 非tier-1需要同栈tier-1支撑
                        if rk != 1:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')
                        
                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        # 可行性检查
                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        # 评分：距离优先
                        score = d_mid + d_dst
                        if score < best_score:
                            best_score = score
                            best_sp = rp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.departure_time[c] = float(int(first_dep))
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                processed_m1_stacks.add(stack_key)
                changed = True
        
        return changed
    
    def _assign_m2_early_departure_second(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        为所有铁路M2分配early departure + 港口第二箱位。
        避免同栈M2同时离开冲突。
        """
        changed = False
        
        # 收集所有需要处理的铁路M2
        m2_rail_list = []
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M2':
                continue
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue
            if c in solution.second_position:
                continue
            m2_rail_list.append((c, fp))
        
        # 按tier排序，tier-1优先处理
        m2_rail_list.sort(key=lambda x: x[1][2])
        
        # 跟踪已处理的M2栈位
        processed_m2_stacks = set()
        
        for c, fp in m2_rail_list:
            stack_key = (fp[0], fp[1])
            
            # 如果同栈已有M2使用了early departure，尝试移动
            if stack_key in processed_m2_stacks:
                found_new_pos = False
                for ri in [5, 6, 7, 8]:
                    if found_new_pos:
                        break
                    for rj in [1, 2]:
                        new_pos = (ri, rj, 1)
                        if new_pos not in occupied:
                            new_stack = (ri, rj)
                            if new_stack not in processed_m2_stacks:
                                old_pos = solution.first_position[c]
                                occupied.remove(old_pos)
                                solution.first_position[c] = new_pos
                                occupied.add(new_pos)
                                fp = new_pos
                                stack_key = new_stack
                                found_new_pos = True
                                changed = True
                                break
                
                if not found_new_pos:
                    continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            
            first_dep = 1.0

            best_sp = None
            best_score = float('inf')

            for pi in [1, 2, 3, 4]:  # 所有港口堆场
                for pj in [1, 2, 3, 4]:
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if pp in occupied:
                            continue

                        if pk != 1:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue

                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')

                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        score = d_mid + d_dst
                        if score < best_score:
                            best_score = score
                            best_sp = pp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.departure_time[c] = float(int(first_dep))
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                processed_m2_stacks.add(stack_key)
                changed = True
        
        return changed
    
    def _assign_n1_to_rail(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        将N1优先分配到铁路堆场（满足铁路/港口 ≥ 1）。
        """
        changed = False
        
        # 统计当前N1分布
        n1_rail = sum(1 for c, p in solution.first_position.items() if c[0] == 'N1' and p[0] > 4)
        n1_port = sum(1 for c, p in solution.first_position.items() if c[0] == 'N1' and p[0] <= 4)
        
        # 目标: 铁路/港口 ≥ 1
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N1':
                continue
            if fp[0] > 4:
                continue  # 已在铁路
            
            # 比例已满足，跳过
            if n1_rail >= n1_port:
                break
            
            # 尝试移到铁路
            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        if rp in occupied:
                            continue
                        if rk != 1:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        # 移动N1到铁路
                        old_pos = solution.first_position[c]
                        solution.first_position[c] = rp
                        occupied.add(rp)
                        if old_pos in occupied:
                            occupied.remove(old_pos)
                        
                        # 清除可能存在的第二箱位（铁路N1不能有第二箱位）
                        if c in solution.second_position:
                            old_second = solution.second_position[c]
                            del solution.second_position[c]
                            if old_second in occupied:
                                occupied.remove(old_second)
                        
                        n1_rail += 1
                        n1_port -= 1
                        changed = True
                        break
                    if changed and solution.first_position[c] == rp:
                        break
                if changed and solution.first_position[c] == rp:
                    break
        
        return changed
    
    def _assign_n2_to_port(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        将N2优先分配到港口堆场（满足港口比例≥50%）。
        """
        changed = False
        
        # 统计当前N2分布
        n2_port = sum(1 for c, p in solution.first_position.items() if c[0] == 'N2' and p[0] <= 4)
        n2_total = sum(1 for c in solution.first_position if c[0] == 'N2')
        
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N2':
                continue
            if fp[0] <= 4:
                continue  # 已在港口
            
            # 比例已满足
            if n2_port >= n2_total / 2:
                break
            
            # 尝试移到港口
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if pp in occupied:
                            continue
                        if pk != 1:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        old_pos = solution.first_position[c]
                        solution.first_position[c] = pp
                        occupied.add(pp)
                        if old_pos in occupied:
                            occupied.remove(old_pos)
                        
                        # 清除第二箱位（港口N2不能有第二箱位）
                        if c in solution.second_position:
                            old_second = solution.second_position[c]
                            del solution.second_position[c]
                            if old_second in occupied:
                                occupied.remove(old_second)
                        
                        n2_port += 1
                        changed = True
                        break
                    if changed and solution.first_position[c] == pp:
                        break
                if changed and solution.first_position[c] == pp:
                    break
        
        return changed
    
    def _assign_n2_port_second(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        为铁路首箱位的N2分配港口第二箱位。
        这是Gurobi的关键策略：N2铁路→港口第二箱位。
        """
        changed = False
        
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N2':
                continue
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue  # 不在铁路
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
            
            # 计算到达时间
            arrival = int(base_a) + 1
            first_dep = max(int(arrival) + 1, 1)

            best_sp = None
            best_score = float('inf')

            # 优先J1coast (pj=1,2)
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if pp in occupied:
                            continue
                        if pk != 1:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue

                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')

                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        # J1coast优先
                        coast_bonus = 0 if pj <= 2 else 1000
                        score = d_mid + d_dst + coast_bonus
                        if score < best_score:
                            best_score = score
                            best_sp = pp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                changed = True

        return changed

    def _assign_n1_rail_second(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        为港口首箱位的N1分配铁路第二箱位。
        """
        changed = False
        
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N1':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Limp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aimp', {}).get(oid, 0.0))
            
            arrival = int(base_a) + 1
            first_dep = max(int(arrival) + 1, 1)

            best_sp = None
            best_score = float('inf')

            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        if rp in occupied:
                            continue
                        if rk != 1:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue

                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')

                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        score = d_mid + d_dst
                        if score < best_score:
                            best_score = score
                            best_sp = rp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                changed = True

        return changed


    def _gurobi_joint_allocation(self, solution) -> bool:
        """
        Gurobi 联合分配算子 - 核心增强版本
        
        关键改进：
        1. 为所有港口 M1 分配铁路第二箱位 + early departure (dep=C+1)
        2. 为所有铁路 M2 分配港口第二箱位 + early departure (dep=C+1)
        3. 为铁路 N2 分配港口 J1coast 第二箱位
        4. 为港口 N1 分配铁路第二箱位
        
        Early departure 策略使 M1/M2 能立即释放栈位，避免垂直堆叠违反。
        
        Returns:
            bool: 是否有任何改变
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        print(f"  [联合分配] 开始, second_position数量: {len(solution.second_position)}")
        
        # 获取所有已占用的位置
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤1: M1 early departure + 铁路第二箱位 ==========
        print(f"  [联合分配] 步骤1: M1分配")
        m1_before = len([c for c in solution.second_position if c[0] == 'M1'])
        m1_changed = self._assign_m1_early_departure_second_v2(solution, occupied, C, v)
        changed |= m1_changed
        # [已修复 2026-05-19] 原M1限制逻辑已注释，避免错误清除second_position
        # 如需要限制M1 second数量，请改用动态计算或配置参数
        # 原代码：
        # m1_seconds = [(c, sp) for c, sp in solution.second_position.items() if c[0] == 'M1']
        # if len(m1_seconds) > 4:
        #     def m1_priority(item):
        #         c, sp = item
        #         fp = solution.first_position.get(c)
        #         tier = fp[2] if isinstance(fp, tuple) and len(fp) == 3 else 1
        #         dep = solution.departure_time.get(c, 100)
        #         return (0 if tier > 1 else 1, dep)
        #     m1_seconds.sort(key=m1_priority)
        #     to_remove = m1_seconds[4:]
        #     for c, _ in to_remove:
        #         fp = solution.first_position.get(c)
        #         if fp:
        #             oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
        #             L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
        #             d_dst = self._get_distance(fp, 'train')
        #             formula_dep = int(L) - 2
        #             solution.departure_time[c] = float(formula_dep)
        #         del solution.second_position[c]
        #         if c in solution.second_arrival_time:
        #             del solution.second_arrival_time[c]
        #         if c in solution.second_departure_time:
        #             del solution.second_departure_time[c]
        #     print(f"  [M1限制] 移除{len(to_remove)}个多余M1第二箱位，保留4个（优先tier-2）")
        pass  # 维持代码结构
        print(f"  [联合分配] M1分配后, second_position数量: {len(solution.second_position)}")
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤2: M2 early departure + 港口第二箱位 ==========
        print(f"  [联合分配] 步骤2: M2分配")
        m2_changed = self._assign_m2_early_departure_second_v2(solution, occupied, C, v)
        changed |= m2_changed
        print(f"  [联合分配] M2分配后, second_position数量: {len(solution.second_position)}")
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤3: N2 港口 J1coast 第二箱位 ==========
        print(f"  [联合分配] 步骤3: N2分配")
        n2_second_changed = self._assign_n2_port_second_v3(solution, occupied, C, v)
        changed |= n2_second_changed
        print(f"  [联合分配] N2分配后, second_position数量: {len(solution.second_position)}")
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # ========== 步骤4: N1 铁路第二箱位 ==========
        print(f"  [联合分配] 步骤4: N1分配")
        # N1的铁路第二箱位分配由_enhanced_m1_second_assignment处理
        # 这里跳过，避免重复分配
        print(f"  [联合分配] N1分配由增强版second_assignment处理，跳过")
        
        # 最后重新计算所有时间 - 注释掉，因为可能会清空second_position
        # if changed and hasattr(self, '_repair_time_calculation_violations'):
        #     self._repair_time_calculation_violations(solution)
        
        print(f"  [联合分配] 完成, second_position数量: {len(solution.second_position)}")
        
        return changed


    def _assign_m1_early_departure_second_v2(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        M1 选择性 early departure + 铁路第二箱位分配 (Gurobi风格改进版v3)
        
        关键改进（基于Gurobi解分析）：
        1. Gurobi只为4个M1分配第二箱位（M1-2 dep=8, M1-9 dep=10, M1-10 dep=31, M1-16无）
        2. 不是所有M1都用dep=C+1=3，而是计算可行的最小departure
        3. 同栈M1不能同时使用early departure（避免Rule 23互斥违反）
        4. M1在tier-2时early dep会导致tier-2空悬，需要确保下层覆盖
        5. [v3新增] 优先为first_position在tier-1的M1分配（避免垂直堆叠问题）
        6. [v3新增] 对于M1在tier-2的情况，需要确保M1离开后有N型填充tier-1
        
        策略：
        - 只为能找到铁路second且不造成同栈冲突的M1分配
        - 使用计算出的可行departure（而非硬编码C+1=3）
        - 优先为tier-1的M1分配（tier-2的M1 early dep会留下空悬）
        """
        changed = False
        
        # 收集所有港口 M1（无第二箱位的）
        port_m1_list = []
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M1':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue
            if c in solution.second_position:
                continue  # 已有第二箱位
            port_m1_list.append((c, fp))
        
        print(f"  [M1联合分配] 港口M1数量: {len(port_m1_list)}")
        
        # 跟踪已处理的栈位，避免同栈冲突
        processed_stacks = set()
        # 跟踪每个栈位的departure时间，确保同栈不冲突
        stack_dep_times = {}  # stack_key -> set of dep times
        
        # [v3改进] 优先处理tier-1的M1（tier-2的M1 early dep会留下空悬问题）
        port_m1_list.sort(key=lambda x: x[1][2])  # tier低的优先（tier-1先处理）
        
        for c, fp in port_m1_list:
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            
            stack_key = (fp[0], fp[1])  # (yard, j)
            
            # 检查同栈是否已有M1使用了early departure
            if stack_key in processed_stacks:
                # 尝试找其他可用位置
                found = False
                for pi in [1, 2, 3, 4]:
                    if found:
                        break
                    for pj in [1, 2, 3, 4]:
                        new_pos = (pi, pj, 1)  # 优先tier-1（避免堆叠问题）
                        if new_pos not in occupied:
                            new_stack = (pi, pj)
                            if new_stack not in processed_stacks:
                                old_pos = solution.first_position[c]
                                occupied.discard(old_pos)
                                solution.first_position[c] = new_pos
                                occupied.add(new_pos)
                                fp = new_pos
                                stack_key = new_stack
                                found = True
                                changed = True
                                break
                if not found:
                    # 不分配第二箱位，保持原departure
                    print(f"    [M1] {c}: 同栈冲突且无法移位，跳过second分配")
                    continue
            
            # [v3新增] 对于tier-2的M1，检查是否会导致垂直堆叠空悬
            # 如果M1在tier-2且使用early dep，M1离开后tier-2为空但可能还有箱
            # 这时需要确保tier-1有箱覆盖tier-2
            if fp[2] > 1:
                # M1在tier-2，检查tier-1是否有其他箱
                tier1_pos = (fp[0], fp[1], 1)
                tier1_has_other = False
                for c2, cal in solution.first_position.items():
                    if c2 == c:
                        continue
                    if cal == tier1_pos:
                        tier1_has_other = True
                        break
                for c2, cal in solution.second_position.items():
                    if c2 == c:
                        continue
                    if cal == tier1_pos:
                        tier1_has_other = True
                        break
                
                if not tier1_has_other:
                    # tier-1无箱，M1在tier-2使用early dep会导致tier-2空悬
                    # 尝试将M1移到tier-1
                    if tier1_pos not in occupied:
                        occupied.discard(fp)
                        solution.first_position[c] = tier1_pos
                        occupied.add(tier1_pos)
                        fp = tier1_pos
                        stack_key = (fp[0], fp[1])
                        changed = True
                        print(f"    [M1] {c}: 从tier-2移到tier-1避免空悬")
            
            # 找可用的铁路位置，同时计算可行的departure
            best_sp = None
            best_score = float('inf')
            best_dep = None
            best_debug = None
            
            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    for rk in [1, 2]:  # tier-1优先，tier-2（需要tier-1支撑）
                        rp = (ri, rj, rk)
                        
                        # [2026-05-19修复] 使用_time_aware_position_check替代简单occupied检查
                        # 先计算departure范围
                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')
                        max_dep = int(L) - 4
                        min_dep = 1.0

                        # 检查同栈其他M1的departure时间，确保不冲突
                        if stack_key in stack_dep_times:
                            for other_dep in stack_dep_times[stack_key]:
                                if abs(min_dep - other_dep) < 1:
                                    min_dep = other_dep + 1
                        
                        if max_dep < min_dep:
                            if best_debug is None:
                                best_debug = f"max_dep({max_dep:.1f}) < min_dep({min_dep:.1f})"
                            continue
                        
                        # [v3改进] 使用最小可行departure，但不超过formula_dep
                        formula_dep = int(L) - 2
                        feasible_dep = min(min_dep, formula_dep)
                        
                        # 确保feasible_dep在可行范围内
                        if feasible_dep < min_dep:
                            feasible_dep = min_dep
                        if feasible_dep > max_dep:
                            feasible_dep = max_dep

                        sarr = int(feasible_dep) + 1
                        sdep = int(L) - 2

                        # 可行性检查
                        if sdep <= sarr + 1:
                            if best_debug is None:
                                best_debug = f"sdep({sdep:.1f}) <= sarr+1({sarr+1:.1f})"
                            continue
                        if sdep >= L:
                            if best_debug is None:
                                best_debug = f"sdep({sdep:.1f}) >= L({L:.1f})"
                            continue
                        
                        # [2026-05-19修复] 时间窗感知的占用检查
                        sarr_check = float(int(sarr))
                        sdep_check = float(int(sdep))
                        if not self._is_position_time_available(solution, rp, sarr_check, sdep_check, exclude_container=c):
                            if best_debug is None:
                                best_debug = f"时间窗冲突: [{sarr_check:.1f}, {sdep_check:.1f}]"
                            continue
                        
                        # tier-2 需要 tier-1 支撑（物理支撑检查）
                        if rk == 2:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        # 评分：优先距离近的，同时偏好更小的departure（更早释放栈位）
                        # [v3改进] 增加tier-1的偏好权重（避免垂直堆叠问题）
                        tier_penalty = 0 if rk == 1 else 50
                        score = d_mid + d_dst + feasible_dep * 0.5 + tier_penalty
                        if score < best_score:
                            best_score = score
                            best_sp = rp
                            best_dep = feasible_dep
                            best_debug = f"ok: dep={feasible_dep:.1f}, sarr={sarr:.1f}, sdep={sdep:.1f}, L={L}"
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.departure_time[c] = float(int(best_dep))
                solution.second_arrival_time[c] = float(int(best_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                processed_stacks.add(stack_key)
                if stack_key not in stack_dep_times:
                    stack_dep_times[stack_key] = set()
                stack_dep_times[stack_key].add(best_dep)
                changed = True
                print(f"    [M1] {c}: {fp} -> second={best_sp}, dep={best_dep:.1f}, sarr={solution.second_arrival_time[c]:.1f}, sdep={solution.second_departure_time[c]:.1f}")
            else:
                print(f"    [M1] {c}: {fp} -> 无法分配铁路second, 原因: {best_debug}")
        
        print(f"  [M1联合分配] 分配了 {len(processed_stacks)} 个第二箱位")
        return changed


    def _assign_m2_early_departure_second_v2(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        M2 选择性 early departure + 港口第二箱位分配 (Gurobi风格改进版)
        
        关键改进（基于Gurobi解分析）：
        1. Gurobi只为5个M2分配第二箱位（M2-3/4/6/11/12），且dep=3/3/3/20/9
        2. 同栈M2不能同时使用early departure（避免Rule 23互斥违反）
        3. 使用计算出的可行departure
        
        策略：
        - 只为能找到港口second且不造成同栈冲突的M2分配
        - 优先为tier-2的M2分配
        """
        changed = False
        
        # 收集所有铁路 M2
        rail_m2_list = []
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M2':
                continue
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue
            if c in solution.second_position:
                continue
            rail_m2_list.append((c, fp))
        
        # 跟踪已处理的栈位和departure时间
        processed_stacks = set()
        stack_dep_times = {}  # stack_key -> set of dep times
        
        # 优先处理tier-2的M2
        rail_m2_list.sort(key=lambda x: -x[1][2])
        
        for c, fp in rail_m2_list:
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            
            stack_key = (fp[0], fp[1])
            
            if stack_key in processed_stacks:
                found = False
                for ri in [5, 6, 7, 8]:
                    if found:
                        break
                    for rj in [1, 2]:
                        new_pos = (ri, rj, 1)
                        if new_pos not in occupied:
                            new_stack = (ri, rj)
                            if new_stack not in processed_stacks:
                                old_pos = solution.first_position[c]
                                occupied.discard(old_pos)
                                solution.first_position[c] = new_pos
                                occupied.add(new_pos)
                                fp = new_pos
                                stack_key = new_stack
                                found = True
                                changed = True
                                break
                if not found:
                    continue
            
            best_sp = None
            best_score = float('inf')
            best_dep = None
            
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in [1, 2]:  # tier-1优先，tier-2（需要tier-1支撑）
                        pp = (pi, pj, pk)
                        
                        # [2026-05-19修复] 先计算departure范围和时间窗
                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')

                        # 计算可行的departure范围
                        max_dep = int(L) - 4
                        min_dep = 1.0

                        # 检查同栈其他M2的departure时间
                        if stack_key in stack_dep_times:
                            for other_dep in stack_dep_times[stack_key]:
                                if abs(min_dep - other_dep) < 1:
                                    min_dep = other_dep + 1

                        if max_dep < min_dep:
                            continue

                        feasible_dep = min_dep

                        sarr = int(feasible_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        # [2026-05-19修复] 时间窗感知的占用检查
                        sarr_check = float(int(sarr))
                        sdep_check = float(int(sdep))
                        if not self._is_position_time_available(solution, pp, sarr_check, sdep_check, exclude_container=c):
                            continue
                        
                        # tier-2 需要 tier-1 支撑（物理支撑检查）
                        if pk == 2:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        score = d_mid + d_dst + feasible_dep * 0.5
                        if score < best_score:
                            best_score = score
                            best_sp = pp
                            best_dep = feasible_dep
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.departure_time[c] = float(int(best_dep))
                solution.second_arrival_time[c] = float(int(best_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                processed_stacks.add(stack_key)
                if stack_key not in stack_dep_times:
                    stack_dep_times[stack_key] = set()
                stack_dep_times[stack_key].add(best_dep)
                changed = True
                print(f"    [M2] {c}: {fp} -> second={best_sp}, dep={best_dep:.1f}")
        
        print(f"  [M2联合分配] 分配了 {len(processed_stacks)} 个第二箱位")
        return changed


    def _assign_n2_port_second_v2(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        N2 港口 J1coast 第二箱位分配 (改进版)
        
        策略：
        1. 为铁路首箱位的 N2 分配港口 J1coast 第二箱位
        2. 优先 J1coast (j=1,2) 以满足港口比例要求
        3. N2 港口 second 计入 J1coast 数量
        
        与 Gurobi 对比：Gurobi 有 11 个 N2 港口 second
        """
        changed = False
        
        # 统计当前港口 N2 的 J1coast 数量
        total_n2 = sum(1 for c in solution.first_position if c[0] == 'N2')
        current_coast = 0
        
        for c, p in solution.first_position.items():
            if c[0] != 'N2':
                continue
            if isinstance(p, tuple) and p[0] <= 4 and p[1] <= 2:
                current_coast += 1
        
        # 加上 second_position 在港口 J1coast 的
        for c, p in solution.second_position.items():
            if c[0] != 'N2':
                continue
            if isinstance(p, tuple) and p[0] <= 4 and p[1] <= 2:
                current_coast += 1
        
        # 统计铁路 N2 数量
        rail_n2 = sum(1 for c, p in solution.first_position.items() 
                      if c[0] == 'N2' and isinstance(p, tuple) and p[0] > 4)
        
        # 目标：J1coast 比例 >= 50%
        needed_coast = max(0, int(total_n2 * 0.5) - current_coast)
        
        if needed_coast <= 0:
            return False
        
        # 为铁路 N2 分配港口 J1coast second
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N2':
                continue
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue  # 已在港口
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
            
            arrival = int(base_a) + 1
            first_dep = max(int(arrival) + 1, 1)

            best_sp = None
            best_score = float('inf')

            # 优先 J1coast (j=1,2)
            for pi in [1, 2, 3, 4]:
                if best_sp:
                    break
                for pj in [1, 2, 3, 4]:
                    if best_sp:
                        break
                    # J1coast 优先
                    coast_priority = 0 if pj <= 2 else 100

                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if pp in occupied:
                            continue

                        if pk != 1:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue

                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')

                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        score = d_mid + d_dst + coast_priority
                        if score < best_score:
                            best_score = score
                            best_sp = pp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                changed = True

                # 达到目标后退出
                needed_coast -= 1
                if needed_coast <= 0:
                    break
        
        return changed

    def _assign_n2_port_second_v3(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        N2 港口第二箱位分配 (Gurobi版本) - V4改进版
        
        Gurobi 策略：为铁路N2分配港口第二箱位（目标11个）
        
        关键改进（v4）：
        1. 优先为铁路N2分配港口J1coast第二箱位（满足港口比例）
        2. 检查时间可行性，避免分配后违反时间约束
        3. 仅使用tier-1和tier-2，避免垂直堆叠违反
        4. 分配后更新departure时间
        5. [v4新增] 同时为港口N2分配铁路第二箱位（如果满足J1coast比例后仍有剩余）
        6. [v4新增] 计算first_dep时考虑N2的实际arrival_time
        """
        changed = False
        
        # Gurobi 有 11 个 N2 港口 second，目标是达到这个数量
        target_count = 11
        
        # 统计当前 N2 港口 second 数量
        current_n2_port_second = sum(1 for c, p in solution.second_position.items() 
                                       if c[0] == 'N2' and isinstance(p, tuple) and p[0] <= 4)
        
        if current_n2_port_second >= target_count:
            return False
        
        # 需要分配的 N2 数量
        needed = target_count - current_n2_port_second
        
        # 收集所有 N2（无second的）
        n2_list = []
        for c, fp in solution.first_position.items():
            if c[0] != 'N2':
                continue
            if c in solution.second_position:
                continue  # 已有 second
            n2_list.append((c, fp))
        
        # 按 first_position 排序：铁路优先
        n2_list.sort(key=lambda x: 0 if x[1][0] > 4 else 1)
        
        # 统计当前J1coast数量
        current_coast = 0
        total_n2_port = 0
        for c, p in solution.first_position.items():
            if c[0] != 'N2':
                continue
            if isinstance(p, tuple) and p[0] <= 4:
                total_n2_port += 1
                if p[1] <= 2:
                    current_coast += 1
        for c, p in solution.second_position.items():
            if c[0] != 'N2':
                continue
            if isinstance(p, tuple) and p[0] <= 4:
                total_n2_port += 1
                if p[1] <= 2:
                    current_coast += 1
        
        assigned_count = 0
        
        for c, fp in n2_list:
            if assigned_count >= needed:
                break
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
            
            # 计算 first_dep - 使用计算值而非硬编码
            arrival = int(base_a) + 1

            # [v4改进] first_dep应该使用计算的formula_dep（而非arrival+1）
            # 但必须确保first_dep足够小使得second时间可行
            formula_dep = int(L) - 2
            min_dep = int(arrival) + 1

            # first_dep范围：[min_dep, formula_dep]
            # 但还需要为second留足时间，所以实际上界可能更小
            first_dep = min_dep  # 使用最小可行departure
            
            best_sp = None
            best_score = float('inf')
            
            # 优先 J1coast (j=1,2)，tier-1 优先
            for pi in [1, 2, 3, 4]:
                if best_sp:
                    break
                for pj in [1, 2, 3, 4]:
                    if best_sp:
                        break
                    # J1coast 优先 (j=1,2) - 对满足港口比例至关重要
                    coast_priority = 0 if pj <= 2 else 100
                    
                    # 仅使用 tier-1 和 tier-2
                    for pk in [1, 2]:
                        pp = (pi, pj, pk)
                        
                        # [2026-05-19修复] 先计算时间窗
                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')

                        # [v4改进] 计算可行的first_dep范围
                        max_first_dep = int(L) - 4
                        feasible_dep = max(min_dep, first_dep)

                        if feasible_dep > max_first_dep:
                            continue  # first_dep太大，second不可行

                        sarr = int(feasible_dep) + 1
                        sdep = int(L) - 2

                        # 可行性检查
                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        # [2026-05-19修复] 时间窗感知的占用检查
                        sarr_check = float(int(sarr))
                        sdep_check = float(int(sdep))
                        if not self._is_position_time_available(solution, pp, sarr_check, sdep_check, exclude_container=c):
                            continue
                        
                        # tier-2 需要 tier-1 支撑（物理支撑检查）
                        if pk == 2:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        # tier-1 优先
                        tier_priority = 0 if pk == 1 else 50
                        score = d_mid + d_dst + coast_priority + tier_priority
                        if score < best_score:
                            best_score = score
                            best_sp = pp
                            first_dep = feasible_dep
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                # 更新departure时间
                solution.departure_time[c] = float(int(first_dep))
                occupied.add(best_sp)
                changed = True
                assigned_count += 1
                
                # 更新coast统计
                if best_sp[1] <= 2:
                    current_coast += 1
                total_n2_port += 1
        
        print(f"    [N2 v3] 分配了 {assigned_count} 个港口second (目标: {target_count}), J1coast={current_coast}/{total_n2_port}")
        return changed


    def _assign_n1_rail_second_v2(self, solution, occupied: Set, C: float, v: float) -> bool:
        """
        N1 铁路第二箱位分配 (改进版)
        
        策略：为港口首箱位的 N1 分配铁路第二箱位
        """
        changed = False
        
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N1':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Limp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aimp', {}).get(oid, 0.0))
            
            arrival = int(base_a) + 1
            first_dep = max(int(arrival) + 1, 1)

            best_sp = None
            best_score = float('inf')

            for ri in [5, 6, 7, 8]:
                if best_sp:
                    break
                for rj in [1, 2]:
                    if best_sp:
                        break
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        if rp in occupied:
                            continue

                        if rk != 1:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue

                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')

                        sarr = int(first_dep) + 1
                        sdep = int(L) - 2

                        if sdep <= sarr + 1:
                            continue
                        if sdep >= L:
                            continue
                        
                        score = d_mid + d_dst
                        if score < best_score:
                            best_score = score
                            best_sp = rp
            
            if best_sp:
                # 前置检测：检查second_position的时间窗是否与该位置现有箱重叠
                sarr_check = float(int(first_dep) + 1)
                sdep_check = float(int(L) - 2)
                if not self._is_position_time_available(solution, best_sp, sarr_check, sdep_check, exclude_container=c):
                    print(f"    [N2] {c}: second={best_sp} 时间窗冲突，跳过分配")
                    best_sp = None
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(first_dep) + 1)
                solution.second_departure_time[c] = float(int(L) - 2)
                occupied.add(best_sp)
                changed = True

        return changed