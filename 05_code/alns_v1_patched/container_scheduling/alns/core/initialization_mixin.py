"""
初始化MixIn

包含方法：
- generate_initial_solution() - 生成初始解
- _assign_all_unassigned_first_positions() - 分配未分配的首箱位
- _repair_with_constraint_enforcement() - 约束强制修复
- _get_all_positions_in_yard() - 获取堆场所有位置
- run_alns() - ALNS主循环
"""
from typing import Any, List, Tuple, Optional, Dict
import random
import time


class InitializationMixin:
    """初始化MixIn"""
    
    def generate_initial_solution(self) -> Any:
        """生成初始解"""
        # 动态导入Solution避免循环导入
        from .solution import Solution
        solution = Solution()
        for c, p in self.data.get('initial_positions', {}).items():
            solution.first_position[c] = p
            ctype = c[0]
            # 只有M1/M2的初始位置是固定的（locked），N1/N2可以移动
            is_locked = ctype in ('M1', 'M2')
            solution.container_type_map[c] = {'locked_first': is_locked, 'original_id': c[1], 'type': ctype}
        for ctype in ['N1', 'N2', 'M1', 'M2']:
            for oid in self.data.get(ctype, []):
                c = (ctype, int(oid))
                if c not in solution.container_type_map: solution.container_type_map[c] = {'original_id': int(oid), 'type': ctype}
        
        # 初始分配所有 N1/N2 的 first_position
        self._assign_all_unassigned_first_positions(solution)
        
        self._repair_with_constraint_enforcement(solution)
        return solution
    
    def _assign_all_unassigned_first_positions(self, solution: Any) -> bool:
        """v10改进：分层插入策略（Layer-Aware Insertion）
        
        核心思想：按层（tier）分配，先确保每个栈的底层（tier-1）被覆盖，再分配上层。
        步骤：
        1. 第一轮：只插入到 tier-1（确保每个底层有容器作为支撑）
        2. 第二轮：允许插入到 tier-2（检查同栈tier-1的departure >= 上层arrival）
        3. 第三轮：允许插入到 tier-3（检查同栈tier-2的departure >= 上层arrival）
        4. 若某轮有容器无法插入，将其departure临时延后，进入下一轮尝试
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))

        unassigned = [c for c in self.containers if c not in solution.first_position]
        if not unassigned:
            return changed

        n1_list = [c for c in unassigned if c[0] == 'N1']
        n2_list = [c for c in unassigned if c[0] == 'N2']

        # 构建位置时间占用表：pos -> [(arrival, departure, container)]
        pos_timeline = {}
        for c, p in solution.first_position.items():
            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, 100)
            pos_timeline.setdefault(p, []).append((arr, dep, c))
        for c, p in solution.second_position.items():
            sarr = solution.second_arrival_time.get(c, 0)
            sdep = solution.second_departure_time.get(c, 100)
            pos_timeline.setdefault(p, []).append((sarr, sdep, c))

        def _is_position_available(pos, new_arr, new_dep):
            """检查位置在指定时间窗是否可用（无重叠）"""
            if pos not in pos_timeline:
                return True
            for arr, dep, c in pos_timeline[pos]:
                # 增加安全间隔避免同栈同刻操作
                if not (new_dep <= arr - 1.0 or new_arr >= dep + 1.0):
                    return False
            return True

        def _get_stack_lower_dep(solution, pos):
            """获取同栈下层的最大departure时间"""
            y, j, k = pos
            if k <= 1:
                return float('inf')  # tier-1无下层
            max_dep = 0
            for tier in range(1, k):
                lower_pos = (y, j, tier)
                if lower_pos in pos_timeline:
                    for arr, dep, c in pos_timeline[lower_pos]:
                        max_dep = max(max_dep, dep)
            return max_dep if max_dep > 0 else float('inf')

        def _find_pos_for_container(c, ctype, est_arr, est_dep, preferred_yards, j_range, max_tier, require_lower_cover=True):
            """为容器找到合适位置（分层检查）"""
            for yi in preferred_yards:
                for j in j_range:
                    for k in range(1, max_tier + 1):
                        pos = (yi, j, k)
                        if not _is_position_available(pos, est_arr, est_dep):
                            continue
                        
                        # 分层检查：非tier-1需要下层覆盖
                        if k > 1 and require_lower_cover:
                            lower_dep = _get_stack_lower_dep(solution, pos)
                            # +1.0 缓冲: 检查器使用t+1延迟生效模型, 下层实际离开晚1时刻
                            if lower_dep + 1.0 < est_dep - 0.01:
                                # 下层departure早于本容器departure，违反Rule 24
                                continue
                        
                        return pos
            return None

        def _try_assign_container(c, preferred_yards, j_range, max_tier, src, dst, require_lower_cover=True):
            """尝试分配一个容器"""
            ctype = c[0]
            orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
            earliest, latest = self._get_time_window(ctype, orig_id)
            
            if ctype == 'N1':
                base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                L = float(self.data.get('Limp_n', {}).get(orig_id, 100.0))
            else:  # N2
                base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                L = float(self.data.get('Lexp_n', {}).get(orig_id, 100.0))
            
            dist_src = self._get_distance(src, None)  # 通用距离，后续用具体位置
            
            # 按yard尝试找到可用位置
            for yi in preferred_yards:
                for j in j_range:
                    for k in range(1, max_tier + 1):
                        pos = (yi, j, k)
                        est_arr = float(int(base_arr) + 1) if ctype in ('N1', 'N2') else 0.0
                        dist_dst = self._get_distance(pos, dst)
                        est_dep = float(int(L) - 2)
                        if est_dep <= est_arr + 1:
                            est_dep = est_arr + 1
                        
                        if not _is_position_available(pos, est_arr, est_dep):
                            continue
                        
                        # 分层检查：非tier-1需要下层覆盖
                        if k > 1 and require_lower_cover:
                            lower_dep = _get_stack_lower_dep(solution, pos)
                            if lower_dep < est_dep - 0.01:
                                continue
                        
                        # 找到可用位置
                        solution.first_position[c] = pos
                        arrival_clamped = max(float(earliest), min(float(latest) - 1.0, float(est_arr)))
                        solution.arrival_time[c] = float(arrival_clamped)
                        solution.departure_time[c] = max(arrival_clamped + 1.0, est_dep)
                        pos_timeline.setdefault(pos, []).append((arrival_clamped, solution.departure_time[c], c))
                        return True
            return False

        # === v10改进版: 带时间检查的逐容器分配 ===
        # 先分配容器到 tier-1，再 tier-2，最后 tier-3
        # 每个容器分配时检查时间可用性
        
        def _process_container_list(container_list, src, dst):
            """为一组容器分配位置（先tier-1优先）"""
            nonlocal changed
            for c in container_list:
                if c in solution.first_position:
                    continue
                ctype = c[0]
                orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
                earliest, latest = self._get_time_window(ctype, orig_id)
                
                if ctype == 'N1':
                    base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                    L = float(self.data.get('Limp_n', {}).get(orig_id, 100.0))
                else:  # N2
                    base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                    L = float(self.data.get('Lexp_n', {}).get(orig_id, 100.0))
                
                assigned = False
                # 第一轮：只尝试 tier-1
                for tier in range(1, 4):
                    if assigned:
                        break
                    # N1优先铁路，N2优先港口
                    if ctype == 'N1':
                        yard_order = [5,6,7,8,1,2,3,4]
                    else:
                        yard_order = [1,2,3,4,5,6,7,8]
                    
                    for yi in yard_order:
                        if assigned:
                            break
                        j_range = [1,2] if yi > 4 else [1,2,3,4]
                        max_tier = self.rail_tiers if yi > 4 else self.port_tiers
                        if tier > max_tier:
                            continue
                        
                        for j in j_range:
                            pos = (yi, j, tier)
                            est_arr = float(int(base_arr) + 1) if ctype in ('N1', 'N2') else 0.0
                            dist_dst = self._get_distance(pos, dst)
                            est_dep = float(int(L) - 2)
                            if est_dep <= est_arr + 1:
                                est_dep = est_arr + 1
                            
                            # 时间可用性检查
                            if _is_position_available(pos, est_arr, est_dep):
                                # 分层检查：非tier-1需要下层覆盖
                                if tier > 1:
                                    # C24逐时刻覆盖检查：在[est_arr, est_dep)期间
                                    # 下层必须每个时刻都有容器
                                    # 使用t+1延迟生效模型：arr在t生效=容器从t时刻开始占用
                                    # dep在t生效=容器从t时刻开始不再占用
                                    c24_covered = False
                                    for t_check in range(int(est_arr), int(est_dep) + 1):
                                        has_coverage = False
                                        for t_layer in range(1, tier):
                                            lp = (yi, j, t_layer)
                                            if lp in pos_timeline:
                                                for arr_l, dep_l, c_l in pos_timeline[lp]:
                                                    # 容器在[arr, dep)期间占用
                                                    if arr_l <= t_check + 0.5 and dep_l >= t_check - 0.5:
                                                        has_coverage = True
                                                        break
                                            if has_coverage:
                                                break
                                        if not has_coverage:
                                            c24_covered = False
                                            break
                                    else:
                                        c24_covered = True
                                    if not c24_covered:
                                        continue
                                
                                # 分配！
                                solution.first_position[c] = pos
                                arrival_clamped = max(float(earliest), min(float(latest) - 1.0, float(est_arr)))
                                solution.arrival_time[c] = float(arrival_clamped)
                                solution.departure_time[c] = max(arrival_clamped + 1.0, est_dep)
                                pos_timeline.setdefault(pos, []).append((arrival_clamped, solution.departure_time[c], c))
                                assigned = True
                                changed = True
                                break
        
        # 执行分配
        print(f"  [分层插入] N1={len(n1_list)}, N2={len(n2_list)} 待分配")
        _process_container_list(n1_list, 'ship', 'train')
        _process_container_list(n2_list, 'train', 'ship')
        
        # 检查是否有未分配的容器
        final_unassigned = [c for c in unassigned if c not in solution.first_position]
        if final_unassigned:
            print(f"  [警告] 仍有 {len(final_unassigned)} 个容器未分配，启动强制分配fallback...")
            # FALLBACK: 强制分配到任何空闲且时间可用的first_position
            occupied_first = set(solution.first_position.values())
            for c in final_unassigned:
                ctype = c[0]
                orig_id = solution.container_type_map.get(c, {}).get('original_id', c[1])
                earliest, latest = self._get_time_window(ctype, orig_id)
                if ctype == 'N1':
                    base_arr = float(self.data.get('Aimp', {}).get(orig_id, earliest))
                    L = float(self.data.get('Limp_n', {}).get(orig_id, 100.0))
                    src, dst = 'ship', 'train'
                    yard_order = [5,6,7,8,1,2,3,4]
                else:
                    base_arr = float(self.data.get('Aexp', {}).get(orig_id, earliest))
                    L = float(self.data.get('Lexp_n', {}).get(orig_id, 100.0))
                    src, dst = 'train', 'ship'
                    yard_order = [1,2,3,4,5,6,7,8]
                
                assigned = False
                for yi in yard_order:
                    if assigned:
                        break
                    j_range = [1,2] if yi > 4 else [1,2,3,4]
                    max_tier = self.rail_tiers if yi > 4 else self.port_tiers
                    for j in j_range:
                        for k in range(1, max_tier + 1):
                            pos = (yi, j, k)
                            if pos in occupied_first:
                                continue
                            
                            # 【2026-05-25】计算时间并检查可用性
                            est_arr = float(int(base_arr) + 1) if ctype in ('N1', 'N2') else 0.0
                            dist_dst = self._get_distance(pos, dst)
                            est_dep = float(int(L) - 2)
                            if est_dep <= est_arr + 1:
                                est_dep = est_arr + 1
                            
                            # 检查时间可用性
                            if not _is_position_available(pos, est_arr, est_dep):
                                continue
                            
                            # 检查tier覆盖
                            if k > 1:
                                lower_dep = _get_stack_lower_dep(solution, pos)
                                if lower_dep < est_dep - 0.01:
                                    continue
                            
                            solution.first_position[c] = pos
                            solution.arrival_time[c] = float(est_arr)
                            solution.departure_time[c] = float(est_dep)
                            pos_timeline.setdefault(pos, []).append((est_arr, est_dep, c))
                            occupied_first.add(pos)
                            assigned = True
                            changed = True
                            break
                if not assigned:
                    print(f"    [CRITICAL] {c} 无法分配（所有first_position已满或时间冲突）")
        
        return changed
    
    def _repair_with_constraint_enforcement(self, solution: Any, force_strict: bool = False) -> bool:
        """使用约束强制执行修复"""
        # 首先清理所有不合法的位置
        if hasattr(self, '_cleanup_illegal_positions'):
            self._cleanup_illegal_positions(solution)
        
        # 精简修复循环：减少迭代次数，避免卡住
        for _ in range(5):  # 增加迭代次数确保充分修复
            if hasattr(self, '_try_assign_second_positions'):
                self._try_assign_second_positions(solution)
            if hasattr(self, '_early_departure_batch_assign'):
                self._early_departure_batch_assign(solution)
            if hasattr(self, '_fill_vacated_tier1_positions'):
                self._fill_vacated_tier1_positions(solution)
            if hasattr(self, '_repair_tier_time_overstay'):
                self._repair_tier_time_overstay(solution)
            if hasattr(self, '_repair_position_state_violations'):
                self._repair_position_state_violations(solution)
            if hasattr(self, '_improve_import_ratio'):
                self._improve_import_ratio(solution)
            if hasattr(self, '_improve_export_coast_ratio'):
                self._improve_export_coast_ratio(solution)
            if hasattr(self, '_force_balance_to_tolerance'):
                self._force_balance_to_tolerance(solution)
        
        if hasattr(self, '_repair_time_calculation_violations'):
            self._repair_time_calculation_violations(solution)
        
        for _ in range(5):  # 增加迭代次数确保充分修复
            prev = dict(solution.first_position)
            if hasattr(self, '_repair_position_state_violations'):
                self._repair_position_state_violations(solution)
            if hasattr(self, '_try_assign_second_positions'):
                self._try_assign_second_positions(solution)
            if hasattr(self, '_early_departure_batch_assign'):
                self._early_departure_batch_assign(solution)
            if hasattr(self, '_fill_vacated_tier1_positions'):
                self._fill_vacated_tier1_positions(solution)
            if hasattr(self, '_repair_tier_time_overstay'):
                self._repair_tier_time_overstay(solution)
            if solution.first_position != prev: 
                if hasattr(self, '_repair_time_calculation_violations'):
                    self._repair_time_calculation_violations(solution)
                if hasattr(self, '_extend_tier1_coverage_for_rule24'):
                    self._extend_tier1_coverage_for_rule24(solution)  # 每次位置变化后修复垂直堆叠
            else: 
                break
        
        # 关键修复：延长 M1/M2 在 tier-1 的 departure 时间以覆盖 tier-2
        if hasattr(self, '_extend_tier1_coverage_for_rule24'):
            self._extend_tier1_coverage_for_rule24(solution)
        # 方案B: 为存在堆叠冲突的上层M型集装箱分配第二箱位
        if hasattr(self, '_fix_stacking_time_extension_v10'):
            self._fix_stacking_time_extension_v10(solution)
        # 修复早出发导致的堆叠 gap：M1/M2 早出发后，将 N 容器填充释放的 tier-1
        if hasattr(self, '_fill_vacated_tier1_positions'):
            self._fill_vacated_tier1_positions(solution)
        # 修复所有 tier-2/3 容器的超时悬空：将其移到有空 tier-1 的其他栈
        if hasattr(self, '_repair_tier_time_overstay'):
            self._repair_tier_time_overstay(solution)
        return True
    
    def _get_all_positions_in_yard(self, yard_id: int):
        """获取指定堆场的所有位置（使用动态层数）"""
        positions = []
        js = self._get_js(yard_id)
        ks = self._get_ks(yard_id)
        for j in js:
            for k in ks:
                positions.append((yard_id, j, k))
        return positions
    
    def run_alns(self, max_iterations=500, destroy_count=None, initial_solution=None):
        """ALNS主循环"""
        # 动态导入Solution
        from .solution import Solution
        
        if initial_solution is None:
            solution = self.generate_initial_solution()
        else:
            solution = initial_solution
        
        best_solution = solution
        best_D = self._calculate_D(solution)
        
        start_time = time.time()
        
        for iteration in range(max_iterations):
            if self.max_runtime_sec and (time.time() - start_time) > self.max_runtime_sec:
                print(f"  [ALNS] 达到最大运行时间，停止于 iteration {iteration}")
                break
            
            # 选择destroy和repair算子
            if self.enable_adaptive and hasattr(self, 'selector'):
                destroy_op = self.selector.select_destroy()
                repair_op = self.selector.select_repair()
            else:
                destroy_op = random.choice(self.destroy_operators)
                repair_op = random.choice(self.repair_operators)
            
            # 执行destroy (25%破坏率, 2026-05-23增大)
            destroyed = self._apply_destroy_operator(solution, destroy_op, destroy_count or 0.25)
            
            # 执行repair
            self._apply_repair_operator(destroyed, repair_op)
            
            # 计算新解的目标值
            new_D = self._calculate_D(destroyed)
            
            # 接受准则
            current_D = self._calculate_D(solution)
            if self._acceptance_criterion(new_D, current_D, self.current_temperature):
                solution = destroyed
                
                if new_D < best_D:
                    best_solution = solution
                    best_D = new_D
                    if self.enable_adaptive and hasattr(self, 'selector'):
                        self.selector.update_scores(destroy_op, repair_op, 'new_best')
            
            # 更新温度
            self.current_temperature *= self.cooling_rate
            
            if self.enable_adaptive and hasattr(self, 'selector'):
                self.selector.update_scores(destroy_op, repair_op, 'iteration')
        
        return best_solution
