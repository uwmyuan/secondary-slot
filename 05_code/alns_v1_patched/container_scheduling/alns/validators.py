from typing import Dict, List, Tuple, Any
from solution import Solution


class ConstraintValidatorsMixin:
    def _validate_second_position_rules(self, solution: Solution) -> List[Tuple[Tuple[str, int], str]]:
        """
        校验第二箱位分配规则（约束3-6）。
        返回违反列表：(container, message)
        
        约束(3): N1 - 初始港口→第二箱位只能铁路；初始铁路→不能有第二箱位
        约束(4): M1 - 同上
        约束(5): N2 - 初始铁路→第二箱位只能港口；初始港口→不能有第二箱位
        约束(6): M2 - 同上
        """
        violations: List[Tuple[Tuple[str, int], str]] = []
        
        for container, first_pos in solution.first_position.items():
            ctype = solution.get_container_type(container)
            second_pos = solution.second_position.get(container)
            
            # 判断初始箱位是在港口(i<=4)还是铁路(i>4)
            is_first_port = first_pos[0] <= 4
            is_second_port = second_pos[0] <= 4 if second_pos is not None else None
            
            # 进口集装箱 (N1, M1)
            if ctype in ('N1', 'M1'):
                if not is_first_port and second_pos is not None:
                    # 初始在铁路，不能有第二箱位
                    violations.append((container, f'{ctype} 初始在铁路堆场(i>4)却存在第二箱位 违反约束(3)/(4)'))
                if is_first_port and second_pos is not None:
                    if is_second_port:
                        # 第二箱位在港口，违反规则
                        violations.append((container, f'{ctype} 第二箱位在港口堆场 违反约束(3)/(4)（必须在铁路堆场）'))
            
            # 出口集装箱 (N2, M2)
            elif ctype in ('N2', 'M2'):
                if is_first_port and second_pos is not None:
                    # 初始在港口，不能有第二箱位
                    violations.append((container, f'{ctype} 初始在港口堆场(i<=4)不允许有第二箱位 违反约束(5)/(6)'))
                if not is_first_port and second_pos is not None:
                    if not is_second_port:
                        # 第二箱位在铁路，违反规则
                        violations.append((container, f'{ctype} 第二箱位在铁路堆场 违反约束(5)/(6)（必须在港口堆场）'))
        
        return violations

    def _validate_time_window_rules(self, solution: Solution) -> List[Tuple[Tuple[str, int], str]]:
        """
        校验时间窗规则（约束7-20）。
        到达/离开时刻必须是整数，且在时间窗内。
        新公式: dep feasibility = dep > arr (不再要求 dep >= arr + C + 1)
        """
        violations: List[Tuple[Tuple[str, int], str]] = []

        for container in solution.first_position.keys():
            ctype = solution.get_container_type(container)
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(ctype, orig_id)

            a1 = solution.arrival_time.get(container)
            d1 = solution.departure_time.get(container)

            if a1 is None or d1 is None:
                violations.append((container, '首箱位时间缺失'))
            else:
                # 检查是否为整数
                if a1 != int(a1):
                    violations.append((container, f'首箱位到达时刻 {a1} 不是整数'))
                if d1 != int(d1):
                    violations.append((container, f'首箱位离开时刻 {d1} 不是整数'))

                # 检查时间窗
                if not (earliest < a1 < latest):
                    violations.append((container, f'首箱位到达时刻 {a1} 不在时间窗({earliest}, {latest})内'))
                if not (a1 < d1 < latest):
                    violations.append((container, f'首箱位离开时刻 {d1} 不在时间窗({a1}, {latest})内'))
                # 新公式: dep feasibility = dep > arr
                if d1 <= a1:
                    violations.append((container, f'首箱位离开时刻 {d1} <= 到达时刻 {a1}'))

            # 第二箱位检查
            if container in solution.second_position:
                a2 = solution.second_arrival_time.get(container)
                d2 = solution.second_departure_time.get(container)

                if a2 is None or d2 is None:
                    violations.append((container, '第二箱位时间缺失'))
                else:
                    # 检查是否为整数
                    if a2 != int(a2):
                        violations.append((container, f'第二箱位到达时刻 {a2} 不是整数'))
                    if d2 != int(d2):
                        violations.append((container, f'第二箱位离开时刻 {d2} 不是整数'))

                    # 检查时间窗
                    if not (a1 < a2 < latest):
                        violations.append((container, f'第二箱位到达时刻 {a2} 不在时间窗({a1}, {latest})内'))
                    if not (a2 < d2 < latest):
                        violations.append((container, f'第二箱位离开时刻 {d2} 不在时间窗({a2}, {latest})内'))
                    # 新公式: dep feasibility = dep > arr
                    if d2 <= a2:
                        violations.append((container, f'第二箱位离开时刻 {d2} <= 到达时刻 {a2}'))

        return violations

    def _validate_time_calculation_rules(self, solution: Solution) -> List[Tuple[Tuple[str, int], str]]:
        """
        校验时间计算公式（约束11-20）。
        新公式:
        无第二箱位: t_dep = int(L) - 2
        有第二箱位:
          - t_dep: N type = int(A) + 1, M type = 1
          - t2_ar = int(dep) + 1
          - t2_dep = int(L) - 2
        """
        violations: List[Tuple[Tuple[str, int], str]] = []

        for container in solution.first_position.keys():
            ctype = solution.get_container_type(container)
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            first_pos = solution.first_position[container]

            # 获取L
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(orig_id, 100.0))

            a1 = solution.arrival_time.get(container, 0)
            d1 = solution.departure_time.get(container)

            if container in solution.second_position:
                sp = solution.second_position[container]
                a2 = solution.second_arrival_time.get(container, 0)
                d2 = solution.second_departure_time.get(container, 0)

                # 新公式计算期望值
                if ctype.startswith('M'):
                    expected_d1 = 1
                else:
                    expected_d1 = int(a1) + 1
                expected_a2 = int(d1) + 1
                expected_d2 = int(L) - 2

                # 检查第一箱位离开时刻
                if abs(d1 - expected_d1) > 0.5:
                    violations.append((container, f'{ctype} 第一箱位离开 {d1} 与公式dep={expected_d1}不符'))

                # 检查第二箱位到达时刻
                if abs(a2 - expected_a2) > 0.5:
                    violations.append((container, f'{ctype} 第二箱位到达 {a2} 与公式dep+1={expected_a2}不符'))

                # 检查第二箱位离开时刻
                if abs(d2 - expected_d2) > 0.5:
                    violations.append((container, f'{ctype} 第二箱位离开 {d2} 与公式int(L)-2={expected_d2}不符'))
            else:
                # 无第二箱位: t_dep = int(L) - 2
                expected_d1 = int(L) - 2

                if abs(d1 - expected_d1) > 0.5:
                    violations.append((container, f'{ctype} 离开时刻 {d1} 与公式int(L)-2={expected_d1}不符'))

        return violations

    def _validate_vertical_and_mutex_violations(self, solution: Solution) -> List[str]:
        """
        校验垂直堆叠层级与同刻互斥违规（约束22-27）。
        - t+1生效：到达t时刻，t+1变为非空；离开t时刻，t+1变为空
        - 上下层时间约束：上层占用区间必须被下层覆盖
        - 同刻互斥：同栈同一时刻最多一个操作
        """
        messages: List[str] = []
        stacks: Dict[Tuple[int, ...], List[Dict[str, Any]]] = {}
        
        for container, position in solution.first_position.items():
            if isinstance(position, tuple) and len(position) >= 3:
                if len(position) > 3:
                    i, j, s, t = position[0], position[1], position[2], position[3]
                    key = (i, j, s)
                    tier = t
                else:
                    i, j, k = position[0], position[1], position[2]
                    key = (i, j)
                    tier = k
                stacks.setdefault(key, []).append({
                    'container': container,
                    'tier': tier,
                    'arrival': solution.arrival_time.get(container, 0),
                    'departure': solution.departure_time.get(container, float('inf')),
                    'pos_type': 'first'
                })
        
        for container, position in solution.second_position.items():
            if isinstance(position, tuple) and len(position) >= 3:
                if len(position) > 3:
                    i, j, s, t = position[0], position[1], position[2], position[3]
                    key = (i, j, s)
                    tier = t
                else:
                    i, j, k = position[0], position[1], position[2]
                    key = (i, j)
                    tier = k
                stacks.setdefault(key, []).append({
                    'container': container,
                    'tier': tier,
                    'arrival': solution.second_arrival_time.get(container, 0),
                    'departure': solution.second_departure_time.get(container, float('inf')),
                    'pos_type': 'second'
                })

        for key, records in stacks.items():
            if len(records) <= 1:
                continue
            records.sort(key=lambda x: x['tier'])
            
            for i in range(len(records) - 1):
                lower = records[i]
                upper = records[i + 1]
                
                # t+1生效的有效时间
                up_arr_eff = upper['arrival'] + 1
                low_arr_eff = lower['arrival'] + 1
                up_dep_eff = upper['departure'] + 1
                low_dep_eff = lower['departure'] + 1
                
                # 约束24: 上层必须在下层之后才能到达（up_arr_eff >= low_arr_eff）
                if up_arr_eff < low_arr_eff:
                    messages.append(
                        f"约束24违反: 栈{key} 上层{upper['container']}有效到达时刻{up_arr_eff}早于下层{lower['container']}有效到达时刻{low_arr_eff}"
                    )
                
                # 约束24: 上层必须在下层离开前离开（up_dep_eff <= low_dep_eff）
                if up_dep_eff > low_dep_eff:
                    messages.append(
                        f"约束24违反: 栈{key} 上层{upper['container']}有效离开时刻{up_dep_eff}晚于下层{lower['container']}有效离开时刻{low_dep_eff}"
                    )
                
                # 约束23: 同刻互斥（上下层不能同时离开）
                if abs(lower['departure'] - upper['departure']) < 0.5 and lower['departure'] > 0.5:
                    messages.append(
                        f"约束23违反: 栈{key} 上层{upper['container']}与下层{lower['container']}同刻离开 {lower['departure']}"
                    )
        
        return messages

    def _validate_n1_initial_ratio(self, solution: Solution, lambda1: float = 1.0) -> Dict[str, Any]:
        """
        校验 N1 进口集装箱比例约束(2)：铁路堆场数量 / 港口堆场数量 ≥ λ1 (=1)
        """
        rail = 0
        port = 0
        for container, pos in solution.first_position.items():
            ctype = solution.get_container_type(container)
            if ctype == 'N1':
                if pos[0] <= 4:  # 港口堆场 i=1-4
                    port += 1
                else:  # 铁路堆场 i=5-8
                    rail += 1
        ratio = float('inf') if port == 0 else rail / port
        return {
            'rail': rail,
            'port': port,
            'lambda1': lambda1,
            'ratio': ratio,
            'violated': ratio < lambda1
        }

    def _validate_n2_export_ratio(self, solution: Solution, lambda2: float = 1.0) -> Dict[str, Any]:
        """
        校验 N2 出口集装箱J1coast比例约束(2)：J1coast数量 / 其他位置数量 ≥ λ2 (=1)
        """
        coast_count = 0  # J1coast: j=1,2
        other_count = 0
        
        for container, pos in solution.first_position.items():
            ctype = solution.get_container_type(container)
            if ctype in ('N2', 'M2') and pos[0] <= 4:  # 港口堆场
                if pos[1] <= 2:  # J1coast
                    coast_count += 1
                else:  # J1notcoast
                    other_count += 1
            elif ctype in ('N2', 'M2') and pos[0] > 4:  # 铁路堆场
                other_count += 1
        
        ratio = float('inf') if other_count == 0 else coast_count / other_count
        return {
            'coast': coast_count,
            'other': other_count,
            'lambda2': lambda2,
            'ratio': ratio,
            'violated': ratio < lambda2
        }

    def validate_all_constraints(self, solution: Solution) -> Dict[str, Any]:
        """统一校验接口，返回约束违反摘要。"""
        second_rules = self._validate_second_position_rules(solution)
        time_windows = self._validate_time_window_rules(solution)
        time_calc = self._validate_time_calculation_rules(solution)
        vertical_mutex = self._validate_vertical_and_mutex_violations(solution)
        n1_ratio = self._validate_n1_initial_ratio(solution)
        n2_ratio = self._validate_n2_export_ratio(solution)
        
        summary = {
            'second_rules_violations': second_rules,
            'time_window_violations': time_windows,
            'time_calculation_violations': time_calc,
            'vertical_mutex_violations': vertical_mutex,
            'n1_ratio': n1_ratio,
            'n2_ratio': n2_ratio,
            'total_violations': len(second_rules) + len(time_windows) + len(time_calc) + len(vertical_mutex),
        }
        return summary