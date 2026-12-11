"""
Repair算子增强MixIn

包含方法：
- _ratio_balancing_repair() - 比例平衡Repair (实现版)

注: tier_aware_repair, second_position_benefit_repair, gurobi_joint_repair 已删除 (Ghost算子)
"""
from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class RepairOpsEnhancedMixin:
    """Repair算子增强MixIn"""
    
    def _apply_repair_operator(self, solution: Solution, operator: str):
        """扩展repair操作，动态调度 + 位置冲突消毒"""
        if hasattr(self, f"_{operator}_repair"):
            getattr(self, f"_{operator}_repair")(solution)
        else:
            super()._apply_repair_operator(solution, operator)
        # 统一位置冲突消毒（所有repair算子后执行）
        self._sanitize_position_time_conflicts(solution)

    def _ratio_balancing_repair(self, solution: Solution):
        """
        比例平衡Repair算子 - 分配未分配N型容器以修复比例
        N1优先铁路，N2优先J1coast。同时计算到达/离开时间。
        
        【2026-05-25】增强：插入时检查同栈departure冲突和tier覆盖安全
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        all_n1 = [c for c in solution.container_type_map if c[0] == 'N1']
        all_n2 = [c for c in solution.container_type_map if c[0] == 'N2']
        unas_n1 = [c for c in all_n1 if c not in solution.first_position]
        unas_n2 = [c for c in all_n2 if c not in solution.first_position]
        if not unas_n1 and not unas_n2:
            return
        n1_rail = sum(1 for c, p in solution.first_position.items() if isinstance(p, tuple) and c[0] == 'N1' and p[0] > 4)
        n1_port = sum(1 for c, p in solution.first_position.items() if isinstance(p, tuple) and c[0] == 'N1' and p[0] <= 4)
        n2_coast = sum(1 for c, p in solution.first_position.items() if isinstance(p, tuple) and c[0] == 'N2' and p[0] <= 4 and p[1] in [1, 2])
        n2_port = sum(1 for c, p in solution.first_position.items() if isinstance(p, tuple) and c[0] == 'N2' and p[0] <= 4)
        
        n1_need_rail = max(0, n1_port - n1_rail)
        n2_need_coast = max(0, int(n2_port * 0.5) - n2_coast)
        
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        def _is_same_stack_departure_safe(pos, candidate_dep, exclude_container=None):
            """检查在pos插入后不会造成同栈departure冲突"""
            for c, p in solution.first_position.items():
                if c == exclude_container:
                    continue
                if p[0] == pos[0] and p[1] == pos[1]:  # 同栈
                    existing_dep = solution.departure_time.get(c, 0)
                    if abs(candidate_dep - existing_dep) < C:
                        return False
            for c, p in solution.second_position.items():
                if c == exclude_container:
                    continue
                if p[0] == pos[0] and p[1] == pos[1]:  # 同栈
                    existing_dep = solution.second_departure_time.get(c, 0)
                    if abs(candidate_dep - existing_dep) < C:
                        return False
            return True
        
        def _assign_with_times(container, target_yards, preferred_js=None):
            """分配容器到最佳位置并设置到达/离开时间（增强安全检查）"""
            ctype = container[0]
            oid = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(ctype, oid)
            for yid in target_yards:
                js = preferred_js if preferred_js else ([1, 2, 3, 4] if yid <= 4 else [1, 2])
                for jj in js:
                    for tier in self._get_ks(yid):
                        pos = (yid, jj, tier)
                        if pos in occupied:
                            continue
                        
                        if ctype == 'N1':
                            d_port = self.data.get('Dship_to_p', {}).get((yid if yid <= 4 else yid - 4, jj), 0)
                            d_rail = self.data.get('Dship_to_r', {}).get((yid if yid <= 4 else yid - 4, jj), 0)
                            base_a = float(self.data.get('Aimp', {}).get(oid, earliest))
                            n_a = int(base_a) + 1
                            dst1 = self._get_distance(pos, 'train')
                            Lv = float(self.data.get('Limp_n', {}).get(oid, 100.0))
                            n_d = int(Lv) - 2
                        else:
                            base_a = float(self.data.get('Aexp', {}).get(oid, earliest))
                            n_a = int(base_a) + 1
                            dst1 = self._get_distance(pos, 'ship')
                            Lv = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
                            n_d = int(Lv) - 2

                        if n_d <= n_a or n_d >= Lv:
                            continue
                        
                        # 【2026-05-25】安全检查1: 同栈departure冲突
                        if not _is_same_stack_departure_safe(pos, n_d, container):
                            continue
                        
                        # 【2026-05-25】安全检查2: tier-2/3需要tier-1支撑
                        if tier >= 2:
                            tier1_pos = (yid, jj, 1)
                            if tier1_pos not in occupied:
                                continue  # tier-1空，不能放tier-2/3
                            # 检查tier-1是否覆盖当前容器的时间
                            tier1_cover = False
                            for c, p in solution.first_position.items():
                                if p == tier1_pos:
                                    t1_arr = solution.arrival_time.get(c, 0)
                                    t1_dep = solution.departure_time.get(c, 100)
                                    if t1_arr <= n_a + 0.01 and t1_dep >= n_d - 0.01:
                                        tier1_cover = True
                                        break
                            for c, p in solution.second_position.items():
                                if p == tier1_pos:
                                    t1_arr = solution.second_arrival_time.get(c, 0)
                                    t1_dep = solution.second_departure_time.get(c, 100)
                                    if t1_arr <= n_a + 0.01 and t1_dep >= n_d - 0.01:
                                        tier1_cover = True
                                        break
                            if not tier1_cover:
                                continue  # tier-1不覆盖，不能放tier-2/3
                        
                        # 所有检查通过，分配
                        solution.first_position[container] = pos
                        solution.arrival_time[container] = float(int(n_a))
                        solution.departure_time[container] = float(int(n_d))
                        occupied.add(pos)
                        return True
            return False
        
        for c in unas_n1[:n1_need_rail]:
            _assign_with_times(c, [5, 6, 7, 8])
        for c in unas_n2[:n2_need_coast]:
            _assign_with_times(c, [1, 2, 3, 4], [1, 2])
        remaining = [c for c in unas_n1 + unas_n2 if c not in solution.first_position]
        for c in remaining:
            ctype = c[0]
            target_yards = [5, 6, 7, 8, 1, 2, 3, 4] if ctype == 'N1' else [1, 2, 3, 4, 5, 6, 7, 8]
            _assign_with_times(c, target_yards)
