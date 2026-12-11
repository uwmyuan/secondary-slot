import random
from typing import List
from solution import Solution
from .selection_heuristics import (
    first_position_preference_score as _first_pref_score_util,
    first_position_balanced_score as _first_balanced_score_util,
    second_position_distance_wait_score as _second_distance_wait_score_util,
    second_position_composite_score as _second_composite_score_util,
)


class SelectionMixin:
    def _is_position_free_in_window(self, position, start_time, end_time, solution: Solution, exclude_container=None, tier_constraint=True):
        """检查某个箱位在给定时间窗[start_time, end_time]内是否空闲（无占用冲突）。
        可选参数 exclude_container 用于在自检场景下排除自身占用。
        可选参数 tier_constraint：如果为True，检查tier-2位置时要求tier-1被占用。
        
        性能优化：先按位置过滤，再检查时间窗，避免遍历所有集装箱
        """
        # 检查垂直堆叠约束：如果是tier-2位置，tier-1必须有集装箱占用
        if tier_constraint and isinstance(position, tuple) and len(position) == 3 and position[2] == 2:
            tier1_pos = (position[0], position[1], 1)
            tier1_has_container = False
            for c, p in solution.first_position.items():
                if p == tier1_pos:
                    tier1_has_container = True
                    break
            if not tier1_has_container:
                return False  # tier-1为空，tier-2不能被占用

        # 性能优化：构建位置索引，只检查同位置的集装箱
        # 检查所有首箱位占用是否与时间窗冲突
        for c, pos in solution.first_position.items():
            if exclude_container is not None and c == exclude_container:
                continue
            if pos != position:
                continue
            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, float('inf'))
            # t+1 生效：占用区间视为 [arr+1, dep]
            arr_eff = arr + 1
            # 如果时间窗与有效占用区间有重叠，则不可用
            if not (end_time <= arr_eff or start_time >= dep):
                return False
        
        # 检查所有第二箱位占用是否与时间窗冲突
        for c, pos in solution.second_position.items():
            if exclude_container is not None and c == exclude_container:
                continue
            if pos != position:
                continue
            arr = solution.second_arrival_time.get(c, 0)
            dep = solution.second_departure_time.get(c, float('inf'))
            arr_eff = arr + 1
            # 同样应用 t+1 生效
            if not (end_time <= arr_eff or start_time >= dep):
                return False
        return True

    def _select_optimal_second_position(self, container, first_pos, available_positions,
                                       earliest_arrival, latest_departure, solution, yard_workload=None):
        """智能选择最优的第二箱位（新模型：2nd_arr = 1st_dep + 1, 2nd_dep = L - 2）"""
        first_departure = solution.departure_time[container]

        # 预筛：新模型中 2nd_arr = 1st_dep + 1, 需满足 2nd_arr <= L - 3
        if not available_positions:
            return None
        # 新模型: second_arrival = first_dep + 1, second_departure = L - 2
        # 可行性: first_dep + 1 <= L - 3 (即 first_dep <= L - 4)
        if first_departure + 1 > latest_departure - 3:
            return None
        feasible_candidates = []

        def _conflict_density_for_second(pos, start, end):
            count = 0
            for c, p in solution.first_position.items():
                if p == pos:
                    arr = solution.arrival_time.get(c, 0)
                    dep = solution.departure_time.get(c, 0)
                    arr_eff = arr + 1
                    if not (end <= arr_eff or start >= dep):
                        count += 1
            for c, p in solution.second_position.items():
                if p == pos:
                    arr = solution.second_arrival_time.get(c, 0)
                    dep = solution.second_departure_time.get(c, 0)
                    arr_eff = arr + 1
                    if not (end <= arr_eff or start >= dep):
                        count += 1
            return float(count)

        def _find_earliest_free(pos, base_arrival):
            start = max(base_arrival, earliest_arrival)
            end_limit = latest_departure - 2.0
            if start + 1.0 > latest_departure:
                return None
            step = 0.5
            t = start
            max_steps = 40
            steps = 0
            while t <= end_limit and steps <= max_steps:
                if self._is_position_free_in_window(pos, t, t + 1.0, solution):
                    return t
                t += step
                steps += 1
            return None

        for pos in available_positions:
            # 新模型: base_arrival = first_dep + 1
            transport_distance = self._get_distance(first_pos, pos)

            base_arrival = first_departure + 1
            # 优先尝试直接时间窗，否则滑动搜索到最早可行时刻
            direct_arrival = max(base_arrival, earliest_arrival)
            free_arrival = None
            if direct_arrival + 1.0 <= latest_departure:
                if self._is_position_free_in_window(pos, direct_arrival, direct_arrival + 1.0, solution):
                    free_arrival = direct_arrival
                else:
                    free_arrival = _find_earliest_free(pos, base_arrival)
            if free_arrival is None:
                continue

            wait_penalty = max(0.0, free_arrival - base_arrival)
            yard_key = self._yard_key(pos)
            yard_factor = yard_workload.get(yard_key, 0) if isinstance(yard_workload, dict) else 0
            group_a = (yard_workload.get("R-1", 0) + yard_workload.get("R-2", 0)) if isinstance(yard_workload, dict) else 0
            group_b = (yard_workload.get("R-3", 0) + yard_workload.get("R-4", 0)) if isinstance(yard_workload, dict) else 0
            group_penalty = 0.0
            if isinstance(pos, tuple) and pos[0] > 4:
                r_idx = pos[0] - 4
                if r_idx in (1, 2):
                    diff = float(max(0, group_a - group_b))
                    base = diff ** 2 * float(getattr(self, 'yard_balance_penalty_weight', 1.0))
                    agg = 1.0 + (diff - 1.0) * 1.5 if diff >= 2.0 else 1.0
                    group_penalty = base * agg
                elif r_idx in (3, 4):
                    diff = float(max(0, group_b - group_a))
                    base = diff ** 2 * float(getattr(self, 'yard_balance_penalty_weight', 1.0))
                    agg = 1.0 + (diff - 1.0) * 1.5 if diff >= 2.0 else 1.0
                    group_penalty = base * agg
            inst = yard_workload.get("P-1", 0) if isinstance(yard_workload, dict) else 0
            cal = yard_workload.get("P-2", 0) if isinstance(yard_workload, dict) else 0
            eq = yard_workload.get("P-3", 0) if isinstance(yard_workload, dict) else 0
            p4 = yard_workload.get("P-4", 0) if isinstance(yard_workload, dict) else 0
            g12 = group_a
            g34 = group_b
            current_values = [inst, cal, eq, p4, g12, g34]
            current_range = float(max(current_values) - min(current_values)) if current_values else 0.0
            if pos[0] <= 4:
                idx = pos[0]
                if idx == 1:
                    inst += 1
                elif idx == 2:
                    cal += 1
                elif idx == 3:
                    eq += 1
                elif idx == 4:
                    p4 += 1
            else:
                r_idx2 = pos[0] - 4
                if r_idx2 in (1, 2):
                    g12 += 1
                elif r_idx2 in (3, 4):
                    g34 += 1
            after_values = [inst, cal, eq, p4, g12, g34]
            after_range = float(max(after_values) - min(after_values)) if after_values else 0.0
            range_soft = (after_range ** 2) * float(getattr(self, 'yard_balance_penalty_weight', 1.0)) * 0.5
            range_hard = max(0.0, after_range - 1.0) * float(getattr(self, 'yard_balance_penalty_weight', 1.0)) * 400.0
            range_penalty = range_soft + range_hard
            conflict_penalty = _conflict_density_for_second(pos, free_arrival, latest_departure) * float(getattr(self, 'yard_balance_penalty_weight', 1.0)) * 40.0
            score = _second_composite_score_util(transport_distance, yard_factor, wait_penalty, group_penalty, range_penalty, conflict_penalty)
            feasible_candidates.append((score, yard_factor, wait_penalty, transport_distance, random.random(), pos))

        if not feasible_candidates:
            return None

        # 选择评分最优候选，兼顾负载与等待
        best_tuple = min(feasible_candidates, key=lambda t: (t[0], t[1], t[2], t[3], t[4]))
        best_position = best_tuple[5]
        return best_position

    def _select_optimal_first_position(self, container_type, available_positions,
                                      earliest_arrival, latest_departure, yard_workload=None, solution: Solution=None, orig_id: int=None,
                                      global_position_usage=None):
        """智能选择最优的第一箱位，强化堆场均衡评分并加入6键极差>1硬惩罚。
        说明：
        - 默认优先按类别选择（N2/M2偏好港口，N1/M1偏好铁路）。
        - 使用均衡评分工具，综合堆场局部负载、铁路分组差异与6键聚合极差约束。
        - 若未提供 yard_workload，则回退为偏好评分。
        - global_position_usage: 全局位置使用计数器，限制同一位置重复使用
        """
        if not available_positions:
            return None

        if len(available_positions) == 1:
            return available_positions[0]

        # 使用全局位置使用计数器过滤掉过度使用的位置
        if global_position_usage is not None:
            # 限制同一位置最多使用2次
            filtered_positions = [p for p in available_positions if global_position_usage.get(p, 0) < 2]
            if filtered_positions:
                available_positions = filtered_positions

        # 类别偏好：出口(N2/M2)偏好港口；进口(N1/M1)偏好铁路
        prefer_port = container_type in ['N2', 'M2']
        target_positions = [pos for pos in available_positions if (isinstance(pos, tuple) and len(pos) >= 1 and (pos[0] <= 4) == prefer_port)]
        if not target_positions:
            target_positions = available_positions

        # 若有当前堆场作业量，使用均衡评分；否则回退为偏好评分
        use_balance = isinstance(yard_workload, dict)
        best_position = None
        best_score = float('inf')

        def _conflict_density_for_pos(pos):
            if solution is None:
                return 0.0
            # 若提供原始ID，使用新模型公式时刻窗口 [A+1, A+2]
            start = earliest_arrival
            end = latest_departure
            try:
                if orig_id is not None:
                    if container_type == 'N1':
                        A = float(self.data.get('Aimp', {}).get(orig_id, earliest_arrival))
                    elif container_type == 'N2':
                        A = float(self.data.get('Aexp', {}).get(orig_id, earliest_arrival))
                    elif container_type in ('M1', 'M2'):
                        A = 0
                    else:
                        A = earliest_arrival
                    # 新模型: arr = A + 1 (N类) 或 0 (M类)
                    if container_type in ('M1', 'M2'):
                        t_form = 0
                    else:
                        t_form = int(A) + 1
                    start = float(t_form)
                    end = float(t_form) + 1.0
            except Exception:
                start = earliest_arrival
                end = latest_departure
            count = 0
            for c, p in solution.first_position.items():
                if p == pos:
                    arr = solution.arrival_time.get(c, 0)
                    dep = solution.departure_time.get(c, 0)
                    arr_eff = arr + 1
                    if not (end <= arr_eff or start >= dep):
                        count += 1
            for c, p in solution.second_position.items():
                if p == pos:
                    arr = solution.second_arrival_time.get(c, 0)
                    dep = solution.second_departure_time.get(c, 0)
                    arr_eff = arr + 1
                    if not (end <= arr_eff or start >= dep):
                        count += 1
            return float(count)

        def _coast_ratio_penalty(pos):
            if solution is None:
                return 0.0
            if container_type not in ['N2']:
                return 0.0
            if not (isinstance(pos, tuple) and pos[0] <= 4):
                return 0.0
            J1coast = set(int(x) for x in (solution.alns.data.get('J1coast') or [])) if hasattr(solution, 'alns') else set(int(x) for x in (self.data.get('J1coast') or []))
            coast = 0
            noncoast = 0
            for c, p in solution.first_position.items():
                if solution.get_container_type(c) != 'N2':
                    continue
                if not (isinstance(p, tuple) and p[0] <= 4):
                    continue
                if int(p[1]) in J1coast:
                    coast += 1
                else:
                    noncoast += 1
            need_coast = 1 if coast < noncoast else 0
            if need_coast and (int(pos[1]) not in J1coast):
                return float(getattr(self, 'yard_balance_penalty_weight', 1.0)) * 200.0
            return 0.0

        for pos in target_positions:
            if use_balance:
                try:
                    score = _first_balanced_score_util(
                        pos,
                        prefer_port,
                        yard_workload or {},
                        float(getattr(self, 'yard_balance_penalty_weight', 1.0)),
                    )
                except Exception:
                    # 安全回退至偏好评分
                    score = _first_pref_score_util(container_type, pos)
            else:
                score = _first_pref_score_util(container_type, pos)
            conflict_penalty = _conflict_density_for_pos(pos) * float(getattr(self, 'yard_balance_penalty_weight', 1.0)) * 200.0
            ratio_penalty = _coast_ratio_penalty(pos)
            score = float(score) + float(conflict_penalty) + float(ratio_penalty)
            # 垂直堆叠惩罚：tier-2/3且同栈tier-1离开太早
            if isinstance(pos, tuple) and len(pos) == 3 and pos[2] > 1 and solution is not None:
                tier1_p = (pos[0], pos[1], 1)
                found_tier1 = False
                for t1_c, t1_p_actual in solution.first_position.items():
                    if t1_p_actual == tier1_p:
                        found_tier1 = True
                        t1_dep = solution.departure_time.get(t1_c, 100)
                        # 如果tier-1是M型且有second_position（将使用early departure）
                        t1_has_second = t1_c in solution.second_position
                        if t1_has_second:
                            score += 8000.0  # 强惩罚：M型early departure会导致tier-1空悬
                        elif t1_dep < latest_departure - 0.01:
                            score += 5000.0  # 强惩罚：tier-1离开早于N的离开
                        break
                if not found_tier1:
                    # 检查second_position中是否有tier-1的容器
                    for t1_c, t1_p_actual in solution.second_position.items():
                        if t1_p_actual == tier1_p:
                            found_tier1 = True
                            t1_dep = solution.second_departure_time.get(t1_c, 100)
                            t1_arr = solution.second_arrival_time.get(t1_c, 0)
                            if t1_dep < latest_departure - 0.01:
                                score += 5000.0
                            break
                if not found_tier1:
                    score += 10000.0  # 极强惩罚：tier-1无箱，上层不能用
            if score < best_score:
                best_score = score
                best_position = pos

        return best_position if best_position else target_positions[0]
