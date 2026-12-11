"""
约束感知ALNS算子 - ConstraintAwareOperatorsMixin

P4: 实现约束感知的Destroy和Repair算子
- n_stacking_aware_destroy: 堆叠感知Destroy
- n_conflict_aware_destroy: 冲突感知Destroy
- n_coverage_aware_destroy: 下层覆盖Destroy
- n_constraint_aware_repair: 约束安全位置选择

注: 所有Destroy直接操作solution (不用yield)
"""
from typing import Dict, List, Tuple, Optional
import random


class ConstraintAwareOperatorsMixin:
    """
    约束感知ALNS算子MixIn
    
    提供基于约束检查的智能Destroy/Repair算子
    """
    
    def _n_stacking_aware_destroy(self, solution, percentage: float):
        """
        堆叠感知Destroy算子（增强版）
        
        【2026-05-25】改进：
        1. 优先处理tier-2且tier-1完全不覆盖（无任何容器在tier-1）的情况 → 最高优先级
        2. 处理tier-2且tier-1有时间间隙（上层到达早于下层）的情况 → 次高优先级
        3. 处理同栈departure冲突的容器 → 第三优先级
        4. 其余违反 → 正常优先级
        
        同时处理M型second_position的堆叠冲突（如M1[7]和M1[10]的second在同一栈位）
        """
        violating_priority_1 = []  # tier-2且tier-1完全空
        violating_priority_2 = []  # tier-2且tier-1有时间间隙（上层到达早于下层）
        violating_priority_3 = []  # 同栈departure冲突
        violating_normal = []      # 普通堆叠违反
        
        # === 检查first_position的堆叠违反 ===
        for (c_type, c_idx), pos in list(solution.first_position.items()):
            if not isinstance(pos, tuple) or pos[2] <= 1:
                continue  # tier-1不可能有堆叠违反
            
            yi, yj, yk = pos
            arr = solution.arrival_time.get((c_type, c_idx), 0)
            dep = solution.departure_time.get((c_type, c_idx), 1000)
            
            # 检查下层覆盖（包括first和second）
            lower_pos = (yi, yj, yk - 1)
            lower_occupants = []
            
            for (lc, li), lp in solution.first_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'first',
                                           solution.arrival_time.get((lc, li), 0),
                                           solution.departure_time.get((lc, li), 1000)))
            for (lc, li), lp in solution.second_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'second',
                                           solution.second_arrival_time.get((lc, li), 0),
                                           solution.second_departure_time.get((lc, li), 1000)))
            
            if not lower_occupants:
                # tier-1完全空但tier-2有箱 → 最高优先级
                violating_priority_1.append((c_type, c_idx))
            else:
                # 检查时间覆盖
                covered = False
                for lc, li, lptype, l_arr, l_dep in lower_occupants:
                    if l_arr <= arr + 0.01 and l_dep >= dep - 0.01:
                        covered = True
                        break
                
                if not covered:
                    # 检查是否是时间间隙（上层到达早于下层）
                    gap_exists = False
                    for lc, li, lptype, l_arr, l_dep in lower_occupants:
                        if l_arr > arr + 0.01:
                            gap_exists = True
                            break
                    
                    if gap_exists:
                        violating_priority_2.append((c_type, c_idx))
                    else:
                        violating_normal.append((c_type, c_idx))
        
        # === 检查second_position的堆叠违反（M型second冲突） ===
        for (c_type, c_idx), pos in list(solution.second_position.items()):
            if not isinstance(pos, tuple) or pos[2] <= 1:
                continue
            
            yi, yj, yk = pos
            sarr = solution.second_arrival_time.get((c_type, c_idx), 0)
            sdep = solution.second_departure_time.get((c_type, c_idx), 1000)
            
            lower_pos = (yi, yj, yk - 1)
            lower_occupants = []
            
            for (lc, li), lp in solution.first_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'first',
                                           solution.arrival_time.get((lc, li), 0),
                                           solution.departure_time.get((lc, li), 1000)))
            for (lc, li), lp in solution.second_position.items():
                if lp == lower_pos and (lc, li) != (c_type, c_idx):
                    lower_occupants.append((lc, li, 'second',
                                           solution.second_arrival_time.get((lc, li), 0),
                                           solution.second_departure_time.get((lc, li), 1000)))
            
            if not lower_occupants:
                # M型second在tier-2但tier-1空 → 最高优先级
                if c_type in ('M1', 'M2'):
                    violating_priority_1.append((c_type, c_idx))
            else:
                covered = False
                for lc, li, lptype, l_arr, l_dep in lower_occupants:
                    if l_arr <= sarr + 0.01 and l_dep >= sdep - 0.01:
                        covered = True
                        break
                
                if not covered:
                    # 检查是否是M型second时间间隙冲突
                    gap_exists = False
                    for lc, li, lptype, l_arr, l_dep in lower_occupants:
                        if l_arr > sarr + 0.01:
                            gap_exists = True
                            break
                    
                    if gap_exists and c_type in ('M1', 'M2'):
                        violating_priority_2.append((c_type, c_idx))
        
        # === 检查同栈departure冲突（约束23） ===
        stacks = {}
        for (c_type, c_idx), pos in list(solution.first_position.items()):
            if not isinstance(pos, tuple):
                continue
            key = (pos[0], pos[1])
            stacks.setdefault(key, []).append((c_type, c_idx))
        
        for stack_key, containers in stacks.items():
            if len(containers) <= 1:
                continue
            for i in range(len(containers)):
                for j in range(i + 1, len(containers)):
                    c1 = containers[i]; c2 = containers[j]
                    deinst = solution.departure_time.get(c1, 0)
                    decal = solution.departure_time.get(c2, 0)
                    if abs(deinst - decal) < 1:  # New: just needs to be different (dep > arr)
                        if c1 not in violating_priority_1 and c1 not in violating_priority_2:
                            violating_priority_3.append(c1)
                        if c2 not in violating_priority_1 and c2 not in violating_priority_2:
                            violating_priority_3.append(c2)
        
        # 按优先级合并
        all_violating = (violating_priority_1 + 
                        violating_priority_2 + 
                        violating_priority_3 + 
                        violating_normal)
        
        # 去重
        seen = set()
        unique_violating = []
        for c in all_violating:
            if c not in seen:
                seen.add(c)
                unique_violating.append(c)
        
        n_remove = max(1, int(len(unique_violating) * percentage))
        
        for container in unique_violating[:n_remove]:
            # 【2026-05-25】保护locked_first的M型容器不被移除
            is_locked = solution.container_type_map.get(container, {}).get('locked_first', False)
            if is_locked:
                continue
            if container in solution.first_position:
                del solution.first_position[container]
            solution.arrival_time.pop(container, None)
            solution.departure_time.pop(container, None)
            solution.second_position.pop(container, None)
            solution.second_arrival_time.pop(container, None)
            solution.second_departure_time.pop(container, None)
            
    def _n_conflict_aware_destroy(self, solution, percentage: float):
        """
        冲突感知Destroy算子
        优先移除有位置时间冲突的N容器
        """
        # 构建位置→容器列表映射
        pos_containers = {}
        for (c_type, c_idx), pos in solution.first_position.items():
            if c_type not in ('N1', 'N2'):
                continue
            pos_containers.setdefault(pos, []).append((c_type, c_idx))
        
        # 找有冲突的容器
        conflicting = set()
        for pos, containers in pos_containers.items():
            if len(containers) <= 1:
                continue
            for i in range(len(containers)):
                for j in range(i + 1, len(containers)):
                    c1 = containers[i]; c2 = containers[j]
                    arr1 = solution.arrival_time.get(c1, 0)
                    deinst = solution.departure_time.get(c1, 1000)
                    arr2 = solution.arrival_time.get(c2, 0)
                    decal = solution.departure_time.get(c2, 1000)
                    if arr1 < decal and arr2 < deinst:
                        conflicting.add(c1)
                        conflicting.add(c2)
        
        conflicting = list(conflicting)
        n_remove = max(1, int(len(conflicting) * percentage))
        random.shuffle(conflicting)
        
        for container in conflicting[:n_remove]:
            if container in solution.first_position:
                del solution.first_position[container]
            solution.arrival_time.pop(container, None)
            solution.departure_time.pop(container, None)
            solution.second_position.pop(container, None)
            solution.second_arrival_time.pop(container, None)
            solution.second_departure_time.pop(container, None)
            
    def _n_coverage_aware_destroy(self, solution, percentage: float):
        """
        下层覆盖Destroy算子（增强版）
        
        【2026-05-25】改进：
        1. 处理N型容器的下层覆盖不足
        2. 处理M型second_position的下层覆盖不足（新增）
        3. 优先移除导致时间间隙的second_position（如M1[7]和M1[10]的second冲突）
        """
        coverage_scores = []
        
        # === 检查N型first_position的下层覆盖 ===
        for (c_type, c_idx), pos in solution.first_position.items():
            if c_type not in ('N1', 'N2'):
                continue
                
            yi, yj, yk = pos
            if yk <= 1:
                continue  # tier-1跳过
                
            lower_pos = (yi, yj, yk - 1)
            
            # 收集下层所有占用者（first + second）
            lower_occupants = []
            for (lc, li), lp in solution.first_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'first',
                                           solution.arrival_time.get((lc, li), 0),
                                           solution.departure_time.get((lc, li), 1000)))
            for (lc, li), lp in solution.second_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'second',
                                           solution.second_arrival_time.get((lc, li), 0),
                                           solution.second_departure_time.get((lc, li), 1000)))
            
            if not lower_occupants:
                coverage_scores.append((c_type, c_idx, 0, 'first'))
            else:
                arr = solution.arrival_time.get((c_type, c_idx), 0)
                dep = solution.departure_time.get((c_type, c_idx), 1000)
                
                # 计算最佳覆盖时间
                best_coverage = 0
                for lc, li, lptype, l_arr, l_dep in lower_occupants:
                    coverage_start = max(arr, l_arr)
                    coverage_end = min(dep + 1, l_dep)
                    coverage_time = max(0, coverage_end - coverage_start)
                    best_coverage = max(best_coverage, coverage_time)
                
                coverage_scores.append((c_type, c_idx, best_coverage, 'first'))
        
        # === 检查M型second_position的下层覆盖（新增） ===
        for (c_type, c_idx), pos in list(solution.second_position.items()):
            if c_type not in ('M1', 'M2'):
                continue
            if not isinstance(pos, tuple) or pos[2] <= 1:
                continue
                
            yi, yj, yk = pos
            lower_pos = (yi, yj, yk - 1)
            
            # 收集下层所有占用者
            lower_occupants = []
            for (lc, li), lp in solution.first_position.items():
                if lp == lower_pos:
                    lower_occupants.append((lc, li, 'first',
                                           solution.arrival_time.get((lc, li), 0),
                                           solution.departure_time.get((lc, li), 1000)))
            for (lc, li), lp in solution.second_position.items():
                if lp == lower_pos and (lc, li) != (c_type, c_idx):
                    lower_occupants.append((lc, li, 'second',
                                           solution.second_arrival_time.get((lc, li), 0),
                                           solution.second_departure_time.get((lc, li), 1000)))
            
            sarr = solution.second_arrival_time.get((c_type, c_idx), 0)
            sdep = solution.second_departure_time.get((c_type, c_idx), 1000)
            
            if not lower_occupants:
                # M型second在tier-2但tier-1完全空 → 严重违反，最高优先级（用负分标记）
                coverage_scores.append((c_type, c_idx, -100, 'second'))
            else:
                # 检查时间覆盖
                covered = False
                for lc, li, lptype, l_arr, l_dep in lower_occupants:
                    if l_arr <= sarr + 0.01 and l_dep >= sdep - 0.01:
                        covered = True
                        break
                
                if not covered:
                    # 检查是否有时间间隙（上层到达早于下层）
                    gap_exists = False
                    for lc, li, lptype, l_arr, l_dep in lower_occupants:
                        if l_arr > sarr + 0.01:
                            gap_exists = True
                            break
                    
                    if gap_exists:
                        # 时间间隙 → 高优先级（如M1[7]在tier-2但M1[10]在tier-1晚到）
                        coverage_scores.append((c_type, c_idx, -50, 'second'))
                    else:
                        coverage_scores.append((c_type, c_idx, 0, 'second'))
        
        # 按覆盖时间排序（覆盖越少越优先移除）
        coverage_scores.sort(key=lambda x: x[2])
        n_remove = max(1, int(len(coverage_scores) * percentage))
        
        for c_type, c_idx, _, ptype in coverage_scores[:n_remove]:
            container = (c_type, c_idx)
            if ptype == 'first':
                if container in solution.first_position:
                    del solution.first_position[container]
                solution.arrival_time.pop(container, None)
                solution.departure_time.pop(container, None)
            else:  # second
                # 对于M型second，移除后恢复formula departure
                if c_type in ('M1', 'M2'):
                    fp = solution.first_position.get(container)
                    if fp:
                        oid = solution.container_type_map.get(container, {}).get('original_id', c_idx)
                        if c_type == 'M1':
                            L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                        else:
                            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                        # New formula: dep = L - 2
                        formula_dep = float(int(L) - 2)
                        solution.departure_time[container] = formula_dep
                
                if container in solution.second_position:
                    del solution.second_position[container]
                solution.second_arrival_time.pop(container, None)
                solution.second_departure_time.pop(container, None)
            
            # 同时清理关联的second/first
            solution.second_position.pop(container, None)
            solution.second_arrival_time.pop(container, None)
            solution.second_departure_time.pop(container, None)
            
    def _n_constraint_aware_repair(self, solution):
        """
        约束感知Repair算子
        重新分配所有未分配的N容器，优先选择约束安全的位置
        """
        assigned = 0
        unassigned = [c for c in self.containers if c[0] in ('N1', 'N2') and c not in solution.first_position]
        
        for container in unassigned:
            best_pos = self._find_best_constraint_safe_position(solution, container)
            if best_pos:
                solution.first_position[container] = best_pos
                self._recalculate_n_times(solution)
                assigned += 1
        
        return assigned
        
    def _find_best_constraint_safe_position(self, solution, container: Tuple) -> Optional[Tuple]:
        """为容器找约束最安全的位置"""
        c_type, c_idx = container
        
        if c_type == 'N1':
            target_yards = [5, 6, 7, 8]
        elif c_type == 'N2':
            target_yards = [1, 2, 3, 4]
        else:
            return None
            
        time_windows = self._build_time_window_graph(solution)
        
        best_pos = None
        best_score = float('inf')
        
        for yi in target_yards:
            for yj in range(1, 5 if yi <= 4 else 3):
                for yk in self._get_ks(yi):
                    pos = (yi, yj, yk)
                    
                    if self._is_pos_occupied_by_m(solution, pos, time_windows):
                        continue
                        
                    arr = solution.arrival_time.get(container, 0)
                    dep = solution.departure_time.get(container, 1000)
                    
                    if self._check_time_conflict(time_windows, pos, arr, dep + 1):
                        continue

                    if yk > 1:
                        lower_pos = (yi, yj, yk - 1)
                        if not self._check_lower_coverage(time_windows, lower_pos, arr, dep + 1):
                            continue
                            
                    src = 'ship' if c_type == 'N1' else 'train'
                    dst = 'train' if c_type == 'N1' else 'ship'
                    
                    score = self._get_distance(src, pos) + self._get_distance(pos, dst)
                    if yk == 1:
                        score -= 10  # 奖励tier-1
                        
                    if score < best_score:
                        best_score = score
                        best_pos = pos
                        
        return best_pos
