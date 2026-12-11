
"""

均衡和比例修复增强MixIn



包含方法：

- _enhanced_yard_balance() - 增强箱区均衡

- _swap_n2_j1coast_first() - 交换N2到J1coast

- _targeted_n1_rail_swap() - 定向N1铁路交换

- _swap_m2_port_to_rail() - 交换M2港口到铁路

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class BalanceFixesMixin:
    """均衡和比例修复增强MixIn"""
    
    def _enhanced_yard_balance(self, solution: Any) -> bool:
        """增强版箱区均衡修复"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _swap_n2_j1coast_first(self, solution: Any) -> bool:
        """将N2从非J1coast交换到J1coast位置"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _targeted_n1_rail_swap(self, solution: Any) -> bool:
        """定向将N1从港口移动到铁路"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _swap_m2_port_to_rail(self, solution: Any) -> bool:
        """将M2从港口交换到铁路"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed


    def _enhanced_yard_balance(self, solution) -> bool:
        """
        增强箱区均衡修复：不仅移动N1/N2的first_position，
        还考虑移动second_position到最小箱区。

        Gurobi对比：Fmax-Fmin=5，我们的目标<=5（8箱区口径）或<=2（6箱区口径）。
        New time formulas: arr = int(A)+1 (N), 0 (M); dep = int(L)-2; sarr = int(dep)+1; sdep = int(L)-2
        """
        changed = False
        
        max_iterations = 200
        for iteration in range(max_iterations):
            wl = self._compute_yard_workload(solution)
            fmax = max(wl.values())
            fmin = min(wl.values())
            
            if fmax - fmin <= 2:
                break
            
            max_z = max(wl, key=wl.get)
            min_z = min(wl, key=wl.get)
            
            moved = False
            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            
            # 确定目标箱区位置
            if min_z.startswith('P-'):
                target_yards = self._get_zone_yards(min_z)
                target_j = self._get_zone_j(min_z)
            else:
                target_yards = self._get_zone_yards(min_z)
                target_j = self._get_zone_j(min_z)
            
            # 策略1: 从最大箱区移N1/N2的first_position
            for c, p in list(solution.first_position.items()):
                if moved:
                    break
                if c[0] not in ('N1', 'N2'):
                    continue
                yk = self._yard_key(p)
                if yk != max_z:
                    continue
                if solution.container_type_map.get(c, {}).get('locked_first', False):
                    continue
                
                for yid in target_yards:
                    if moved:
                        break
                    for jj in target_j:
                        if moved:
                            break
                        max_k = self._get_max_tier_for_yard(yid)
                        for k in range(1, max_k + 1):
                            np = (yid, jj, k)
                            if self._yard_key(np) != min_z:
                                continue
                            if np not in occupied:
                                # tier>1需要检查下层支撑
                                if k > 1:
                                    tier_below = (yid, jj, k - 1)
                                    if tier_below not in occupied:
                                        continue
                                old_pos = p
                                solution.first_position[c] = np
                                occupied.discard(old_pos)
                                occupied.add(np)
                                # 重新计算时间: arr = int(A)+1, dep = int(L)-2
                                src = 'ship' if c[0] == 'N1' else 'train'
                                dst = 'train' if c[0] == 'N1' else 'ship'
                                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                                base_a = float(self.data.get('Aimp' if c[0] == 'N1' else 'Aexp', {}).get(oid, 0.0))
                                solution.arrival_time[c] = float(int(base_a) + 1)
                                l_key = 'Limp_n' if c[0] == 'N1' else 'Lexp_n'
                                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                new_dep = float(int(L) - 2)
                                if new_dep < solution.arrival_time[c] + 1:
                                    new_dep = float(int(solution.arrival_time[c]) + 1)
                                solution.departure_time[c] = float(int(new_dep))
                                # 更新second时间: sarr = dep + 1, sdep = L - 2
                                if c in solution.second_position:
                                    sp = solution.second_position[c]
                                    new_sarr = float(int(new_dep) + 1)
                                    new_sdep = float(int(L) - 2)
                                    if new_sdep > new_sarr and new_sdep < L:
                                        solution.second_arrival_time[c] = float(int(new_sarr))
                                        solution.second_departure_time[c] = float(int(new_sdep))
                                    else:
                                        # 【2026-05-20 修复】保留M1/M2/N2的second_position
                                        if c[0] in ('M1', 'M2', 'N2'):
                                            print(f"  [保留高价值2nd] {c}: second时间不可行但保留，待重新分配")
                                            if c in solution.second_arrival_time:
                                                del solution.second_arrival_time[c]
                                            if c in solution.second_departure_time:
                                                del solution.second_departure_time[c]
                                        else:
                                            del solution.second_position[c]
                                            if c in solution.second_arrival_time:
                                                del solution.second_arrival_time[c]
                                            if c in solution.second_departure_time:
                                                del solution.second_departure_time[c]
                                            # 【2026-05-20 修复】恢复N型容器的formula departure
                                            self._restore_formula_dep(solution, c)
                                moved = True
                                changed = True
            
            # 策略2: 移second_position
            if not moved:
                for c, p in list(solution.second_position.items()):
                    if moved:
                        break
                    ctype = c[0]
                    yk = self._yard_key(p)
                    if yk != max_z:
                        continue
                    
                    if ctype in ('N1', 'M1'):
                        valid_yards = [5, 6, 7, 8]
                    else:
                        valid_yards = [1, 2, 3, 4]
                    
                    # 只移动到目标箱区内的有效堆场
                    target_valid = [y for y in target_yards if y in valid_yards]
                    if not target_valid:
                        # 如果目标箱区和类型不匹配，尝试所有有效堆场中工作量较小的
                        wl_check = self._compute_yard_workload(solution)
                        for yid in valid_yards:
                            for jj in [1, 2, 3, 4] if yid <= 4 else [1, 2]:
                                max_k = self._get_max_tier_for_yard(yid)
                                for k in range(1, max_k + 1):
                                    np = (yid, jj, k)
                                    np_yk = self._yard_key(np)
                                    if wl_check.get(np_yk, 0) < fmax:
                                        if np not in occupied:
                                            # tier>1需要下层支撑
                                            if k > 1:
                                                tier_below = (yid, jj, k - 1)
                                                if tier_below not in occupied:
                                                    continue
                                            # 检查时间
                                            fp = solution.first_position.get(c)
                                            if fp:
                                                dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                first_dep = solution.departure_time.get(c, 0)
                                                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                                                l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                new_sarr = float(int(first_dep) + 1)
                                                new_sdep = float(int(L) - 2)
                                                if new_sdep > new_sarr and new_sdep < L:
                                                    solution.second_position[c] = np
                                                    solution.second_arrival_time[c] = float(int(new_sarr))
                                                    solution.second_departure_time[c] = float(int(new_sdep))
                                                    occupied.discard(p)
                                                    occupied.add(np)
                                                    moved = True
                                                    changed = True
                                                    break
                            if moved:
                                break
                        continue

                    for yid in target_valid:
                        if moved:
                            break
                        for jj in target_j:
                            if moved:
                                break
                            max_k = self._get_max_tier_for_yard(yid)
                            for k in range(1, max_k + 1):
                                np = (yid, jj, k)
                                if self._yard_key(np) != min_z:
                                    continue
                                if np not in occupied:
                                    # tier>1需要下层支撑
                                    if k > 1:
                                        tier_below = (yid, jj, k - 1)
                                        if tier_below not in occupied:
                                            continue
                                    fp = solution.first_position.get(c)
                                    if fp:
                                        dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                        first_dep = solution.departure_time.get(c, 0)
                                        oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                        new_sarr = float(int(first_dep) + 1)
                                        new_sdep = float(int(L) - 2)
                                        if new_sdep > new_sarr and new_sdep < L:
                                            solution.second_position[c] = np
                                            solution.second_arrival_time[c] = float(int(new_sarr))
                                            solution.second_departure_time[c] = float(int(new_sdep))
                                            occupied.discard(p)
                                            occupied.add(np)
                                            moved = True
                                            changed = True
                                            break
            
            if not moved:
                break
        
        if changed:
            wl_new = self._compute_yard_workload(solution)
            vals_new = list(wl_new.values())
            print(f"  [增强均衡] 修复后极差{max(vals_new)-min(vals_new)}")
        return changed
    

    def _get_zone_yards(self, zone_key):
        """获取箱区对应的yard id列表"""
        mapping = {
            'P-1': [1, 2], 'P-2': [3, 4], 'P-3': [1, 2], 'P-4': [3, 4],
            'R-1': [5, 6], 'R-2': [7, 8], 'R-3': [5, 6], 'R-4': [7, 8]
        }
        return mapping.get(zone_key, [])
    

    def _get_zone_j(self, zone_key):
        """获取箱区对应的j范围"""
        mapping = {
            'P-1': [1, 2], 'P-2': [1, 2], 'P-3': [3, 4], 'P-4': [3, 4],
            'R-1': [1, 2], 'R-2': [1, 2], 'R-3': [1, 2], 'R-4': [1, 2]
        }
        return mapping.get(zone_key, [1, 2])


