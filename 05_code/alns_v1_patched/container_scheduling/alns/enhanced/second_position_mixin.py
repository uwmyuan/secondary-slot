
"""

第二箱位增强MixIn



包含方法：

- _enhanced_m1_second_assignment() - 增强M1第二箱位分配

- _assign_second_for_stacking_conflicts() - 为堆叠冲突分配第二箱位

- _assign_second_for_m_stacking_conflict() - 为M堆叠冲突分配

- _calculate_second_position_benefit() - 计算第二箱位收益

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class SecondPositionEnhancedMixin:
    """第二箱位增强MixIn"""
    
    def _enhanced_m1_second_assignment(self, solution: Any) -> int:
        """增强版M1第二箱位分配"""
        assigned = 0
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return assigned
    
    def _assign_second_for_stacking_conflicts(self, solution: Any) -> int:
        """为堆叠冲突的容器分配第二箱位"""
        assigned = 0
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return assigned
    
    def _assign_second_for_m_stacking_conflict(self, solution: Any, 
                                                container: Any, first_pos: Tuple,
                                                C: float, v: float) -> Optional[Tuple]:
        """为M型堆叠冲突分配第二箱位"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return None
    
    def _calculate_second_position_benefit(self, solution: Any, container: Any) -> float:
        """计算为容器分配第二箱位的收益"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return 0.0


    def _enhanced_m1_second_assignment(self, solution: Solution) -> int:
        """
        【2026-05-18 增强版】支持M1/M2/N1/N2的第二箱位分配。

        核心改进：
        1. M1/M2: 只分配rail tier-1第二箱位（避免tier-2无支撑被清理）
        2. N1: 港口首箱位 → 铁路第二箱位（Gurobi有3个）
        3. N2: 铁路首箱位 → 港口第二箱位（Gurobi有11个）
        4. 使用时间窗感知的可行性检查
        5. 分配后不触发cascading cleanup

        New time formulas:
        - N arrival: int(A) + 1; M arrival: 0
        - No second dep: int(L) - 2
        - With second, M first_dep: 1 (min), N first_dep >= int(A) + 2
        - With second, first_dep max: int(L) - 4
        - 2nd arrival: int(first_dep) + 1
        - 2nd departure: int(L) - 2
        - 2nd arrival constraint: <= int(L) - 3
        - min dep gap: dep > arr (not dep > arr + C)

        返回：成功分配的second_position数量
        """
        assigned = 0
        
        # 构建位置时间占用表
        pos_timeline = {}
        for c2, cal in solution.first_position.items():
            pos_timeline.setdefault(cal, []).append(
                (solution.arrival_time.get(c2, 0), solution.departure_time.get(c2, 200)))
        for c2, cal in solution.second_position.items():
            pos_timeline.setdefault(cal, []).append(
                (solution.second_arrival_time.get(c2, 0), solution.second_departure_time.get(c2, 200)))
        
        def _pos_free(pos, t_arr, t_dep):
            if pos not in pos_timeline:
                return True
            for a, d in pos_timeline[pos]:
                if not (t_dep <= a - 0.01 or t_arr >= d + 0.01):
                    return False
            return True
        
        def _is_stack_safe(pos, t_arr, t_dep):
            """【2026-05-20 新增】检查分配后不会引起垂直堆叠违反"""
            if not isinstance(pos, tuple) or len(pos) < 3:
                return True
            yard_id, j_id, tier = pos
            if tier <= 1:
                return True  # tier-1 无需下层支撑
            # tier-2/3 需要 tier-1 有箱且时间覆盖
            lower_pos = (yard_id, j_id, tier - 1)
            if lower_pos not in pos_timeline or not pos_timeline[lower_pos]:
                return False
            # 检查下层是否有箱覆盖 [t_arr, t_dep] 全程
            for a, d in pos_timeline[lower_pos]:
                if a <= t_arr + 0.01 and d >= t_dep - 0.01:
                    return True
            return False
        
        def _get_l_key(ctype):
            return ('Limp_m' if ctype == 'M1' else 
                    'Lexp_m' if ctype == 'M2' else
                    'Limp_n' if ctype == 'N1' else 'Lexp_n')
        
        def _get_dst(ctype):
            return 'train' if ctype in ('M1', 'N1') else 'ship'
        
        def _get_src(ctype):
            return 'ship' if ctype == 'N1' else 'train' if ctype == 'N2' else None
        
        # ===== 步骤1: M1/M2 第二箱位分配 =====
        for ctype in ['M1', 'M2']:
            candidates = []
            for c in solution.first_position:
                if c[0] != ctype:
                    continue
                fp = solution.first_position.get(c)
                if not isinstance(fp, tuple):
                    continue
                # M1: 港口首箱位 → 铁路第二箱位
                # M2: 铁路首箱位 → 港口第二箱位
                if ctype == 'M1' and fp[0] > 4:
                    continue  # M1已在铁路，不需要second
                if ctype == 'M2' and fp[0] <= 4:
                    continue  # M2已在港口，不需要second
                if c in solution.second_position:
                    continue  # 已有second
                
                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                L = float(self.data.get(_get_l_key(ctype), {}).get(oid, 100.0))
                candidates.append((c, fp, L))
            
            for mc, mfp, L in candidates:
                if assigned >= 12:  # 最多12个M型second（Gurobi有9个）
                    break
                
                best_pos = None
                best_sdep = 0
                
                # M1 → 铁路, M2 → 港口
                if ctype == 'M1':
                    target_yards = [(i2 + 4, j2) for i2 in [1, 2, 3, 4] for j2 in [1, 2]]
                else:
                    target_yards = [(i1, j1) for i1 in [1, 2, 3, 4] for j1 in [1, 2, 3, 4]]
                
                for yard_id, j_id in target_yards:
                    sp = (yard_id, j_id, 1)  # 只使用tier-1

                    # M型使用early departure: first_dep = 1 (min for M types)
                    first_dep = 1.0
                    sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                    sdep = float(int(L) - 2)  # 2nd departure = L - 2

                    if sdep <= sarr:  # just needs dep > arr
                        continue
                    if sdep >= L:
                        continue
                    if not _pos_free(sp, sarr, sdep):
                        continue
                    if not _is_stack_safe(sp, sarr, sdep):
                        continue
                    if sdep > best_sdep:
                        best_pos = sp
                        best_sdep = sdep
                
                if best_pos:
                    solution.second_position[mc] = best_pos
                    sarr_calc = float(int(1) + 1)  # first_dep=1, sarr = dep + 1 = 2
                    solution.second_arrival_time[mc] = float(int(sarr_calc))
                    solution.second_departure_time[mc] = float(int(best_sdep))
                    solution.departure_time[mc] = 1.0  # M type early dep = 1
                    pos_timeline.setdefault(best_pos, []).append((sarr_calc, best_sdep))
                    assigned += 1
                    print(f"  [e{ctype}-2nd] {mc}: {mfp} → second={best_pos}, dep=1, sdep={float(int(best_sdep)):.0f}")
        
        # ===== 步骤2: N1 第二箱位分配（港口首箱位 → 铁路第二箱位） =====
        n1_candidates = []
        for c in solution.first_position:
            if c[0] != 'N1':
                continue
            fp = solution.first_position.get(c)
            if not isinstance(fp, tuple) or fp[0] > 4:
                continue  # N1在铁路，不需要second（或已在铁路）
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Limp_n', {}).get(oid, 100.0))
            n1_candidates.append((c, fp, L))
        
        # 按departure时间排序（早离开的优先分配second，释放位置价值更高）
        n1_candidates.sort(key=lambda x: solution.departure_time.get(x[0], 100))
        
        for nc, nfp, L in n1_candidates:
            if assigned >= 18:  # 限制总数
                break
            
            # 计算无second时的总距离
            d_direct = self._get_distance(nfp, 'train')
            dist_no_second = d_direct
            
            best_pos = None
            best_score = float('inf')
            
            for i2 in [1, 2, 3, 4]:
                for j2 in [1, 2]:
                    for k2 in [1]:       # 只使用tier-1（修复垂直堆叠违反）
                        sp = (i2 + 4, j2, k2)
                        
                        # 计算N1的first_dep（使用公式值）
                        oid = solution.container_type_map.get(nc, {}).get('original_id', nc[1])
                        base_a = float(self.data.get('Aimp', {}).get(oid, 0.0))
                        arrival = float(int(base_a) + 1)  # N1 arrival = int(A) + 1

                        # N1有second时的first_dep（需要提前离开）
                        d_mid = self._get_distance(nfp, sp)
                        d_dst = self._get_distance(sp, 'train')

                        # 计算可行的first_dep范围
                        min_dep = float(int(arrival) + 1)  # N types with second: >= A + 2
                        max_dep = float(int(L) - 4)  # ensures 2nd_arr = dep+1 <= L-3

                        if max_dep < min_dep:
                            continue

                        first_dep = min_dep  # 使用最小可行departure
                        sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                        sdep = float(int(L) - 2)  # 2nd departure = L - 2

                        if sdep <= sarr:  # just needs dep > arr
                            continue
                        if sdep >= L:
                            continue
                        
                        # 检查时间可用性和堆叠安全性（tier-2需tier-1时间覆盖）
                        if not _pos_free(sp, sarr, sdep):
                            continue
                        if not _is_stack_safe(sp, sarr, sdep):
                            continue
                        
                        # 评分：距离节省 + 释放位置价值
                        dist_with_second = d_mid + d_dst
                        dist_saved = dist_no_second - dist_with_second
                        
                        # 释放港口位置的价值
                        release_value = 30.0 if nfp[0] <= 4 else 0.0
                        
                        score = dist_with_second - dist_saved * 0.5 - release_value
                        
                        if score < best_score:
                            best_score = score
                            best_pos = sp
                            best_first_dep = first_dep
                            best_sarr = sarr
                            best_sdep = sdep
            
            if best_pos:
                solution.second_position[nc] = best_pos
                solution.departure_time[nc] = float(int(best_first_dep))
                solution.second_arrival_time[nc] = float(int(best_sarr))
                solution.second_departure_time[nc] = float(int(best_sdep))
                pos_timeline.setdefault(best_pos, []).append((best_sarr, best_sdep))
                assigned += 1
                print(f"  [eN1-2nd] {nc}: {nfp} → second={best_pos}, dep={best_first_dep:.1f}, sdep={best_sdep:.1f}")
        
        # ===== 步骤3: N2 第二箱位分配（铁路首箱位 → 港口第二箱位） =====
        n2_candidates = []
        for c in solution.first_position:
            if c[0] != 'N2':
                continue
            fp = solution.first_position.get(c)
            if not isinstance(fp, tuple) or fp[0] <= 4:
                continue  # N2在港口，不需要second
            if c in solution.second_position:
                continue
            
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            L = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
            n2_candidates.append((c, fp, L))
        
        # 按departure时间排序
        n2_candidates.sort(key=lambda x: solution.departure_time.get(x[0], 100))
        
        for nc, nfp, L in n2_candidates:
            if assigned >= 25:  # 限制总数（Gurobi有22个）
                break
            
            # 计算无second时的总距离
            d_direct = self._get_distance(nfp, 'ship')
            dist_no_second = d_direct
            
            best_pos = None
            best_score = float('inf')
            
            for i1 in [1, 2, 3, 4]:
                for j1 in [1, 2, 3, 4]:
                    for k1 in [1]:       # 只使用tier-1（修复垂直堆叠违反）
                        sp = (i1, j1, k1)
                        
                        # 计算N2的first_dep
                        oid = solution.container_type_map.get(nc, {}).get('original_id', nc[1])
                        base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
                        arrival = float(int(base_a) + 1)  # N2 arrival = int(A) + 1

                        d_mid = self._get_distance(nfp, sp)
                        d_dst = self._get_distance(sp, 'ship')

                        min_dep = float(int(arrival) + 1)  # N types with second: >= A + 2
                        max_dep = float(int(L) - 4)  # ensures 2nd_arr = dep+1 <= L-3

                        if max_dep < min_dep:
                            continue

                        first_dep = min_dep
                        sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                        sdep = float(int(L) - 2)  # 2nd departure = L - 2

                        if sdep <= sarr:  # just needs dep > arr
                            continue
                        if sdep >= L:
                            continue
                        
                        # 检查时间可用性和堆叠安全性（tier-2需tier-1时间覆盖）
                        if not _pos_free(sp, sarr, sdep):
                            continue
                        if not _is_stack_safe(sp, sarr, sdep):
                            continue
                        
                        # 评分：N2的港口second通常有正收益
                        dist_with_second = d_mid + d_dst
                        dist_saved = dist_no_second - dist_with_second
                        
                        # J1coast优先（j=1,2）
                        coast_bonus = 20.0 if j1 <= 2 else 0.0
                        
                        score = dist_with_second - dist_saved * 0.5 - coast_bonus
                        
                        if score < best_score:
                            best_score = score
                            best_pos = sp
                            best_first_dep = first_dep
                            best_sarr = sarr
                            best_sdep = sdep
            
            if best_pos:
                solution.second_position[nc] = best_pos
                solution.departure_time[nc] = float(int(best_first_dep))
                solution.second_arrival_time[nc] = float(int(best_sarr))
                solution.second_departure_time[nc] = float(int(best_sdep))
                pos_timeline.setdefault(best_pos, []).append((best_sarr, best_sdep))
                assigned += 1
                print(f"  [eN2-2nd] {nc}: {nfp} → second={best_pos}, dep={best_first_dep:.1f}, sdep={best_sdep:.1f}")
        
        return assigned


    def _second_position_benefit_destroy(self, solution: Solution, percentage: float):
        """
        【2026-05-18 新增】第二箱位收益destroy算子。

        目标：移除"收益低"的第二箱位，为后续repair重新分配高收益的第二箱位做准备。

        策略：
        1. 计算每个second_position的收益
        2. 移除收益低于阈值的second_position
        3. 优先保留N2的港口second（通常收益高）
        """
        
        # 收集所有second_position及其收益
        second_benefits = []
        for c, sp in list(solution.second_position.items()):
            benefit = self._calculate_second_position_benefit(solution, c)
            second_benefits.append((c, sp, benefit))
        
        # 按收益排序（低到高）
        second_benefits.sort(key=lambda x: x[2])
        
        # 计算需要移除的数量
        n_remove = max(1, int(len(second_benefits) * percentage))
        
        removed = 0
        for c, sp, benefit in second_benefits:
            if removed >= n_remove:
                break
            
            # 保留高收益的N2港口second
            if c[0] == 'N2' and sp[0] <= 4 and benefit > 20:
                continue
            
            # 移除second_position
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]
            
            # 恢复first_departure为公式值: L - 2
            fp = solution.first_position.get(c)
            if fp:
                ctype = c[0]
                l_key = ('Limp_m' if ctype == 'M1' else
                         'Lexp_m' if ctype == 'M2' else
                         'Limp_n' if ctype == 'N1' else 'Lexp_n')
                oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                formula_dep = float(int(L) - 2)
                min_dep = 1.0 if ctype in ('M1', 'M2') else float(int(solution.arrival_time.get(c, 0)) + 1)
                if formula_dep < min_dep:
                    formula_dep = min_dep
                solution.departure_time[c] = float(int(formula_dep))
            
            removed += 1
            print(f"  [SP-Destroy] 移除 {c} 的second_position {sp} (收益={benefit:.1f})")
        
        return removed > 0
    

    def _second_position_benefit_repair(self, solution: Solution) -> bool:
        """
        【2026-05-18 新增】第二箱位收益repair算子。
        
        目标：为"收益高"的集装箱添加第二箱位。
        
        策略：
        1. 识别所有无second_position但可能受益的集装箱
        2. 优先为N2铁路首箱位分配港口second（Gurobi策略）
        3. 其次为M1/M2分配second
        4. 最后考虑N1港口首箱位分配铁路second
        """
        changed = False
        
        # 使用增强的second assignment方法
        assigned = self._enhanced_m1_second_assignment(solution)
        if assigned > 0:
            changed = True
            print(f"  [SP-Repair] 分配了 {assigned} 个新的second_position")
        
        return changed
    

    def _restore_normal_departure_for_no_second(self, solution) -> None:
        """
        为没有second_position的M1/M2恢复normal departure。

        问题：联合分配可能将M1/M2的departure设为early dep（如1），
        但如果这些M1/M2没有获得second_position，early departure就是错误的。
        Gurobi策略：只有有second_position的M1/M2才使用early departure。

        New formula: normal dep = L - 2, min dep for M types = 1

        改进：恢复前检查恢复后是否会产生垂直堆叠违反。如果会，则不恢复。
        """
        
        for c in list(solution.first_position.keys()):
            if c[0] not in ('M1', 'M2'):
                continue
            if c in solution.second_position:
                continue  # 有second_position，保持early dep
            
            fp = solution.first_position.get(c)
            if not isinstance(fp, tuple):
                continue
            
            current_dep = solution.departure_time.get(c, 0)
            
            # 计算normal departure: L - 2
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            l_key = 'Limp_m' if c[0] == 'M1' else 'Lexp_m'
            L = float(self.data.get(l_key, {}).get(oid, 100.0))
            formula_dep = float(int(L) - 2)

            # M1到达时刻为0，至少停留1
            min_dep = 1.0
            if formula_dep < min_dep:
                formula_dep = min_dep
            
            if current_dep == float(int(formula_dep)):
                continue  # 已经是formula_dep，不需要恢复
            
            # 改进：恢复前检查是否会产生垂直堆叠违反
            # 如果该容器在tier-1且同栈有上层容器，恢复departure可能导致上层悬空
            would_cause_stacking = False
            if fp[2] == 1:
                # 在tier-1，检查同栈tier-2及以上是否有容器
                stack_key = (fp[0], fp[1])
                for other_c, other_p in solution.first_position.items():
                    if other_c == c:
                        continue
                    if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > fp[2]:
                        other_dep = solution.departure_time.get(other_c, 0)
                        other_arr = solution.arrival_time.get(other_c, 0)
                        # 恢复后current_dep -> formula_dep，检查是否仍覆盖上层
                        if other_dep > formula_dep:
                            # 上层departure大于恢复后的departure，会产生违反
                            would_cause_stacking = True
                            break
                        # 也检查到达时间覆盖
                        if other_arr < formula_dep and other_dep > formula_dep:
                            # 部分覆盖问题
                            would_cause_stacking = True
                            break
                for other_c, other_p in solution.second_position.items():
                    if other_c == c:
                        continue
                    if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > fp[2]:
                        other_dep = solution.second_departure_time.get(other_c, 0)
                        other_arr = solution.second_arrival_time.get(other_c, 0)
                        if other_dep > formula_dep:
                            would_cause_stacking = True
                            break
                        if other_arr < formula_dep and other_dep > formula_dep:
                            would_cause_stacking = True
                            break
            elif fp[2] == 2:
                # 在tier-2，检查同栈tier-3是否有容器
                stack_key = (fp[0], fp[1])
                for other_c, other_p in solution.first_position.items():
                    if other_c == c:
                        continue
                    if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > fp[2]:
                        other_dep = solution.departure_time.get(other_c, 0)
                        if other_dep > formula_dep:
                            would_cause_stacking = True
                            break
                for other_c, other_p in solution.second_position.items():
                    if other_c == c:
                        continue
                    if isinstance(other_p, tuple) and (other_p[0], other_p[1]) == stack_key and other_p[2] > fp[2]:
                        other_dep = solution.second_departure_time.get(other_c, 0)
                        if other_dep > formula_dep:
                            would_cause_stacking = True
                            break
            
            if would_cause_stacking:
                # 恢复后会产生堆叠违反
                # 改进：尝试"释放-填充"策略 - 将N型容器填充到同栈tier-1，确保上层覆盖
                fill_success = self._try_release_and_fill(solution, c, fp, formula_dep, C, v)
                if fill_success:
                    # 填充成功，可以安全恢复departure
                    pass
                else:
                    # 无法填充，不恢复departure
                    continue
            
            # 额外检查：恢复departure后，该容器自己是否仍被下层覆盖
            # 如果容器在tier-2或tier-3，恢复后departure可能超出下层覆盖范围
            if fp[2] > 1:
                lower_tier_pos = (fp[0], fp[1], fp[2] - 1)
                lower_covers_after_restore = False
                for other_c, other_p in solution.first_position.items():
                    if other_c == c:
                        continue
                    if other_p == lower_tier_pos:
                        other_arr = solution.arrival_time.get(other_c, 0)
                        other_dep = solution.departure_time.get(other_c, 0)
                        if other_arr <= solution.arrival_time.get(c, 0) + 1 and other_dep >= formula_dep:
                            lower_covers_after_restore = True
                            break
                for other_c, other_p in solution.second_position.items():
                    if other_c == c:
                        continue
                    if other_p == lower_tier_pos:
                        other_arr = solution.second_arrival_time.get(other_c, 0)
                        other_dep = solution.second_departure_time.get(other_c, 0)
                        if other_arr <= solution.arrival_time.get(c, 0) + 1 and other_dep >= formula_dep:
                            lower_covers_after_restore = True
                            break
                
                if not lower_covers_after_restore:
                    # 恢复后该容器自己不被下层覆盖，不恢复
                    continue
            
            old_dep = current_dep
            solution.departure_time[c] = float(int(formula_dep))
            print(f"  [恢复正常dep] {c}: {old_dep} -> {formula_dep:.1f} (无second_position)")


    def _repair_time_preserving_seconds(self, solution) -> None:
        """
        修复时间计算约束，但保留second_position。

        与_repair_time_calculation_violations不同，这个方法不会删除second_position，
        而是重新计算所有时间值，确保符合公式。

        New time formulas:
        - N arrival: int(A) + 1; M arrival: 0
        - No second dep: int(L) - 2
        - With second, 2nd departure: int(L) - 2
        - With second, 1st departure min: N >= int(A)+2, M >= 1
        - With second, 1st departure max: int(L) - 4
        - 2nd arrival: int(dep) + 1
        - 2nd arrival constraint: <= int(L) - 3
        - min dep gap: dep > arr

        关键策略：
        1. 有second_position的M1/M2：使用联合分配器设的early dep（如果可行）
           如果early dep不可行，尝试使用formula_dep
        2. 有second_position的N1/N2：重新计算first_dep和second时间
        3. 无second_position：使用标准formula_dep = int(L) - 2
        """
        
        for container in list(solution.container_type_map.keys()):
            if container not in solution.first_position:
                continue
            ctype = container[0]
            oid = solution.container_type_map[container].get('original_id', container[1])
            first_pos = solution.first_position[container]
            
            if not isinstance(first_pos, tuple):
                continue
            
            # 1. 到达时刻: N types = int(A) + 1, M types = 0
            if ctype in ('M1', 'M2'):
                solution.arrival_time[container] = 0.0
            else:
                base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(oid, 0.0))
                solution.arrival_time[container] = float(int(base_a) + 1)
            
            # 2. L值
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(oid, 100.0))
            dst = 'train' if ctype in ('N1', 'M1') else 'ship'
            
            # 3. 离开时刻计算
            if container in solution.second_position:
                sp = solution.second_position[container]
                # formula_dep for no-second case: L - 2
                formula_dep = float(int(L) - 2)

                # 有second_position：计算可行的时间
                # min_dep: N types >= int(A)+2, M types >= 1
                if ctype in ('M1', 'M2'):
                    min_dep = 1.0
                else:
                    min_dep = float(int(solution.arrival_time[container]) + 1)
                max_dep = float(int(L) - 4)  # ensures 2nd_arr = dep+1 <= L-3

                if max_dep >= min_dep:
                    # 使用当前departure（可能是early dep），但确保在可行范围内
                    current_dep = solution.departure_time.get(container, 0)

                    if current_dep >= min_dep and current_dep <= max_dep:
                        # 当前departure可行
                        t_dep = current_dep
                    elif min_dep <= max_dep:
                        # 使用最小可行departure
                        t_dep = min_dep
                    else:
                        t_dep = min_dep

                    t2_ar = float(int(t_dep) + 1)  # 2nd arrival = dep + 1
                    t2_dep = float(int(L) - 2)  # 2nd departure = L - 2

                    # 验证second时间可行性: just needs t2_dep > t2_ar
                    if t2_dep > t2_ar and t2_dep < L:
                        solution.departure_time[container] = float(int(t_dep))
                        solution.second_arrival_time[container] = float(int(t2_ar))
                        solution.second_departure_time[container] = float(int(t2_dep))
                    else:
                        # second时间不可行，但保留second_position（让后续修复处理）
                        # 使用formula_dep代替
                        t_dep = formula_dep
                        if t_dep < min_dep:
                            t_dep = min_dep
                        solution.departure_time[container] = float(int(t_dep))
                        # 保留second_position但调整时间
                        min_t2_dep = float(int(t2_ar) + 1)  # just needs t2_dep > t2_ar
                        if min_t2_dep < L:
                            solution.second_arrival_time[container] = float(int(t2_ar))
                            solution.second_departure_time[container] = float(int(min(t2_dep, L - 1)))
                        else:
                            # 确实无法保留，但尽量保留M1/M2/N2的second_position
                            if container[0] in ('M1', 'M2', 'N2'):
                                print(f"  [保留高价值2nd] {container}: 时间不可行但保留，待重新分配")
                                # 清空时间记录但不删除position，让_enhanced_m1_second_assignment重新分配
                                if container in solution.second_arrival_time:
                                    del solution.second_arrival_time[container]
                                if container in solution.second_departure_time:
                                    del solution.second_departure_time[container]
                            else:
                                self._restore_formula_dep(solution, container)
                                del solution.second_position[container]
                                if container in solution.second_arrival_time:
                                    del solution.second_arrival_time[container]
                                if container in solution.second_departure_time:
                                    del solution.second_departure_time[container]
                                print(f"  [时间修复] {container}: second不可行，已删除，formula_dep已恢复")
                else:
                    # max_dep < min_dep，second不可行
                    # 尝试使用更大的second_distance来找到可行组合
                    # 先恢复normal departure
                    t_dep = formula_dep
                    if t_dep < min_dep:
                        t_dep = min_dep
                    solution.departure_time[container] = float(int(t_dep))
                    # 【2026-05-20 修复】尽量保留M1/M2/N2的second_position
                    if container[0] in ('M1', 'M2', 'N2'):
                        print(f"  [保留高价值2nd] {container}: 时间不可行但保留second_position，待重新分配")
                        if container in solution.second_arrival_time:
                            del solution.second_arrival_time[container]
                        if container in solution.second_departure_time:
                            del solution.second_departure_time[container]
                    else:
                        self._restore_formula_dep(solution, container)
                        del solution.second_position[container]
                        if container in solution.second_arrival_time:
                            del solution.second_arrival_time[container]
                        if container in solution.second_departure_time:
                            del solution.second_departure_time[container]
                        print(f"  [时间修复] {container}: second不可行，已删除，formula_dep已恢复")
            else:
                # 无second_position：标准公式 dep = L - 2
                t_dep = float(int(L) - 2)
                min_dep = float(int(solution.arrival_time[container]) + 1)
                if t_dep < min_dep:
                    t_dep = min_dep
                solution.departure_time[container] = float(int(t_dep))


    def _calculate_second_position_benefit(self, solution, container) -> float:
        """
        【2026-05-18 修改】计算保留second_position的收益。
        
        根据Gurobi分析，第二箱位的核心价值是释放高价值箱位，让更多集装箱使用。
        这个价值远大于距离节省，因此收益计算应该反映这一点。
        
        收益来源：
        1. 释放first_position位置（容量价值）- 核心价值
        2. 缩短总运输距离（如果second_position更近）
        3. 避免垂直堆叠违反（如果first_position在tier-2）
        4. 类型特定奖励（N2的港口second价值最高）
        
        Returns:
            float: 收益值（越高越应该保留）
        """
        c = container
        ctype = c[0]
        fp = solution.first_position.get(c)
        sp = solution.second_position.get(c)
        
        if not fp or not sp:
            return 0.0
        
        benefit = 0.0
        
        # 1. 释放first_position的价值（容量价值）- 核心价值
        # 根据Gurobi分析，释放港口位置的价值约为200-300（避免N型去远处铁路）
        if ctype in ('M1', 'M2'):
            if fp[0] <= 4:  # 港口
                benefit += 200.0  # 高价值释放（让N型可以使用港口位置）
            else:
                benefit += 100.0  # 铁路位置释放价值
        elif ctype == 'N2':
            if fp[0] > 4:  # N2在铁路，释放铁路位置
                benefit += 150.0  # N2铁路位置释放，让其他N2可以使用
            else:
                benefit += 80.0
        elif ctype == 'N1':
            if fp[0] <= 4:  # N1在港口，释放港口位置
                benefit += 120.0
            else:
                benefit += 60.0
        
        # 2. 距离节省（可正可负，但核心价值已在上面的容量价值中体现）
        dst = 'train' if ctype in ('M1', 'N1') else 'ship'
        d_direct = self._get_distance(fp, dst)
        d_via_second = self._get_distance(fp, sp) + self._get_distance(sp, dst)
        dist_saved = d_direct - d_via_second
        benefit += dist_saved * 0.5  # 距离节省的权重降低（核心价值是容量释放）
        
        # 3. 避免垂直堆叠违反（如果first在tier-2且没有second会early dep导致悬空）
        if fp[2] > 1:
            benefit += 80.0  # 避免悬空的价值（堆叠违反惩罚很高）
        
        # 4. 类型特定奖励（与目标函数一致）
        if ctype == 'N2' and sp[0] <= 4:
            benefit += 100.0  # N2港口second额外奖励（Gurobi有11个）
        elif ctype == 'M1':
            benefit += 50.0   # M1 second奖励
        elif ctype == 'M2':
            benefit += 50.0   # M2 second奖励
        
        return benefit


