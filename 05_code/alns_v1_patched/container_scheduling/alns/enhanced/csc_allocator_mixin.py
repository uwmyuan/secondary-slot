"""
全局CSP约束求解器风格N分配器 - CSCAllocatorMixin
(Constraint-Satisfaction Container Allocator)

一次性分配所有N容器，使用CSP(约束满足问题)技术：
1. 域缩减: 对每个N容器，计算所有可行位置
2. 变量排序: 域最小的容器优先(失败优先原则)
3. 前向检验: 分配后更新其他容器的可行域
4. 回溯: 当容器无可行位置时回溯
5. 冲突导向回跳: 跳过无关替代方案

设计决策:
- 放弃追求全局最优解（那是Gurobi的工作）
- 追求可行解（0违反），使用启发式评分选择次优位置
- 有限制回溯（最多5步），避免指数爆炸
"""

from typing import Dict, List, Tuple, Optional, Set, Any, Callable
from collections import defaultdict
import random
import math


class CSCAllocatorMixin:
    """
    Constraint-Satisfaction Container Allocator MixIn.
    使用CSP技术一次性分配所有N容器，替代贪婪分配。
    """
    
    # 最大回溯深度
    MAX_BACKTRACK = 20
    MAX_SEARCH = 20000
    
    def _allocate_constraint_satisfaction(self, solution) -> int:
        """
        CSP风格全局N容器分配 + 迭代修复。

        Returns:
            Number of containers successfully assigned
        """
        print("  [CSC分配器] 开始全局约束满足分配...")
        
        # Step 1: 构建时间窗口图
        time_windows = self._build_time_window_graph(solution)
        
        # Step 2: 获取所有M占用的位置
        m_occupied = self._get_m_occupied_positions(solution)
        
        # Step 3: 收集所有N容器
        all_containers = set()
        for ctype in ['N1', 'N2']:
            for oid in self.data.get(ctype, []):
                all_containers.add((ctype, int(oid)))
        assigned = set(solution.first_position.keys())
        unassigned = [c for c in all_containers if c not in assigned]
        print(f"  [CSC] 待分配: {len(unassigned)}个N容器, {len(m_occupied)}个M占位")
        
        # Step 4: 并行构建可行位置域
        domains = {}
        for container in unassigned:
            feasible = self._compute_feasible_positions(solution, container, time_windows, m_occupied)
            domains[container] = feasible
        
        zero_domain = [c for c, pos in domains.items() if len(pos) == 0]
        if zero_domain:
            print(f"  [CSC] [WARN] {len(zero_domain)}个容器无可行位置，尝试放松...")
            for c in zero_domain:
                domains[c] = self._compute_feasible_positions(solution, c, time_windows, m_occupied, relax=True)
        
        domain_sizes = [(c, len(pos)) for c, pos in domains.items()]
        domain_sizes.sort(key=lambda x: x[1])
        print(f"  [CSC] 域范围: {domain_sizes[0][1]}~{domain_sizes[-1][1]}个位置")
        
        # Step 5: 多轮迭代分配 + 冲突修复 (替代纯CSP搜索)
        # 思路：贪婪分配 + 检测冲突 + 迭代修复冲突
        assignment = {}
        used_positions = {}  # position -> (container, arr, dep)
        
        # 按域大小降序分配 (域最大的先分配，减少冲突概率)
        order = sorted(unassigned, key=lambda c: len(domains.get(c, [])), reverse=True)
        
        for container in order:
            best_pos = None
            best_score = float('inf')
            
            for pos in domains.get(container, []):
                arr = self._get_arrival_time(container, pos)
                dep = self._get_departure_time(container, pos)
                if arr is None or dep is None:
                    continue
                
                # 检查与已分配容器的冲突
                conflict = False
                for c2, (cal, arr2, decal) in list(used_positions.items()):
                    if cal == pos and not (dep + 1.0 <= arr2 or arr >= decal + 1.0):
                        conflict = True
                        break
                
                if conflict:
                    continue
                
                # 评分
                ctype = container[0]
                src = 'ship' if ctype == 'N1' else 'train'
                dst = 'train' if ctype == 'N1' else 'ship'
                score = self._get_distance(src, pos) + self._get_distance(pos, dst)
                if pos[2] == 1:
                    score -= 5  # tier-1奖励
                
                if score < best_score:
                    best_score = score
                    best_pos = pos
            
            if best_pos:
                arr = self._get_arrival_time(container, best_pos)
                dep = self._get_departure_time(container, best_pos)
                assignment[container] = best_pos
                used_positions[best_pos] = (container, arr, dep)
        
        print(f"  [CSC] 初始分配: {len(assignment)}/{len(unassigned)}个")
        
        # Step 6: 迭代冲突修复 (最多10轮)
        for repair_round in range(10):
            # 检测冲突：同位置时间重叠
            conflicts = []
            for c1, inst in assignment.items():
                arr1 = self._get_arrival_time(c1, inst)
                deinst = self._get_departure_time(c1, inst)
                for c2, cal in assignment.items():
                    if c1 >= c2:
                        continue
                    if inst != cal:
                        continue
                    arr2 = self._get_arrival_time(c2, cal)
                    decal = self._get_departure_time(c2, cal)
                    if not (deinst + 1.0 <= arr2 or arr1 >= decal + 1.0):
                        conflicts.append((c1, c2, inst))
            
            if not conflicts:
                print(f"  [CSC] 迭代{repair_round}: 全部无冲突 [OK]")
                break
            
            # 尝试修复每个冲突：移动时间窗更紧的容器
            for c1, c2, pos in conflicts[:5]:  # 最多修复5个
                # 找出哪个容器更灵活（域更大）
                d1 = len(domains.get(c1, []))
                d2 = len(domains.get(c2, []))
                to_move = c1 if d1 >= d2 else c2  # 域大的优先移动
                
                # 寻找替代位置
                for alt_pos in domains.get(to_move, []):
                    if alt_pos == pos:
                        continue
                    arr = self._get_arrival_time(to_move, alt_pos)
                    dep = self._get_departure_time(to_move, alt_pos)
                    if arr is None or dep is None:
                        continue
                    
                    # 检查与所有已分配容器的冲突
                    conflict = False
                    for c_other, p_other in assignment.items():
                        if c_other == to_move:
                            continue
                        if p_other != alt_pos:
                            continue
                        arr_o = self._get_arrival_time(c_other, p_other)
                        dep_o = self._get_departure_time(c_other, p_other)
                        if not (dep + 1.0 <= arr_o or arr >= dep_o + 1.0):
                            conflict = True
                            break
                    
                    if not conflict:
                        del assignment[to_move]
                        assignment[to_move] = alt_pos
                        break
            
            if repair_round == 9:
                print(f"  [CSC] 迭代完成: {len(conflicts)}个残留冲突")
        
        # Step 7: 应用分配结果
        for c, pos in assignment.items():
            solution.first_position[c] = pos
            arr = self._get_arrival_time(c, pos)
            dep = self._get_departure_time(c, pos)
            solution.arrival_time[c] = float(int(arr))
            solution.departure_time[c] = float(int(dep))
        
        if assignment:
            print(f"  [CSC] [OK] 分配 {len(assignment)}/{len(unassigned)} 个N容器 "
                  f"(迭代修复{repair_round + 1}轮)")
            self._recalculate_n_times(solution)
        else:
            print(f"  [CSC] [FAIL] 分配失败: 0/{len(unassigned)}")
        
        return len(assignment)
    
    def _get_m_occupied_positions(self, solution) -> Set[Tuple]:
        """获取所有M型容器占用的位置（first + second）"""
        occupied = set()
        for c, pos in solution.first_position.items():
            if c[0] in ('M1', 'M2') and isinstance(pos, tuple):
                occupied.add(pos)
        for c, pos in solution.second_position.items():
            if c[0] in ('M1', 'M2') and isinstance(pos, tuple):
                occupied.add(pos)
        return occupied
    
    def _compute_feasible_positions(self, solution, container: Tuple,
                                     time_windows: Dict, m_occupied: Set[Tuple],
                                     relax: bool = False) -> List[Tuple]:
        """
        计算一个容器的可行位置列表。

        Args:
            relax: 是否放松约束（允许时间窗边界违反）

        Returns:
            排序后的可行位置列表 (按评分升序)
        """
        ctype = container[0]
        oid = container[1]
        earliest, latest = self._get_time_window(ctype, oid)
        src = 'ship' if ctype == 'N1' else 'train'
        dst = 'train' if ctype == 'N1' else 'ship'

        # 目标箱区
        if ctype == 'N1':
            target_yards = list(range(1, 9))  # 所有箱区
        else:  # N2
            target_yards = list(range(1, 9))  # 所有箱区

        feasible = []
        tolerance = 2.0 if relax else 0.5  # 时间窗边界容差

        for yi in target_yards:
            for yj in self._get_js(yi):
                for yk in self._get_ks(yi):
                    pos = (yi, yj, yk)

                    # Check 1: M占用?
                    if pos in m_occupied:
                        continue

                    # Check 2: 时间窗可行? New formula: arr = int(A)+1, dep = int(L)-2
                    arr_time = float(int(earliest) + 1)
                    dep_time = float(int(latest) - 2)

                    if dep_time < arr_time + 1:
                        if not relax:
                            continue
                        # 放松：只要求dep > arr
                        if dep_time <= arr_time:
                            continue

                    # 时间窗边界容差
                    slack = tolerance if not relax else 5.0
                    if dep_time + slack < arr_time + 1:
                        if not relax:
                            continue

                    # Check 3: 时间冲突?
                    if self._check_time_conflict(time_windows, pos,
                                                 arr_time, dep_time + 1):
                        # 只在非放松模式下严格检查
                        if not relax:
                            continue
                        # 放松模式下，允许小冲突
                        if self._check_time_conflict_strict(time_windows, pos,
                                                           arr_time, dep_time + 1):
                            continue

                    # Check 4: 下层覆盖 (for tier-2+)
                    if yk > 1:
                        lower_pos = (yi, yj, yk - 1)
                        if not self._check_lower_coverage(time_windows, lower_pos,
                                                          arr_time, dep_time + 1):
                            if not relax:
                                continue
                            # 放松模式：检查下层是否有容器（不要求完整覆盖）
                            if not self._has_any_occupant(time_windows, lower_pos):
                                continue

                    # 评分: 距离 + tier偏好
                    d_src = self._get_distance(src, pos)
                    d_dst = self._get_distance(pos, dst)
                    score = d_src + d_dst
                    if yk == 1:
                        score -= 5  # tier-1奖励

                    feasible.append((score, pos))

        # 按评分排序
        feasible.sort(key=lambda x: x[0])
        return [pos for score, pos in feasible]
    
    def _csp_backtracking_search(self, solution, containers: List[Tuple],
                                  domains: Dict, time_windows: Dict,
                                  assignment: Dict, depth: int) -> bool:
        """
        CSP回溯搜索主循环。
        
        Uses:
        - Forward checking: after assigning, update other containers' domains
        - Backjumping: on failure, jump to the most recent conflicting assignment
        - Limited backtracking: MAX_BACKTRACK max failures
        
        Returns:
            True if ALL containers assigned, False otherwise
        """
        self._csp_search_count += 1
        
        # 基础情况：所有容器已分配
        if len(assignment) == len(containers):
            return True
        
        # 限幅：搜索次数过多
        if self._csp_search_count > self.MAX_SEARCH:
            return False
        if self._csp_backtrack_count > self.MAX_BACKTRACK * len(containers):
            return False
        
        # 选择下一个要分配的容器（域最小的优先 - MRV启发式）
        unassigned = [c for c in containers if c not in assignment]
        unassigned.sort(key=lambda c: len(domains.get(c, [])))
        container = unassigned[0]
        
        # DEBUG: 第一个容器的分配详情
        if self._csp_search_count <= 3:
            print(f"  [CSC] 尝试分配 {container} (domain={len(domains.get(container, []))}) "
                  f"已分配={len(assignment)}, 回溯={self._csp_backtrack_count}")
        
        # 如果当前容器无可行域，回溯
        if not domains.get(container, []):
            self._csp_backtrack_count += 1
            if self._csp_search_count <= 10:
                print(f"  [CSC] [WARN] {container} 域为空，回溯")
            return False
        
        # 尝试每个可行位置（评分低的优先）
        for pos in domains.get(container, []):
            # 检查分配后的约束
            arr = self._get_arrival_time(container, pos)
            dep = self._get_departure_time(container, pos)
            
            if arr is None or dep is None:
                continue
            
            # 前向检验：检查与已分配容器是否冲突
            conflict = False
            conflict_containers = set()
            for c2, cal in assignment.items():
                arr2 = solution.arrival_time.get(c2, 0)
                decal = solution.departure_time.get(c2, 1000)
                if cal == pos and not (dep + 1.0 <= arr2 or arr >= decal + 1.0):
                    conflict = True
                    conflict_containers.add(c2)
                    break
            
            if conflict:
                continue
            
            # 尝试分配
            assignment[container] = pos
            
            # 前向检验：更新未分配容器的域（移除与这个位置冲突的位置）
            # 简化版：只移除同一位置有时间冲突的其他容器
            domains_changed = []
            for c2 in unassigned[1:]:
                old_domain = domains.get(c2, [])
                new_domain = [p for p in old_domain if not self._would_conflict(solution, container, pos, c2, p)]
                if len(new_domain) < len(old_domain):
                    domains[c2] = new_domain
                    domains_changed.append((c2, old_domain))
            
            # 递归搜索
            if self._csp_backtracking_search(solution, containers, domains,
                                              time_windows, assignment, depth + 1):
                return True
            
            # 回溯：撤销分配和域更新
            del assignment[container]
            for c2, old_d in domains_changed:
                domains[c2] = old_d
        
        # 所有位置尝试失败
        self._csp_backtrack_count += 1
        return False
    
    def _get_arrival_time(self, container: Tuple, pos: Tuple) -> Optional[float]:
        """计算公式到达时间: N types = int(A) + 1, M types = 0"""
        ctype = container[0]
        oid = container[1]
        earliest, _ = self._get_time_window(ctype, oid)
        if ctype in ('M1', 'M2'):
            return 0.0
        else:
            return float(int(earliest) + 1)
    
    def _get_departure_time(self, container: Tuple, pos: Tuple) -> Optional[float]:
        """计算公式离开时间: L - 2"""
        ctype = container[0]
        oid = container[1]
        _, latest = self._get_time_window(ctype, oid)
        return float(int(latest) - 2)
    
    def _would_conflict(self, solution, c1: Tuple, inst: Tuple, c2: Tuple, cal: Tuple) -> bool:
        """检查两个容器的分配是否冲突"""
        if inst != cal:
            return False  # 不同位置无冲突
        
        arr1 = self._get_arrival_time(c1, inst) or 0
        deinst = self._get_departure_time(c1, inst) or 0
        arr2 = self._get_arrival_time(c2, cal) or 0
        decal = self._get_departure_time(c2, cal) or 0
        
        return not (deinst + 1.0 <= arr2 or arr1 >= decal + 1.0)
    
    def _check_time_conflict_strict(self, time_windows: Dict, pos: Tuple, arr: float, dep: float) -> bool:
        """严格版本的时间冲突检查（2单位容差）"""
        for occ_arr, occ_dep, occ_cid, occ_type in time_windows.get(pos, []):
            if not (dep + 2.0 <= occ_arr or arr >= occ_dep + 2.0):
                return True
        return False
    
    def _has_any_occupant(self, time_windows: Dict, pos: Tuple) -> bool:
        """检查位置是否有任何占用者"""
        return len(time_windows.get(pos, [])) > 0
    
    def _set_n_time_simple(self, solution, container: Tuple, ctype: str, oid: int,
                           pos: Tuple, earliest: float, latest: float):
        """Set N container time simply. New formula: arr = int(A) + 1, dep = int(L) - 2"""
        arr = float(int(earliest) + 1)
        dep = float(int(latest) - 2)
        solution.arrival_time[container] = arr
        solution.departure_time[container] = dep

    def _get_time_window(self, ctype: str, oid: int) -> Tuple[float, float]:
        """Get time window [earliest, latest] for container."""
        try:
            if ctype == 'N1': return float(self.data['Aimp'][oid]), float(self.data['Limp_n'][oid])
            if ctype == 'N2': return float(self.data['Aexp'][oid]), float(self.data['Lexp_n'][oid])
            if ctype == 'M1': return 0.0, float(self.data['Limp_m'][oid])
            if ctype == 'M2': return 0.0, float(self.data['Lexp_m'][oid])
        except: pass
        return 0.0, 100.0
