
"""

时间修复增强MixIn



包含方法：

- _restore_formula_dep() - 恢复公式计算离开时间

- _repair_time_preserving_seconds() - 修复时间（保留第二箱位）

- _fix_time_gaps_on_solution() - 修复时间间隙

- _ensure_formula_compliance() - 确保公式合规

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class TimeFixesMixin:
    """时间修复增强MixIn"""
    
    def _restore_formula_dep(self, solution: Any, container: Any) -> None:
        """恢复容器的公式计算离开时间"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        pass
    
    def _repair_time_preserving_seconds(self, solution: Any) -> None:
        """修复时间，保留第二箱位"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        pass
    
    def _fix_time_gaps_on_solution(self, solution: Any) -> bool:
        """修复解中的时间间隙"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return False
    
    def _ensure_formula_compliance(self, solution: Any) -> None:
        """确保所有容器满足公式约束"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        pass


    def _restore_formula_dep(self, solution, container):
        """
        【2026-05-20 新增】删除second_position后恢复N型容器的formula departure。

        当N1/N2的second_position被删除时，first_position的departure可能已被
        修改为配合second_position的值（提前离开）。此函数恢复为公式计算的departure。
        新公式: dep = L - 2
        """
        ctype = container[0]
        if ctype not in ('N1', 'N2'):
            return  # M1/M2不需要恢复

        fp = solution.first_position.get(container)
        if not isinstance(fp, tuple):
            return

        oid = solution.container_type_map.get(container, {}).get('original_id', container[1])
        l_key = 'Limp_n' if ctype == 'N1' else 'Lexp_n'
        L = float(self.data.get(l_key, {}).get(oid, 100.0))
        formula_dep = float(int(L) - 2)

        # 确保恢复后的departure满足基本约束: dep >= arr + 1 (for N types with second pos)
        arr = solution.arrival_time.get(container, 0)
        min_dep = float(int(arr) + 1)
        if formula_dep < min_dep:
            formula_dep = min_dep
        if formula_dep < L:
            solution.departure_time[container] = float(int(formula_dep))
            print(f"  [恢复formula_dep] {container}: dep恢复为{formula_dep:.1f} (second已删除)")


    def _fix_time_gaps_on_solution(self, solution) -> bool:
        """
        全局修复同位置容器的时间间隙违反。
        对每个位置，按arrival排序，检查相邻容器是否有足够的C间隙。

        修复策略（按优先级）:
        1. 移动后到达的容器到时间空闲位置
        2. 如果无法移动，调整前一个容器的departure（提前离开）
        3. 如果仍不行，标记冲突（让外层继续迭代）
        """
        changed = False
        
        # 按位置分组，按arrival排序
        pos_containers = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, 100)
            pos_containers.setdefault(p, []).append((arr, dep, c, 'first'))
        
        for pos, items in pos_containers.items():
            if len(items) <= 1:
                continue
            items.sort(key=lambda x: x[0])  # 按arrival排序
            
            for i in range(len(items) - 1):
                arr1, deinst, c1, pt1 = items[i]
                arr2, decal, c2, pt2 = items[i+1]
                
                if deinst > arr2:
                    # 时间间隙不足！
                    print(f"  [时间间隙修复] {c1}(dep={deinst})与{c2}(arr={arr2})在{pos}冲突, gap={arr2-deinst}")

                    # 策略1: 移动后到达的容器（如果不是locked_first或M型）
                    if not (solution.container_type_map.get(c2, {}).get('locked_first', False) or c2[0] in ('M1', 'M2')):
                        if self._try_relocate_container(solution, c2, 'first', pos):
                            changed = True
                            return changed

                    # 策略1b: 如果c2无法移动，尝试移动c1（如果不是locked_first或M型）
                    if not (solution.container_type_map.get(c1, {}).get('locked_first', False) or c1[0] in ('M1', 'M2')):
                        if self._try_relocate_container(solution, c1, 'first', pos):
                            changed = True
                            return changed

                    # 策略2: N型容器可以微调departure（提前离开）
                    # 新公式: formula_dep = L - 2
                    if c1[0] in ('N1', 'N2'):
                        oid = solution.container_type_map.get(c1, {}).get('original_id', c1[1])
                        l_key = 'Limp_n' if c1[0] == 'N1' else 'Lexp_n'
                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                        formula_dep = float(int(L) - 2)

                        # 尝试提前离开（deinst减小到arr2 - 1）
                        new_deinst = arr2 - 1
                        # 保护公式: 提前幅度不能超过1（避免严重偏离formula_dep）
                        max_advance = 1.0
                        if new_deinst >= solution.arrival_time.get(c1, 0) + 1 and new_deinst <= formula_dep:
                            if formula_dep - new_deinst <= max_advance:
                                # 提前幅度在允许范围内
                                solution.departure_time[c1] = float(int(new_deinst))
                                changed = True
                                print(f"    {c1}: dep {deinst} -> {new_deinst} (微调提前, 偏离formula={formula_dep-new_deinst:.1f})")
                                return changed
                            else:
                                # 提前幅度太大，会严重违反公式，尝试其他策略
                                print(f"    {c1}: 拒绝大幅提前 dep {deinst}->{new_deinst} (formula={formula_dep:.1f}, 偏离={formula_dep-new_deinst:.1f}>{max_advance})")
                    
                    # 策略2b: 如果c1无法微调，尝试移动c2（如果c2是N型且可移动）
                    if c2[0] in ('N1', 'N2') and not solution.container_type_map.get(c2, {}).get('locked_first', False):
                        if self._try_relocate_container(solution, c2, 'first', pos):
                            changed = True
                            return changed
                    
                    # 策略3: 尝试delay c2的arrival（通过移动到更远的位置）
                    if c2[0] in ('N1', 'N2'):
                        # 已经尝试过_relocate，如果失败则尝试调整arrival
                        pass
        
        return changed


    def _ensure_formula_compliance(self, solution):
        """
        【2026-05-18 修改】公式合规检查 - 软惩罚模式。

        原逻辑：直接移除违反公式的M型second_position（过于激进，导致第二箱位数量不足）
        新逻辑：
        1. 记录公式偏离程度（formula_deviation_penalty）
        2. 对于偏离较小的容器，保留second_position（收益 > 成本）
        3. 对于偏离较大的容器，考虑移除second_position
        4. 同时支持N1/N2的second_position检查

        新公式: expected_dep = L - 2 (无second), first_dep = L - 4 (with second max)
        """
        changed = False
        
        # 初始化公式偏离惩罚（用于目标函数）
        if not hasattr(solution, 'formula_deviation_penalty'):
            solution.formula_deviation_penalty = 0.0
        
        containers_to_fix = []
        total_deviation = 0.0
        
        for c in list(solution.first_position.keys()):
            ctype = c[0]
            if ctype not in ('M1', 'M2', 'N1', 'N2'):
                continue
            if c not in solution.second_position:
                continue  # 无second_position，公式自然满足
            
            fp = solution.first_position.get(c)
            if not isinstance(fp, tuple) or len(fp) < 3:
                continue
            
            # 计算公式期望的first_departure:
            # 无第二箱位: L - 2
            # 有第二箱位: dep ≤ L - 4 (确保 sarr = dep+1 ≤ L-3)
            orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
            l_key = ('Limp_m' if ctype == 'M1' else
                     'Lexp_m' if ctype == 'M2' else
                     'Limp_n' if ctype == 'N1' else 'Lexp_n')
            L = float(self.data.get(l_key, {}).get(orig_id, 100))

            # 有第二箱位时上限为L-4，偏离度基于此计算
            max_allowed_dep = float(int(L) - 4)  # 有第二箱位时dep上界
            actual_dep = float(solution.departure_time.get(c, 0))
            
            deviation = max(0.0, actual_dep - max_allowed_dep)  # 只在dep超过L-4时计算偏离
            
            # 【软惩罚策略】根据偏离程度决定处理方式
            if deviation > 0.5:
                # 计算保留second_position的收益
                benefit = self._calculate_second_position_benefit(solution, c)
                
                # 如果收益 > 偏离成本，保留second_position
                # 【2026-05-20 修复】M1/M2/N2的second_position权重更高
                type_weight = 2.0 if ctype in ('M1', 'M2', 'N2') else 1.0
                if benefit * type_weight > deviation * 10:  # 收益阈值
                    total_deviation += deviation
                    print(f"  [公式软惩罚] {c}: 偏离={deviation:.1f}, 收益={benefit:.1f}, 保留second")
                else:
                    # 收益不足，标记移除
                    containers_to_fix.append((c, max_allowed_dep, deviation))
            
        # 更新公式偏离惩罚
        solution.formula_deviation_penalty = total_deviation * 100.0
        
        # 移除高偏离且低收益的second_position
        for c, max_allowed_dep, deviation in containers_to_fix:
            if c in solution.second_position:
                sp = solution.second_position[c]
                # 移除second_position后，dep应恢复为L-2（无第二箱位公式）
                ctype = c[0]
                orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
                l_key = ('Limp_m' if ctype == 'M1' else
                         'Lexp_m' if ctype == 'M2' else
                         'Limp_n' if ctype == 'N1' else 'Lexp_n')
                L = float(self.data.get(l_key, {}).get(orig_id, 100))
                no_second_dep = float(int(L) - 2)
                print(f"  [公式合规] 移除 {c} 的second_position {sp}，"
                      f"偏离={deviation:.1f}, first_dep {solution.departure_time.get(c, 0):.1f} -> {no_second_dep:.1f}")
                del solution.second_position[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]

            # 重新计算first_departure (无第二箱位: dep = L-2)
            solution.departure_time[c] = no_second_dep
            changed = True
        
        return changed
    

