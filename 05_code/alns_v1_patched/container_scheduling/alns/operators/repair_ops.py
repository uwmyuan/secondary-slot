import random
import math
from solution import Solution


class RepairOpsMixin:
    def _get_reserved_rail_positions(self, solution: Solution) -> set:
        """
        识别需要为 M1 第二箱位预留的铁路位置。
        
        M1 初始在港口必须分配铁路第二箱位。当 M1 尚未获得第二箱位时，
        部分铁路位置应保留给它们。
        
        简单策略：为每个需要第二箱位的 M1 预留一个铁路位置。
        """
        # 统计需要第二箱位的 M1 数量
        m1_needing_second = 0
        for c, fp in solution.first_position.items():
            ctype = self.get_container_type(c)
            if ctype != 'M1': continue
            if not isinstance(fp, tuple) or len(fp) < 1: continue
            if fp[0] > 4: continue  # M1 at rail, no second needed
            if c in solution.second_position: continue  # already has one
            m1_needing_second += 1
        
        if m1_needing_second == 0:
            return set()
        
        # 预留最靠前的铁路位置给 M1
        reserved = set()
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        for i2 in [5, 6]:  # yards 5,6 (closest to train)
            for j in [1, 2]:
                for k in [1, 2]:
                    pos = (i2, j, k)
                    if pos not in occupied and len(reserved) < m1_needing_second:
                        reserved.add(pos)
        
        return reserved
    def _apply_repair_operator(self, solution: Solution, operator: str):
        """应用修复操作符。
        - `greedy_insert`：贪心插入未分配集装箱到候选堆场的最优位置。
        - `regret_insert`：按后悔值排序，优先插入后悔值高的集装箱。
        - `m1_second_aware`：先为 M1 分配第二箱位再插剩余容器。
        - `ratio_swap`：比例交换修复。
        - `early_departure_batch`：强制 M1/M2 early departure 批量分配第二箱位。
        - `n2_port_ratio`：专修 N2 港口比例，为铁路 N2 分配港口 J1coast 第二箱位。
        - `coordinated_restart_repair`：全局重建 repair 端。
        """
        if operator == 'greedy_insert':
            self._greedy_insert(solution)
        elif operator == 'regret_insert':
            self._regret_insert(solution)
        elif operator == 'm1_second_aware':
            self._m1_second_aware_repair(solution)
        elif operator == 'ratio_swap':
            self._greedy_insert(solution)
        elif operator == 'early_departure_batch':
            self._early_departure_batch_assign(solution)
        elif operator == 'n2_port_ratio':
            self._n2_port_ratio_repair(solution)
        elif operator == 'coordinated_restart_repair':
            self._coordinated_restart_repair(solution)
        elif operator == 'gurobi_inspired':
            self._gurobi_inspired_repair(solution)
        elif operator == 'ucfr':
            self._ucfr_repair(solution)
        elif operator == 'ipgr':
            self._ipgr_repair(solution)
        elif operator == 'n1_rail_quota':
            self._n1_rail_quota_repair(solution)
        elif operator == 'joint_second_reservation':
            self._joint_second_reservation_repair(solution)
        else:
            self._greedy_insert(solution)

    def _greedy_insert(self, solution: Solution):
        """贪心插入 + N1优先tier-1 + 两两交换"""
        # 获取未分配的集装箱
        unassigned_containers = []
        for container in self.containers:
            if container not in solution.first_position:
                unassigned_containers.append(container)
        if not unassigned_containers:
            return

        # ===== 方向C: N1优先tier-1，N2可tier-2/3 =====
        # N1（进口）需要tier-1长覆盖且去铁路第二 → 必须tier-1
        # N2（出口）depart较早可上tier-2/3
        n1_list = [c for c in unassigned_containers if c[0] == 'N1']
        n2_list = [c for c in unassigned_containers if c[0] == 'N2']
        other_list = [c for c in unassigned_containers if c[0] not in ('N1', 'N2')]
        
        # N2按dep降序（晚离开的优先）
        if n2_list:
            n2_with = []
            for c in n2_list:
                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                _, lv = self._get_time_window('N2', oid)
                n2_with.append((c, lv))
            n2_with.sort(key=lambda x: x[1], reverse=True)
            n2_list = [c for c, _ in n2_with]
        
        unassigned_containers = n1_list + n2_list + other_list

        for container in unassigned_containers:
            container_type = self.get_container_type(container)
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(container_type, orig_id)

            existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            
            # 目标堆场
            if container_type in ['M1', 'N1']:
                if container_type == 'N1':
                    target_yards = [5, 6, 7, 8]
                else:
                    target_yards = [1, 2, 3, 4]
            elif container_type in ['M2', 'N2']:
                try:
                    total_n2 = sum(1 for c in self.containers if self.get_container_type(c) == 'N2')
                    current_port_n2 = sum(1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'N2' and isinstance(pos, tuple) and pos[0] <= 4)
                    required_port_n2 = int(math.ceil(float(total_n2) * 0.5))
                except Exception:
                    current_port_n2, required_port_n2 = 0, 0
                target_yards = [1, 2, 3, 4] if current_port_n2 < required_port_n2 else [5, 6, 7, 8]
            else:
                target_yards = [5, 6, 7, 8]

            # ===== 【2026-05-23 修改】时间窗感知位置搜索前置 =====
            # 核心改进：对于N型容器，先进行时间窗检查，避免与M型second_position冲突
            # 原逻辑：先物理占用检查 -> 时间窗检查（仅在物理检查非空时）
            # 新逻辑：时间窗检查作为前置条件，物理占用只作为fallback
            if container_type in ('N1', 'N2') and solution is not None:
                tw_positions = []
                for yard_id in target_yards:
                    tw_positions.extend(
                        self._available_time_window_positions(yard_id, set(), solution, earliest, latest)
                    )
                if container_type == 'N1' and not tw_positions:
                    for yard_id in [1, 2, 3, 4]:
                        tw_positions.extend(
                            self._available_time_window_positions(yard_id, set(), solution, earliest, latest)
                        )
                if container_type == 'N2' and not tw_positions:
                    fallback = [5, 6, 7, 8] if target_yards == [1, 2, 3, 4] else [1, 2, 3, 4]
                    for yid in fallback:
                        tw_positions.extend(
                            self._available_time_window_positions(yid, set(), solution, earliest, latest)
                        )
                available_positions_all = tw_positions
            
            # 如果时间窗检查未返回结果，回退到物理占用检查
            if not available_positions_all:
                available_positions_all = []
                for yard_id in target_yards:
                    available_positions_all.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
                if container_type == 'N1' and not available_positions_all:
                    for yard_id in [1, 2, 3, 4]:
                        available_positions_all.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
                if container_type == 'N2' and not available_positions_all:
                    fallback = [5, 6, 7, 8] if target_yards == [1, 2, 3, 4] else [1, 2, 3, 4]
                    for yid in fallback:
                        available_positions_all.extend(self._available_positions_in_yard_global(yid, existing_positions))
            
            # ===== 【2026-05-23 REPRO】堆叠感知过滤: tier-2+必须被tier-1覆盖 =====
            if container_type in ('N1', 'N2') and solution is not None and available_positions_all:
                stacking_safe = []
                for pos in available_positions_all:
                    if not isinstance(pos, tuple) or len(pos) < 3:
                        stacking_safe.append(pos)
                        continue
                    if pos[2] == 1:
                        stacking_safe.append(pos)  # tier-1 always safe
                        continue
                    # tier-2+: 检查下层是否全覆盖该容器的时间窗(延迟模型)
                    lower_pos = (pos[0], pos[1], pos[2] - 1)
                    covered = False
                    # 【v37】延迟模型C24: 下层有效占用[a+1,d+1)需覆盖上层有效占用[arr+1,dep+1)
                    # 收集下层所有有效占用区间并合并
                    lower_intervals = []
                    for c2, fcal in solution.first_position.items():
                        if fcal == lower_pos:
                            c2_a = solution.arrival_time.get(c2, 0)
                            c2_d = solution.departure_time.get(c2, 0)
                            lower_intervals.append((c2_a + 1, c2_d + 1))
                    for c2, scal in solution.second_position.items():
                        if scal == lower_pos:
                            c2_a = solution.second_arrival_time.get(c2, 0)
                            c2_d = solution.second_departure_time.get(c2, 0)
                            lower_intervals.append((c2_a + 1, c2_d + 1))
                    if lower_intervals:
                        lower_intervals.sort()
                        merged = []
                        for s, e in lower_intervals:
                            if merged and s <= merged[-1][1]:
                                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
                            else:
                                merged.append((s, e))
                        # 检查上层有效占用[arr+1, dep+1)是否被包含
                        upper_start = est_arr + 1
                        upper_end = est_dep + 1
                        covered = any(s <= upper_start + 0.01 and e >= upper_end - 0.01 for s, e in merged)
                    if covered:
                        stacking_safe.append(pos)
                if stacking_safe:
                    available_positions_all = stacking_safe
                # 如果没有堆叠安全的位置,保留原列表(让后续逻辑处理)
            
            if not available_positions_all:
                continue
            
            # ===== 时间窗匹配：对N型容器 =====
            if container_type in ('N1', 'N2') and solution is not None:
                def _compute_n_time(pos):
                    """估算N在pos的arr/dep"""
                    if container_type == 'N1':
                        base_a = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                        n_a = int(base_a) + 1
                    else:
                        base_a = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                        n_a = int(base_a) + 1
                    l_key = 'Limp_n' if container_type=='N1' else 'Lexp_n'
                    Lv = float(self.data.get(l_key, {}).get(orig_id, 100.0))
                    n_d = int(Lv) - 2
                    return n_a, n_d
                
                tier1_cands = [p for p in available_positions_all if isinstance(p, tuple) and p[2] == 1]
                tier23_cands = [p for p in available_positions_all if isinstance(p, tuple) and p[2] > 1]
                
                # ===== 方向C: N1只放tier-1 =====
                if container_type == 'N1' and tier1_cands:
                    available_positions_all = tier1_cands
                elif container_type == 'N1':
                    # N1无tier-1可选 → 只能用tier-2/3
                    pass  # 保留所有
                else:
                    # N2: 检查每个tier-2/3的tier-1覆盖
                    matched = []
                    unmatched = []
                    for pos in tier23_cands:
                        n_a, n_d = _compute_n_time(pos)
                        t1p = (pos[0], pos[1], 1)
                        ok = False
                        for c2, fcal in solution.first_position.items():
                            if fcal == t1p:
                                t1d = solution.departure_time.get(c2, 100)
                                if t1d >= n_d - 0.5:
                                    ok = True
                                break
                        if not ok:
                            for c2, scal in solution.second_position.items():
                                if scal == t1p:
                                    t1d = solution.second_departure_time.get(c2, 0)
                                    if t1d >= n_d - 0.5:
                                        ok = True
                                    break
                        (matched if ok else unmatched).append(pos)
                    
                    if tier1_cands:
                        available_positions_all = tier1_cands
                    elif matched:
                        available_positions_all = matched
                    elif not unmatched:
                        pass
                    else:
                        # ===== 方向B: 两两交换 =====
                        # 无匹配的tier-2/3 → 扫描已有N，如果交换后双方都更好则执行
                        if self._try_swap_with_existing_n(solution, container, container_type, 
                                                           orig_id, earliest, latest, unmatched, target_yards):
                            continue  # 已通过交换放置，跳过后续逻辑

            first_pos = self._select_optimal_first_position(container_type, available_positions_all, earliest, latest, {}, solution)
            if not first_pos:
                continue

            solution.first_position[container] = first_pos
            # 时间计算
            if container_type == 'N1':
                base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                arrival_exact = int(base_arr) + 1
            elif container_type == 'N2':
                base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                arrival_exact = int(base_arr) + 1
            else:
                arrival_exact = 0  # M1/M2 arrival = 0
            arrival_clamped = max(float(earliest), min(float(latest)-1.0, float(arrival_exact)))
            solution.arrival_time[container] = float(arrival_clamped)
            min_dep = float(solution.arrival_time[container]) + 1.0
            dep = float(solution.departure_time.get(container, min_dep))
            # No second position: dep = int(L) - 2
            if container_type in ('N1', 'N2'):
                l_key = 'Limp_n' if container_type == 'N1' else 'Lexp_n'
                L = float(self.data.get(l_key, {}).get(orig_id, 100.0))
                formula_dep = int(L) - 2
                dep = max(min_dep, min(dep, float(formula_dep)))
            elif container_type in ('M1', 'M2'):
                l_key = 'Limp_m' if container_type == 'M1' else 'Lexp_m'
                L = float(self.data.get(l_key, {}).get(orig_id, 100.0))
                formula_dep = int(L) - 2
                dep = max(min_dep, min(dep, float(formula_dep)))
            solution.departure_time[container] = dep

            # 第二箱位分配（出口铁路→港口，进口港口→铁路）
            is_first_port = isinstance(first_pos, tuple) and first_pos[0] <= 4
            needs_second = False
            if container_type in ['M1', 'N1'] and is_first_port:
                needs_second = True
                target_second_yards = [5, 6, 7, 8]
            elif container_type in ['M2', 'N2'] and not is_first_port:
                needs_second = True
                target_second_yards = [1, 2, 3, 4]
            else:
                target_second_yards = []

            if needs_second and target_second_yards:
                second_candidates = []
                existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                for yid in target_second_yards:
                    second_candidates.extend(self._available_positions_in_yard_global(yid, existing_positions))
                second_pos = self._select_optimal_second_position(
                    container, first_pos, second_candidates, earliest, latest, solution, {})
                if second_pos:
                    solution.second_position[container] = second_pos
                    transport_time = self._get_transport_time(first_pos, second_pos)
                    first_dep = solution.departure_time[container]
                    ideal_sarr = float(int(first_dep)) + 1
                    try:
                        final_leg_time = self._get_transport_time(second_pos, 'train' if container_type in ['M1','N1'] else 'ship')
                    except Exception:
                        final_leg_time = 0.0
                    strict_dep_upper = float(int(latest)) - 2
                    max_arr_allowed = float(int(latest)) - 3
                    min_allowed = max(ideal_sarr, float(earliest), float(first_dep) + 1.0)
                    sarr = max(min_allowed, min(ideal_sarr, float(int(latest)) - 3, float(max_arr_allowed)))
                    min_sdep_needed = float(sarr) + 1.0
                    if strict_dep_upper < min_sdep_needed:
                        adjusted = max(min_allowed, float(int(latest)) - 4)
                        if adjusted + 1.0 > strict_dep_upper:
                            del solution.second_position[container]
                            continue
                        sarr = adjusted
                    solution.second_arrival_time[container] = float(sarr)
                    min_sdep = float(sarr) + 1.0
                    sdep_existing = solution.second_departure_time.get(container, min_sdep)
                    solution.second_departure_time[container] = min(float(strict_dep_upper), max(min_sdep, float(sdep_existing)))

    def _try_swap_with_existing_n(self, solution, new_container, ctype, orig_id, earliest, latest, 
                                    bad_positions, target_yards):
        """
        方向B: 两两交换 - 当新容器在tier-2/3找不到好位置时，
        扫描已有N容器，看是否有交换后双方都更好的方案。
        """
        if ctype not in ('N1', 'N2'):
            return False
        
        # 粗略估算新容器的时间
        v = float(getattr(self, 'v', 6))
        base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(orig_id, 0))
        l_key = 'Limp_n' if ctype == 'N1' else 'Lexp_n'
        L_new = float(self.data.get(l_key, {}).get(orig_id, 100.0))
        
        # 扫描每个已有位置的N
        for exist_c, exist_p in list(solution.first_position.items()):
            if exist_c[0] not in ('N1', 'N2'):
                continue
            if solution.container_type_map.get(exist_c, {}).get('locked_first', False):
                continue
            if not isinstance(exist_p, tuple):
                continue
            if exist_p[2] != 1:  # 只考虑tier-1的N
                continue
            if exist_c in solution.second_position:
                continue  # 有second的移动影响太大
            
            # 检查: 如果新容器占tier-1, 旧容器去tier-2/3
            # 需要: 新在tier-1的时间窗覆盖旧在tier-2/3的时间窗
            exist_oid = solution.container_type_map.get(exist_c, {}).get('original_id', exist_c[1])
            exist_l_key = 'Limp_n' if exist_c[0] == 'N1' else 'Lexp_n'
            L_exist = float(self.data.get(exist_l_key, {}).get(exist_oid, 100.0))
            exist_arr = solution.arrival_time.get(exist_c, 0)
            exist_dep = solution.departure_time.get(exist_c, 100)
            
            # 创建位置-时间配对
            c1_new_pos = exist_p  # 新容器去旧容器的tier-1
            c2_new_pos = (exist_p[0], exist_p[1], 2)  # 旧容器上tier-2
            
            # 检查c2_new_pos是否被占用
            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            if c2_new_pos in occupied:
                continue
            
            # 检查交换后的时间可行性
            # 新容器去tier-1: 自动满足（tier-1不需下层支撑）
            # 旧容器去tier-2: 需要tier-1（新容器）覆盖
            # 还需要计算新容器的精确时间
            
            # 粗略估算新在tier-1的时间
            dst_new = 'train' if ctype == 'N1' else 'ship'
            d_dst_new = self._get_distance(c1_new_pos, dst_new)
            new_dep = int(L_new) - 2
            new_arr = int(base_a) + 1
            
            # 【v37】延迟模型C24: 新在tier-1有效占用[new_arr+1, new_dep+1)需覆盖旧上tier-2有效占用[exist_arr+1, exist_dep+1)
            if new_dep + 1 < exist_dep + 1 - 0.01 or new_arr + 1 > exist_arr + 1 + 0.01:
                continue  # 新容器有效占用无法覆盖旧容器
            
            # 执行交换
            solution.first_position[new_container] = c1_new_pos
            solution.first_position[exist_c] = c2_new_pos
            # 更新时间
            solution.arrival_time[new_container] = float(int(new_arr))
            solution.departure_time[new_container] = float(int(new_dep))
            solution.arrival_time[exist_c] = float(exist_arr)
            solution.departure_time[exist_c] = float(exist_dep)
            
            return True
        
        return False

    def _regret_insert(self, solution: Solution):
        """后悔插入：使用选择策略，插入后执行第二箱位时间守卫"""
        # 获取未分配的集装箱
        unassigned_containers = []
        for container in self.containers:
            if container not in solution.first_position:
                unassigned_containers.append(container)

        if not unassigned_containers:
            return

        # 计算每个集装箱的后悔值（简化版：可用位置数量越少，后悔值越高）
        container_regrets = []
        for container in unassigned_containers:
            container_type = self.get_container_type(container)
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(container_type, orig_id)
            existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            if container_type in ['M1', 'N1']:
                # N1 优先铁路，铁路无位时再考虑港口
                if container_type == 'N1':
                    target_yards = [5, 6, 7, 8]
                else:
                    target_yards = [1, 2, 3, 4]
            elif container_type in ['M2', 'N2']:
                # 动态维持 N2 港口比例达标
                try:
                    total_n2 = sum(1 for c in self.containers if self.get_container_type(c) == 'N2')
                    current_port_n2 = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'N2' and isinstance(pos, tuple) and pos[0] <= 4
                    )
                    required_port_n2 = int(math.ceil(float(total_n2) * 0.5))
                except Exception:
                    current_port_n2 = 0
                    required_port_n2 = 0
                target_yards = [1, 2, 3, 4] if current_port_n2 < required_port_n2 else [5, 6, 7, 8]
            else:
                target_yards = [5, 6, 7, 8]
            all_available_positions = []
            for yard_id in target_yards:
                all_available_positions.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
            regret = max(0, 100 - len(all_available_positions))
            container_regrets.append((container, regret))

        # 按后悔值排序
        container_regrets.sort(key=lambda x: x[1], reverse=True)

        # 逐个插入
        for container, _ in container_regrets:
            container_type = self.get_container_type(container)
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(container_type, orig_id)
            existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            if container_type in ['M1', 'N1']:
                if container_type == 'N1':
                    target_yards = [5, 6, 7, 8]
                else:
                    target_yards = [1, 2, 3, 4]
            elif container_type in ['M2', 'N2']:
                # 与 greedy_insert 相同的动态港口比例逻辑
                try:
                    total_n2 = sum(1 for c in self.containers if self.get_container_type(c) == 'N2')
                    current_port_n2 = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'N2' and isinstance(pos, tuple) and pos[0] <= 4
                    )
                    required_port_n2 = int(math.ceil(float(total_n2) * 0.5))
                except Exception:
                    current_port_n2 = 0
                    required_port_n2 = 0
                target_yards = [1, 2, 3, 4] if current_port_n2 < required_port_n2 else [5, 6, 7, 8]
            else:
                target_yards = [5, 6, 7, 8]
            all_available_positions = []
            for yard_id in target_yards:
                all_available_positions.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
            # 若为 N1 且铁路无位，回退港口尝试
            if container_type == 'N1' and not all_available_positions:
                for yard_id in [1, 2, 3, 4]:
                    all_available_positions.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
            # 若为 N2 且目标堆场无位，强制回退另一侧
            if container_type == 'N2' and not all_available_positions:
                fallback_yards = [5, 6, 7, 8] if target_yards == [1, 2, 3, 4] else [1, 2, 3, 4]
                for yard_id in fallback_yards:
                    all_available_positions.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
            if not all_available_positions:
                continue

            # 使用选择策略挑选首箱位（加入当前堆场作业量以增强均衡偏好）
            current_wl = {}
            try:
                current_wl = self._compute_yard_workload(solution)
            except Exception:
                current_wl = {}
            # 当为 N2 且分配至港口时，优先选择 J1coast（包含已堆存 M2 的静态数量）
            if container_type in ['N2'] and all(yi <= 4 for yi in target_yards):
                try:
                    static_m2_port = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'M2' and isinstance(pos, tuple) and pos[0] <= 4
                    )
                    static_m2_coast = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'M2' and isinstance(pos, tuple) and pos[0] <= 4 and self._is_coast_position(pos)
                    )
                    current_port_n2 = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'N2' and isinstance(pos, tuple) and pos[0] <= 4
                    )
                    current_coast_n2 = sum(
                        1 for c, pos in solution.first_position.items()
                        if self.get_container_type(c) == 'N2' and isinstance(pos, tuple) and pos[0] <= 4 and self._is_coast_position(pos)
                    )
                    coast_needed_after_add = max(0, int(math.ceil(float(static_m2_port + current_port_n2 + 1) * 0.5)) - int(static_m2_coast))
                except Exception:
                    current_coast_n2 = 0
                    coast_needed_after_add = 0
                if current_coast_n2 < coast_needed_after_add:
                    all_available_positions = [p for p in all_available_positions if self._is_coast_position(p)] or all_available_positions
            first_pos = self._select_optimal_first_position(container_type, all_available_positions, earliest, latest, current_wl, solution)
            if not first_pos:
                continue
            solution.first_position[container] = first_pos
            if container_type == 'N1':
                base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                arrival_exact = int(base_arr) + 1
            elif container_type == 'N2':
                base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                arrival_exact = int(base_arr) + 1
            else:
                arrival_exact = 0  # M1/M2 arrival = 0
            arrival_clamped = max(float(earliest), min(float(latest) - 1.0, float(arrival_exact)))
            solution.arrival_time[container] = float(arrival_clamped)
            min_departure = float(solution.arrival_time[container]) + 1.0
            departure = float(solution.departure_time.get(container, min_departure))
            # No second position: dep = int(L) - 2
            if container_type in ('N1', 'N2'):
                l_key = 'Limp_n' if container_type == 'N1' else 'Lexp_n'
                L = float(self.data.get(l_key, {}).get(orig_id, 100.0))
                formula_dep = int(L) - 2
                departure = max(min_departure, min(departure, float(formula_dep)))
            elif container_type in ('M1', 'M2'):
                l_key = 'Limp_m' if container_type == 'M1' else 'Lexp_m'
                L = float(self.data.get(l_key, {}).get(orig_id, 100.0))
                formula_dep = int(L) - 2
                departure = max(min_departure, min(departure, float(formula_dep)))
            solution.departure_time[container] = departure

            # 需要第二箱位则分配并校正时间
            is_first_port = isinstance(first_pos, tuple) and first_pos[0] <= 4
            needs_second_position = False
            if container_type in ['M1', 'N1'] and is_first_port:
                needs_second_position = True
                target_second_yards = [5, 6, 7, 8]
            elif container_type in ['M2', 'N2'] and not is_first_port:
                needs_second_position = True
                target_second_yards = [1, 2, 3, 4]
            else:
                target_second_yards = []

            if needs_second_position:
                second_candidates = []
                existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                for yard_id in target_second_yards:
                    second_candidates.extend(self._available_positions_in_yard_global(yard_id, existing_positions))
                second_pos = self._select_optimal_second_position(
                    container,
                    first_pos,
                    second_candidates,
                    earliest,
                    latest,
                    solution,
                    {},
                )
                if second_pos:
                    solution.second_position[container] = second_pos
                    transport_time = self._get_transport_time(first_pos, second_pos)
                    first_departure = solution.departure_time[container]
                    ideal_second_arrival = float(int(first_departure)) + 1
                    # 统一计算最终段运输时间，避免与约束计算不一致
                    try:
                        if container_type in ['M1', 'N1']:
                            final_leg_time = self._get_transport_time(second_pos, 'train')
                        else:
                            final_leg_time = self._get_transport_time(second_pos, 'ship')
                    except Exception:
                        final_leg_time = 0.0
                    strict_departure_upper = float(int(latest)) - 2
                    max_arrival_allowed = float(int(latest)) - 3
                    min_allowed_arrival = max(ideal_second_arrival, float(earliest), float(first_departure) + 1.0)
                    tentative_arrival = ideal_second_arrival
                    second_arrival = max(min_allowed_arrival, min(tentative_arrival, float(int(latest)) - 3, float(max_arrival_allowed)))
                    min_second_departure_needed = float(second_arrival) + 1.0
                    if strict_departure_upper < min_second_departure_needed:
                        adjusted_arrival = max(min_allowed_arrival, float(int(latest)) - 4)
                        if adjusted_arrival + 1.0 > strict_departure_upper:
                            del solution.second_position[container]
                            continue
                        second_arrival = adjusted_arrival
                    solution.second_arrival_time[container] = float(second_arrival)
                    min_second_departure = float(second_arrival) + 1.0
                    second_departure_existing = solution.second_departure_time.get(container, min_second_departure)
                    solution.second_departure_time[container] = min(float(strict_departure_upper), max(min_second_departure, float(second_departure_existing)))

    def _m1_second_aware_repair(self, solution):
        """
        同步 repair：先为 M1 分配第二箱位（占用铁路），再插入剩余容器。
        确保 N1 不会占用 M1 所需铁路位置。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 1. 先为 M1 分配第二箱位（占用铁路位置，防止 greedy 插入 N1）
        occupied_before = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M1': continue
            if not isinstance(fp, tuple) or fp[0] > 4: continue
            if c in solution.second_position: continue
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            for ri in [5, 6, 7, 8]:
                if c in solution.second_position: break
                for rj in [1, 2]:
                    if c in solution.second_position: break
                    for rk in [1, 2]:
                        rp = (ri, rj, rk)
                        occ_cur = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                        if rp in occ_cur: continue
                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')
                        first_dep = 1.0
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2
                        if sdep > sarr + 0.5 and sdep < Lv:
                            solution.second_position[c] = rp
                            solution.second_arrival_time[c] = float(int(sarr))
                            solution.second_departure_time[c] = float(int(sdep))
                            solution.departure_time[c] = float(int(first_dep))
                            break
        
        # 2. 插入剩余容器（greedy 会跳过已被 M1 第二箱位占用的铁路）
        self._greedy_insert(solution)
        
        # 3. 时间重算
        self._repair_time_calculation_violations(solution)

    def _early_departure_batch_assign(self, solution):
        """
        强制 M1/M2 使用 early departure (1) 并批量分配第二箱位。

        核心思路：与 Gurobi 一致——M1 有第二箱位时，departure = 1（最小可能值），
        而不是 L - 2 ≈ 35-40。early departure 释放港口栈位，
        让后续 N 型容器可以填充。
        
        同时为 N1(first_port) 和 N2(first_rail) 也分配第二箱位。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        # 第一步：清除所有 M1/M2 的 second_position（重来）
        for c in list(solution.second_position.keys()):
            ctype = c[0]
            if ctype in ('M1', 'M2'):
                del solution.second_position[c]
                if c in solution.second_arrival_time:
                    del solution.second_arrival_time[c]
                if c in solution.second_departure_time:
                    del solution.second_departure_time[c]
        
        # 第二步：为所有港口 M1 分配铁路第二箱位
        # 使用 early departure: first_dep = 1
        first_dep = 1.0
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M1': continue
            if not isinstance(fp, tuple) or fp[0] > 4: continue  # 不在港口
            if c in solution.second_position: continue
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            
            # 找最近的铁路位置
            best_sp = None
            best_sarr = None
            best_sdep = None
            
            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        # 检查是否被其他容器的 first_position 占用
                        occ_occupied = False
                        for c_occ, p_occ in solution.first_position.items():
                            if p_occ == rp:
                                occ_occupied = True
                                break
                        if occ_occupied:
                            continue
                        
                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2

                        # 可行性检查：sdep > sarr + 0.5 且 sdep < Lv
                        if sdep > sarr + 0.5 and sdep < Lv:
                            # 检查第二箱位是否被其他容器的 second_position 占用
                            second_occupied = False
                            for c_occ, p_occ in solution.second_position.items():
                                if p_occ == rp:
                                    second_occupied = True
                                    break
                            if second_occupied:
                                continue
                            # 非tier-1需要同栈tier-1支撑
                            if rk != 1:
                                tier1 = (ri, rj, 1)
                                tier1_has = any(p == tier1 for p in solution.first_position.values())
                                if not tier1_has:
                                    continue
                            # 选距离最近的
                            if best_sp is None or d_mid + d_dst < self._get_distance(fp, best_sp) + self._get_distance(best_sp, 'train'):
                                best_sp = rp
                                best_sarr = sarr
                                best_sdep = sdep
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(best_sarr))
                solution.second_departure_time[c] = float(int(best_sdep))
                solution.departure_time[c] = float(int(first_dep))  # early departure!
                changed = True
        
        # 第三步：为所有铁路 M2 分配港口第二箱位（同样 early departure）
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M2': continue
            if not isinstance(fp, tuple) or fp[0] <= 4: continue  # 不在铁路
            if c in solution.second_position: continue
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            
            best_sp = None
            best_sarr = None
            best_sdep = None
            
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        occ_occupied = any(p == pp for p in solution.first_position.values())
                        if occ_occupied:
                            continue
                        
                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2

                        if sdep > sarr + 0.5 and sdep < Lv:
                            second_occupied = any(p == pp for p in solution.second_position.values())
                            if second_occupied:
                                continue
                            if pk != 1:
                                tier1 = (pi, pj, 1)
                                if not any(p == tier1 for p in solution.first_position.values()):
                                    continue
                            if best_sp is None or d_mid + d_dst < self._get_distance(fp, best_sp) + self._get_distance(best_sp, 'ship'):
                                best_sp = pp
                                best_sarr = sarr
                                best_sdep = sdep
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(best_sarr))
                solution.second_departure_time[c] = float(int(best_sdep))
                solution.departure_time[c] = float(int(first_dep))
                changed = True
        
        # 最后：时间重算
        self._repair_time_calculation_violations(solution)
        return changed

    def _n2_port_ratio_repair(self, solution):
        """
        专修 N2 港口 J1coast 比例。
        
        为铁路 first_position 的 N2 分配港口 J1coast (j=1,2) 第二箱位。
        确保解中 N2 在港口的 J1coast 占比 ≥ 50%。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 统计当前港口 N2 的 J1coast 数量
        port_n2_count = 0
        coast_n2_count = 0
        for c, p in solution.first_position.items():
            if c[0] != 'N2': continue
            if isinstance(p, tuple) and p[0] <= 4:
                port_n2_count += 1
                if self._is_coast_position(p):
                    coast_n2_count += 1
        # 也包括有second在港口的N2
        for c, p in solution.second_position.items():
            if c[0] != 'N2': continue
            if isinstance(p, tuple) and p[0] <= 4:
                if self._is_coast_position(p):
                    coast_n2_count += 1
        
        total_port_n2 = port_n2_count + sum(1 for c, p in solution.second_position.items() if c[0] == 'N2' and p[0] <= 4)
        if total_port_n2 == 0 or coast_n2_count >= total_port_n2 * 0.5:
            return False
        
        # 找铁路 N2 为其分配港口 J1coast second
        changed = False
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'N2': continue
            if not isinstance(fp, tuple) or fp[0] <= 4: continue  # 已在港口
            if c in solution.second_position: continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
            base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
            actual_arrival = int(base_a) + 1
            first_dep = max(int(actual_arrival) + 1, 1)

            # 优先 J1coast (j=1,2)
            for pi in [1, 2, 3, 4]:
                if c in solution.second_position: break
                for pj in [1, 2]:
                    if c in solution.second_position: break
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if any(p == pp for p in solution.first_position.values()):
                            continue
                        if any(p == pp for p in solution.second_position.values()):
                            continue
                        if pk != 1:
                            if not any(p == (pi, pj, 1) for p in solution.first_position.values()):
                                continue
                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2
                        if sdep > sarr + 0.5 and sdep < Lv:
                            solution.second_position[c] = pp
                            solution.second_arrival_time[c] = float(int(sarr))
                            solution.second_departure_time[c] = float(int(sdep))
                            changed = True
                            break
            
            # 如果 J1coast 已满，退而求其次用非 J1coast 港口位
            if c not in solution.second_position:
                for pi in [1, 2, 3, 4]:
                    if c in solution.second_position: break
                    for pj in [3, 4]:
                        if c in solution.second_position: break
                        for pk in self._get_ks(pi):
                            pp = (pi, pj, pk)
                            if any(p == pp for p in solution.first_position.values()):
                                continue
                            if any(p == pp for p in solution.second_position.values()):
                                continue
                            if pk != 1:
                                if not any(p == (pi, pj, 1) for p in solution.first_position.values()):
                                    continue
                            d_mid = self._get_distance(fp, pp)
                            d_dst = self._get_distance(pp, 'ship')
                            sarr = int(first_dep) + 1
                            sdep = int(Lv) - 2
                            if sdep > sarr + 0.5 and sdep < Lv:
                                solution.second_position[c] = pp
                                solution.second_arrival_time[c] = float(int(sarr))
                                solution.second_departure_time[c] = float(int(sdep))
                                changed = True
                                break
        
        if changed:
            self._repair_time_calculation_violations(solution)
        return changed

    def _coordinated_restart_repair(self, solution):
        """
        Gurobi 风格全局重建：清除所有 N1/N2 first+second，清除 M1/M2 second，
        然后按正确顺序重建。
        
        destroy 端由 _coordinated_restart_destroy 完成。
        本 repair 按 Gurobi 顺序分配：
        1. M1 early_departure + second
        2. M2 early_departure + second
        3. N1 first（优先铁路）
        4. N2 first（优先港口 J1coast）
        5. N1/N2 second
        """
        # 先调用主要的批量分配
        self._early_departure_batch_assign(solution)
        # 再调用 greedy_insert 来处理剩余（如果有被 destroy 移除的）
        self._greedy_insert(solution)
        # 最后修复 N2 比例
        self._n2_port_ratio_repair(solution)
        self._repair_time_calculation_violations(solution)

    def _ucfr_repair(self, solution: Solution):
        """
        UCFR (Uncovered First-priority Coverage Repair) 算子
        修复策略：
        1. N1优先tier-1插入（长覆盖需求）
        2. N2可tier-2/3但检查tier-1是否覆盖其时间窗
        3. 如tier-2无tier-1覆盖，尝试交换到另一个栈
        """
        unassigned = [c for c in self.containers if c not in solution.first_position]
        if not unassigned:
            # 没有未分配容器 -> 直接调用greedy insert
            self._greedy_insert(solution)
            return
        
        n1_list = [c for c in unassigned if c[0] == 'N1']
        n2_list = [c for c in unassigned if c[0] == 'N2']
        other_list = [c for c in unassigned if c[0] not in ('N1', 'N2')]
        unassigned = n1_list + n2_list + other_list
        
        existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        for c in unassigned:
            ctype = self.get_container_type(c)
            orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
            earliest, latest = self._get_time_window(ctype, orig_id)
            
            target_yards = [5,6,7,8] if ctype in ('M1','N1') else [1,2,3,4] if ctype in ('M2','N2') else [5,6,7,8]
            
            best_pos = None
            best_score = -999
            
            for yard_id in target_yards:
                for pos in self._available_positions_in_yard_global(yard_id, existing_positions):
                    if not isinstance(pos, tuple) or len(pos) < 3:
                        continue
                    arr = float(earliest)
                    dep = float(int(latest)) - 2
                    if not self._is_position_time_available(solution, pos, arr, dep, exclude_container=c):
                        continue
                    # UCFR评分：tier-1位置得分最高；tier-2位置检查下层是否有覆盖
                    score = 0
                    if pos[2] == 1:
                        score += 100  # tier-1优先
                    elif pos[2] >= 2:
                        lower_tier = pos[2] - 1
                        lower_pos = (pos[0], pos[1], lower_tier)
                        # 【v37】延迟模型C24: 合并下层有效占用，检查是否覆盖上层[arr+1,dep+1)
                        covered = False
                        lower_intervals = []
                        for oc, fp in solution.first_position.items():
                            if fp == lower_pos:
                                oc_a = solution.arrival_time.get(oc, 0)
                                oc_d = solution.departure_time.get(oc, 0)
                                lower_intervals.append((oc_a + 1, oc_d + 1))
                        for oc, sp in solution.second_position.items():
                            if sp == lower_pos:
                                oc_a = solution.second_arrival_time.get(oc, 0)
                                oc_d = solution.second_departure_time.get(oc, 0)
                                lower_intervals.append((oc_a + 1, oc_d + 1))
                        if lower_intervals:
                            lower_intervals.sort()
                            merged_l = []
                            for s, e in lower_intervals:
                                if merged_l and s <= merged_l[-1][1] + 0.01:
                                    merged_l[-1] = (merged_l[-1][0], max(merged_l[-1][1], e))
                                else:
                                    merged_l.append((s, e))
                            upper_eff_start = arr + 1
                            upper_eff_end = dep + 1
                            if any(s <= upper_eff_start + 0.01 and e >= upper_eff_end - 0.01 for s, e in merged_l):
                                covered = True
                                score += 50
                        if not covered:
                            score -= 50  # 无覆盖惩罚
                    if score > best_score:
                        best_score = score
                        best_pos = pos
            
            if best_pos is not None:
                solution.first_position[c] = best_pos
                solution.arrival_time[c] = float(earliest)
                dep = float(int(latest)) - 2
                solution.departure_time[c] = max(float(earliest) + 1, dep)
                existing_positions.add(best_pos)
            else:
                # Fallback to greedy for this container
                pass
        
        # Run greedy insert to handle any remaining unassigned
        self._greedy_insert(solution)

    def _ipgr_repair(self, solution: Solution):
        """
        IPGR (Initial Position Guided Repair) 算子
        修复策略：
        1. 对M-type集装箱，优先使用initial_positions作为软约束
        2. 当候选位置评分时，越接近initial_positions的位置得分越高
        3. 减少incorrect_initial_position违反风险
        """
        unassigned = [c for c in self.containers if c not in solution.first_position]
        if not unassigned:
            self._greedy_insert(solution)
            return
        
        existing_positions = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        data = getattr(self, 'data', {})
        initial_positions = data.get('initial_positions', {})
        
        for c in unassigned:
            ctype = self.get_container_type(c)
            orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
            earliest, latest = self._get_time_window(ctype, orig_id)
            
            target_yards = [1,2,3,4] if ctype == 'M1' else [5,6,7,8] if ctype == 'M2' else \
                           [5,6,7,8] if ctype == 'N1' else [1,2,3,4]
            
            init_pos = initial_positions.get(c)
            best_pos = None
            best_score = -999
            
            for yard_id in target_yards:
                for pos in self._available_positions_in_yard_global(yard_id, existing_positions):
                    if not isinstance(pos, tuple) or len(pos) < 3:
                        continue
                    arr = float(earliest)
                    dep = float(int(latest)) - 2
                    if not self._is_position_time_available(solution, pos, arr, dep, exclude_container=c):
                        continue
                    # IPGR评分：越接近initial_positions得分越高
                    score = 0
                    if init_pos is not None and isinstance(init_pos, tuple):
                        # 同栈位(同yard同col)且同tier → 最高分
                        if pos[0] == init_pos[0] and pos[1] == init_pos[1] and pos[2] == init_pos[2]:
                            score += 200
                        elif pos[0] == init_pos[0] and pos[1] == init_pos[1] and pos[2] != init_pos[2]:
                            score += 50  # 同栈不同tier
                        elif pos[0] == init_pos[0] and pos[1] != init_pos[1]:
                            score += 20  # 同yard不同列
                    if score > best_score:
                        best_score = score
                        best_pos = pos
            
            if best_pos is not None:
                solution.first_position[c] = best_pos
                solution.arrival_time[c] = float(earliest)
                dep = float(int(latest)) - 2
                solution.departure_time[c] = max(float(earliest) + 1, dep)
                existing_positions.add(best_pos)
        
        # Fallback to greedy insert for any remaining unassigned
        self._greedy_insert(solution)

    # ================================================================
    # REPRO 算子: n1_rail_quota_repair — N1铁路配额强制Repair
    # ================================================================
    def _n1_rail_quota_repair(self, solution):
        """
        N1铁路配额强制Repair — REPRO算子
        
        核心策略: 配额感知的插入——在每次插入N1前检查 rail/port 比例，
        确保铁路N1 >= 港口N1。如果铁路无物理空位，触发位置交换。
        
        重建顺序:
        1. M1 early departure + 铁路second (释放港口空间)
        2. M2 early departure + 港口second
        3. N1 配额感知插入 (rail >= port)
        4. N2 正常插入 (优先港口J1coast)
        5. 时间重算
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # ===== Step 1: M1 early departure + 铁路second =====
        first_dep = 1.0  # early departure
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M1':
                continue
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue
            if c in solution.second_position:
                continue
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            
            best_sp = None
            best_sarr = None
            best_sdep = None
            best_dist = float('inf')
            
            for ri in [5, 6, 7, 8]:
                for rj in [1, 2]:
                    for rk in self._get_ks(ri):
                        rp = (ri, rj, rk)
                        # 仅检查first_position占用 (second会重新分配)
                        if any(p == rp for p in solution.first_position.values()):
                            continue
                        if any(p == rp for p in solution.second_position.values()):
                            continue
                        d_mid = self._get_distance(fp, rp)
                        d_dst = self._get_distance(rp, 'train')
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2
                        if sdep > sarr + 0.5 and sdep < Lv:
                            if rk != 1:
                                tier1 = (ri, rj, 1)
                                if not any(p == tier1 for p in solution.first_position.values()):
                                    continue
                            total_dist = d_mid + d_dst
                            if total_dist < best_dist:
                                best_sp, best_sarr, best_sdep, best_dist = rp, sarr, sdep, total_dist

            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(best_sarr))
                solution.second_departure_time[c] = float(int(best_sdep))
                solution.departure_time[c] = float(int(first_dep))

        # ===== Step 2: M2 early departure + 港口second =====
        for c, fp in list(solution.first_position.items()):
            if c[0] != 'M2':
                continue
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue
            if c in solution.second_position:
                continue
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            Lv = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            
            best_sp = None
            best_sarr = None
            best_sdep = None
            best_dist = float('inf')
            
            for pi in [1, 2, 3, 4]:
                for pj in [1, 2, 3, 4]:
                    for pk in self._get_ks(pi):
                        pp = (pi, pj, pk)
                        if any(p == pp for p in solution.first_position.values()):
                            continue
                        if any(p == pp for p in solution.second_position.values()):
                            continue
                        d_mid = self._get_distance(fp, pp)
                        d_dst = self._get_distance(pp, 'ship')
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2
                        if sdep > sarr + 0.5 and sdep < Lv:
                            if pk != 1:
                                tier1 = (pi, pj, 1)
                                if not any(p == tier1 for p in solution.first_position.values()):
                                    continue
                            total_dist = d_mid + d_dst
                            if total_dist < best_dist:
                                best_sp, best_sarr, best_sdep, best_dist = pp, sarr, sdep, total_dist
            
            if best_sp:
                solution.second_position[c] = best_sp
                solution.second_arrival_time[c] = float(int(best_sarr))
                solution.second_departure_time[c] = float(int(best_sdep))
                solution.departure_time[c] = float(int(first_dep))
        
        # ===== Step 3: N1 配额感知插入 =====
        # 核心: 每插入一个N1前检查 rail/port, 确保 rail >= port
        unassigned = [c for c in self.containers if c not in solution.first_position]
        n1_list = [c for c in unassigned if c[0] == 'N1']
        n2_list = [c for c in unassigned if c[0] == 'N2']
        
        # 按到达时间排序N1 (早到优先)
        n1_with_arr = []
        for c in n1_list:
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            earliest, _ = self._get_time_window('N1', oid)
            n1_with_arr.append((c, earliest))
        n1_with_arr.sort(key=lambda x: x[1])
        n1_sorted = [c for c, _ in n1_with_arr]
        
        for container in n1_sorted:
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window('N1', orig_id)
            
            # 统计当前N1比例
            current_rail = sum(1 for c, p in solution.first_position.items()
                              if c[0] == 'N1' and isinstance(p, tuple) and p[0] > 4)
            current_port = sum(1 for c, p in solution.first_position.items()
                              if c[0] == 'N1' and isinstance(p, tuple) and p[0] <= 4)
            
            # 配额判断: 如果 rail < port, 强制铁路; 否则优先铁路
            force_rail = (current_rail < current_port)
            target_yards = [5, 6, 7, 8]  # 始终优先铁路
            
            # 查找可用位置 (时间窗感知)
            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            tw_positions = []
            for yard_id in target_yards:
                tw_positions.extend(
                    self._available_time_window_positions(yard_id, set(), solution, earliest, latest)
                )
            
            # 如果铁路无位且不是强制铁路, 回退港口
            if not tw_positions and not force_rail:
                for yard_id in [1, 2, 3, 4]:
                    tw_positions.extend(
                        self._available_time_window_positions(yard_id, set(), solution, earliest, latest)
                    )
            
            # 如果铁路无位但强制铁路: 尝试物理位置
            if not tw_positions and force_rail:
                for yard_id in target_yards:
                    tw_positions.extend(
                        self._available_positions_in_yard_global(yard_id, occupied)
                    )
                if not tw_positions:
                    # 铁路真的满了, 回退港口
                    for yard_id in [1, 2, 3, 4]:
                        tw_positions.extend(
                            self._available_positions_in_yard_global(yard_id, occupied)
                        )
            
            if not tw_positions:
                continue
            
            # N1优先tier-1, 但铁路满时允许tier-2 (需tier-1覆盖)
            tier1_cands = [p for p in tw_positions if isinstance(p, tuple) and p[2] == 1]
            tier2_cands = [p for p in tw_positions if isinstance(p, tuple) and p[2] >= 2]
            
            if tier1_cands:
                candidates = tier1_cands
            elif tier2_cands:
                # 只选有tier-1时间覆盖的tier-2位置
                covered_t2 = []
                for p in tier2_cands:
                    t1p = (p[0], p[1], 1)
                    for c2, fcal in solution.first_position.items():
                        if fcal == t1p:
                            t1d = solution.departure_time.get(c2, 100)
                            if t1d >= latest - C:
                                covered_t2.append(p)
                                break
                    if p not in covered_t2:
                        for c2, scal in solution.second_position.items():
                            if scal == t1p:
                                t1d = solution.second_departure_time.get(c2, 0)
                                if t1d >= latest - C:
                                    covered_t2.append(p)
                                    break
                candidates = covered_t2 if covered_t2 else tier2_cands
            else:
                candidates = tw_positions  # fallback
            
            first_pos = self._select_optimal_first_position('N1', candidates, earliest, latest, {}, solution)
            if not first_pos:
                continue
            
            solution.first_position[container] = first_pos
            
            # 时间计算
            base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
            arrival = int(base_arr) + 1
            solution.arrival_time[container] = float(arrival)

            dst = 'train'
            dep = int(latest) - 2
            solution.departure_time[container] = max(arrival + 1.0, float(dep))

            # Second position: port->rail
            if isinstance(first_pos, tuple) and first_pos[0] <= 4:
                second_candidates = []
                occ = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                for yi in [5, 6, 7, 8]:
                    second_candidates.extend(self._available_positions_in_yard_global(yi, occ))
                sp = self._select_optimal_second_position(container, first_pos, second_candidates, earliest, latest, solution, {})
                if sp:
                    solution.second_position[container] = sp
                    f_dep = solution.departure_time[container]
                    sarr = float(int(f_dep)) + 1
                    sdep_upper = float(int(latest)) - 2
                    solution.second_arrival_time[container] = float(sarr)
                    solution.second_departure_time[container] = min(float(sdep_upper), max(float(sarr) + 1.0, float(sdep_upper - 1.0)))
        
        # ===== Step 4: N2 正常插入 =====
        n2_with_arr = []
        for c in n2_list:
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            earliest, _ = self._get_time_window('N2', oid)
            n2_with_arr.append((c, earliest))
        n2_with_arr.sort(key=lambda x: x[1])
        n2_sorted = [c for c, _ in n2_with_arr]
        
        for container in n2_sorted:
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window('N2', orig_id)
            
            # 优先港口J1coast
            target_yards = [1, 2, 3, 4]
            
            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            av_positions = []
            for yard_id in target_yards:
                av_positions.extend(self._available_positions_in_yard_global(yard_id, occupied))
            
            if not av_positions:
                for yard_id in [5, 6, 7, 8]:
                    av_positions.extend(self._available_positions_in_yard_global(yard_id, occupied))
            
            if not av_positions:
                continue
            
            first_pos = self._select_optimal_first_position('N2', av_positions, earliest, latest, {}, solution)
            if not first_pos:
                continue
            
            solution.first_position[container] = first_pos
            
            base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
            arrival = int(base_arr) + 1
            solution.arrival_time[container] = float(arrival)

            dst = 'ship'
            dep = int(latest) - 2
            solution.departure_time[container] = max(arrival + 1.0, float(dep))

            # Second position: rail->port
            if isinstance(first_pos, tuple) and first_pos[0] > 4:
                sc = []
                occ = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                for yi in [1, 2, 3, 4]:
                    sc.extend(self._available_positions_in_yard_global(yi, occ))
                sp = self._select_optimal_second_position(container, first_pos, sc, earliest, latest, solution, {})
                if sp:
                    solution.second_position[container] = sp
                    f_dep = solution.departure_time[container]
                    sarr = float(int(f_dep)) + 1
                    sdep_upper = float(int(latest)) - 2
                    solution.second_arrival_time[container] = float(sarr)
                    solution.second_departure_time[container] = min(float(sdep_upper), max(float(sarr) + 1.0, float(sdep_upper - 1.0)))
        
        # ===== Step 5: 时间重算 =====
        self._repair_time_calculation_violations(solution)

    # ================================================================
    # REPRO 算子: joint_second_reservation — 联合第二箱位预留Repair
    # ================================================================
    def _joint_second_reservation_repair(self, solution):
        """
        联合第二箱位预留Repair — REPRO算子

        核心策略: 在插入N型容器之前，先统一预估所有M型容器的second需求，
        并预留这些位置。与现有的_m1_second_aware_repair的区别:
        - 现有: M1先占铁路→greedy所有N→时间重算 (但N可能还是占了M预留位)
        - 新: 统计所有M需求→统一预留→N插入避开预留位→批量分配M second

        重建顺序:
        1. 统计需要second的所有M (M1在港口, M2在铁路)
        2. 为每个M计算最优second位置 (时间窗可行)
        3. 在occupied中标记这些位置为"reserved" (N不能占用)
        4. N1/N2配额感知greedy插入 (跳过reserved位)
        5. 批量分配M second (使用reserved位)
        6. 时间重算
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # ===== Step 1: 统计需要second的M =====
        m_needs = []  # [(container, first_pos, target_yards, dst)]
        
        for c, fp in solution.first_position.items():
            ctype = c[0]
            if ctype not in ('M1', 'M2'):
                continue
            if not isinstance(fp, tuple):
                continue
            
            if ctype == 'M1' and fp[0] <= 4:
                # M1在港口 → 需要铁路second
                m_needs.append((c, fp, [5, 6, 7, 8], 'train'))
            elif ctype == 'M2' and fp[0] > 4:
                # M2在铁路 → 需要港口second
                m_needs.append((c, fp, [1, 2, 3, 4], 'ship'))
        
        if not m_needs:
            # 没有M需要second → 回退greedy
            self._greedy_insert(solution)
            return
        
        # ===== Step 2: 为每个M计算最优second位置 =====
        first_dep = 1.0  # early departure
        reserved = {}  # container -> (second_pos, sarr, sdep)
        reserved_positions = set()
        
        # 先清除所有M的second (重来)
        for c in list(solution.second_position.keys()):
            if c[0] in ('M1', 'M2'):
                del solution.second_position[c]
                solution.second_arrival_time.pop(c, None)
                solution.second_departure_time.pop(c, None)
        
        # 收集当前占用的first_position (不能覆盖)
        occupied_first = set(solution.first_position.values())
        
        for m_c, m_fp, target_yards, dst in m_needs:
            oid = solution.container_type_map.get(m_c, {}).get('original_id', m_c[1])
            l_key = 'Limp_m' if m_c[0] == 'M1' else 'Lexp_m'
            Lv = float(self.data.get(l_key, {}).get(oid, 100.0))
            
            best_pos = None
            best_sarr = None
            best_sdep = None
            best_dist = float('inf')
            
            for yi in target_yards:
                for yj in self._get_js(yi):
                    for yk in self._get_ks(yi):
                        sp = (yi, yj, yk)
                        # 不能与first_position冲突
                        if sp in occupied_first:
                            continue
                        # 不能与已预留位置冲突
                        if sp in reserved_positions:
                            continue
                        
                        d_mid = self._get_distance(m_fp, sp)
                        d_dst = self._get_distance(sp, dst)
                        sarr = int(first_dep) + 1
                        sdep = int(Lv) - 2

                        if sdep > sarr + 0.5 and sdep < Lv:
                            # tier-2+检查同栈tier-1
                            if yk != 1:
                                tier1 = (yi, yj, 1)
                                t1_occupied = (tier1 in occupied_first)
                                if not t1_occupied:
                                    continue  # tier-2需要tier-1支撑
                            
                            total_dist = d_mid + d_dst
                            if total_dist < best_dist:
                                best_pos, best_sarr, best_sdep, best_dist = sp, sarr, sdep, total_dist
            
            if best_pos:
                reserved[m_c] = (best_pos, best_sarr, best_sdep)
                reserved_positions.add(best_pos)
        
        # ===== Step 3: 授予M second + early departure =====
        for m_c, (sp, sarr, sdep) in reserved.items():
            solution.second_position[m_c] = sp
            solution.second_arrival_time[m_c] = float(int(sarr))
            solution.second_departure_time[m_c] = float(int(sdep))
            solution.departure_time[m_c] = float(int(first_dep))
        
        # ===== Step 4: N1/N2 配额感知greedy插入 (跳过reserved位) =====
        unassigned = [c for c in self.containers if c not in solution.first_position]
        n1_list = [c for c in unassigned if c[0] == 'N1']
        n2_list = [c for c in unassigned if c[0] == 'N2']
        
        # N1按到达时间排序, N2按到达时间排序
        for lst in [n1_list, n2_list]:
            with_arr = []
            for c in lst:
                ctype = c[0]
                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                earliest, _ = self._get_time_window(ctype, oid)
                with_arr.append((c, earliest))
            with_arr.sort(key=lambda x: x[1])
            lst[:] = [c for c, _ in with_arr]
        
        for container in n1_list + n2_list:
            ctype = container[0]
            orig_id = solution.container_type_map.get(container, {}).get('original_id', container[1])
            earliest, latest = self._get_time_window(ctype, orig_id)
            
            # N1优先铁路, N2优先港口
            target_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]
            
            # N1配额检查
            if ctype == 'N1':
                current_rail = sum(1 for c, p in solution.first_position.items()
                                   if c[0] == 'N1' and isinstance(p, tuple) and p[0] > 4)
                current_port = sum(1 for c, p in solution.first_position.items()
                                   if c[0] == 'N1' and isinstance(p, tuple) and p[0] <= 4)
                force_rail = (current_rail < current_port)
            else:
                force_rail = False
            
            # 查找可用位置 (排除reserved_positions)
            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            all_reserved = occupied | reserved_positions
            
            av_positions = []
            for yard_id in target_yards:
                av_positions.extend(
                    self._available_positions_in_yard_global(yard_id, all_reserved)
                )
            
            # 回退逻辑
            if not av_positions:
                fallback_yards = [1, 2, 3, 4] if ctype == 'N1' else [5, 6, 7, 8]
                for yard_id in fallback_yards:
                    av_positions.extend(
                        self._available_positions_in_yard_global(yard_id, all_reserved)
                    )
            
            if not av_positions:
                continue
            
            # N1优先tier-1
            if ctype == 'N1':
                tier1 = [p for p in av_positions if p[2] == 1]
                if tier1:
                    av_positions = tier1
            
            first_pos = self._select_optimal_first_position(ctype, av_positions, earliest, latest, {}, solution)
            if not first_pos:
                continue
            
            solution.first_position[container] = first_pos
            
            # 时间计算
            if ctype == 'N1':
                base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                dst_n = 'train'
            else:
                base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                dst_n = 'ship'

            arrival = int(base_arr) + 1
            solution.arrival_time[container] = float(arrival)
            dep = int(latest) - 2
            solution.departure_time[container] = max(arrival + 1.0, float(dep))

            # Second position
            is_first_port = isinstance(first_pos, tuple) and first_pos[0] <= 4
            needs_sp = (ctype == 'N1' and is_first_port) or (ctype == 'N2' and not is_first_port)
            if needs_sp:
                target_sp_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]
                sc = []
                occ_sp = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                for yi in target_sp_yards:
                    sc.extend(self._available_positions_in_yard_global(yi, occ_sp))
                sp = self._select_optimal_second_position(container, first_pos, sc, earliest, latest, solution, {})
                if sp:
                    solution.second_position[container] = sp
                    f_dep = solution.departure_time[container]
                    sarr = float(int(f_dep)) + 1
                    sdep_upper = float(int(latest)) - 2
                    solution.second_arrival_time[container] = float(sarr)
                    solution.second_departure_time[container] = min(float(sdep_upper), max(float(sarr) + 1.0, float(sdep_upper - 1.0)))
        
        # ===== Step 5: 时间重算 =====
        self._repair_time_calculation_violations(solution)


