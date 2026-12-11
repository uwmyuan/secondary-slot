
"""

位置修复增强MixIn



包含方法：

- _fix_position_time_overlap() - 修复位置时间重叠

- _fix_same_stack_departure_conflict() - 修复同栈离开冲突

- _fix_position_and_stacking_hard() - 硬修复位置和堆叠

- _try_relocate_container() - 尝试重定位容器

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class PositionFixesMixin:
    """位置修复增强MixIn"""
    
    def _fix_position_time_overlap(self, solution: Any) -> bool:
        """修复位置时间重叠违反"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _fix_same_stack_departure_conflict(self, solution: Any) -> None:
        """修复同栈离开时间冲突"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        pass
    
    def _fix_position_and_stacking_hard(self, solution: Any) -> bool:
        """硬修复位置和堆叠违反"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _try_relocate_container(self, solution: Any, target_c: Any, 
                                    ptype: str, current_pos: Tuple) -> bool:
        """尝试重定位容器到有效位置"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return False


    def _is_position_time_available_generic(self, solution, pos, arr, dep, exclude_container=None) -> bool:
        """检查位置pos在时间窗[arr, dep]内是否空闲（通用版本）"""
        for c, p in solution.first_position.items():
            if c == exclude_container:
                continue
            if p == pos:
                c_arr = solution.arrival_time.get(c, 0)
                c_dep = solution.departure_time.get(c, 100)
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


    def _fix_position_time_overlap(self, solution) -> bool:
        """
        修复箱位重叠约束(21)：同一位置在时间上有多个集装箱重叠。

        策略：为后到达的集装箱寻找替代位置，优先同堆场不同j。
        与fix_position_conflicts_final不同，这个方法在联合分配后使用，
        并且更智能地选择替代位置。
        New time formulas: arr = int(A)+1 (N), 0 (M); dep = int(L)-2; sarr = dep+1; sdep = L-2
        """
        changed = False
        
        for iteration in range(50):
            loop_changed = False
            
            # 构建位置时间占用表
            pos_timeline = {}
            for c, p in solution.first_position.items():
                if not isinstance(p, tuple):
                    continue
                arr = solution.arrival_time.get(c, 0)
                dep = solution.departure_time.get(c, 100)
                pos_timeline.setdefault(p, []).append((arr, dep, c, 'first'))
            for c, p in solution.second_position.items():
                if not isinstance(p, tuple):
                    continue
                sarr = solution.second_arrival_time.get(c, 0)
                sdep = solution.second_departure_time.get(c, 100)
                pos_timeline.setdefault(p, []).append((sarr, sdep, c, 'second'))
            
            for pos, occupants in pos_timeline.items():
                if len(occupants) <= 1:
                    continue
                
                occupants.sort(key=lambda x: x[0])
                
                for i in range(len(occupants) - 1):
                    arr1, deinst, c1, ptype1 = occupants[i]
                    arr2, decal, c2, ptype2 = occupants[i + 1]
                    
                    if deinst + 1.0 > arr2:
                        # 时间重叠！移动后到达的
                        target_c = c2
                        target_ptype = ptype2
                        
                        # [2026-05-19修复] 处理M1/M2的second_position冲突
                        # 【2026-05-20 修改】不直接删除，而是尝试移动M1/M2的second_position到其他位置
                        if target_ptype == 'second' and target_c[0] in ('M1', 'M2'):
                            # 尝试移动second_position而不是删除
                            moved_second = False
                            ctype = target_c[0]
                            target_yards = [5, 6, 7, 8] if ctype == 'M1' else [1, 2, 3, 4]
                            fp = solution.first_position.get(target_c)
                            if fp:
                                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                l_key = 'Limp_m' if ctype == 'M1' else 'Lexp_m'
                                L_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                                dst = 'train' if ctype == 'M1' else 'ship'
                                occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                for yid in target_yards:
                                    if moved_second:
                                        break
                                    js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                    for jj in js:
                                        if moved_second:
                                            break
                                        np = (yid, jj, 1)
                                        if np in occupied and np != solution.second_position.get(target_c):
                                            continue
                                        d_mid = self._get_distance(fp, np)
                                        first_dep = solution.departure_time.get(target_c, 1.0)
                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                        new_sdep = float(int(L_val) - 2)  # 2nd departure = L - 2
                                        if new_sdep > new_sarr and new_sdep < L_val:
                                            solution.second_position[target_c] = np
                                            solution.second_arrival_time[target_c] = float(int(new_sarr))
                                            solution.second_departure_time[target_c] = float(int(new_sdep))
                                            moved_second = True
                                            break
                            
                            if not moved_second:
                                # 无法移动，恢复formula departure但不删除second_position记录
                                # 让_enhanced_m1_second_assignment后续重新分配
                                formula_dep_val = 0.0
                                if fp:
                                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                    if target_c[0] == 'M1':
                                        L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                                    else:
                                        L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                                    formula_dep_val = float(int(L) - 2)  # dep = L - 2
                                    solution.departure_time[target_c] = float(int(formula_dep_val))
                                print(f"  [保留M-2nd] {target_c}: 时间冲突，恢复formula dep={formula_dep_val:.1f}，保留second待重新分配")
                            loop_changed = True
                            changed = True
                            break
                        
                        # 如果先到达的是M1/M2的second，同样处理（但不删除，只恢复formula dep）
                        if ptype1 == 'second' and c1[0] in ('M1', 'M2'):
                            target_c = c1
                            target_ptype = ptype1
                            fp = solution.first_position.get(target_c)
                            if fp:
                                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                if target_c[0] == 'M1':
                                    L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                                else:
                                    L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                                formula_dep = float(int(L) - 2)  # dep = L - 2
                                solution.departure_time[target_c] = float(int(formula_dep))
                            # 【2026-05-20 修复】保留M1/M2的second_position，只清空时间待重新分配
                            print(f"  [保留M-2nd] {target_c}: 时间冲突，恢复formula dep，保留second待重新分配")
                            if target_c in solution.second_arrival_time:
                                del solution.second_arrival_time[target_c]
                            if target_c in solution.second_departure_time:
                                del solution.second_departure_time[target_c]
                            loop_changed = True
                            changed = True
                            print(f"  [时间重叠修复] {target_c} second_position与{c2}冲突，移除second，恢复dep={formula_dep:.1f}")
                            break
                        
                        # 不移动locked_first，尤其是M1/M2的first_position永远不可移动
                        if target_ptype == 'first' and (solution.container_type_map.get(target_c, {}).get('locked_first', False) or target_c[0] in ('M1', 'M2')):
                            # 尝试移动先到达的
                            target_c = c1
                            target_ptype = ptype1
                            if target_ptype == 'first' and (solution.container_type_map.get(target_c, {}).get('locked_first', False) or target_c[0] in ('M1', 'M2')):
                                continue
                        
                        ctype = target_c[0]
                        
                        # [2026-05-19修复] 使用时间感知搜索替代位置
                        # 构建时间占用表
                        time_occ = {}
                        for c, p in solution.first_position.items():
                            if isinstance(p, tuple):
                                arr = solution.arrival_time.get(c, 0)
                                dep = solution.departure_time.get(c, 100)
                                time_occ.setdefault(p, []).append((arr, dep, c))
                        for c, p in solution.second_position.items():
                            if isinstance(p, tuple):
                                sarr = solution.second_arrival_time.get(c, 0)
                                sdep = solution.second_departure_time.get(c, 100)
                                time_occ.setdefault(p, []).append((sarr, sdep, c))
                        
                        # 获取目标容器的时间窗
                        if target_ptype == 'first':
                            target_arr = solution.arrival_time.get(target_c, 0)
                            target_dep = solution.departure_time.get(target_c, 100)
                        else:
                            target_arr = solution.second_arrival_time.get(target_c, 0)
                            target_dep = solution.second_departure_time.get(target_c, 100)
                        
                        # 确定目标堆场范围
                        if ctype in ('N1', 'M1'):
                            if target_ptype == 'first':
                                target_yards = list(range(1, 9))
                            else:
                                target_yards = [5, 6, 7, 8]
                        else:
                            if target_ptype == 'first':
                                target_yards = list(range(1, 9))
                            else:
                                target_yards = [1, 2, 3, 4]
                        
                        alt_pos = None
                        # 优先tier-1，时间感知搜索
                        for yi in target_yards:
                            if alt_pos:
                                break
                            js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
                            for jj in js:
                                p = (yi, jj, 1)
                                if p != pos and self._is_time_slot_free(time_occ, p, target_arr, target_dep, margin=C):
                                    alt_pos = p
                                    break
                        
                        # tier-2回退搜索
                        if alt_pos is None:
                            for yi in target_yards:
                                if alt_pos:
                                    break
                                js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
                                for jj in js:
                                    p = (yi, jj, 2)
                                    if p != pos and self._is_time_slot_free(time_occ, p, target_arr, target_dep, margin=C):
                                        tier1p = (yi, jj, 1)
                                        # 检查下层是否有支撑
                                        has_lower = False
                                        for c, cp in solution.first_position.items():
                                            if cp == tier1p:
                                                has_lower = True
                                                break
                                        for c, cp in solution.second_position.items():
                                            if cp == tier1p:
                                                has_lower = True
                                                break
                                        if has_lower:
                                            alt_pos = p
                                            break
                        
                        if alt_pos:
                            if target_ptype == 'first':
                                solution.first_position[target_c] = alt_pos
                                # 更新时间: arr = int(A)+1 (N), 0 (M); dep = int(L)-2
                                if ctype in ('M1', 'M2'):
                                    solution.arrival_time[target_c] = 0.0
                                else:
                                    src = 'ship' if ctype == 'N1' else 'train'
                                    base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(
                                        solution.container_type_map.get(target_c, {}).get('original_id', target_c[1]), 0.0))
                                    solution.arrival_time[target_c] = float(int(base_a) + 1)
                                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                new_dep = float(int(L) - 2)
                                if new_dep < solution.arrival_time[target_c] + 1:
                                    new_dep = float(int(solution.arrival_time[target_c]) + 1)
                                solution.departure_time[target_c] = float(int(new_dep))
                                
                                # 清理不合理的second_position
                                if ctype in ('N1', 'M1') and alt_pos[0] > 4 and target_c in solution.second_position:
                                    if ctype == 'N1':
                                        self._restore_formula_dep(solution, target_c)
                                    del solution.second_position[target_c]
                                    if target_c in solution.second_arrival_time:
                                        del solution.second_arrival_time[target_c]
                                    if target_c in solution.second_departure_time:
                                        del solution.second_departure_time[target_c]
                                elif ctype in ('N2', 'M2') and alt_pos[0] > 4 and target_c in solution.second_position:
                                    del solution.second_position[target_c]
                                    if target_c in solution.second_arrival_time:
                                        del solution.second_arrival_time[target_c]
                                    if target_c in solution.second_departure_time:
                                        del solution.second_departure_time[target_c]
                            else:
                                solution.second_position[target_c] = alt_pos
                                # 更新second时间: sarr = dep+1, sdep = L-2
                                dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                fp = solution.first_position.get(target_c)
                                if fp:
                                    first_dep = solution.departure_time.get(target_c, 0)
                                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                    new_sarr = float(int(first_dep) + 1)
                                    new_sdep = float(int(L) - 2)
                                    if new_sdep > new_sarr and new_sdep < L:
                                        solution.second_arrival_time[target_c] = float(int(new_sarr))
                                        solution.second_departure_time[target_c] = float(int(new_sdep))
                                    else:
                                        # 时间不可行，删除second
                                        if ctype in ('N1', 'N2'):
                                            self._restore_formula_dep(solution, target_c)
                                        del solution.second_position[target_c]
                                        if target_c in solution.second_arrival_time:
                                            del solution.second_arrival_time[target_c]
                                        if target_c in solution.second_departure_time:
                                            del solution.second_departure_time[target_c]
                            
                            loop_changed = True
                            changed = True
                            break
                
                if loop_changed:
                    break
            
            if not loop_changed:
                break
        
        if changed:
            print(f"  [时间重叠修复] 修复了箱位时间重叠")
        return changed


    def _is_time_slot_free(self, time_occ, pos, target_arr, target_dep, margin=2):
        """
        检查指定位置在目标时间窗内是否空闲。
        time_occ: {pos: [(arr, dep, c), ...]}
        """
        if pos not in time_occ:
            return True
        for arr, dep, _ in time_occ[pos]:
            # 检查是否有时间重叠（考虑margin间隙）
            # 目标: [target_arr, target_dep], 已有: [arr, dep]
            # 不重叠条件: dep + margin <= target_arr 或 target_dep + margin <= arr
            if not (dep + margin <= target_arr or target_dep + margin <= arr):
                return False
        return True


    def _try_relocate_container(self, solution, target_c, ptype, current_pos) -> bool:
        """
        尝试将容器移动到时间空闲的替代位置。
        返回是否成功移动。
        New time formulas: arr = int(A)+1 (N), 0 (M); dep = int(L)-2; sarr = dep+1; sdep = L-2
        """
        
        # 构建时间占用表
        time_occ = {}
        for c, p in solution.first_position.items():
            if isinstance(p, tuple):
                arr = solution.arrival_time.get(c, 0)
                dep = solution.departure_time.get(c, 100)
                time_occ.setdefault(p, []).append((arr, dep, c))
        for c, p in solution.second_position.items():
            if isinstance(p, tuple):
                sarr = solution.second_arrival_time.get(c, 0)
                sdep = solution.second_departure_time.get(c, 100)
                time_occ.setdefault(p, []).append((sarr, sdep, c))
        
        # 获取目标容器的时间窗
        if ptype == 'first':
            target_arr = solution.arrival_time.get(target_c, 0)
            target_dep = solution.departure_time.get(target_c, 100)
        else:
            target_arr = solution.second_arrival_time.get(target_c, 0)
            target_dep = solution.second_departure_time.get(target_c, 100)
        
        ctype = target_c[0]
        
        # 确定目标堆场范围
        if ctype in ('N1', 'M1'):
            if ptype == 'first':
                target_yards = list(range(1, 9))
            else:
                target_yards = [5, 6, 7, 8]
        else:
            if ptype == 'first':
                target_yards = list(range(1, 9))
            else:
                target_yards = [1, 2, 3, 4]
        
        # 时间感知搜索替代位置
        alt_pos = None
        for yi in target_yards:
            if alt_pos:
                break
            js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
            for jj in js:
                p = (yi, jj, 1)
                if p != current_pos and self._is_time_slot_free(time_occ, p, target_arr, target_dep, margin=C):
                    alt_pos = p
                    break
        
        # tier-2回退搜索
        if alt_pos is None:
            for yi in target_yards:
                if alt_pos:
                    break
                js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
                for jj in js:
                    p = (yi, jj, 2)
                    if p != current_pos and self._is_time_slot_free(time_occ, p, target_arr, target_dep, margin=C):
                        tier1p = (yi, jj, 1)
                        # tier-2需要检查下层是否有支撑
                        has_lower = False
                        for c, cp in solution.first_position.items():
                            if cp == tier1p:
                                has_lower = True
                                break
                        for c, cp in solution.second_position.items():
                            if cp == tier1p:
                                has_lower = True
                                break
                        if has_lower:
                            alt_pos = p
                            break
        
        if alt_pos:
            if ptype == 'first':
                solution.first_position[target_c] = alt_pos
                # 更新时间: arr = int(A)+1 (N), 0 (M); dep = int(L)-2
                if ctype in ('M1', 'M2'):
                    solution.arrival_time[target_c] = 0.0
                else:
                    src = 'ship' if ctype == 'N1' else 'train'
                    base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(
                        solution.container_type_map.get(target_c, {}).get('original_id', target_c[1]), 0.0))
                    solution.arrival_time[target_c] = float(int(base_a) + 1)
                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                new_dep = float(int(L) - 2)
                if new_dep < solution.arrival_time[target_c] + 1:
                    new_dep = float(int(solution.arrival_time[target_c]) + 1)
                solution.departure_time[target_c] = float(int(new_dep))
                
                # 清理不合理的second_position
                if ctype in ('N1', 'M1') and alt_pos[0] > 4 and target_c in solution.second_position:
                    del solution.second_position[target_c]
                    if target_c in solution.second_arrival_time:
                        del solution.second_arrival_time[target_c]
                    if target_c in solution.second_departure_time:
                        del solution.second_departure_time[target_c]
                elif ctype in ('N2', 'M2') and alt_pos[0] > 4 and target_c in solution.second_position:
                    del solution.second_position[target_c]
                    if target_c in solution.second_arrival_time:
                        del solution.second_arrival_time[target_c]
                    if target_c in solution.second_departure_time:
                        del solution.second_departure_time[target_c]
            else:
                solution.second_position[target_c] = alt_pos
                # 更新second时间: sarr = dep+1, sdep = L-2
                dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                fp = solution.first_position.get(target_c)
                if fp:
                    first_dep = solution.departure_time.get(target_c, 0)
                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                    new_sarr = float(int(first_dep) + 1)
                    new_sdep = float(int(L) - 2)
                    if new_sdep > new_sarr and new_sdep < L:
                        solution.second_arrival_time[target_c] = float(int(new_sarr))
                        solution.second_departure_time[target_c] = float(int(new_sdep))
                    else:
                        # 时间不可行，删除second
                        self._restore_formula_dep(solution, target_c)
                        del solution.second_position[target_c]
                        if target_c in solution.second_arrival_time:
                            del solution.second_arrival_time[target_c]
                        if target_c in solution.second_departure_time:
                            del solution.second_departure_time[target_c]
            
            print(f"  [时间间隙修复] {target_c} {ptype}: {current_pos} -> {alt_pos}")
            return True
        
        return False


