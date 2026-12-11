from typing import Dict, List, Any, Tuple
from solution import Solution

# Module-level config for CLI-overridable parameters
# Set via _configure_from_cli() before any ConstraintChecker is created
_CHECKER_CONFIG = {
    'yard_balance_tolerance': 2,
    'second_pos_target': None,
    'distance_limit': None,
}


def configure_checker(yard_balance_tolerance=None, second_pos_target=None, distance_limit=None):
    """Global config for all ConstraintChecker instances. Call before solver init."""
    if yard_balance_tolerance is not None:
        _CHECKER_CONFIG['yard_balance_tolerance'] = yard_balance_tolerance
    if second_pos_target is not None:
        _CHECKER_CONFIG['second_pos_target'] = second_pos_target
    if distance_limit is not None:
        _CHECKER_CONFIG['distance_limit'] = distance_limit


class ConstraintChecker:
    """约束检查器类，用于验证解决方案是否满足所有约束条件"""
    
    def __init__(self, data: Dict[str, Any], verbose: bool = True):
        self.data = data
        self.verbose = verbose  # 【v21】控制输出冗余
        # 约束检查结果
        self.constraint_results = {}
        # 约束违反详细信息收集（用于摘要输出具体不满足的箱与约束）
        self.violation_details: Dict[str, List[str]] = {
            'import_ratio': [],
            'export_ratio': [],
            'ratio': [],
            'second_position': [],
            'time_window': [],
            'time_calculation': [],
            'position_state': [],
            'yard_balance': [],
            'second_position_count': [],
            'distance_limit': [],
        }
        # 新模型不再使用C和v参数（时间计算不依赖D/v/C）
        self.C = 0
        self.v = 1
        # 箱区均衡容忍度：目标函数D+20*F中F=Fmax-Fmin，容忍度设为2
        self.yard_balance_tolerance = _CHECKER_CONFIG.get('yard_balance_tolerance', 2)
        # CLI可覆盖参数
        self.second_pos_target = _CHECKER_CONFIG.get('second_pos_target', None)      # 第二箱位总数目标 (None=不约束)
        self.distance_limit = _CHECKER_CONFIG.get('distance_limit', None)            # 运输距离上限 (None=不约束)
    
    def _print(self, *args, **kwargs):
        """【v21】控制输出：只在verbose=True时打印"""
        if self.verbose:
            print(*args, **kwargs)
    
    def check_all_constraints(self, solution: Solution) -> Dict[str, int]:
        """检查所有约束条件，返回违反约束的数量"""
        self.constraint_results = {}
        # 清空详细记录
        for k in list(self.violation_details.keys()):
            self.violation_details[k].clear()
        
        # 约束(1)-(2)：初始箱位分配约束
        self.check_position_assignment(solution)
        
        # 约束(3)-(6)：第二箱位分配约束
        self.check_second_position_assignment(solution)
        
        # 约束(7)-(20)：时间窗和时刻计算约束
        self.check_time_windows(solution)
        self.check_time_calculation(solution)
        
        # 约束(21)-(27)：箱位状态约束
        self.check_position_state_constraints(solution)
        
        # 约束(22)：容量约束
        self.check_capacity_constraints(solution)
        
        # 【dynamic】第二箱位总数约束 (from --second-pos)
        if self.second_pos_target is not None:
            self.check_second_position_count_constraint(solution)
        
        # 【dynamic】运输距离约束 (from --D)
        if self.distance_limit is not None:
            self.check_distance_limit_constraint(solution)
        
        # 返回约束违反情况
        return {k: v for k, v in self.constraint_results.items() if v > 0}
    
    def check_position_assignment(self, solution: Solution) -> None:
        """
        检查位置分配约束
        约束(1)：任一待分配进口集装箱和待分配出口集装箱的初始箱位只能在港口堆场或者铁路堆场中的一个堆场，且初始箱位只能有一个。
        约束(2)：初始箱位比例约束
        """
        # 约束(1)：每个集装箱必须分配初始箱位
        missing_first_position = 0
        for container in solution.container_type_map:
            if container not in solution.first_position:
                missing_first_position += 1
        
        self.constraint_results['missing_first_position'] = missing_first_position
        
        # 约束(2)：初始箱位比例约束
        self.check_position_ratio_constraints(solution)
        
        # 约束(1)补充：已堆存集装箱的初始箱位必须与输入数据一致
        incorrect_initial_position = 0
        for container in solution.container_type_map:
            container_type = solution.get_container_type(container)
            if container_type in ['M1', 'M2']:  # 已堆存集装箱
                # 这里应该检查初始箱位是否与输入数据一致
                if container in solution.first_position:
                    expected_position = self._get_expected_initial_position(container)
                    if expected_position is not None and solution.first_position[container] != expected_position:
                        incorrect_initial_position += 1
                        self._print(f"初始箱位不匹配: 集装箱 {container} (类型 {container_type})")
                        self._print(f"  预期位置: {expected_position}")
                        self._print(f"  实际位置: {solution.first_position[container]}")
        
        self.constraint_results['incorrect_initial_position'] = incorrect_initial_position
        
        # 约束(21)：任何一个集装箱箱位在任何时刻要么是空状态，要么是仅被一个集装箱占据的非空状态
        position_conflicts = 0
        position_occupation = {}  # (position, time) -> container
        
        # 检查初始箱位冲突
        for container, position in solution.first_position.items():
            if container in solution.arrival_time:
                arrival_time = solution.arrival_time[container]
                key = (position, arrival_time)
                if key in position_occupation:
                    position_conflicts += 1
                else:
                    position_occupation[key] = container
        
        # 检查第二箱位冲突
        for container, position in solution.second_position.items():
            if container in solution.second_arrival_time:
                arrival_time = solution.second_arrival_time[container]
                key = (position, arrival_time)
                if key in position_occupation:
                    position_conflicts += 1
                else:
                    position_occupation[key] = container
        
        self.constraint_results['position_conflicts'] = position_conflicts
    
    def check_position_ratio_constraints(self, solution: Solution) -> None:
        """
        检查约束(2)：初始箱位比例约束
        【2026-06-11】重新启用比例约束检查
        N1: 铁路堆场数量/港口堆场数量 >= λ1 (=1.0)
        N2: 港口堆场靠海侧数量/港口堆场总数 >= λ2
        """
        import_violations = 0
        export_violations = 0

        # N1比例检查: 铁路/港口 >= λ1
        n1_rail = 0
        n1_port = 0
        for container in solution.container_type_map:
            ctype = solution.get_container_type(container)
            if ctype == 'N1':
                pos = solution.first_position.get(container)
                if pos is not None:
                    if isinstance(pos, tuple) and pos[0] > 4:
                        n1_rail += 1
                    else:
                        n1_port += 1

        lambda1 = 1.0
        if n1_port > 0:
            ratio1 = n1_rail / n1_port
        else:
            ratio1 = float('inf') if n1_rail > 0 else 0.0
        if ratio1 < lambda1:
            import_violations = 1
            self._print(f"约束(2)违反：进口集装箱比例不满足，铁路{n1_rail}/港口{n1_port}={ratio1:.2f} < λ1={lambda1}")
            self.violation_details['ratio'].append(
                f"N1比例: 铁路{n1_rail}/港口{n1_port}={ratio1:.2f} < λ1={lambda1}"
            )
        else:
            self._print(f"约束(2)满足：进口集装箱比例，铁路{n1_rail}/港口{n1_port}={ratio1:.2f} >= λ1={lambda1}")

        # N2比例检查: 港口堆场靠海侧/港口堆场总数 >= λ2
        n2_coast = 0
        n2_port = 0
        n2_total = 0
        for container in solution.container_type_map:
            ctype = solution.get_container_type(container)
            if ctype == 'N2':
                n2_total += 1
                pos = solution.first_position.get(container)
                if pos is not None:
                    if isinstance(pos, tuple) and pos[0] <= 4:
                        n2_port += 1
                        if self._is_coast_position(pos):
                            n2_coast += 1

        lambda2 = 1.0  # C2出口：靠海N2 ≥ 总N2/2
        target_coast = n2_total // 2
        if n2_total > 0 and n2_coast < target_coast:
            export_violations = 1
            self._print(f"约束(2)违反：出口集装箱比例不满足，靠海{n2_coast}/总数{n2_total} < 目标{target_coast}")
            self.violation_details['export_ratio'].append(
                f"N2比例: 靠海{n2_coast}/总数{n2_total} < 目标{target_coast}"
            )
        else:
            self._print(f"约束(2)满足：出口集装箱比例，靠海{n2_coast}/总数{n2_total} >= 目标{target_coast}")

        self.constraint_results['import_ratio_violation'] = import_violations
        self.constraint_results['export_ratio_violation'] = export_violations
    
    def _is_coast_position(self, position):
        """判断港口堆场箱位是否为J1coast（靠海侧）"""
        # 根据数据文件定义：J1coast := 1 2; J1notcoast := 3 4
        # 位置格式为 (i, j, k)，其中 j 值决定是否为J1coast
        if isinstance(position, tuple) and len(position) == 3:
            j_value = position[1]
            return j_value in [1, 2]  # J1coast的j值为1或2
        return False
    
    def _get_expected_initial_position(self, container: Tuple[str, int]):
        """获取已堆存集装箱的预期初始箱位"""
        try:
            # 兼容不同格式的 container 标识
            ctype = container[0]
            cid = container[1]
            initial_pos_map = self.data.get('initial_positions', {})
            # 直接使用 (类型, 原始ID) 进行查找
            return initial_pos_map.get((ctype, cid))
        except Exception:
            return None
    
    def check_second_position_assignment(self, solution: Solution) -> None:
        """检查第二箱位分配是否符合约束"""
        violations = []
        import_second_cnt = 0
        export_second_cnt = 0

        for container, first_pos in solution.first_position.items():
            container_type = solution.get_container_type(container)
            is_port_position = self._is_port_position(first_pos)
            
            # 检查是否有第二箱位
            has_second_pos = container in solution.second_position
            
            # 约束(3): 进口集装箱初始箱位在港口堆场，第二箱位（若存在）只能在铁路堆场
            if container_type in ['M1', 'N1'] and is_port_position:
                if has_second_pos:
                    second_pos = solution.second_position[container]
                    if container[0] == 'M1' and container[1] == 2:
                        self._print(f"DEBUG: M1[2] checking second_pos {second_pos}, is_port={self._is_port_position(second_pos)}")
                    if self._is_port_position(second_pos):
                        msg = f"{container} 违反约束(3): 进口集装箱的第二箱位必须在铁路堆场"
                        violations.append(msg)
                        self.violation_details['second_position'].append(msg)
                        import_second_cnt += 1
            
            # 约束(4): 进口集装箱初始箱位在铁路堆场，不能有第二箱位
            elif container_type in ['M1', 'N1'] and not is_port_position:
                if has_second_pos:
                    msg = f"{container} 违反约束(4): 进口集装箱初始箱位在铁路堆场，不能有第二箱位"
                    violations.append(msg)
                    self.violation_details['second_position'].append(msg)
                    import_second_cnt += 1
            
            # 约束(5): 出口集装箱初始箱位在铁路堆场，第二箱位（若存在）只能在港口堆场（至多一个，不强制存在）
            elif container_type in ['M2', 'N2'] and not is_port_position:
                if has_second_pos:
                    second_pos = solution.second_position[container]
                    if not self._is_port_position(second_pos):
                        msg = f"{container} 违反约束(5): 出口集装箱的第二箱位必须在港口堆场"
                        violations.append(msg)
                        self.violation_details['second_position'].append(msg)
                        export_second_cnt += 1
            
            # 约束(6): 出口集装箱初始箱位在港口堆场，不能有第二箱位
            elif container_type in ['M2', 'N2'] and is_port_position:
                if has_second_pos:
                    msg = f"{container} 违反约束(6): 出口集装箱初始箱位在港口堆场，不能有第二箱位"
                    violations.append(msg)
                    self.violation_details['second_position'].append(msg)
                    export_second_cnt += 1
        
        # 存储违反数量和详细信息
        self.constraint_results['second_position_violations'] = len(violations)
        # 同时记录类型细分计数，便于摘要
        self.constraint_results['import_second_position_violations'] = import_second_cnt
        self.constraint_results['export_second_position_violations'] = export_second_cnt
        if violations:
            self._print(f"\n===== 第二箱位分配约束违反详情 =====")
            for violation in violations[:5]:  # 只显示前5个违反详情
                self._print(violation)
            if len(violations) > 5:
                self._print(f"... 还有 {len(violations) - 5} 个违反")
            self._print(f"===== 共 {len(violations)} 个第二箱位分配约束违反 =====\n")
    
    def _is_port_position(self, position):
        """判断箱位是否在港口堆场"""
        # 根据箱位编码规则判断
        # 位置格式为 (i, j, k)，其中 i <= 4 为港口堆场，i > 4 为铁路堆场
        if isinstance(position, tuple) and len(position) == 3:
            return position[0] <= 4
        elif isinstance(position, str):
            return position.startswith('P')
        return False
    
    def check_time_windows(self, solution: Solution) -> None:
        """
        检查时间窗约束（新模型，不依赖D/v/C）
        约束(7)-(20)：各种时刻的计算规则
        """
        time_window_violations = 0
        violation_details: List[str] = []

        # 检查每个集装箱的时间窗约束
        for container in solution.first_position:
            container_type = solution.get_container_type(container)
            original_id = solution.container_type_map[container]['original_id']

            # 获取集装箱的时间窗
            time_window = self._get_time_window(container_type, original_id)
            if not time_window:
                continue

            earliest_arrival, latest_departure = time_window

            # 检查初始箱位的时间窗约束
            if container in solution.arrival_time and container in solution.departure_time:
                arrival = solution.arrival_time[container]
                departure = solution.departure_time[container]

                # 约束(7)(11)：初始箱位到达时刻必须在时间窗内
                if arrival < earliest_arrival:
                    time_window_violations += 1
                    violation_details.append(f"{container} 初始箱位到达时刻 {arrival} < 最早到达时刻 {earliest_arrival}")

                # 约束(8)(12)：初始箱位离开时刻必须在时间窗内
                if departure > latest_departure:
                    time_window_violations += 1
                    violation_details.append(f"{container} 初始箱位离开时刻 {departure} > 最晚离开时刻 {latest_departure}")

                # 离开时刻必须 > 到达时刻
                if departure <= arrival:
                    time_window_violations += 1
                    violation_details.append(f"{container} 初始箱位离开时刻 {departure} ≤ 到达时刻 {arrival}")

            # 检查第二箱位的时间窗约束
            if container in solution.second_position:
                if container in solution.second_arrival_time and container in solution.second_departure_time:
                    arrival = solution.second_arrival_time[container]
                    departure = solution.second_departure_time[container]

                    # 约束(9)(13)(16)(19)：第二箱位到达时刻必须在时间窗内
                    if arrival < earliest_arrival:
                        time_window_violations += 1
                        violation_details.append(f"{container} 第二箱位到达时刻 {arrival} < 最早到达时刻 {earliest_arrival}")
                    elif arrival > latest_departure:
                        time_window_violations += 1
                        violation_details.append(f"{container} 第二箱位到达时刻 {arrival} > 最晚离开时刻 {latest_departure}")

                    # 约束(10)(14)(17)(20)：第二箱位离开时刻必须在时间窗内
                    if departure > latest_departure:
                        time_window_violations += 1
                        violation_details.append(f"{container} 第二箱位离开时刻 {departure} > 最晚离开时刻 {latest_departure}")

                    # 第二箱位离开时刻必须 > 到达时刻
                    if departure <= arrival:
                        time_window_violations += 1
                        violation_details.append(f"{container} 第二箱位离开时刻 {departure} ≤ 到达时刻 {arrival}")
        
        # 打印违反详情
        if time_window_violations > 0:
            self._print(f"\n===== 时间窗约束违反详情 =====")
            for detail in violation_details:
                self._print(detail)
            self._print(f"===== 共 {time_window_violations} 个时间窗约束违反 =====\n")
            # 存储详细信息以用于摘要输出
            self.violation_details['time_window'].extend(violation_details)
        
        self.constraint_results['time_window_violations'] = time_window_violations
    
    def check_time_calculation(self, solution: Solution) -> None:
        """
        检查时间计算约束（新模型，不依赖D/v/C）
        - N1/N2到达: A + 1
        - M1/M2到达: 0
        - 无第二箱位离开: L - 2
        - 有第二箱位: 2nd_arr = 1st_dep + 1, 2nd_dep = L - 2
        - 有第二箱位1st_dep: N类 >= A+2, M类 >= 1, 且 <= L-4 (确保2nd_arr <= L-3)
        - 2nd_arr <= L - 3
        """
        time_calc_violations = 0
        details: List[str] = []

        for container in solution.first_position:
            container_type = solution.get_container_type(container)
            try:
                orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
                earliest, latest = self._get_time_window(container_type, orig_id)
            except Exception:
                continue

            # ---- 到达时刻验证 ----
            if container_type in ('N1', 'N2'):
                actual_arr = float(solution.arrival_time.get(container, 0))
                A_key = 'Aimp' if container_type == 'N1' else 'Aexp'
                A = float(self.data.get(A_key, {}).get(orig_id, 0))
                expected_arr = A + 1
                if abs(actual_arr - expected_arr) > 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 到达 {actual_arr} != 公式值 A+1 = {expected_arr}"
                    )
            elif container_type in ('M1', 'M2'):
                actual_arr = float(solution.arrival_time.get(container, 0))
                if abs(actual_arr - 0) > 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 到达 {actual_arr} != 公式值 0"
                    )

            # ---- 离开时刻验证 ----
            has_second = container in solution.second_position
            L = float(latest)
            actual_dep = float(solution.departure_time.get(container, 0))

            if not has_second:
                # 无第二箱位: dep = L - 2
                expected_dep = L - 2
                if actual_dep > expected_dep + 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 首位离开 {actual_dep} > 公式值 L-2 = {expected_dep}"
                    )
                elif actual_dep < expected_dep - 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 首位离开 {actual_dep} < 公式值 L-2 = {expected_dep}"
                    )
            else:
                # 有第二箱位: 1st_dep >= A+2 (N类) 或 >= 1 (M类), <= L-4
                A = float(earliest) if container_type in ('N1', 'N2') else 0
                if container_type in ('M1', 'M2'):
                    min_dep = 1
                else:
                    min_dep = A + 2
                max_dep = L - 4  # 确保 2nd_arr = dep+1 <= L-3

                if actual_dep < min_dep - 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 有第二箱位时首位离开 {actual_dep} < 下限 {min_dep}"
                    )
                if actual_dep > max_dep + 0.01:
                    time_calc_violations += 1
                    details.append(
                        f"{container} 有第二箱位时首位离开 {actual_dep} > 上限 L-4 = {max_dep}"
                    )

                # 第二箱位到达: 2nd_arr = dep + 1
                if container in solution.second_arrival_time:
                    actual_2nd_arr = float(solution.second_arrival_time[container])
                    expected_2nd_arr = actual_dep + 1
                    if abs(actual_2nd_arr - expected_2nd_arr) > 0.01:
                        time_calc_violations += 1
                        details.append(
                            f"{container} 第二箱位到达 {actual_2nd_arr} != 公式值 dep+1 = {expected_2nd_arr}"
                        )
                    # 2nd_arr <= L - 3
                    if actual_2nd_arr > L - 3 + 0.01:
                        time_calc_violations += 1
                        details.append(
                            f"{container} 第二箱位到达 {actual_2nd_arr} > 上限 L-3 = {L - 3}"
                        )

                # 第二箱位离开: 2nd_dep = L - 2
                if container in solution.second_departure_time:
                    actual_2nd_dep = float(solution.second_departure_time[container])
                    expected_2nd_dep = L - 2
                    if abs(actual_2nd_dep - expected_2nd_dep) > 0.01:
                        time_calc_violations += 1
                        details.append(
                            f"{container} 第二箱位离开 {actual_2nd_dep} != 公式值 L-2 = {expected_2nd_dep}"
                        )
        
        if time_calc_violations > 0:
            self._print("\n===== 时间计算约束违反详情 =====")
            for d in details:
                self._print(d)
            self._print(f"===== 共 {time_calc_violations} 个时间计算约束违反 =====\n")
            self.violation_details['time_calculation'].extend(details)
        else:
            self._print("\n约束(11-18)满足：所有时间计算约束\n")
        
        self.constraint_results['time_calculation_violations'] = time_calc_violations
    
    def _get_time_window(self, container_type: str, container_id: Any) -> Tuple[float, float]:
        """获取集装箱的时间窗。缺失时输出提示并使用安全默认。"""
        if container_type == 'N1':  # 待分配进口集装箱
            return self._get_import_time_window(container_id, is_stored=False)
        elif container_type == 'N2':  # 待分配出口集装箱
            return self._get_export_time_window(container_id, is_stored=False)
        elif container_type == 'M1':  # 已堆存进口集装箱
            latest = self._get_import_departure_time(container_id, is_stored=True)
            return (0, latest)
        elif container_type == 'M2':  # 已堆存出口集装箱
            latest = self._get_export_departure_time(container_id, is_stored=True)
            return (0, latest)
        self._print(f"提示: 未识别的集装箱类型 {container_type}，使用默认时间窗(0,100)。")
        return (0, 100)
    
    def _get_import_time_window(self, container_id, is_stored=False):
        """获取进口集装箱的时间窗（N1/M1）。缺失时输出提示并回退。"""
        if is_stored:
            earliest_arrival = 0
            latest_departure = self.data.get('Limp_m', {}).get(container_id)
            if latest_departure is None:
                self._print(f"提示: 缺少 Limp_m[{container_id}]，使用默认值 100。")
                latest_departure = 100
        else:
            earliest_arrival = self.data.get('Aimp', {}).get(container_id)
            latest_departure = self.data.get('Limp_n', {}).get(container_id)
            if earliest_arrival is None:
                self._print(f"提示: 缺少 Aimp[{container_id}]，使用默认值 0。")
                earliest_arrival = 0
            if latest_departure is None:
                self._print(f"提示: 缺少 Limp_n[{container_id}]，使用默认值 100。")
                latest_departure = 100
        return float(earliest_arrival), float(latest_departure)
    
    def _get_export_time_window(self, container_id, is_stored=False):
        """获取出口集装箱的时间窗（N2/M2）。缺失时输出提示并回退。"""
        if is_stored:
            earliest_arrival = 0
            latest_departure = self.data.get('Lexp_m', {}).get(container_id)
            if latest_departure is None:
                self._print(f"提示: 缺少 Lexp_m[{container_id}]，使用默认值 100。")
                latest_departure = 100
        else:
            earliest_arrival = self.data.get('Aexp', {}).get(container_id)
            latest_departure = self.data.get('Lexp_n', {}).get(container_id)
            if earliest_arrival is None:
                self._print(f"提示: 缺少 Aexp[{container_id}]，使用默认值 0。")
                earliest_arrival = 0
            if latest_departure is None:
                self._print(f"提示: 缺少 Lexp_n[{container_id}]，使用默认值 100。")
                latest_departure = 100
        return float(earliest_arrival), float(latest_departure)
    
    def _get_import_departure_time(self, container_id, is_stored=False):
        """获取进口集装箱的最晚离开时刻（N1/M1）。缺失时输出提示并回退。"""
        if is_stored:
            val = self.data.get('Limp_m', {}).get(container_id)
            if val is None:
                self._print(f"提示: 缺少 Limp_m[{container_id}]，使用默认值 100。")
                val = 100
            return float(val)
        val = self.data.get('Limp_n', {}).get(container_id)
        if val is None:
            self._print(f"提示: 缺少 Limp_n[{container_id}]，使用默认值 100。")
            val = 100
        return float(val)
    
    def _get_export_departure_time(self, container_id, is_stored=False):
        """获取出口集装箱的最晚离开时刻（N2/M2）。缺失时输出提示并回退。"""
        if is_stored:
            val = self.data.get('Lexp_m', {}).get(container_id)
            if val is None:
                self._print(f"提示: 缺少 Lexp_m[{container_id}]，使用默认值 100。")
                val = 100
            return float(val)
        val = self.data.get('Lexp_n', {}).get(container_id)
        if val is None:
            self._print(f"提示: 缺少 Lexp_n[{container_id}]，使用默认值 100。")
            val = 100
        return float(val)
    
    def _get_import_arrival_time(self, container, is_stored=False):
        """获取进口集装箱的到达时刻（N1/M1）。缺失时输出提示并回退。"""
        if is_stored:
            return 0.0
        val = self.data.get('Aimp', {}).get(container)
        if val is None:
            self._print(f"提示: 缺少 Aimp[{container}]，使用默认值 0。")
            val = 0
        return float(val)
    
    def _get_export_arrival_time(self, container, is_stored=False):
        """获取出口集装箱的到达时刻（N2/M2）。缺失时输出提示并回退。"""
        if is_stored:
            return 0.0
        val = self.data.get('Aexp', {}).get(container)
        if val is None:
            self._print(f"提示: 缺少 Aexp[{container}]，使用默认值 0。")
            val = 0
        return float(val)
    
    
    def check_yard_balance_constraint(self, solution: Solution) -> int:
        """检查约束(29)：箱区作业箱量均衡约束
        【2026-06-11】重新启用均衡约束检查，目标函数统一为D+20*F
        """
        violations = 0
        
        # 动态累积各箱区作业量：键使用稳定格式，如 "P-1"、"R-2"
        workload = {}
        
        def add_workload(position):
            key = self._get_yard_id_from_position(position)
            if key is not None:
                # 仅统计限定的6个箱区：P-1..P-4，R-1..R-2
                allowed_ports = {f"P-{i}" for i in range(1, 5)}
                allowed_rails = {"R-1", "R-2"}
                if (key.startswith('P-') and key in allowed_ports) or (key.startswith('R-') and key in allowed_rails):
                    workload[key] = workload.get(key, 0) + 1
        
        # 仅统计待分配进口/出口集装箱（N1/N2）的首箱位
        for container in solution.container_type_map:
            ctype = solution.get_container_type(container)
            if ctype not in ('N1', 'N2'):
                continue
            initial_pos = solution.first_position.get(container)
            if initial_pos is not None:
                add_workload(initial_pos)
        
        # 统计所有集装箱（N1/N2/M1/M2）的第二箱位
        for container, second_pos in solution.second_position.items():
            if second_pos is not None:
                add_workload(second_pos)
        
        # 补齐所有箱区键（港口4个：P-1..P-4；铁路2个：R-1..R-2，约束检查使用规范化索引）
        for i in range(1, 5):
            workload.setdefault(f"P-{i}", 0)
        for i in range(1, 3):
            workload.setdefault(f"R-{i}", 0)
        
        # 计算最大值和最小值
        if workload:
            f_max = max(workload.values())
            f_min = min(workload.values())
            balance_diff = f_max - f_min
            
            self._print(f"各箱区作业箱量：{workload}")
            self._print(f"Fmax = {f_max}, Fmin = {f_min}")
            self._print(f"Fmax - Fmin = {balance_diff}")
            
            if balance_diff > self.yard_balance_tolerance:
                violations = 1
                self._print(f"约束(29)违反：箱区作业箱量不均衡，Fmax - Fmin = {balance_diff} > {self.yard_balance_tolerance}")
                self.violation_details['yard_balance'].append(
                    f"作业量不均衡：{workload}，差值={balance_diff} > {self.yard_balance_tolerance}"
                )
            else:
                self._print(f"约束(29)满足：箱区作业箱量均衡，Fmax - Fmin = {balance_diff} ≤ {self.yard_balance_tolerance}")
        else:
            self._print("各箱区作业箱量：无统计数据（未设置任何箱位），视为均衡")
            self._print("Fmax = 0, Fmin = 0")
            self._print("Fmax - Fmin = 0")
            self._print("约束(29)满足：箱区作业箱量均衡")
        
        return violations
    
    def get_detailed_constraint_violations(self) -> str:
        """
        获取详细的约束违反信息，用于写入结果文件
        """
        detailed_info = []
        
        # 添加约束违反详情标题
        detailed_info.append("\n===== 详细约束违反情况 =====")
        
        # 检查约束(2) - 比例约束（进口/出口）
        if self.constraint_results.get('import_ratio_violation', 0) > 0:
            detailed_info.append("\n约束(2)违反：待分配进口集装箱比例约束")
            for line in self.violation_details.get('import_ratio', [])[:10]:
                detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(2)满足：待分配进口集装箱比例约束")

        if self.constraint_results.get('export_ratio_violation', 0) > 0:
            detailed_info.append("\n约束(2)违反：待分配出口集装箱比例约束")
            for line in self.violation_details.get('export_ratio', [])[:10]:
                detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(2)满足：待分配出口集装箱比例约束")
        
        # 检查约束(4) - 进口集装箱第二箱位
        import_second_violations = self.constraint_results.get('import_second_position_violations', 0)
        if import_second_violations > 0:
            detailed_info.append(f"\n约束(4)违反：进口集装箱第二箱位分配约束 ({import_second_violations}个)")
            for line in self.violation_details.get('second_position', [])[:20]:
                if '约束(4)' in line:
                    detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(4)满足：进口集装箱第二箱位分配约束")
        
        # 检查约束(5) - 出口集装箱第二箱位
        export_second_violations = self.constraint_results.get('export_second_position_violations', 0)
        if export_second_violations > 0:
            detailed_info.append(f"\n约束(5)违反：出口集装箱第二箱位分配约束 ({export_second_violations}个)")
            for line in self.violation_details.get('second_position', [])[:20]:
                if '约束(5)' in line:
                    detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(5)满足：出口集装箱第二箱位分配约束")
        
        # 检查时间计算约束(11-18)
        time_violations = (self.constraint_results.get('time_window_violations', 0) + 
                         self.constraint_results.get('time_calculation_violations', 0))
        if time_violations > 0:
            detailed_info.append(f"\n约束(11-18)违反：时间计算约束 ({time_violations}个)")
            # 列出具体不满足的箱与描述
            for line in self.violation_details.get('time_window', [])[:20]:
                detailed_info.append(f"- {line}")
            for line in self.violation_details.get('time_calculation', [])[:20]:
                detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(11-18)满足：所有时间计算约束")
        
        # 检查箱位状态约束(21-27)
        position_violations = self.constraint_results.get('position_state_violations', 0)
        if position_violations > 0:
            detailed_info.append(f"\n约束(21-27)违反：箱位状态约束 ({position_violations}个)")
            # 子项：同栈同刻事件互斥（组级）
            grouped_count = self.constraint_results.get('grouped_simultaneous_ops_violations', 0)
            if grouped_count > 0:
                detailed_info.append(f"- 子项违反：同栈同刻事件互斥 ({grouped_count}个)")
            for line in self.violation_details.get('position_state', [])[:30]:
                detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n约束(21-27)满足：箱位状态约束全部满足")
        
        # 检查箱区作业箱量均衡
        yard_balance_violations = self.constraint_results.get('yard_balance_violations', 0)
        if yard_balance_violations > 0:
            detailed_info.append(f"\n箱区作业箱量：存在不均衡 ({yard_balance_violations}个)")
            for line in self.violation_details.get('yard_balance', [])[:10]:
                detailed_info.append(f"- {line}")
        else:
            detailed_info.append("\n箱区作业箱量：均衡")
        
        # 添加总结（区分结构性和软约束）
        total_violations = sum(self.constraint_results.values())
        structural_keys = ['position_state_violations', 'time_window_violations',
                       'time_calculation_violations', 'position_conflicts',
                       'second_position_violations', 'missing_first_position',
                       'incorrect_initial_position', 'port_capacity_violations',
                       'rail_capacity_violations', 'grouped_simultaneous_ops_violations',
                       'import_second_position_violations', 'export_second_position_violations',
                       'second_position_count_violations', 'distance_limit_violations']
        structural_violations = sum(self.constraint_results.get(k, 0) for k in structural_keys)
        soft_keys = ['import_ratio_violation', 'export_ratio_violation', 'yard_balance_violations']
        soft_violations = sum(self.constraint_results.get(k, 0) for k in soft_keys)
        
        structural_total = sum(1 for k in structural_keys if k in self.constraint_results)
        structural_ok = sum(1 for k in structural_keys if self.constraint_results.get(k, 0) == 0)
        satisfaction_rate = structural_ok / structural_total * 100 if structural_total > 0 else 0
        
        detailed_info.append(f"\n总计：{total_violations}个约束违反（结构性: {structural_violations}, 软约束: {soft_violations}）")
        detailed_info.append(f"结构性约束满足率：{satisfaction_rate:.2f}%")
        detailed_info.append("===============================")
        
        return "\n".join(detailed_info)
    
    def _get_yard_id_from_position(self, position):
        """从箱位获取箱区ID（返回稳定键）
        
        根据2×2地理网格划分返回箱区键：
        - 对 tuple (i, j, k)：
          - 港口堆场: i=1,2 AND j=1,2 -> P-1 (左上角)
          - 港口堆场: i=3,4 AND j=1,2 -> P-2 (右上角)
          - 港口堆场: i=1,2 AND j=3,4 -> P-3 (左下角)
          - 港口堆场: i=3,4 AND j=3,4 -> P-4 (右下角)
          - 铁路堆场: i2=1,2 -> R-1
          - 铁路堆场: i2=3,4 -> R-2
        - 对 str：优先解析 "P_i_j_k"/"R_i_j_k" 格式；其次兼容 "yard-position" 的旧格式
        - 对 int：解析为港口/铁路并取 i 维度作为分组键
        """
        if position is None:
            return None
        
        # tuple 编码：按2×2地理网格划分
        if isinstance(position, tuple) and len(position) == 3:
            i, j, k = position
            if i <= 4:  # 港口堆场
                # 按2×2网格划分
                if i <= 2 and j <= 2:
                    return "P-1"  # 左上角
                elif i <= 2 and j >= 3:
                    return "P-3"  # 左下角
                elif i >= 3 and j <= 2:
                    return "P-2"  # 右上角
                else:
                    return "P-4"  # 右下角
            else:  # 铁路堆场
                i_norm = i - 4  # i2 = 1,2,3,4
                return f"R-{1 if i_norm <= 2 else 2}"
        
        # 尝试使用统一解析器解析 str/int
        coords = self._parse_position_coordinates(position)
        if coords:
            yard, i, j, k = coords
            if yard in ('P', 'R'):
                # 按2×2网格划分
                if yard == 'P':
                    if i <= 2 and j <= 2:
                        return "P-1"
                    elif i <= 2 and j >= 3:
                        return "P-3"
                    elif i >= 3 and j <= 2:
                        return "P-2"
                    else:
                        return "P-4"
                else:  # R
                    return f"R-{1 if i <= 2 else 2}"
        
        # 兼容旧的 "yard-position" 字符串格式，例如 "3-205"
        if isinstance(position, str) and '-' in position:
            try:
                yard_part = position.split('-')[0]
                return str(yard_part)
            except (ValueError, IndexError):
                return None
        
        return None
    
    def check_capacity_constraints(self, solution: Solution) -> None:
        """检查容量约束"""
        # 约束5：港口堆场容量约束
        port_capacity_violations = 0
        
        # 约束6：铁路堆场容量约束
        rail_capacity_violations = 0
        
        # 简化实现，实际应该检查每个时刻的堆场占用情况
        
        # 约束(29)：箱区作业箱量均衡约束
        balance_violations = self.check_yard_balance_constraint(solution)
        
        self.constraint_results['port_capacity_violations'] = port_capacity_violations
        self.constraint_results['rail_capacity_violations'] = rail_capacity_violations
        self.constraint_results['yard_balance_violations'] = balance_violations
    
    def print_constraint_check_results(self):
        """打印约束检查结果（区分结构性和软约束）"""
        total_violations = sum(self.constraint_results.values())
        
        # 结构性约束键（必须满足）
        structural_keys = ['position_state_violations', 'time_window_violations',
                       'time_calculation_violations', 'position_conflicts',
                       'second_position_violations', 'missing_first_position',
                       'incorrect_initial_position', 'port_capacity_violations',
                       'rail_capacity_violations', 'grouped_simultaneous_ops_violations',
                       'import_second_position_violations', 'export_second_position_violations',
                       'second_position_count_violations', 'distance_limit_violations']
        structural_violations = sum(self.constraint_results.get(k, 0) for k in structural_keys)
        
        if self.verbose:
            self._print("\n===== 约束检查报告 =====")
            if structural_violations == 0:
                self._print("所有结构性约束都满足！解决方案是可行的。")
            else:
                self._print(f"发现 {structural_violations} 个结构性约束违反。解决方案是不可行的。")
            
            soft_keys = ['import_ratio_violation', 'export_ratio_violation', 'yard_balance_violations']
            soft_violations = sum(self.constraint_results.get(k, 0) for k in soft_keys)
            if soft_violations > 0:
                self._print(f"（比例/均衡软约束 {soft_violations} 个违反，已忽略）")
        
            if structural_violations > 0:
                self._print("\n违反约束的详细情况：")
                for constraint_type, count in self.constraint_results.items():
                    if count > 0:
                        self._print(f"- {constraint_type}: {count} 个违反")
                self._print(self.get_detailed_constraint_violations())
        
        # 软约束统计（比例/均衡）
        soft_keys = ['import_ratio_violation', 'export_ratio_violation', 'yard_balance_violations']
        soft_violations = sum(self.constraint_results.get(k, 0) for k in soft_keys)
        
        # 结构性约束满足率
        structural_total = sum(1 for k in structural_keys if k in self.constraint_results)
        structural_ok = sum(1 for k in structural_keys if self.constraint_results.get(k, 0) == 0)
        satisfaction_rate = structural_ok / structural_total * 100 if structural_total > 0 else 0
        
        if self.verbose:
            self._print(f"\n结构性约束满足率: {satisfaction_rate:.2f}%")
            self._print(f"总约束违反数: {total_violations}（结构性: {structural_violations}, 软约束: {soft_violations}）")
            self._print("=========================")
    
    def check_position_state_constraints(self, solution: Solution) -> None:
        """
        检查箱位状态约束(21-27)
        约束(21)：任何一个集装箱箱位在任何时刻要么是空状态，要么是仅被一个集装箱占据的非空状态
        约束(22)：箱位状态变化时序约束
        约束(23)：同一时刻箱位操作唯一性约束
        约束(24-27)：箱位垂直堆叠约束
        """
        # 初始化违反计数
        position_state_violations = 0
        
        # 构建箱位时间状态表
        position_timeline = self._build_position_timeline(solution)
        
        # 检查约束(21)：箱位唯一占用约束
        position_state_violations += self._check_position_uniqueness(position_timeline)
        
        # 检查约束(22-23)：箱位状态变化时序约束
        transitions_violations = self._check_position_state_transitions(position_timeline)
        position_state_violations += transitions_violations
        # 检查约束(24-27)：箱位垂直堆叠约束
        stacking_violations = self._check_vertical_stacking_constraints(position_timeline)
        position_state_violations += stacking_violations

        # 追加检查：按 (yard,i,j) 分组的同刻事件互斥（同一栈位同刻最多一个操作）
        grouped_simul_violations = self._check_grouped_simultaneous_operations(position_timeline)
        position_state_violations += grouped_simul_violations
        
        # 存储结果
        self.constraint_results['position_state_violations'] = position_state_violations
        # 单独记录"堆叠违反"数量（约束24-27）
        self.constraint_results['stacking_violations'] = stacking_violations
        # 单独记录“同栈同刻事件互斥”违反数量，便于统计输出
        self.constraint_results['grouped_simultaneous_ops_violations'] = grouped_simul_violations
        # 单独记录“箱位状态变化时序”违反数量（约束22-23），便于修复器精确计数
        self.constraint_results['transition_violations'] = transitions_violations
        
        if position_state_violations > 0:
            if self.verbose:
                self._print(f"\n===== 箱位状态约束违反详情 =====")
                self._print(f"总计 {position_state_violations} 个箱位状态约束违反")
                if grouped_simul_violations > 0:
                    self._print(f"其中，同栈同刻事件互斥违反: {grouped_simul_violations} 个")
                self._print(f"===== 箱位状态约束检查完成 =====\n")
        else:
            if self.verbose:
                self._print("\n===== 箱位状态约束: 全部满足 =====\n")
    
    def _build_position_timeline(self, solution: Solution) -> Dict:
        """
        构建箱位时间状态表
        返回格式: {position: {time: {'state': 'empty'/'occupied', 'container': container_id, 'event': 'arrive'/'depart'}}}
        """
        position_timeline = {}
        
        # 处理初始箱位
        for container, position in solution.first_position.items():
            if position not in position_timeline:
                position_timeline[position] = {}
            
            # 获取到达和离开时间
            arrival_time = solution.arrival_time.get(container, 0)
            departure_time = solution.departure_time.get(container, float('inf'))
            
            # 记录到达事件
            if arrival_time not in position_timeline[position]:
                position_timeline[position][arrival_time] = []
            position_timeline[position][arrival_time].append({
                'event': 'arrive',
                'container': container,
                'position_type': 'first'
            })
            
            # 记录离开事件
            if departure_time != float('inf'):
                if departure_time not in position_timeline[position]:
                    position_timeline[position][departure_time] = []
                position_timeline[position][departure_time].append({
                    'event': 'depart',
                    'container': container,
                    'position_type': 'first'
                })
        
        # 处理第二箱位
        for container, position in solution.second_position.items():
            if position not in position_timeline:
                position_timeline[position] = {}
            
            # 获取第二箱位的到达和离开时间
            arrival_time = solution.second_arrival_time.get(container, 0)
            departure_time = solution.second_departure_time.get(container, float('inf'))
            
            # 记录到达事件
            if arrival_time not in position_timeline[position]:
                position_timeline[position][arrival_time] = []
            position_timeline[position][arrival_time].append({
                'event': 'arrive',
                'container': container,
                'position_type': 'second'
            })
            
            # 记录离开事件
            if departure_time != float('inf'):
                if departure_time not in position_timeline[position]:
                    position_timeline[position][departure_time] = []
                position_timeline[position][departure_time].append({
                    'event': 'depart',
                    'container': container,
                    'position_type': 'second'
                })
        
        return position_timeline
    
    def _check_position_uniqueness(self, position_timeline: Dict) -> int:
        """
        检查约束(21)：任何一个集装箱箱位在任何时刻要么是空状态，要么是仅被一个集装箱占据的非空状态
        """
        violations = 0
        
        for position, timeline in position_timeline.items():
            # 按时间排序事件
            sorted_times = sorted(timeline.keys())
            current_occupants = set()  # 当前占用该箱位的集装箱
            
            for time in sorted_times:
                events = timeline[time]
                
                # 处理该时刻的所有事件——先处理depart再处理arrive
                # 这样同一时刻depart和arrive不会触发C21违反（时分复用）
                depart_events = [e for e in events if e['event'] == 'depart']
                arrive_events = [e for e in events if e['event'] == 'arrive']
                for event in depart_events + arrive_events:
                    if event['event'] == 'arrive':
                        # 检查箱位是否已被占用
                        if current_occupants:
                            violations += 1
                            # [2026-05-19] 增强冲突详情：区分M型second vs N型first
                            arriving_c = event['container']
                            arriving_type = arriving_c[0]
                            arriving_ptype = event['position_type']
                            for occ_c in current_occupants:
                                occ_type = occ_c[0]
                                # 查找occupy的position_type
                                occ_ptype = 'unknown'
                                for e in events:
                                    if e['container'] == occ_c and e['event'] == 'arrive':
                                        occ_ptype = e.get('position_type', 'first')
                                        break
                                # 如果occ_c还在current_occupants中，说明它之前arrived还没depart
                                # 从timeline中查找它的position_type
                                for t, evts in timeline.items():
                                    for e in evts:
                                        if e['container'] == occ_c and e['event'] == 'arrive':
                                            occ_ptype = e.get('position_type', 'first')
                                            break
                                
                                conflict_type = "一般冲突"
                                if arriving_ptype == 'second' and arriving_type in ('M1', 'M2'):
                                    conflict_type = "M型second与现有箱冲突"
                                elif occ_ptype == 'second' and occ_type in ('M1', 'M2'):
                                    conflict_type = "现有M型second与新箱冲突"
                                elif arriving_ptype == 'first' and arriving_type in ('N1', 'N2'):
                                    conflict_type = "N型first与现有箱冲突"
                                
                                msg = (f"条目编号: 21 | 约束(21)违反 [{conflict_type}]: 箱位 {position} 在时刻 {time} "
                                       f"已被 {occ_c}({occ_ptype}) 占用，"
                                       f"集装箱 {arriving_c}({arriving_ptype}) 无法到达")
                                self._print(msg)
                                self.violation_details['position_state'].append(msg)
                        current_occupants.add(event['container'])
                    
                    elif event['event'] == 'depart':
                        # 检查集装箱是否确实在该箱位
                        if event['container'] not in current_occupants:
                            violations += 1
                            msg = (f"条目编号: 21 | 约束(21)违反: 集装箱 {event['container']} 在时刻 {time} "
                                   f"试图离开箱位 {position}，但该集装箱并未占用此箱位")
                            self._print(msg)
                            self.violation_details['position_state'].append(msg)
                        else:
                            current_occupants.remove(event['container'])
                
                # 检查是否有多个集装箱同时占用同一箱位
                if len(current_occupants) > 1:
                    violations += 1
                    # [2026-05-19] 增强：分析冲突类型
                    occupant_types = []
                    for occ_c in current_occupants:
                        occ_type = occ_c[0]
                        # 查找position_type
                        occ_ptype = 'first'
                        for t, evts in timeline.items():
                            for e in evts:
                                if e['container'] == occ_c and e['event'] == 'arrive':
                                    occ_ptype = e.get('position_type', 'first')
                                    break
                        occupant_types.append(f"{occ_c}({occ_ptype})")
                    
                    has_m_second = any('M' in occ[0] and 'second' in occ for occ in occupant_types)
                    msg = (f"条目编号: 21 | 约束(21)违反: 箱位 {position} 在时刻 {time} 被多个集装箱同时占用: "
                           f"{', '.join(occupant_types)}")
                    self._print(msg)
                    self.violation_details['position_state'].append(msg)
        
        return violations
    
    def _check_position_state_transitions(self, position_timeline: Dict) -> int:
        """
        检查约束(22-23)：箱位状态变化时序约束
        约束(22)：箱位状态变化有1个时间单位的延迟
        约束(23)：同一时刻箱位最多只能有一个操作
        """
        violations = 0
        
        for position, timeline in position_timeline.items():
            sorted_times = sorted(timeline.keys())
            
            for time in sorted_times:
                events = timeline[time]
                
                # 约束(23)：检查同一时刻是否有多个操作
                if len(events) > 1:
                    # 检查是否有冲突的操作（同时到达多个或同时离开多个）
                    arrivals = [e for e in events if e['event'] == 'arrive']
                    departures = [e for e in events if e['event'] == 'depart']
                    
                    if len(arrivals) > 1:
                        violations += 1
                        containers = [e['container'] for e in arrivals]
                        msg = f"条目编号: 23 | 约束(23)违反: 箱位 {position} 在时刻 {time} 有多个集装箱同时到达: {containers}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)
                    
                    if len(departures) > 1:
                        violations += 1
                        containers = [e['container'] for e in departures]
                        msg = f"条目编号: 23 | 约束(23)违反: 箱位 {position} 在时刻 {time} 有多个集装箱同时离开: {containers}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)
                    
                    # 检查是否有一个离开同时另一个到达的情况
                    # 约束(23): 同一位置同一时刻不能出现depart+arrive
                    if len(arrivals) > 0 and len(departures) > 0:
                        violations += 1
                        arr_containers = [e['container'] for e in arrivals]
                        dep_containers = [e['container'] for e in departures]
                        msg = f"条目编号: 23 | 约束(23)违反: 箱位 {position} 在时刻 {time} 一个离开同时另一个到达: 离开={dep_containers}, 到达={arr_containers}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)
        
        return violations
    
    def _check_vertical_stacking_constraints(self, position_timeline: Dict) -> int:
        """
        检查约束(24-27)：箱位垂直堆叠约束
        约束(24)：不能出现上层箱位非空而下层箱位空的情况
        约束(25-26)：箱位状态变化的合法性
        约束(27)：初始状态设定
        """
        violations = 0
        
        # 获取所有箱位并按层级分组
        position_layers = self._group_positions_by_layer(position_timeline.keys())
        
        # 为每个箱区检查垂直堆叠约束
        for yard_positions in position_layers.values():
            violations += self._check_yard_vertical_constraints(yard_positions, position_timeline)

        return violations

    def _check_grouped_simultaneous_operations(self, position_timeline: Dict) -> int:
        """
        检查同一栈位 (yard,i,j) 在同一时刻是否发生多个操作（到达/离开）
        要求：同一栈位同一时刻最多只能有一个操作，避免上下层同时操作（如同时离开）。
        """
        violations = 0

        # 使用已有分组，键格式：{(yard, i, j): {layer: position}}
        position_layers = self._group_positions_by_layer(position_timeline.keys())

        for group_key, layer_map in position_layers.items():
            # 汇总该栈位的所有事件
            combined_events = {}
            for layer, pos in layer_map.items():
                if pos not in position_timeline:
                    continue
                for t, events in position_timeline[pos].items():
                    if t not in combined_events:
                        combined_events[t] = []
                    # 标注来源层级，便于输出
                    for e in events:
                        combined_events[t].append({
                            'event': e['event'],
                            'container': e['container'],
                            'position': pos,
                            'layer': layer,
                        })

            # 检查同刻是否有多个操作 (使用 1e-3 容忍度进行时间聚类)
            sorted_times = sorted(combined_events.keys())
            time_groups = []
            if sorted_times:
                current_group = [sorted_times[0]]
                for idx in range(1, len(sorted_times)):
                    if sorted_times[idx] - sorted_times[idx-1] < 1e-3:
                        current_group.append(sorted_times[idx])
                    else:
                        time_groups.append(current_group)
                        current_group = [sorted_times[idx]]
                time_groups.append(current_group)

            for group in time_groups:
                t = group[0]
                events_at_t = []
                for gt in group: events_at_t.extend(combined_events[gt])
                
                if len(events_at_t) > 1:
                    # 特例：时刻 0 的已堆存集装箱(M1/M2)到达不计入互斥（初始状态）
                    # 同时，t=0 的 N 型到达（若存在）也不计入，因为它们表示"已计划但尚未物理到达"
                    if abs(t) < 1e-3:
                        all_arrive = all(e['event'] == 'arrive' for e in events_at_t)
                        if all_arrive:
                            continue
                            
                    # 统计到达与离开分别数量
                    arrivals = [e for e in events_at_t if e['event'] == 'arrive']
                    departures = [e for e in events_at_t if e['event'] == 'depart']

                    # C23严格: 同位置depart+arrive也算违反
                    # 约束(23)原文: 同时刻不能出现一个离开而同时另一个又到达

                    # 任意同刻多操作都视为互斥违反
                    violations += 1
                    # 输出详细信息，突出同刻上下层同时离开的情况
                    if len(departures) >= 2:
                        dep_info = [(e['container'], e['position'], e['layer']) for e in departures]
                        msg = f"条目编号: 23 | 同栈互斥违反: 栈位{group_key} 在时刻 {t} 有多个离开操作: {dep_info}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)
                    elif len(arrivals) >= 2:
                        arr_info = [(e['container'], e['position'], e['layer']) for e in arrivals]
                        msg = f"条目编号: 23 | 同栈互斥违反: 栈位{group_key} 在时刻 {t} 有多个到达操作: {arr_info}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)
                    else:
                        mix_info = [(e['event'], e['container'], e['position'], e['layer']) for e in events_at_t]
                        msg = f"条目编号: 23 | 同栈互斥违反: 栈位{group_key} 在时刻 {t} 同时发生多个操作: {mix_info}"
                        self._print(msg)
                        self.violation_details['position_state'].append(msg)

        return violations
    
    def _group_positions_by_layer(self, positions) -> Dict:
        """
        将箱位按照箱区和层级分组
        返回格式: {(yard, i, j): {layer: position}}
        """
        position_groups = {}
        
        for position in positions:
            # 解析箱位坐标
            coords = self._parse_position_coordinates(position)
            if coords:
                yard, i, j, k = coords
                group_key = (yard, i, j)
                
                if group_key not in position_groups:
                    position_groups[group_key] = {}
                
                position_groups[group_key][k] = position
        
        return position_groups
    
    def _parse_position_coordinates(self, position):
        """
        解析箱位坐标
        返回 (yard, i, j, k) 或 None
        """
        try:
            if isinstance(position, str):
                # 假设格式为 "P_i_j_k" 或 "R_i_j_k"
                parts = position.split('_')
                if len(parts) == 4:
                    yard = parts[0]  # 'P' 或 'R'
                    i, j, k = int(parts[1]), int(parts[2]), int(parts[3])
                    return (yard, i, j, k)
            elif isinstance(position, int):
                # 假设整数编码：港口堆场 1-32，铁路堆场 101-116
                if 1 <= position <= 32:
                    # 港口堆场：4x4x2 = 32个箱位
                    position -= 1
                    k = position % 2 + 1
                    j = (position // 2) % 4 + 1
                    i = (position // 8) + 1
                    return ('P', i, j, k)
                elif 101 <= position <= 116:
                    # 铁路堆场：4x2x2 = 16个箱位
                    position -= 101
                    k = position % 2 + 1
                    j = (position // 2) % 2 + 1
                    i = (position // 4) + 1
                    return ('R', i, j, k)
            elif isinstance(position, tuple):
                if len(position) == 3:
                    yard_idx, j, k = position
                    yard = 'P' if yard_idx <= 4 else 'R'
                    i = yard_idx if yard_idx <= 4 else yard_idx - 4
                    return (yard, i, j, k)
        except:
            pass
        
        return None
    
    def _check_yard_vertical_constraints(self, layer_positions, position_timeline) -> int:
        """
        检查单个箱区的垂直堆叠约束
        【2026-06-11】改进：使用占用计数代替二元状态，支持时分复用。
        同一位置在不同时间可被不同容器占用，只要在任一时刻有至少1个容器在下层即可。
        """
        violations = 0

        if not layer_positions:
            return violations

        # 获取所有时间点（包含事件时刻、t+1 生效时刻、以及中间所有整数时刻
        # ——修复 C24 时间采样盲区：原实现仅在事件时刻{t, t+1}检查，事件稀疏时
        # 相邻事件之间的数十个时刻完全未检查，导致"悬空"被漏报）
        all_times = set()
        for layer, position in layer_positions.items():
            if position in position_timeline:
                for t in position_timeline[position].keys():
                    all_times.add(t)
                    all_times.add(t + 1)
        if all_times:
            # 将 min..max 之间的所有整数时刻加入检查，关闭采样间隙
            min_t, max_t = int(min(all_times)), int(max(all_times))
            for t in range(min_t, max_t + 1):
                all_times.add(float(t))

        if not all_times:
            return violations

        # 按时间顺序检查每个时刻的状态
        sorted_times = sorted(all_times)

        # 初始化箱位占用计数（约束27）：已堆存集装箱在时刻0就占用
        # 使用计数而非二元状态，支持时分复用（同一位置多个容器不同时段占用）
        occupancy_count = {}
        for layer, position in layer_positions.items():
            if position in position_timeline and 0 in position_timeline[position]:
                events_at_0 = position_timeline[position][0]
                arrive_count = sum(1 for e in events_at_0 if e['event'] == 'arrive')
                occupancy_count[layer] = arrive_count
            else:
                occupancy_count[layer] = 0
        # 确保缺失的中间层级也被初始化为0（例如tier-2空而导致
        # _group_positions_by_layer 未将其纳入 → tier-2→tier-3悬空漏检）
        if layer_positions:
            max_k = max(layer_positions.keys())
            for k in range(1, max_k + 1):
                if k not in occupancy_count:
                    occupancy_count[k] = 0

        # 记录延迟生效的占用变更：time -> [(layer, delta)]
        # delta = +1 for arrive, -1 for depart
        pending_changes: Dict[int, list] = {}

        # 遍历时间轴
        for time in sorted_times:
            # 1) 应用在当前时刻到期的延迟变更
            if time in pending_changes:
                for layer, delta in pending_changes[time]:
                    occupancy_count[layer] = max(0, occupancy_count[layer] + delta)
                del pending_changes[time]

            # 2) 检查垂直堆叠约束(24)
            # 下层有≥1个占用且上层有≥1个占用 → OK
            # 下层空(0)且上层有占用(≥1) → 违反
            layers_sorted = sorted(occupancy_count.keys())
            for idx in range(len(layers_sorted) - 1):
                lower_layer = layers_sorted[idx]
                upper_layer = layers_sorted[idx + 1]
                if (occupancy_count[lower_layer] == 0 and
                    occupancy_count[upper_layer] > 0):
                    violations += 1
                    lower_pos = layer_positions.get(lower_layer, "(空层级)")
                    upper_pos = layer_positions.get(upper_layer, "(空层级)")
                    msg = (f"条目编号: 24 | 约束(24)违反: 时刻 {time}，下层箱位 {lower_pos} 为空，"
                           f"但上层箱位 {upper_pos} 被占用")
                    if self.verbose:
                        self._print(msg)
                    self.violation_details['position_state'].append(msg)

            # 3) 读取当前时刻事件，安排 t+1 生效的占用变更
            for layer, position in layer_positions.items():
                if position in position_timeline and time in position_timeline[position]:
                    events = position_timeline[position][time]
                    for event in events:
                        if time == 0 and event['event'] == 'arrive':
                            continue  # 初始占用已在初始化时处理
                        effect_time = time + 1
                        if event['event'] == 'arrive':
                            pending_changes.setdefault(effect_time, []).append((layer, +1))
                        elif event['event'] == 'depart':
                            pending_changes.setdefault(effect_time, []).append((layer, -1))

        return violations

    def _get_distance(self, pos1, pos2):
        """约束检查器内部的距离计算，优先使用数据集字典，缺失时回退默认值"""
        data = self.data
        
        def is_port_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] <= 4
        
        def is_rail_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] > 4
        
        def port_ij(pos):
            if is_port_tuple(pos):
                return (pos[0], pos[1])
            return None
        
        def rail_ij(pos):
            if is_rail_tuple(pos):
                return (pos[0] - 4, pos[1])
            return None
        
        def lookup(key, tpl, default):
            dic = data.get(key, {})
            try:
                return float(dic.get(tpl, default))
            except Exception:
                return float(default)
        
        # 船/列车到箱位
        if pos1 == 'ship':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dship_to_p', (i1, j1), 50.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dship_to_r', (i2, j2), 150.0)
            return 80.0
        if pos1 == 'train':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dtrain_to_p', (i1, j1), 120.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dtrain_to_r', (i2, j2), 30.0)
            return 80.0
        
        # 箱位到船/列车
        if pos2 == 'ship':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_ship', (i1, j1), 50.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_ship', (i2, j2), 150.0)
            return 80.0
        if pos2 == 'train':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_train', (i1, j1), 120.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_train', (i2, j2), 30.0)
            return 80.0
        
        # 箱位到箱位
        if is_port_tuple(pos1) and is_port_tuple(pos2):
            return 20.0
        if is_rail_tuple(pos1) and is_rail_tuple(pos2):
            return 15.0
        if is_port_tuple(pos1) and is_rail_tuple(pos2):
            i1, j1 = port_ij(pos1)
            i2, j2 = rail_ij(pos2)
            return lookup('Dp_to_r', (i1, j1, i2, j2), 100.0)
        if is_rail_tuple(pos1) and is_port_tuple(pos2):
            i2, j2 = rail_ij(pos1)
            i1, j1 = port_ij(pos2)
            return lookup('Dr_to_p', (i2, j2, i1, j1), 100.0)
        
        return 80.0

    def _get_transport_time(self, pos1, pos2):
        """获取两个位置之间的运输时间，按距离/速度计算"""
        distance = self._get_distance(pos1, pos2)
        speed = float(self.v)
        transport_time = distance / speed
        return transport_time

    # ===== 【dynamic】CLI可覆盖约束 =====

    def check_second_position_count_constraint(self, solution: Solution) -> None:
        """检查第二箱位总数约束 (from --second-pos)
        要求第二箱位的总数 == self.second_pos_target
        """
        actual_count = len([sp for sp in solution.second_position.values() if sp is not None])
        target = self.second_pos_target
        if actual_count != target:
            self.constraint_results['second_position_count_violations'] = abs(actual_count - target)
            self.violation_details['second_position_count'].append(
                f"第二箱位总数: 实际={actual_count}, 目标={target}"
            )
        else:
            self.constraint_results['second_position_count_violations'] = 0

    def check_distance_limit_constraint(self, solution: Solution) -> None:
        """检查运输距离约束 (from --D)
        要求总运输距离 <= self.distance_limit
        """
        total_dist = sum(solution.transport_distance.values())
        if total_dist > self.distance_limit:
            self.constraint_results['distance_limit_violations'] = 1
            self.violation_details['distance_limit'].append(
                f"总运输距离: 实际={total_dist:.1f}, 上限={self.distance_limit}, 超额={total_dist - self.distance_limit:.1f}"
            )
        else:
            self.constraint_results['distance_limit_violations'] = 0

