"""
堆叠修复MixIn

包含方法：
- _fix_stacking_time_extension_v10() - 堆叠时间延伸修复
- _fix_stacking_by_swap_v10() - 交换修复堆叠
- _extend_tier1_coverage_for_rule24() - 延伸tier-1覆盖
- _fill_vacated_tier1_positions() - 填充空tier-1位置
"""
from typing import Any, Dict, List, Tuple, Optional


class StackingRepairMixin:
    """堆叠修复MixIn"""
    
    def _extend_tier1_coverage_for_rule24(self, solution: Any, disable: bool = True) -> bool:
        """【已禁用】延长 tier-1 的 departure 时间以覆盖同栈 tier-2 的集装箱
        
        警告：此方法直接修改 arrival_time/departure_time，严重违反严格时间公式约束。
        时间必须由公式计算得出，不可随意修改。此方法已禁用，仅保留接口兼容性。
        """
        if disable:
            return False
        # 原实现已禁用
        return False
    
    def _fix_stacking_time_extension_v10(self, solution: Any) -> bool:
        """v10思路4: Stack Time-Extend算子 - 专门针对下层容器离开太早的违反
        
        对每个违反Rule 24的栈：
        1. 检查下层容器的formula_dep是否允许延伸departure时间来覆盖上层
        2. 若可延伸 -> 延伸下层departure
        3. 若不可延伸 -> 尝试将上层容器移到其他位置
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 按栈位分组
        stacks = {}
        for c, p in solution.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        for c, p in solution.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
        
        for stack_key, tiers in stacks.items():
            for tier in sorted(tiers.keys()):
                if tier + 1 not in tiers:
                    continue
                
                lower_items = tiers[tier]
                upper_items = tiers[tier + 1]
                
                for upper_c, upper_ptype, upper_pos in upper_items:
                    # 获取上层时间
                    if upper_ptype == 'first':
                        upper_arr = solution.arrival_time.get(upper_c, 0)
                        upper_dep = solution.departure_time.get(upper_c, 100)
                    else:
                        upper_arr = solution.second_arrival_time.get(upper_c, 0)
                        upper_dep = solution.second_departure_time.get(upper_c, 100)
                    
                    for lower_c, lower_ptype, lower_pos in lower_items:
                        # 获取下层时间
                        if lower_ptype == 'first':
                            lower_arr = solution.arrival_time.get(lower_c, 0)
                            lower_dep = solution.departure_time.get(lower_c, 100)
                        else:
                            lower_arr = solution.second_arrival_time.get(lower_c, 0)
                            lower_dep = solution.second_departure_time.get(lower_c, 100)
                        
                        # 检查是否违反Rule 24: 上层departure时间 > 下层departure时间
                        if lower_dep >= upper_dep - 0.01:
                            continue  # 已覆盖
                        
                        # 违规！尝试延伸下层departure
                        ctype = lower_c[0]
                        oid = solution.container_type_map.get(lower_c, {}).get('original_id', lower_c[1])
                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                        
                        # 计算formula_dep（允许的最大departure）
                        if ctype in ('M1', 'M2'):
                            dst = 'train' if ctype == 'M1' else 'ship'
                            d_dst = self._get_distance(lower_pos, dst)
                            formula_dep = int(L) - 2
                        else:
                            dst = 'train' if ctype == 'N1' else 'ship'
                            d_dst = self._get_distance(lower_pos, dst)
                            formula_dep = int(L) - 2
                        
                        # 需要的departure：至少覆盖上层的departure
                        needed_dep = upper_dep + 1.0
                        
                        if needed_dep <= formula_dep - 0.5 and needed_dep < L:
                            # 可以延伸！
                            if lower_ptype == 'first':
                                solution.departure_time[lower_c] = float(int(needed_dep))
                            else:
                                solution.second_departure_time[lower_c] = float(int(needed_dep))
                            changed = True
                        else:
                            # 无法延伸下层departure
                            # 方案B: 如果上层是M型且没有second_position，尝试分配第二箱位
                            if upper_c[0] in ('M1', 'M2') and upper_ptype == 'first' and upper_c not in solution.second_position:
                                if hasattr(self, '_assign_second_position_for_m_container'):
                                    assigned_sp = self._assign_second_position_for_m_container(solution, upper_c, upper_pos, C, v)
                                    if assigned_sp:
                                        changed = True
        
        return changed
    
    def _fix_stacking_by_swap_v10(self, solution: Any) -> bool:
        """v10思路5: Stack-Rotate算子 - 交换不同栈之间的容器
        针对"下层容器departure无法延伸"的情况，尝试将上层容器移到其他可行栈
        """
        changed = False
        
        # 获取所有集装箱的位置和时间
        def get_container_info(c, pos):
            """获取容器在某个位置的时间范围"""
            if pos in solution.first_position.values():
                if solution.first_position.get(c) == pos:
                    return (solution.arrival_time.get(c, 0), solution.departure_time.get(c, 100))
            if pos in solution.second_position.values():
                if solution.second_position.get(c) == pos:
                    return (solution.second_arrival_time.get(c, 0), solution.second_departure_time.get(c, 100))
            return None
        
        # 构建栈状态
        stacks = {}
        for c, p in solution.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first'))
        for c, p in solution.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second'))
        
        # 找违反的栈
        for stack_key, tiers in stacks.items():
            for tier in sorted(tiers.keys()):
                if tier + 1 not in tiers:
                    continue
                
                for upper_c, upper_ptype in tiers[tier + 1]:
                    # 【2026-05-27】M1/M2 first_position 不可变
                    if upper_ptype == 'first' and solution.container_type_map.get(upper_c, {}).get('locked_first', False):
                        continue
                    upper_pos = solution.first_position.get(upper_c) if upper_ptype == 'first' else solution.second_position.get(upper_c)
                    if upper_pos is None:
                        continue
                    
                    # 找其他有可空位的栈
                    for other_stack, other_tiers in stacks.items():
                        if other_stack == stack_key:
                            continue
                        # 尝试放到其他栈的同一tier
                        if tier + 1 not in other_tiers:
                            # 目标栈的 tier+1 为空，检查下层是否覆盖
                            if tier in other_tiers:
                                # 有下层，检查时间覆盖
                                lower_ok = True
                                for lower_c2, lower_pt2 in other_tiers[tier]:
                                    if lower_pt2 == 'first':
                                        ld = solution.departure_time.get(lower_c2, 100)
                                    else:
                                        ld = solution.second_departure_time.get(lower_c2, 100)
                                    if ld < (solution.departure_time.get(upper_c, 0) if upper_ptype == 'first' else solution.second_departure_time.get(upper_c, 0)) - 0.01:
                                        lower_ok = False
                                        break
                                if not lower_ok:
                                    continue
                            
                            # 检查目标位置是否被占用
                            target_pos = (other_stack[0], other_stack[1], tier + 1)
                            occupied = False
                            for cc, pp in solution.first_position.items():
                                if pp == target_pos:
                                    occupied = True
                                    break
                            for cc, pp in solution.second_position.items():
                                if pp == target_pos:
                                    occupied = True
                                    break
                            
                            if not occupied:
                                # 移动上层容器到目标栈
                                if upper_ptype == 'first':
                                    solution.first_position[upper_c] = target_pos
                                else:
                                    solution.second_position[upper_c] = target_pos
                                changed = True
                                break
                    if changed:
                        break
                if changed:
                    break
            if changed:
                break
        
        return changed
    
    def _fill_vacated_tier1_positions(self, solution: Any) -> bool:
        """
        修复 M1/M2 早出发（有第二箱位）导致的堆叠 gap。
        
        当 M1 以 dep=3 离开港口 (i, j, 1) 后，该 tier-1 位置变空，
        但同栈 tier-2/3 容器还在，违反约束(24)。
        
        策略：找到时间窗匹配的 N1/N2 容器，填充到空出的 tier-1 位置。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        # 1. 找出所有有第二箱位的 M1/M2（已早出发）
        early_departure_containers = []
        for c, p in solution.first_position.items():
            ctype = c[0]
            if ctype not in ('M1', 'M2'): continue
            if c not in solution.second_position: continue
            # 确认使用了 early departure
            dep = solution.departure_time.get(c, 0)
            if dep <= 1:  # early departure for M types (new formula: min_dep = 1)
                early_departure_containers.append((c, p, ctype))
        
        if not early_departure_containers:
            return False
        
        # 2. 对每个早出发的 M1/M2，检查同栈 tier-1 是否空出
        for mc, mp, mtype in early_departure_containers:
            stack_key = (mp[0], mp[1])  # (yard, j)
            vacated_pos = (mp[0], mp[1], 1)  # tier-1 position
            
            # 检查是否有其他容器已经填充了该位置
            already_filled = any(p == vacated_pos for p in solution.first_position.values())
            if already_filled:
                continue
            
            # 检查同栈是否有 tier-2/3 容器悬空
            tier2_containers = []
            for c, p in solution.first_position.items():
                if p[0] == mp[0] and p[1] == mp[1] and p[2] > 1:
                    arr = solution.arrival_time.get(c, 0)
                    dep = solution.departure_time.get(c, 100)
                    tier2_containers.append((c, p, arr, dep))
            for c, p in solution.second_position.items():
                if p[0] == mp[0] and p[1] == mp[1] and p[2] > 1:
                    arr = solution.second_arrival_time.get(c, 0)
                    dep = solution.second_departure_time.get(c, 100)
                    tier2_containers.append((c, p, arr, dep))
            
            if not tier2_containers:
                continue
            
            # 获取悬空 tier-2 的时间范围
            t2_arr = min(t[2] for t in tier2_containers)
            t2_dep = max(t[3] for t in tier2_containers)
            
            # 3. 找时间窗与 [t2_arr, t2_dep] 重叠的 N1/N2 容器
            best_n = None
            best_arr = None
            best_dep = None
            
            for c, p in list(solution.first_position.items()):
                ctype = c[0]
                if ctype not in ('N1', 'N2'): continue
                if solution.container_type_map.get(c, {}).get('locked_first'): continue
                
                n_arr = solution.arrival_time.get(c, 0)
                n_dep = solution.departure_time.get(c, 100)
                
                # 检查时间窗重叠
                if not (n_dep <= t2_arr + 0.01 or n_arr >= t2_dep - 0.01):
                    # 时间重叠！检查能否移到 vacated_pos
                    if vacated_pos not in set(solution.first_position.values()):
                        # 检查箱型与位置匹配
                        new_is_port = vacated_pos[0] <= 4
                        if ctype == 'N1' and not new_is_port:
                            continue  # N1 不能直接在铁路
                        if ctype == 'N2' and new_is_port:
                            # N2 在港口可以，检查时间
                            pass
                        
                        # 时间可行性：N 的到达不晚于 vacated_pos 的可用时间
                        vacated_available = float(solution.departure_time.get(mc, 0)) + 1
                        if n_arr >= vacated_available - 0.01:
                            best_n = c
                            best_arr = n_arr
                            best_dep = n_dep
                            break
            
            if best_n:
                # 移动到 vacated_pos
                old_pos = solution.first_position[best_n]
                if vacated_pos[0] <= 4:
                    # N2 在铁路 → 移到港口
                    if best_n[0] == 'N2' and old_pos[0] > 4:
                        # 允许，N2 在港口更好
                        # 但N2在港口不能有第二箱位（约束6）
                        if best_n in solution.second_position:
                            del solution.second_position[best_n]
                            if best_n in solution.second_arrival_time:
                                del solution.second_arrival_time[best_n]
                            if best_n in solution.second_departure_time:
                                del solution.second_departure_time[best_n]
                solution.first_position[best_n] = vacated_pos
                changed = True
        
        return changed
