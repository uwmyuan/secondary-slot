
"""

容器移动增强MixIn



包含方法：

- _move_to_available_tier1() - 移动到可用tier-1

- _try_release_and_fill() - 释放并填充

- _restore_normal_departure_for_no_second() - 恢复无第二箱位的正常离开

- _fill_vacated_lower_tiers() - 填充空下层

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class MovementMixin:
    """容器移动增强MixIn"""
    
    def _move_to_available_tier1(self, solution: Any, container: Any, 
                                    current_pos: Tuple, exclude_stack: Optional[Tuple] = None) -> bool:
        """移动容器到可用tier-1位置"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return False
    
    def _try_release_and_fill(self, solution: Any, container: Any, 
                                     pos: Tuple, formula_dep: float, C: float, v: float) -> bool:
        """尝试释放容器并填充空位"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return False
    
    def _restore_normal_departure_for_no_second(self, solution: Any) -> None:
        """恢复无第二箱位容器的正常离开时间"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        pass
    
    def _fill_vacated_lower_tiers(self, solution: Any) -> bool:
        """填充被释放的下层位置"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return False


    def _swap_n2_j1coast_first(self, solution: Solution) -> bool:
        """
        N2 J1coast比例修复：【新增·直接swap first位置】
        
        直接swap N2 first位置从non-J1coast到J1coast，避免second_position堆叠问题。
        这是first-position交换，直接修改约束(2)中J1coast计数。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 统计当前N2分布
        n2_coast = []  # N2 at J1coast
        n2_notcoast = []  # N2 at port non-J1coast
        for c, p in solution.first_position.items():
            if c[0] != 'N2' or not isinstance(p, tuple):
                continue
            if p[0] > 4:
                continue
            if p[1] in [1, 2]:
                n2_coast.append(c)
            else:
                n2_notcoast.append(c)
        
        coast_cnt = len(n2_coast)
        notcoast_cnt = len(n2_notcoast)
        port_cnt = coast_cnt + notcoast_cnt
        
        need_coast = max(0, int(math.ceil(port_cnt * 0.5)) - coast_cnt)
        if need_coast <= 0:
            return False
        
        print(f"  [N2-Swap] coast={coast_cnt}, port={port_cnt}, ratio={coast_cnt/port_cnt:.2f}, need={need_coast}")
        moved = 0
        
        occupied = set(solution.first_position.values())
        
        for nc in n2_notcoast:
            if moved >= need_coast:
                break
            fp = solution.first_position[nc]
            oid = solution.container_type_map.get(nc, {}).get('original_id', nc[1])
            earliest, latest = self._get_time_window('N2', oid)
            
            for yid in [1, 2, 3, 4]:  # port yards
                for jj in [1, 2]:  # J1coast only
                    for tier in self._get_ks(yid):
                        np = (yid, jj, tier)
                        if np in occupied:
                            continue
                        
                        base_a = float(self.data.get('Aexp', {}).get(oid, earliest))
                        n_a = int(base_a) + 1
                        dst = self._get_distance(np, 'ship')
                        Lv = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
                        n_d = int(Lv) - 2

                        if n_d <= n_a or n_d >= Lv:
                            continue
                        
                        # tier>1 need tier-1 support
                        if tier > 1:
                            t1p = (yid, jj, 1)
                            t1_ok = False
                            # 【v37】延迟模型C24检查: 下层有效占用[arr_l+1, dep_l+1) 需覆盖上层[arr+1, dep+1)
                            for c2, cal in solution.first_position.items():
                                if cal == t1p:
                                    t1a = solution.arrival_time.get(c2, 0)
                                    t1d = solution.departure_time.get(c2, 200)
                                    # Delay model: lower [t1a+1, t1d+1) covers upper [n_a+1, n_d+1)
                                    if t1a + 1 <= n_a + 1 + 0.01 and t1d + 1 >= n_d + 1 - 0.01:
                                        t1_ok = True
                                        break
                            if not t1_ok:
                                continue
                        
                        solution.first_position[nc] = np
                        solution.arrival_time[nc] = float(int(n_a))
                        solution.departure_time[nc] = float(int(n_d))
                        occupied.add(np)
                        moved += 1
                        print(f"  [N2-Swap] N2[{nc[1]}]: {fp} → {np} (J1coast)")
                        break
                    if fp != solution.first_position.get(nc):
                        break
                if fp != solution.first_position.get(nc):
                    break
        
        return moved > 0


    def _targeted_n1_rail_swap(self, solution: Solution) -> bool:
        """
        目标化N1铁路比例修复：【新增】
        
        采用swap方式而非destroy-repair，避免产生大量堆叠违反。
        找到一个在港口的N1和一个在铁路的N1（或其他可交换的位置），
        直接交换它们的位置和时间。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        n1_port = []  # N1 at port
        n1_rail = []  # N1 at rail
        for c, p in solution.first_position.items():
            if c[0] != 'N1' or not isinstance(p, tuple):
                continue
            if p[0] <= 4:
                n1_port.append(c)
            else:
                n1_rail.append(c)
        
        n1_port_cnt = len(n1_port)
        n1_rail_cnt = len(n1_rail)
        need_move = max(0, n1_port_cnt - n1_rail_cnt)  # N1 port > rail, need to move
        
        if need_move <= 0:
            return False
        
        print(f"  [N1Swap] 当前: port={n1_port_cnt}, rail={n1_rail_cnt}, need_move={need_move}")
        moved = 0
        
        for nc in n1_port:
            if moved >= need_move:
                break
            fp = solution.first_position[nc]
            oid = solution.container_type_map.get(nc, {}).get('original_id', nc[1])
            earliest, latest = self._get_time_window('N1', oid)
            
            occupied = set(solution.first_position.values())
            
            for yid in [5, 6, 7, 8]:  # rail yards
                for jj in [1, 2]:
                    for tier in self._get_ks(yid):
                        np = (yid, jj, tier)
                        if np in occupied:
                            continue
                        
                        # Calculate new times at rail
                        base_a = float(self.data.get('Aimp', {}).get(oid, earliest))
                        n_a = int(base_a) + 1
                        dst = self._get_distance(np, 'train')
                        Lv = float(self.data.get('Limp_n', {}).get(oid, 100.0))
                        n_d = int(Lv) - 2

                        if n_d > n_a and n_d < Lv:
                            # Check stacking: if tier > 1, need tier-1 support (delay model)
                            if tier > 1:
                                t1p = (yid, jj, 1)
                                t1_ok = False
                                # 【v37】延迟模型C24检查
                                for c2, cal in solution.first_position.items():
                                    if cal == t1p:
                                        t1a = solution.arrival_time.get(c2, 0)
                                        t1d = solution.departure_time.get(c2, 200)
                                        if t1a + 1 <= n_a + 1 + 0.01 and t1d + 1 >= n_d + 1 - 0.01:
                                            t1_ok = True
                                            break
                                if not t1_ok:
                                    continue
                            
                            solution.first_position[nc] = np
                            solution.arrival_time[nc] = float(int(n_a))
                            solution.departure_time[nc] = float(int(n_d))
                            occupied.add(np)
                            moved += 1
                            print(f"  [N1Swap] N1[{nc[1]}]: {fp} → {np}")
                            break
                    if nc in solution.first_position and fp != solution.first_position.get(nc):
                        break
                if nc in solution.first_position and fp != solution.first_position.get(nc):
                    break
        
        return moved > 0


    def _move_to_available_tier1(self, solution, container, current_pos, exclude_stack=None):
        """将容器移到其他位置的tier-1 - 辅助方法"""
        # M1/M2 的 first_position 永远不可移动
        if container[0] in ('M1', 'M2'):
            return False
            
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        ctype = container[0]
        
        # 确定目标范围
        if ctype in ('N1', 'M1'):
            target_yards = list(range(1, 9))  # 所有堆场
        else:  # N2, M2
            target_yards = list(range(1, 9))
        
        for yid in target_yards:
            js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
            for jj in js:
                if exclude_stack and (yid, jj) == exclude_stack:
                    continue
                new_pos = (yid, jj, 1)
                if new_pos not in occupied:
                    solution.first_position[container] = new_pos
                    return True
        return False


    def _try_release_and_fill(self, solution, container, pos, formula_dep, C, v) -> bool:
        """
        "释放-填充"策略：当M1/M2恢复departure后同栈上层悬空时，
        尝试将一个N型容器填充到该M1/M2的位置，确保上层覆盖。
        
        核心思路（模拟Gurobi）：
        1. M1/M2使用early departure离开tier-1后，tier-1被"释放"
        2. 将一个N型容器移到该tier-1位置
        3. N型的departure覆盖同栈上层的时间
        
        改进v2：也处理M1/M2使用early departure期间的悬空问题
        - 当M1在tier-1使用early dep(如dep=3)，在t=3到t=formula_dep期间上层无覆盖
        - 尝试将N型容器填充到同栈的tier-1位置，时间窗覆盖early dep到上层departure
        
        Args:
            solution: 当前解
            container: 需要恢复departure的M1/M2容器
            pos: 该容器的位置(yard, j, tier)
            formula_dep: 恢复后的departure时间
            C, v: 参数
            
        Returns:
            True如果成功填充，False如果无法填充
        """
        stack_key = (pos[0], pos[1])
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # 收集同栈上层容器的最大departure时间
        max_upper_dep = 0
        min_upper_arr = float('inf')
        upper_containers = []
        for other_c, other_p in solution.first_position.items():
            if other_c == container:
                continue
            if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > pos[2]:
                other_dep = solution.departure_time.get(other_c, 0)
                other_arr = solution.arrival_time.get(other_c, 0)
                if other_dep > max_upper_dep:
                    max_upper_dep = other_dep
                if other_arr < min_upper_arr:
                    min_upper_arr = other_arr
                upper_containers.append((other_c, other_arr, other_dep))
        for other_c, other_p in solution.second_position.items():
            if other_c == container:
                continue
            if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > pos[2]:
                other_dep = solution.second_departure_time.get(other_c, 0)
                other_arr = solution.second_arrival_time.get(other_c, 0)
                if other_dep > max_upper_dep:
                    max_upper_dep = other_dep
                if other_arr < min_upper_arr:
                    min_upper_arr = other_arr
                upper_containers.append((other_c, other_arr, other_dep))
        
        if not upper_containers:
            return False  # 无上层容器，不需要填充
        
        # 寻找可以填充的N型容器
        # 条件：N型的departure >= max_upper_dep（覆盖所有上层）
        # N型不能有second_position（移动会影响太大）
        best_filler = None
        best_filler_score = float('inf')
        
        for fc, fp_pos in solution.first_position.items():
            if fc[0] not in ('N1', 'N2'):
                continue
            if fc in solution.second_position:
                continue  # 已有second，移动影响太大
            if not isinstance(fp_pos, tuple):
                continue
            if fp_pos == pos:
                continue  # 已经在该位置
            
            # 检查N型放到pos后的departure是否能覆盖上层
            dst_fc = 'train' if fc[0] == 'N1' else 'ship'
            d_dst_fc = self._get_distance(pos, dst_fc)
            oid_fc = solution.container_type_map.get(fc, {}).get('original_id', fc[1])
            l_key_fc = 'Limp_n' if fc[0] == 'N1' else 'Lexp_n'
            L_fc = float(self.data.get(l_key_fc, {}).get(oid_fc, 100.0))
            new_dep_fc = int(L_fc) - 2

            # 新的arrival时间
            src_fc = 'ship' if fc[0] == 'N1' else 'train'
            base_a = float(self.data.get('Aimp' if fc[0] == 'N1' else 'Aexp', {}).get(oid_fc, 0.0))
            new_arr_fc = int(base_a) + 1

            # 检查新位置时间可行性
            if new_dep_fc <= new_arr_fc:
                continue
            if new_dep_fc >= L_fc:
                continue
            
            # 【v37】延迟模型C24: 填充器有效占用[new_arr+1, new_dep+1)需覆盖所有上层有效占用
            # 需满足: new_arr+1 <= min_upper_arr+1 (覆盖最早到达) AND new_dep+1 >= max_upper_dep+1 (覆盖最晚离开)
            if new_dep_fc + 1 < max_upper_dep + 1 - 0.01:
                continue
            if new_arr_fc + 1 > min_upper_arr + 1 + 0.01:
                continue
            
            # 检查N型的arrival是否足够早（在M1/M2 early dep之前到达）
            # 理想情况：N型在M1/M2离开前到达，无缝覆盖
            current_dep = solution.departure_time.get(container, 0)
            if new_arr_fc > current_dep + 1:
                # N型到达太晚，在M1/M2离开后才有覆盖
                # 但只要N型最终覆盖了上层，也可以接受（部分时间仍有违反）
                pass  # 仍然允许，只是不是最优
            
            # 检查该位置是否可用（时间窗不重叠）
            if not self._is_position_time_available(solution, pos, new_arr_fc, new_dep_fc, exclude_container=fc):
                continue
            
            # 评分：优先departure覆盖范围刚好够的（避免浪费大departure的容器）
            # 同时优先arrival早的（更早覆盖上层）
            arr_penalty = max(0, new_arr_fc - current_dep) * 2  # arrival晚于M1离开的惩罚
            score = abs(new_dep_fc - max_upper_dep) + self._get_distance(fp_pos, pos) * 0.1 + arr_penalty
            if score < best_filler_score:
                best_filler_score = score
                best_filler = (fc, fp_pos, new_arr_fc, new_dep_fc)
        
        if best_filler:
            fc, old_pos, new_arr, new_dep = best_filler
            # 执行填充：将N型移到pos
            occupied.discard(old_pos)
            solution.first_position[fc] = pos
            occupied.add(pos)
            solution.arrival_time[fc] = float(int(new_arr))
            solution.departure_time[fc] = float(int(new_dep))
            print(f"  [释放-填充] {fc}: {old_pos} -> {pos}, dep={new_dep:.1f} (覆盖上层dep={max_upper_dep:.1f})")
            return True
        
        return False


    def _swap_m2_port_to_rail(self, solution) -> bool:
        # 【2026-05-27】禁用：M2初始箱位为不可变约束，不允许移动 first_position
        return False
        """  # 原始文档保留但不再执行
        M2港口→铁路位置交换算子（Gurobi关键策略）。
        
        问题：当前大部分M2在港口首箱位，无法分配港口second_position。
        Gurobi最优解中M2-3/4/6/11/12在铁路首箱位，分配了港口second。
        
        策略：
        1. 找到在港口首箱位且无second_position的M2
        2. 将其移到铁路空位
        3. 然后为该M2分配港口second_position（使用early departure）
        
        Returns:
            bool: 是否有任何改变
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # 收集港口M2（无second的）
        port_m2_no_second = []
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M2':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue  # 已在铁路
            if c in solution.second_position:
                continue  # 已有second
            port_m2_no_second.append((c, fp))
        
        if not port_m2_no_second:
            return False
        
        # 收集铁路M2数量
        rail_m2_count = sum(1 for c, fp in solution.first_position.items() 
                           if c[0] == 'M2' and isinstance(fp, tuple) and fp[0] > 4)
        
        # Gurobi有5个铁路M2，目标是达到5个
        target_rail_m2 = 5
        need_swap = max(0, target_rail_m2 - rail_m2_count)
        
        if need_swap == 0:
            return False
        
        swapped_count = 0
        # 跟踪已处理的铁路栈位
        processed_rail_stacks = set()
        # 收集已在铁路的M2的栈位
        for c, fp in solution.first_position.items():
            if c[0] == 'M2' and isinstance(fp, tuple) and fp[0] > 4:
                processed_rail_stacks.add((fp[0], fp[1]))
        
        for c, fp in port_m2_no_second:
            if swapped_count >= need_swap:
                break
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            
            # 找铁路空位（tier-1优先）
            best_rail_pos = None
            best_rail_score = float('inf')
            
            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    rail_stack = (ri, rj)
                    if rail_stack in processed_rail_stacks:
                        continue  # 避免同栈M2冲突
                    for rk in [1, 2]:
                        rp = (ri, rj, rk)
                        if rp in occupied:
                            continue
                        # tier-2需要tier-1支撑
                        if rk == 2:
                            tier1 = (ri, rj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        # 计算移到铁路后的departure
                        d_dst = self._get_distance(rp, 'ship')
                        formula_dep = int(L) - 2
                        min_dep = 1
                        if formula_dep < min_dep:
                            formula_dep = min_dep
                        
                        # 评分：距离近的优先，tier-1优先
                        tier_penalty = 0 if rk == 1 else 50
                        score = self._get_distance(fp, rp) + tier_penalty
                        if score < best_rail_score:
                            best_rail_score = score
                            best_rail_pos = rp
                            best_rail_dep = formula_dep
            
            if not best_rail_pos:
                continue
            
            # 执行交换：M2从港口移到铁路
            old_pos = solution.first_position[c]
            occupied.discard(old_pos)
            solution.first_position[c] = best_rail_pos
            occupied.add(best_rail_pos)
            solution.departure_time[c] = float(int(best_rail_dep))
            processed_rail_stacks.add((best_rail_pos[0], best_rail_pos[1]))
            
            # 现在尝试为该M2分配港口second_position
            best_port_sp = None
            best_port_score = float('inf')
            best_port_dep = None
            
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in [1, 2]:
                        pp = (pi, pj, pk)
                        if pp in occupied:
                            continue
                        if pk == 2:
                            tier1 = (pi, pj, 1)
                            if tier1 not in occupied:
                                continue
                        
                        d_mid = self._get_distance(best_rail_pos, pp)
                        d_dst = self._get_distance(pp, 'ship')
                        
                        # 新模型: max_dep = L-4, min_dep = 1 (M类)
                        max_dep = int(L) - 4
                        min_dep_sp = 1

                        if max_dep < min_dep_sp:
                            continue

                        feasible_dep = min_dep_sp
                        sarr = feasible_dep + 1
                        sdep = int(L) - 2

                        if sdep <= sarr:
                            continue
                        if sdep >= L:
                            continue
                        
                        tier_penalty = 0 if pk == 1 else 50
                        score = d_mid + d_dst + tier_penalty
                        if score < best_port_score:
                            best_port_score = score
                            best_port_sp = pp
                            best_port_dep = feasible_dep
            
            if best_port_sp:
                # 检查时间窗不重叠
                # 新模型: sarr = dep+1, sdep = L-2
                sarr_check = float(int(best_port_dep + 1))
                sdep_check = float(int(L - 2))
                if self._is_position_time_available(solution, best_port_sp, sarr_check, sdep_check, exclude_container=c):
                    solution.second_position[c] = best_port_sp
                    solution.departure_time[c] = float(int(best_port_dep))
                    solution.second_arrival_time[c] = float(int(best_port_dep + 1))
                    solution.second_departure_time[c] = float(int(L - 2))
                    occupied.add(best_port_sp)
                    print(f"  [M2交换] {c}: {old_pos} -> 铁路{best_rail_pos} + 港口second={best_port_sp}, dep={best_port_dep:.1f}")
                else:
                    print(f"  [M2交换] {c}: {old_pos} -> 铁路{best_rail_pos} (无港口second, 时间冲突)")
            else:
                print(f"  [M2交换] {c}: {old_pos} -> 铁路{best_rail_pos} (无可用港口second)")
            
            swapped_count += 1
            changed = True
        
        if swapped_count > 0:
            print(f"  [M2交换] 共交换 {swapped_count} 个M2到铁路")
        return changed


