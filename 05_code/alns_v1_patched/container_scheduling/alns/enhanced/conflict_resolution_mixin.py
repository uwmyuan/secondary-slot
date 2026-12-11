"""
冲突解决系统 - ConflictResolutionMixin

EQ: 主动检测并解决分配后的冲突
- 位置时间冲突 (Constraint 21)
- 堆叠冲突 (Constraint 24)
- 同栈互斥 (Constraint 23)
"""

from typing import Dict, List, Tuple, Optional, Set
import random


class ConflictResolutionMixin:
    """
    冲突解决MixIn

    提供主动冲突检测和解决能力
    """

    def _detect_and_resolve_conflicts(self, solution: Dict) -> int:
        """
        主入口: 检测并解决所有冲突
        
        Returns:
            解决的冲突数量
        """
        total_resolved = 0
        
        # 1. 解决位置时间冲突
        resolved = self._resolve_position_time_conflicts(solution)
        total_resolved += resolved
        if resolved > 0:
            print(f"  [Conflict] Resolved {resolved} position-time conflicts")
        
        # 2. 解决堆叠冲突
        resolved = self._resolve_stacking_conflicts(solution)
        total_resolved += resolved
        if resolved > 0:
            print(f"  [Conflict] Resolved {resolved} stacking conflicts")
        
        # 3. 解决同栈互斥冲突（禁用：直接修改时间会导致新违反）
        # resolved = self._resolve_simultaneous_ops(solution)
        # total_resolved += resolved
        if True:  # 禁用此函数
            print(f"  [Conflict] Skipped simultaneous ops resolution (unsafe)")
        
        return total_resolved

    def _resolve_position_time_conflicts(self, solution: Dict) -> int:
        """
        解决位置时间冲突 (Constraint 21)
        
        检测同一位置在时间上重叠的容器，尝试重新分配
        
        Returns:
            解决的冲突数量
        """
        resolved = 0
        
        # 构建位置→容器列表映射
        pos_containers = {}  # (yard_id, bay, stack, tier) -> [(container_key, arr, dep)]
        
        for (c_type, c_idx), pos in solution.first_position.items():
            if pos is None:
                continue
            
            container = (c_type, c_idx)
            arr = solution.arrival_time.get(container, 0)
            dep = solution.departure_time.get(container, 1000)
            
            if pos not in pos_containers:
                pos_containers[pos] = []
            pos_containers[pos].append((container, arr, dep))

        # 检测冲突：同一位置有多个容器时间重叠
        for pos, containers in pos_containers.items():
            if len(containers) <= 1:
                continue

            # 检查每对容器是否时间重叠
            for i in range(len(containers)):
                for j in range(i + 1, len(containers)):
                    c1, arr1, deinst = containers[i]
                    c2, arr2, decal = containers[j]

                    # 时间重叠检查
                    if arr1 < decal and arr2 < deinst:
                        # 冲突！尝试重新分配其中一个
                        if self._try_resolve_single_conflict(solution, c1, c2, pos):
                            resolved += 1

        return resolved

    def _resolve_stacking_conflicts(self, solution: Dict) -> int:
        """
        解决堆叠冲突 (Constraint 24)
        
        检测tier-2+容器，检查下层是否有覆盖
        使用CAL的_ensure_lower_coverage()进行修复（更成熟的策略）
        
        Returns:
            解决的冲突数量
        """
        # 直接使用CAL的_ensure_lower_coverage()，它已经有成熟的修复策略
        # 策略包括：延长下层departure、移动上层容器、填充下层容器
        if hasattr(self, '_ensure_lower_coverage'):
            self._ensure_lower_coverage(solution)
            # 注意：_ensure_lower_coverage()不返回解决的冲突数，只修复
            # 返回0表示函数已执行（不计数）
            return 0
        else:
            print("  [Conflict] Warning: _ensure_lower_coverage not available")
            return 0

    def _resolve_simultaneous_ops(self, solution: Dict) -> int:
        """
        解决同栈互斥冲突 (Constraint 23)

        检测同一栈位在同一时刻有多个操作

        Returns:
            解决的冲突数量
        """
        resolved = 0

        # 构建时间→操作列表映射
        time_ops = {}  # time -> [(container, pos, op_type)]
        
        # 重要：迭代副本，因为循环体可能修改字典
        for container, arr in list(solution.arrival_time.items()):
            if container not in solution.first_position:
                continue
            pos = solution.first_position[container]
            
            if arr not in time_ops:
                time_ops[arr] = []
            time_ops[arr].append((container, pos, 'arrival'))
            
        for container, dep in list(solution.departure_time.items()):
            if container not in solution.first_position:
                continue
            pos = solution.first_position[container]

            if dep not in time_ops:
                time_ops[dep] = []
            time_ops[dep].append((container, pos, 'departure'))

        # 检测同一栈位同一时刻有多个操作
        for t, ops in time_ops.items():
            # 按栈位分组
            pos_ops = {}
            for container, pos, op_type in ops:
                yi, yj, yk = pos
                stack_key = (yi, yj)  # 同一栈位

                if stack_key not in pos_ops:
                    pos_ops[stack_key] = []
                pos_ops[stack_key].append((container, pos, op_type))

            # 检查每个栈位是否有多个操作
            for stack_key, stack_ops in pos_ops.items():
                if len(stack_ops) <= 1:
                    continue

                # 多个操作在同一栈位同一时刻，尝试修复
                if self._try_resolve_simultaneous_ops(solution, stack_ops, t):
                    resolved += 1

        return resolved

    def _try_resolve_single_conflict(self, solution: Dict, c1: Tuple, c2: Tuple, pos: Tuple) -> bool:
        """
        尝试解决两个容器在同一位置的冲突

        Strategy: 重新分配其中一个容器到新位置

        Returns:
            True if resolved, False otherwise
        """
        # 尝试重新分配c1
        if self._try_relocate(solution, c1, exclude_pos=pos):
            return True

        # 尝试重新分配c2
        if self._try_relocate(solution, c2, exclude_pos=pos):
            return True

        return False

    def _try_fix_stacking_violation(self, solution: Dict, container: Tuple, pos: Tuple, lower_pos: Tuple) -> bool:
        """
        尝试修复堆叠违反

        Strategy: 分配一个N容器到下层位置

        Returns:
            True if fixed, False otherwise
        """
        # 找一个未分配的N容器
        all_n = set()
        for c_type in ['N1', 'N2']:
            if c_type in self.data:
                for container in self.data[c_type]:
                    all_n.add((c_type, container))

        assigned_n = set(solution.first_position.keys())
        unassigned_n = all_n - assigned_n

        if not unassigned_n:
            # 所有N都已分配，尝试移动一个已分配的N到下层
            for (c_type, c_idx), assigned_pos in list(solution.first_position.items()):
                if c_type in ('N1', 'N2') and assigned_pos != lower_pos:
                    # 尝试移动这个N到下层
                    if self._try_relocate(solution, (c_type, c_idx), target_pos=lower_pos):
                        return True
        else:
            # 分配一个未分配的N到下层
            for n_container in unassigned_n:
                if self._assign_n_container(solution, n_container, lower_pos, {}):
                    return True

        return False

    def _try_resolve_simultaneous_ops(self, solution: Dict, ops: List[Tuple], t: float) -> bool:
        """
        尝试解决同一栈位同一时刻的多个操作

        Strategy: 调整其中一个容器的时间

        Returns:
            True if resolved, False otherwise
        """
        # 尝试调整第一个容器的到达时间
        c1, pos1, oinst = ops[0]

        if oinst == 'arrival':
            # 延迟到达
            solution.arrival_time[c1] = t + 0.5
            return True
        elif oinst == 'departure':
            # 提前离开
            solution.departure_time[c1] = t - 0.5
            return True

        return False

    def _try_relocate(self, solution: Dict, container: Tuple, exclude_pos: Optional[Tuple] = None, target_pos: Optional[Tuple] = None) -> bool:
        """
        尝试重新定位容器到新位置

        Args:
            solution: 当前解
            container: 要重新定位的容器
            exclude_pos: 排除的位置（冲突位置）
            target_pos: 目标位置（如果指定）

        Returns:
            True if relocated, False otherwise
        """
        if container not in solution.first_position:
            return False

        old_pos = solution.first_position[container]

        if target_pos:
            # 尝试分配到指定位置
            if self._is_valid_position(solution, container, target_pos):
                solution.first_position[container] = target_pos
                self._recalculate_n_times(solution)
                return True
        else:
            # 寻找新位置
            c_type, c_idx = container

            # 确定目标箱区
            if c_type == 'N1':
                target_yards = [5, 6, 7, 8]
            elif c_type == 'N2':
                target_yards = [1, 2, 3, 4]
            else:
                return False

            for yi in target_yards:
                max_tier = self._get_ks(yi)[-1] if self._get_ks(yi) else 2

                for yj in range(1, max_tier + 1):
                    for yk in self._get_ks(yi):
                        new_pos = (yi, yj, yk)

                        if new_pos == old_pos:
                            continue
                        if exclude_pos and new_pos == exclude_pos:
                            continue

                        if self._is_valid_position(solution, container, new_pos):
                            solution.first_position[container] = new_pos
                            self._recalculate_n_times(solution)
                            return True

        return False

    def _is_valid_position(self, solution: Dict, container: Tuple, pos: Tuple) -> bool:
        """
        检查位置是否有效（不冲突）

        Returns:
            True if valid, False otherwise
        """
        # 检查位置是否已被占用
        if pos in solution.first_position.values():
            # 检查时间冲突
            for other_c, other_pos in solution.first_position.items():
                if other_pos == pos and other_c != container:
                    other_arr = solution.arrival_time.get(other_c, 0)
                    other_dep = solution.departure_time.get(other_c, 1000)
                    arr = solution.arrival_time.get(container, 0)
                    dep = solution.departure_time.get(container, 1000)

                    if arr < other_dep and other_arr < dep:
                        return False

        # 检查堆叠约束
        yi, yj, yk = pos
        if yk > 1:
            lower_pos = (yi, yj, yk - 1)
            if lower_pos not in solution.first_position.values():
                return False  # 下层为空，无效

        return True
