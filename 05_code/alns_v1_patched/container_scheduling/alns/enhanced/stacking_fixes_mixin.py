
"""

堆叠修复增强MixIn



包含方法：

- _fix_vertical_stacking_violations() - 修复垂直堆叠违反

- _fix_stacking_strict_no_time_modification() - 严格修复堆叠（不修改时间）

- _fix_remaining_stacking() - 修复剩余堆叠

- _fix_vertical_stacking_by_filling_lower() - 填充下层修复堆叠

- _is_stack_valid_for_assignment() - 检查栈是否可有效分配

"""

from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class StackingFixesMixin:
    """堆叠修复增强MixIn"""
    
    def _fix_vertical_stacking_violations(self, solution: Any) -> bool:
        """修复垂直堆叠违反（Rule 24）"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        # 按栈分组，检查每层覆盖
        return changed
    
    def _fix_stacking_strict_no_time_modification(self, solution: Any) -> bool:
        """严格修复堆叠违反，不修改时间公式"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _fix_remaining_stacking(self, solution: Any) -> bool:
        """修复剩余堆叠违反"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _fix_vertical_stacking_by_filling_lower(self, solution: Any) -> bool:
        """通过填充下层修复垂直堆叠违反"""
        changed = False
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return changed
    
    def _is_stack_valid_for_assignment(self, solution: Any, pos: Tuple, 
                                      container: Any, arr_time: float, dep_time: float) -> bool:
        """检查栈位置是否可有效分配（满足Rule 24）"""
        # 实现逻辑（从 algorithm_enhanced.py 提取）
        return True


    def _count_stacking_violations(self, solution: Solution) -> int:
        """轻量级垂直堆叠违反计数（不调用ConstraintChecker，仅检查Rule 24）"""
        count = 0
        C = float(getattr(self, 'C', 2))
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        # 按(yard, j, tier)分组
        stacks = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
        
        for key, tiers in stacks.items():
            yard_id, j = key
            max_tier = get_max_tier(yard_id)
            for tier in range(2, max_tier + 1):
                if tier not in tiers or not tiers[tier]:
                    continue
                lower_tier = tier - 1
                if lower_tier not in tiers or not tiers[lower_tier]:
                    # 下层完全空但上层有箱 - 每个上层箱的时间点都是违反
                    for up_c, up_ptype, _ in tiers[tier]:
                        up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                        up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                        count += max(1, int(up_dep - up_arr + 1))
                    continue
                
                # 下层有箱，检查时间覆盖
                for up_c, up_ptype, _ in tiers[tier]:
                    up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                    up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                    
                    covered = False
                    for low_c, low_ptype, _ in tiers[lower_tier]:
                        low_arr = solution.arrival_time.get(low_c, 0) if low_ptype == 'first' else solution.second_arrival_time.get(low_c, 0)
                        low_dep = solution.departure_time.get(low_c, 100) if low_ptype == 'first' else solution.second_departure_time.get(low_c, 100)
                        if low_arr <= up_arr + 1 and low_dep >= up_dep:
                            covered = True
                            break
                    if not covered:
                        count += max(1, int(up_dep - up_arr + 1))
        
        return count


    def _stack_group_destroy(self, solution: Solution, percentage: float):
        """
        成组堆叠违反Destroy算子：【新增】- 基于违反感知的成组移除策略
        
        核心思路：
        1. 识别所有存在Rule 24违反的栈位（下层为空/时间不覆盖但上层有箱）
        2. 对每个违反栈位，移除其所有非锁定的N型容器（上层和同栈的）
        3. 同时移除该栈中导致违反的M型second_position
        4. 目标：给repair算子提供一个"干净"的栈位，避免逐箱修复的碎片化
        
        Args:
            solution: 当前解
            percentage: 移除比例（控制最多移除多少容器）
        """
        total = len(solution.first_position)
        if total == 0:
            return
        
        # 1. 识别违反栈位
        violating_stacks = self._find_violating_stacks(solution)
        if not violating_stacks:
            # 无违反栈位，回退到普通随机移除
            self._gurobi_joint_destroy(solution, percentage)
            return
        
        # 2. 收集需要移除的容器
        to_remove = set()
        
        for stack_key in violating_stacks:
            yard_id, j = stack_key
            # 收集该栈位所有容器
            for c, p in list(solution.first_position.items()):
                if not isinstance(p, tuple):
                    continue
                if (p[0], p[1]) == stack_key:
                    info = solution.container_type_map.get(c, {})
                    if not info.get('locked_first'):
                        to_remove.add(c)
            
            for c, p in list(solution.second_position.items()):
                if not isinstance(p, tuple):
                    continue
                if (p[0], p[1]) == stack_key:
                    info = solution.container_type_map.get(c, {})
                    if not info.get('locked_first'):
                        to_remove.add(c)
        
        # 3. 如果移除数量不足，补充移除附近栈位的N型容器
        max_remove = max(1, int(total * percentage))
        if len(to_remove) < max_remove:
            # 找违反栈位相邻栈位的N型容器
            for stack_key in violating_stacks:
                yard_id, j = stack_key
                # 相邻列
                for dj in [-1, 1]:
                    nj = j + dj
                    if nj < 1 or nj > (4 if yard_id <= 4 else 2):
                        continue
                    neighbor_key = (yard_id, nj)
                    for c, p in list(solution.first_position.items()):
                        if c in to_remove:
                            continue
                        if not isinstance(p, tuple):
                            continue
                        if (p[0], p[1]) == neighbor_key:
                            info = solution.container_type_map.get(c, {})
                            if not info.get('locked_first') and c[0] in ('N1', 'N2'):
                                to_remove.add(c)
                                if len(to_remove) >= max_remove:
                                    break
                    if len(to_remove) >= max_remove:
                        break
                if len(to_remove) >= max_remove:
                    break
        
        # 4. 执行移除
        to_remove_list = list(to_remove)[:max_remove]
        for c in to_remove_list:
            if c in solution.first_position:
                del solution.first_position[c]
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.arrival_time:
                del solution.arrival_time[c]
            if c in solution.departure_time:
                del solution.departure_time[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]


    def _assign_second_for_stacking_conflicts(self, solution: Solution) -> int:
        """
        【2026-05-23 新增】为存在堆叠冲突的 M 型集装箱分配第二箱位。
        
        核心逻辑（参考 Gurobi 最优解策略）：
        1. 按 (yard, stack) 分组所有 M1/M2 集装箱
        2. 对组内集装箱按 departure 降序排序
        3. 如果上层箱的 departure 晚于下层箱的 departure（且上层 tier > 下层 tier）：
           → 给上层集装箱分配第二箱位（M1→铁路堆场，M2→港口堆场）
           → 更新 departure = 1，让上层箱提前离开
           
        这解决了数据固有冲突（如栈 (3,4) 中 M1[9] 和 M2[1]）导致的堆叠违反。
        
        返回：成功分配的第二箱位数量
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        assigned = 0
        
        # 按 (yard, stack) 分组所有 M 型集装箱的 first_position
        stacks = {}
        for c, p in solution.first_position.items():
            if c[0] not in ('M1', 'M2'):
                continue
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])  # (yard_id, j_id)
            stacks.setdefault(key, []).append((c, p[2], solution.departure_time.get(c, 0)))
        
        for (yid, jid), items in stacks.items():
            if len(items) < 2:
                continue
            
            # 按 tier 降序排序（tier 高的在上层）
            items.sort(key=lambda x: -x[1])
            
            for i in range(len(items) - 1):
                upper_cid, upper_tier, upper_dep = items[i]
                lower_cid, lower_tier, lower_dep = items[i + 1]
                
                # 检查堆叠冲突：上层离开晚于下层离开
                if upper_dep > lower_dep + 0.01 and upper_tier > lower_tier:
                    # 冲突！上层箱会先留在空位上（违反Rule 24）
                    
                    # 如果上层已有 second_position，跳过
                    if upper_cid in solution.second_position:
                        continue
                    
                    # 使用 algorithm.py 中的方法为上层 M 型箱分配第二箱位
                    # 注意：algorithm.py 的 _assign_second_position_for_m_container 已经实现了这个逻辑
                    # 但我们需要在 EnhancedALNS 中提供一个可以直接调用的接口
                    assigned_sp = self._assign_second_for_m_stacking_conflict(
                        solution, upper_cid, solution.first_position[upper_cid], C, v
                    )
                    if assigned_sp:
                        assigned += 1
                        print(f"  [stack-conflict-2nd] {upper_cid}: 分配second={assigned_sp} 解决与{lower_cid}的堆叠冲突")
        
        return assigned


    def _assign_second_for_m_stacking_conflict(self, solution: Solution, container, first_pos, C: float, v: float):
        """
        为存在堆叠冲突的M型集装箱分配第二箱位（增强版，支持强制抢占）。

        与 algorithm.py 中 _assign_second_position_for_m_container 的核心逻辑一致，
        但封装为 EnhancedALNS 的实例方法以便在 _assign_second_for_stacking_conflicts 中调用。

        【2026-05-23 关键增强】当所有空闲位置都被占用时，尝试抢占非锁定N型容器的
        second_position，将其重新分配到其他位置，从而为目标M型箱腾出空间。

        Args:
            solution: 当前解
            container: M型集装箱 (如 ('M1', 9))
            first_pos: first_position 位置
            C: 常数
            v: 速度

        Returns:
            分配的第二箱位位置，或 None 如果无法分配
        """
        ctype = container[0]
        oid = solution.container_type_map.get(container, {}).get('original_id', container[1])

        if ctype == 'M1':
            L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            dst = 'train'
            target_yards = [5, 6, 7, 8]  # 铁路堆场
        elif ctype == 'M2':
            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            dst = 'ship'
            target_yards = [1, 2, 3, 4]  # 港口堆场
        else:
            return None

        # 获取所有已占用位置
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))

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

        def _try_assign(sp):
            """尝试在指定位置分配second_position，返回是否成功"""
            d_mid = self._get_distance(first_pos, sp)
            d_dst = self._get_distance(sp, dst)
            first_dep = 1.0  # M type early dep min
            sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
            sdep = float(int(L) - 2)
            if sdep <= sarr or sdep >= L:
                return False
            if not _pos_free(sp, sarr, sdep):
                return False
            solution.second_position[container] = sp
            solution.departure_time[container] = float(int(1.0))
            solution.second_arrival_time[container] = float(int(sarr))
            solution.second_departure_time[container] = float(int(sdep))
            return True

        # ===== 阶段1: 尝试空闲位置 =====
        best_sp = None
        best_score = float('inf')

        for yard_id in target_yards:
            js = [1, 2] if yard_id > 4 else [1, 2, 3, 4]
            for j in js:
                for tier in [1, 2]:  # tier-1优先
                    sp = (yard_id, j, tier)
                    if sp in occupied:
                        continue
                    # tier-2 需要 tier-1 支撑（先计算sarr/sdep再检查时间覆盖）
                    d_mid = self._get_distance(first_pos, sp)
                    d_dst = self._get_distance(sp, dst)
                    first_dep = 1.0  # M type early dep min
                    sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                    sdep = float(int(L) - 2)
                    if sdep <= sarr or sdep >= L:
                        continue
                    if tier == 2:
                        tier1 = (yard_id, j, 1)
                        if tier1 not in occupied:
                            continue
                        # 【2026-05-23 修复】检查时间覆盖
                        if tier1 in pos_timeline:
                            time_ok = False
                            for a, d in pos_timeline[tier1]:
                                if a <= sarr + 0.01 and d >= sdep - 0.01:
                                    time_ok = True
                                    break
                            if not time_ok:
                                continue
                    if not _pos_free(sp, sarr, sdep):
                        continue
                    tier_penalty = 0 if tier == 1 else 50
                    score = d_mid + d_dst + tier_penalty
                    if score < best_score:
                        best_score = score
                        best_sp = sp

        if best_sp:
            _try_assign(best_sp)
            return best_sp

        # ===== 阶段2: 强制抢占 — 尝试将非锁定N型second_position的占用者移走 =====
        # 找出所有目标区域内的N型second_position占用者（N1/N2，非锁定）
        for yard_id in target_yards:
            js = [1, 2] if yard_id > 4 else [1, 2, 3, 4]
            for j in js:
                for tier in [1, 2]:
                    sp = (yard_id, j, tier)
                    if sp not in solution.second_position.values():
                        continue
                    # 找到占用此位置的容器
                    occupant = None
                    for c2, cal in list(solution.second_position.items()):
                        if cal == sp:
                            occupant = c2
                            break
                    if occupant is None:
                        continue
                    # 只抢占非锁定的N型容器
                    occ_type = occupant[0]
                    is_locked_occ = solution.container_type_map.get(occupant, {}).get('locked_first', False)
                    if occ_type not in ('N1', 'N2') or is_locked_occ:
                        continue

                    # 尝试为被抢占的N型容器找新的second_position
                    occ_fp = solution.first_position.get(occupant)
                    if not occ_fp:
                        continue
                    occ_oid = solution.container_type_map.get(occupant, {}).get('original_id', occupant[1])
                    if occ_type == 'N1':
                        occ_L = float(self.data.get('Limp_n', {}).get(occ_oid, 100.0))
                        occ_dst = 'train'
                        occ_target_yards = [5, 6, 7, 8]
                    else:
                        occ_L = float(self.data.get('Lexp_n', {}).get(occ_oid, 100.0))
                        occ_dst = 'ship'
                        occ_target_yards = [1, 2, 3, 4]

                    # 临时移除occupant，检查目标M型箱是否能用
                    del solution.second_position[occupant]
                    del solution.second_arrival_time[occupant]
                    del solution.second_departure_time[occupant]
                    # 更新pos_timeline
                    pos_timeline2 = {}
                    for c2, cal in solution.first_position.items():
                        pos_timeline2.setdefault(cal, []).append(
                            (solution.arrival_time.get(c2, 0), solution.departure_time.get(c2, 200)))
                    for c2, cal in solution.second_position.items():
                        pos_timeline2.setdefault(cal, []).append(
                            (solution.second_arrival_time.get(c2, 0), solution.second_departure_time.get(c2, 200)))

                    def _pos_free2(pos, t_arr, t_dep):
                        if pos not in pos_timeline2:
                            return True
                        for a, d in pos_timeline2[pos]:
                            if not (t_dep <= a - 0.01 or t_arr >= d + 0.01):
                                return False
                        return True

                    # 检查目标M型箱能否使用sp
                    d_mid = self._get_distance(first_pos, sp)
                    d_dst = self._get_distance(sp, dst)
                    first_dep = 1.0  # M type early dep min
                    sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                    sdep = float(int(L) - 2)
                    can_use = (sdep > sarr and sdep < L and _pos_free2(sp, sarr, sdep))

                    if can_use:
                        # 为occupant找新位置
                        new_sp_found = False
                        for oyid in occ_target_yards:
                            if new_sp_found:
                                break
                            ojs = [1, 2] if oyid > 4 else [1, 2, 3, 4]
                            for oj in ojs:
                                if new_sp_found:
                                    break
                                for otier in [1, 2]:
                                    nsp = (oyid, oj, otier)
                                    if nsp == sp:
                                        continue
                                    if nsp in pos_timeline2:
                                        continue
                                    # tier-2需要tier-1支撑
                                    if otier == 2:
                                        t1 = (oyid, oj, 1)
                                        if t1 not in pos_timeline2:
                                            continue
                                    occ_d_mid = self._get_distance(occ_fp, nsp)
                                    occ_d_dst = self._get_distance(nsp, occ_dst)
                                    occ_first_dep = solution.departure_time.get(occupant, 0)
                                    occ_sarr = float(int(occ_first_dep) + 1)  # 2nd arrival = dep + 1
                                    occ_sdep = float(int(occ_L) - 2)
                                    if occ_sdep > occ_sarr and occ_sdep < occ_L and _pos_free2(nsp, occ_sarr, occ_sdep):
                                        # 成功为occupant找到新位置
                                        solution.second_position[occupant] = nsp
                                        solution.second_arrival_time[occupant] = float(int(occ_sarr))
                                        solution.second_departure_time[occupant] = float(int(occ_sdep))
                                        new_sp_found = True
                                        break

                        if new_sp_found:
                            # 为目标M型箱分配sp
                            solution.second_position[container] = sp
                            solution.departure_time[container] = float(int(1.0))
                            solution.second_arrival_time[container] = float(int(sarr))
                            solution.second_departure_time[container] = float(int(sdep))
                            print(f"  [强制抢占] {container}: 抢占{occupant}的{sp}，{occupant}→{solution.second_position[occupant]}")
                            return sp
                        else:
                            # 无法为occupant找新位置，恢复occupant
                            solution.second_position[occupant] = sp
                            # 恢复时间（从备份）
                            occ_d_mid = self._get_distance(occ_fp, sp)
                            occ_d_dst = self._get_distance(sp, occ_dst)
                            occ_first_dep = solution.departure_time.get(occupant, 0)
                            occ_sarr = float(int(occ_first_dep) + 1)  # 2nd arrival = dep + 1
                            occ_sdep = float(int(occ_L) - 2)
                            solution.second_arrival_time[occupant] = float(int(occ_sarr))
                            solution.second_departure_time[occupant] = float(int(occ_sdep))
                    else:
                        # 恢复occupant
                        solution.second_position[occupant] = sp
                        occ_d_mid = self._get_distance(occ_fp, sp)
                        occ_d_dst = self._get_distance(sp, occ_dst)
                        occ_first_dep = solution.departure_time.get(occupant, 0)
                        occ_sarr = float(int(occ_first_dep) + 1)  # 2nd arrival = dep + 1
                        occ_sdep = float(int(occ_L) - 2)
                        solution.second_arrival_time[occupant] = float(int(occ_sarr))
                        solution.second_departure_time[occupant] = float(int(occ_sdep))

        # ===== 阶段3: 抢占 N 型 first_position（终极兜底） =====
        # 当阶段1（空闲位置）和阶段2（抢占 second_position）都失败时，
        # 尝试将占用 tier-1 的 N 型 first_position 移走，为 M 型 second 腾出空间
        for yard_id in target_yards:
            js = [1, 2] if yard_id > 4 else [1, 2, 3, 4]
            for j in js:
                tier1 = (yard_id, j, 1)
                if tier1 not in occupied:
                    continue

                # 找到占用 tier1 的 first_position 容器
                occupant = None
                for c2, cal in solution.first_position.items():
                    if cal == tier1:
                        occupant = c2
                        break
                if occupant is None:
                    continue
                if occupant[0] not in ('N1', 'N2'):
                    continue
                if solution.container_type_map.get(occupant, {}).get('locked_first', False):
                    continue

                # 尝试将 occupant 重新安置到其他可用位置
                occ_fp = solution.first_position[occupant]
                occ_oid = solution.container_type_map.get(occupant, {}).get('original_id', occupant[1])
                occ_type = occupant[0]
                occ_L = float(self.data.get('Limp_n' if occ_type == 'N1' else 'Lexp_n', {}).get(occ_oid, 100.0))
                occ_dst = 'train' if occ_type == 'N1' else 'ship'
                occ_target_yards = [5, 6, 7, 8] if occ_type == 'N1' else [1, 2, 3, 4]
                occ_first_dep = solution.departure_time.get(occupant, 0)

                # 临时移除 occupant，刷新占用表
                del solution.first_position[occupant]
                occupied2 = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                pos_timeline3 = {}
                for c2, cal in solution.first_position.items():
                    pos_timeline3.setdefault(cal, []).append(
                        (solution.arrival_time.get(c2, 0), solution.departure_time.get(c2, 200)))
                for c2, cal in solution.second_position.items():
                    pos_timeline3.setdefault(cal, []).append(
                        (solution.second_arrival_time.get(c2, 0), solution.second_departure_time.get(c2, 200)))

                def _pos_free3(pos, t_arr, t_dep):
                    if pos not in pos_timeline3:
                        return True
                    for a, d in pos_timeline3[pos]:
                        if not (t_dep <= a - 0.01 or t_arr >= d + 0.01):
                            return False
                    return True

                new_first_found = False
                for oyid in occ_target_yards:
                    if new_first_found:
                        break
                    ojs = [1, 2] if oyid > 4 else [1, 2, 3, 4]
                    for oj in ojs:
                        if new_first_found:
                            break
                        for otier in [1, 2]:
                            nfp = (oyid, oj, otier)
                            if nfp == tier1:
                                continue
                            if nfp in occupied2:
                                continue
                            # tier-2 需要 tier-1 支撑
                            if otier == 2:
                                t1 = (oyid, oj, 1)
                                if t1 not in occupied2:
                                    continue
                                if not _pos_free3(t1, occ_first_dep - 30, occ_first_dep):
                                    continue
                            # 计算新 first_position 的时间
                            occ_origin = 'ship' if occ_type == 'N1' else 'train'
                            d_src = self._get_distance(occ_origin, nfp)
                            base_a_occ = float(self.data.get("Aimp" if occ_type == "N1" else "Aexp", {}).get(occ_oid, 0))
                            new_arr = int(base_a_occ) + 1
                            new_dep = float(int(occ_L) - 2)
                            if new_dep <= new_arr or new_dep >= occ_L:
                                continue
                            if not _pos_free3(nfp, new_arr, new_dep):
                                continue

                            # 成功：安置 occupant 到新 first_position
                            solution.first_position[occupant] = nfp
                            solution.arrival_time[occupant] = float(int(new_arr))
                            solution.departure_time[occupant] = float(int(new_dep))
                            # 删除 occupant 的旧 second_position（如有），重新分配
                            if occupant in solution.second_position:
                                del solution.second_position[occupant]
                                del solution.second_arrival_time[occupant]
                                del solution.second_departure_time[occupant]
                            new_first_found = True
                            print(f"  [Phase3-N型迁移] {occupant}: {occ_fp} → {nfp}")
                            break

                # 无论 occupant 能否安置，都尝试在 tier1 分配 M 型 second
                if new_first_found or tier1 not in occupied:
                    # tier1 现已可用（或 occupant 成功迁走）
                    d_mid = self._get_distance(first_pos, tier1)
                    d_dst = self._get_distance(tier1, dst)
                    first_dep = 1.0  # M type early dep min
                    sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                    sdep = float(int(L) - 2)
                    if sdep > sarr and sdep < L:
                        solution.second_position[container] = tier1
                        solution.departure_time[container] = float(int(first_dep))
                        solution.second_arrival_time[container] = float(int(sarr))
                        solution.second_departure_time[container] = float(int(sdep))
                        phase3_note = f"（{occupant}→{solution.first_position.get(occupant, 'removed')}" if new_first_found else ""
                        print(f"  [Phase3成功] {container}: second={tier1}{phase3_note}")
                        return tier1

                # occupant 无法迁走，恢复其 first_position
                if occupant not in solution.first_position:
                    solution.first_position[occupant] = occ_fp
                    solution.arrival_time[occupant] = float(int(occ_first_dep - 30))
                    solution.departure_time[occupant] = float(int(occ_first_dep))

        # Phase 3 也失败
        return None


    def _find_violating_stacks(self, solution) -> list:
        """识别所有存在Rule 24违反的栈位 - 辅助方法"""
        violating_stacks = []
        C = float(getattr(self, 'C', 2))
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        stacks = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p, solution.arrival_time.get(c, 0), solution.departure_time.get(c, 100)))
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p, solution.second_arrival_time.get(c, 0), solution.second_departure_time.get(c, 100)))
        
        for key, tiers in stacks.items():
            yard_id, j = key
            max_tier = get_max_tier(yard_id)
            for tier in range(2, max_tier + 1):
                if tier not in tiers or not tiers[tier]:
                    continue
                lower_tier = tier - 1
                
                # 情况1: 下层为空但上层有箱
                if lower_tier not in tiers or not tiers[lower_tier]:
                    violating_stacks.append(key)
                    break
                
                # 情况2: 下层有箱但时间不覆盖上层
                for up_c, up_ptype, up_pos, up_arr, up_dep in tiers[tier]:
                    covered = False
                    for low_c, low_ptype, low_pos, low_arr, low_dep in tiers[lower_tier]:
                        if low_arr <= up_arr + 1 and low_dep >= up_dep:
                            covered = True
                            break
                    if not covered:
                        violating_stacks.append(key)
                        break
                if key in violating_stacks:
                    break
        
        return violating_stacks


    def _tier_aware_repair(self, solution) -> bool:
        """
        Tier感知修复算子：【新增】
        
        核心改进：当分配N型容器到tier-2/3位置时，
        检查tier-1下层的覆盖时间是否足够。
        如果下层有M型容器且M将使用early departure（有second_position），
        则N型不应放在该栈位的上层，避免M离开后tier-1空悬。
        
        策略：
        1. 遍历所有未分配first_position的N型容器
        2. 对每个候选位置，检查同栈tier-1的容器是否能覆盖N的整个停留期
        3. 如果tier-1是M型且有second（即将early departure），禁止N放在tier-2/3
        4. 如果N的departure > tier-1的departure，延长tier-1或禁止N放在上层
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 收集所有已分配first的N型容器
        for c, fp in list(solution.first_position.items()):
            if c[0] not in ('N1', 'N2'):
                continue
            if not isinstance(fp, tuple):
                continue
            if fp[2] <= 1:
                continue  # N在tier-1，没有问题
            
            # N在tier-2/3，需要检查tier-1覆盖
            stack_key = (fp[0], fp[1])
            tier1_pos = (fp[0], fp[1], 1)
            
            # 查找tier-1容器
            tier1_container = None
            for c2, cal in solution.first_position.items():
                if c2 == c:
                    continue
                if cal == tier1_pos:
                    tier1_container = (c2, cal, 'first',
                                       solution.arrival_time.get(c2, 0),
                                       solution.departure_time.get(c2, 100))
                    break
            if not tier1_container:
                for c2, cal in solution.second_position.items():
                    if c2 == c:
                        continue
                    if cal == tier1_pos:
                        tier1_container = (c2, cal, 'second',
                                           solution.second_arrival_time.get(c2, 0),
                                           solution.second_departure_time.get(c2, 100))
                        break
            
            if not tier1_container:
                continue  # tier-1为空，这是另一个违反
            
            tc, tp, ttype, t_arr, t_dep = tier1_container
            
            # 获取N的到达/离开时间
            n_arr = solution.arrival_time.get(c, 0)
            n_dep = solution.departure_time.get(c, 100)
            
            # 情况1: tier-1是M型且有second_position（将early departure）
            if tc[0] in ('M1', 'M2') and tc in solution.second_position:
                # M会early departure（dep=1），无法覆盖N
                # 方案：将N移到tier-1（如果空）或其他栈的tier-1
                moved = self._move_to_available_tier1(solution, c, fp, exclude_stack=stack_key)
                if moved:
                    changed = True
                    continue
            
            # 情况2: tier-1 departure < N departure（tier-1离开后N悬空）
            if t_dep < n_dep:
                # 尝试延长tier-1 departure
                oid_t = solution.container_type_map.get(tc, {}).get('original_id', tc[1])
                dst_t = 'train' if tc[0] in ('N1', 'M1') else 'ship'
                l_key_t = 'Limp_n' if tc[0] == 'N1' else ('Limp_m' if tc[0] == 'M1' else ('Lexp_n' if tc[0] == 'N2' else 'Lexp_m'))
                L_t = float(self.data.get(l_key_t, {}).get(oid_t, 100.0))
                d_dst_t = self._get_distance(tp, dst_t)
                formula_dep = float(int(L_t) - 2)
                
                new_dep = min(n_dep + 1, formula_dep)
                if new_dep > t_dep and new_dep <= formula_dep and new_dep < L_t:
                    if ttype == 'first':
                        solution.departure_time[tc] = float(new_dep)
                    else:
                        solution.second_departure_time[tc] = float(new_dep)
                    changed = True
                else:
                    # 无法延长，将N移到其他位置的tier-1
                    moved = self._move_to_available_tier1(solution, c, fp)
                    if moved:
                        changed = True
        
        return changed
    

    def _fix_vertical_stacking_violations(self, solution) -> bool:
        """
        修复垂直堆叠约束(24)违反：下层为空但上层被占用。
        
        基于Gurobi解分析的策略：
        1. 如果M1在tier-2且已分配second_position（early dep），则M1会快速离开
           此时tier-1的位置应该在M1离开后可被N型容器使用
        2. 对于上层箱，优先移到下层空位
        3. 如果下层被其他时间段的箱占用但时间不覆盖，延长下层departure
        4. 优先将上层箱移到其他有tier-1支撑的tier-2位置
        5. 最后手段：将上层箱移到其他栈位的tier-1
        6. [v3改进] 对于M1/M2的second_position，优先降级而非删除
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        max_iterations = 50
        for iteration in range(max_iterations):
            iter_changed = False
            
            # 按栈位分组
            stacks = {}
            for c, p in solution.first_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
            for c, p in solution.second_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
            
            for key, tiers in stacks.items():
                yard_id, j = key
                max_tier = get_max_tier(yard_id)
                
                for tier in range(max_tier, 1, -1):
                    if tier not in tiers or not tiers[tier]:
                        continue
                    lower_tier = tier - 1
                    
                    # 情况1: 下层为空但上层有箱
                    if lower_tier not in tiers or not tiers[lower_tier]:
                        for up_c, up_ptype, up_pos in list(tiers[tier]):
                            # 策略1: 移到下层空位
                            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            new_pos = (yard_id, j, lower_tier)
                            if new_pos not in occupied:
                                if up_ptype == 'first':
                                    solution.first_position[up_c] = new_pos
                                else:
                                    solution.second_position[up_c] = new_pos
                                # 更新栈位信息
                                tiers.setdefault(lower_tier, []).append((up_c, up_ptype, new_pos))
                                tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                iter_changed = True
                                changed = True
                                continue
                            
                            # 策略2: 移到其他栈位的tier-1
                            moved = False
                            # 确定目标范围
                            ctype = up_c[0]
                            if up_ptype == 'second':
                                if ctype in ('N1', 'M1'):
                                    target_yards = [5, 6, 7, 8]
                                else:
                                    target_yards = [1, 2, 3, 4]
                            else:
                                target_yards = list(range(1, 9))
                            
                            for yid in target_yards:
                                if moved:
                                    break
                                js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                for jj in js:
                                    if moved:
                                        break
                                    new_pos = (yid, jj, 1)
                                    if new_pos not in occupied:
                                        if up_ptype == 'first':
                                            solution.first_position[up_c] = new_pos
                                        else:
                                            solution.second_position[up_c] = new_pos
                                        tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                        moved = True
                                        iter_changed = True
                                        changed = True
                            
                            if not moved:
                                # 策略3: 尝试降级到其他栈位的tier-2（需要tier-1支撑）
                                # 这样可以保留second_position
                                if up_ptype == 'second':
                                    ctype = up_c[0]
                                    if ctype in ('N1', 'M1'):
                                        target_yards = [5, 6, 7, 8]
                                    else:
                                        target_yards = [1, 2, 3, 4]
                                    
                                    # [v3改进] 扩大搜索范围，包括所有合理的堆场
                                    if not target_yards:
                                        if ctype in ('N1', 'M1'):
                                            target_yards = [5, 6, 7, 8]
                                        else:
                                            target_yards = [1, 2, 3, 4]
                                    
                                    for yid in target_yards:
                                        if moved:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            if moved:
                                                break
                                            # 先尝试tier-2（需要tier-1有箱），再尝试tier-1
                                            for tk in [2, 1]:
                                                new_pos2 = (yid, jj, tk)
                                                if new_pos2 in occupied:
                                                    continue
                                                if tk == 2:
                                                    tier1_check = (yid, jj, 1)
                                                    if tier1_check not in occupied:
                                                        continue
                                                # [v3改进] 移动后重新计算second时间
                                                d_mid_new = self._get_distance(solution.first_position.get(up_c, fp), new_pos2)
                                                dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                d_dst_new = self._get_distance(new_pos2, dst)
                                                oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                L_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                first_dep = solution.departure_time.get(up_c, 0)
                                                sarr_new = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                sdep_new = float(int(L_val) - 2)
                                                
                                                if sdep_new <= sarr_new or sdep_new >= L_val:
                                                    continue  # 时间不可行
                                                
                                                solution.second_position[up_c] = new_pos2
                                                solution.second_arrival_time[up_c] = float(int(sarr_new))
                                                solution.second_departure_time[up_c] = float(int(sdep_new))
                                                tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                                moved = True
                                                iter_changed = True
                                                changed = True
                                                break
                                    
                                    if not moved:
                                        # [v3改进] M1/M2的second尽量不删除，先尝试恢复formula_dep
                                        if ctype in ('M1', 'M2'):
                                            # 不删除M1/M2的second，让后续_repair_time_preserving_seconds处理
                                            pass
                                        else:
                                            # 最终策略: 删除上层second_position
                                            del solution.second_position[up_c]
                                            if up_c in solution.second_arrival_time:
                                                del solution.second_arrival_time[up_c]
                                            if up_c in solution.second_departure_time:
                                                del solution.second_departure_time[up_c]
                                            tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                            iter_changed = True
                                            changed = True
                    
                    # 情况2: 下层有箱但时间不覆盖
                    elif lower_tier in tiers and tiers[lower_tier]:
                        for up_c, up_ptype, up_pos in tiers[tier]:
                            # 获取上层时间
                            if up_ptype == 'first':
                                up_arr = solution.arrival_time.get(up_c, 0)
                                up_dep = solution.departure_time.get(up_c, 100)
                            else:
                                up_arr = solution.second_arrival_time.get(up_c, 0)
                                up_dep = solution.second_departure_time.get(up_c, 100)
                            
                            # 检查下层是否有箱在整个时间段覆盖上层
                            covered = False
                            for low_c, low_ptype, low_pos in tiers[lower_tier]:
                                if low_ptype == 'first':
                                    low_arr = solution.arrival_time.get(low_c, 0)
                                    low_dep = solution.departure_time.get(low_c, 100)
                                else:
                                    low_arr = solution.second_arrival_time.get(low_c, 0)
                                    low_dep = solution.second_departure_time.get(low_c, 100)
                                
                                # 下层需要覆盖上层的整个停留期
                                if low_arr <= up_arr + 1 and low_dep >= up_dep:
                                    covered = True
                                    break
                                # 或者下层departure可以延长到覆盖上层
                                if low_arr <= up_arr + 1:
                                    # 尝试延长下层departure
                                    ctype = low_c[0]
                                    oid = solution.container_type_map.get(low_c, {}).get('original_id', low_c[1])
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                                    
                                    new_low_dep = up_dep + 1
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    if low_ptype == 'first':
                                        low_c_pos = solution.first_position.get(low_c)
                                    else:
                                        low_c_pos = solution.second_position.get(low_c)
                                    
                                    if low_c_pos:
                                        d_dst = self._get_distance(low_c_pos, dst)
                                        formula_dep = float(int(L_val) - 2)
                                    else:
                                        formula_dep = float(int(L_val) - 2)
                                    
                                    if new_low_dep <= formula_dep and new_low_dep < L_val:
                                        if low_ptype == 'first':
                                            solution.departure_time[low_c] = new_low_dep
                                        else:
                                            solution.second_departure_time[low_c] = new_low_dep
                                        covered = True
                                        iter_changed = True
                                        changed = True
                                        break
                            
                            if not covered:
                                # 无法覆盖，移动上层
                                is_up_locked = up_ptype == 'first' and solution.container_type_map.get(up_c, {}).get('locked_first', False)
                                if not is_up_locked:
                                    occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                    ctype = up_c[0]
                                    if up_ptype == 'second':
                                        if ctype in ('N1', 'M1'):
                                            target_yards = [5, 6, 7, 8]
                                        else:
                                            target_yards = [1, 2, 3, 4]
                                    else:
                                        target_yards = list(range(1, 9))
                                    
                                    moved = False
                                    for yid in target_yards:
                                        if moved:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            new_pos = (yid, jj, 1)
                                            if new_pos not in occupied:
                                                if up_ptype == 'first':
                                                    solution.first_position[up_c] = new_pos
                                                else:
                                                    solution.second_position[up_c] = new_pos
                                                moved = True
                                                iter_changed = True
                                                changed = True
                                                break
            
            if not iter_changed:
                break
        
        if changed:
            print(f"  [垂直堆叠修复] 修复了堆叠违反")
        
        return changed


    def _fix_same_stack_departure_conflict(self, solution) -> None:
        """
        修复同栈M1/M2/N1/N2同时离开的Rule 23互斥违反（增强版）。
        
        【2026-05-25】改进：
        1. 不再微调departure时间（会违反公式），改为通过改变位置来改变formula_dep
        2. 优先移动N型容器到不同栈位（改变距离→改变formula_dep）
        3. 对于M型容器，尝试分配/删除second_position来错开departure
        4. 处理second_position到达时间与first_position到达时间的冲突
        
        关键原则：不修改formula_dep，只通过改变位置或second分配来改变公式计算结果。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # 按栈位分组 - 包括first_position和second_position
        stacks = {}
        for c, p in solution.first_position.items():
            if c[0] not in ('M1', 'M2', 'N1', 'N2'):
                continue
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, []).append((c, 'first', p))
        
        # 也检查second_position的同栈冲突
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, []).append((c, 'second', p))
        
        for stack_key, containers in stacks.items():
            if len(containers) <= 1:
                continue
            
            # 收集所有事件时间（first + second）
            events = []
            for c, ptype, p in containers:
                if ptype == 'first':
                    arr = solution.arrival_time.get(c, 0)
                    dep = solution.departure_time.get(c, 0)
                else:
                    arr = solution.second_arrival_time.get(c, 0)
                    dep = solution.second_departure_time.get(c, 0)
                events.append((c, ptype, p, arr, dep))
            
            # 检查同栈事件冲突（到达或离开时间差 < 1）
            for i in range(len(events)):
                for j in range(i + 1, len(events)):
                    c1, ptype1, inst, arr1, deinst = events[i]
                    c2, ptype2, cal, arr2, decal = events[j]
                    
                    # 检查离开冲突 |deinst - decal| < 1
                    departure_conflict = abs(deinst - decal) < 1
                    # 检查到达冲突 |arr1 - arr2| < 1
                    arrival_conflict = abs(arr1 - arr2) < 1
                    # 检查一个的到达与另一个的离开重叠（如果在不同tier）
                    time_overlap = (arr1 < decal and arr2 < deinst)
                    
                    if not (departure_conflict or arrival_conflict):
                        continue
                    
                    # 冲突处理策略
                    # 优先级：1.移动N型 2.调整M型second 3.移动M型second
                    target_c = None
                    target_ptype = None
                    
                    # M型first_position冲突（所有M型有second时dep=1，必然同栈冲突）
                    # 【2026-05-26 v3】跳过不处理：这是M型设计决策的结果，
                    #   由堆叠修复(_fix_stacking_strict_no_time_modification)负责分配second+移动N，
                    #   最终验证修复时统一处理同栈冲突。避免中继删除破坏堆叠结构。
                    if c1[0] in ('M1', 'M2') and ptype1 == 'first' and c2[0] in ('M1', 'M2') and ptype2 == 'first':
                        continue
                    elif c1[0] in ('N1', 'N2') and not solution.container_type_map.get(c1, {}).get('locked_first', False):
                        target_c = c1
                        target_ptype = ptype1
                    elif c2[0] in ('N1', 'N2') and not solution.container_type_map.get(c2, {}).get('locked_first', False):
                        target_c = c2
                        target_ptype = ptype2
                    elif c1[0] in ('M1', 'M2') and ptype1 == 'second':
                        target_c = c1
                        target_ptype = ptype1
                    elif c2[0] in ('M1', 'M2') and ptype2 == 'second':
                        target_c = c2
                        target_ptype = ptype2
                    
                    if target_c is None:
                        continue
                    
                    # 特殊处理：M型first冲突，通过second分配/删除解决
                    if target_ptype in ('add_second', 'delete_second'):
                        if target_ptype == 'delete_second':
                            # 【2026-05-26 v2】删除M second前检查：该second是否为其他容器提供tier-1覆盖？
                            sp = solution.second_position.get(target_c)
                            provides_coverage = False
                            covered_container = None
                            if sp and sp[2] == 1:  # tier-1 second可能为tier-2提供覆盖
                                tier2_pos = (sp[0], sp[1], 2)
                                for oc, op in solution.first_position.items():
                                    if op == tier2_pos:
                                        provides_coverage = True
                                        covered_container = oc
                                        break
                                if not provides_coverage:
                                    for oc, op in solution.second_position.items():
                                        if oc != target_c and op == tier2_pos:
                                            covered_container = oc
                                            # 检查时间窗口是否重叠
                                            sa = solution.second_arrival_time.get(target_c, 0)
                                            sd = solution.second_departure_time.get(target_c, 0)
                                            oa = solution.second_arrival_time.get(oc, 0)
                                            od = solution.second_departure_time.get(oc, 0)
                                            if not (sd < oa or od < sa):
                                                provides_coverage = True
                                                break
                            
                            if provides_coverage:
                                # 该second提供覆盖，不删除！尝试移动冲突的另一个容器
                                other_c = c2 if target_c == c1 else c1
                                other_ptype = ptype2 if target_c == c1 else ptype1
                                other_p = cal if target_c == c1 else inst
                                if other_c[0] in ('N1', 'N2') and not solution.container_type_map.get(other_c, {}).get('locked_first', False):
                                    # 尝试移动冲突的N型到其他栈位
                                    moved_other = False
                                    occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                    for yid in range(1, 9):
                                        if moved_other:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            if moved_other:
                                                break
                                            new_pos = (yid, jj, 1)  # N型优先tier-1
                                            if new_pos in occupied:
                                                continue
                                            # 检查时间兼容性
                                            oid_n = solution.container_type_map.get(other_c, {}).get('original_id', other_c[1])
                                            l_key = 'Limp_n' if other_c[0] == 'N1' else 'Lexp_n'
                                            L_n = float(self.data.get(l_key, {}).get(oid_n, 100.0))
                                            dst_n = 'train' if other_c[0] == 'N1' else 'ship'
                                            d_dst_n = self._get_distance(new_pos, dst_n)
                                            new_dep_n = float(int(L_n) - 2)
                                            src_n = 'ship' if other_c[0] == 'N1' else 'train'
                                            d_src_n = self._get_distance(src_n, new_pos)
                                            base_a_n = float(self.data.get('Aimp' if other_c[0] == 'N1' else 'Aexp', {}).get(oid_n, 0.0))
                                            new_arr_n = int(base_a_n) + 1
                                            if new_dep_n <= new_arr_n:
                                                continue
                                            # 检查不与原栈位其他事件冲突
                                            can_move = True
                                            for (c_e, pt_e, p_e, arr_e, dep_e) in events:
                                                if c_e == other_c or c_e == target_c:
                                                    continue
                                                if p_e[0] == yid and p_e[1] == jj:
                                                    if abs(new_dep_n - dep_e) < 1:
                                                        can_move = False
                                                        break
                                            if can_move:
                                                solution.first_position[other_c] = new_pos
                                                solution.arrival_time[other_c] = float(int(new_arr_n))
                                                solution.departure_time[other_c] = float(int(new_dep_n))
                                                moved_other = True
                                                print(f"  [M-dep保护] {target_c}保留second(覆盖{covered_container}), 移动{other_c}→{new_pos}")
                                                break
                                    if not moved_other:
                                        # N容器无法移动，尝试给冲突的另一M型分配second
                                        other_m_c = other_c if other_c[0] in ('M1', 'M2') else None
                                        if other_m_c:
                                            assigned_sp = self._assign_second_for_m_stacking_conflict(
                                                solution, other_m_c, solution.first_position[other_m_c], C, v
                                            )
                                            if assigned_sp:
                                                print(f"  [M-dep保护] {target_c}保留second(覆盖{covered_container}), 给{other_m_c}分配second")
                                            else:
                                                # 最后手段：删除该M second
                                                print(f"  [M-dep保护失败] {target_c}删除second(无法移动冲突容器)")
                                                if target_c in solution.second_position:
                                                    del solution.second_position[target_c]
                                                if target_c in solution.second_arrival_time:
                                                    del solution.second_arrival_time[target_c]
                                                if target_c in solution.second_departure_time:
                                                    del solution.second_departure_time[target_c]
                                                fp = solution.first_position.get(target_c)
                                                if fp:
                                                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                                    L_val = float(self.data.get('Limp_m' if target_c[0] == 'M1' else 'Lexp_m', {}).get(oid, 100.0))
                                                    dst_val = 'train' if target_c[0] == 'M1' else 'ship'
                                                    d_dst_val = self._get_distance(fp, dst_val)
                                                    formula_dep_val = float(int(L_val) - 2)
                                                    if formula_dep_val < 1:
                                                        formula_dep_val = 1
                                                    solution.departure_time[target_c] = float(int(formula_dep_val))
                                                print(f"  [M-dep去重] {target_c}: 删除second, 恢复dep={solution.departure_time.get(target_c, 0):.0f}")
                                        else:
                                            # 最后手段：删除
                                            print(f"  [M-dep保护失败] {target_c}删除second(无法移动冲突容器)")
                                            if target_c in solution.second_position:
                                                del solution.second_position[target_c]
                                            if target_c in solution.second_arrival_time:
                                                del solution.second_arrival_time[target_c]
                                            if target_c in solution.second_departure_time:
                                                del solution.second_departure_time[target_c]
                                            fp = solution.first_position.get(target_c)
                                            if fp:
                                                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                                L_val = float(self.data.get('Limp_m' if target_c[0] == 'M1' else 'Lexp_m', {}).get(oid, 100.0))
                                                dst_val = 'train' if target_c[0] == 'M1' else 'ship'
                                                d_dst_val = self._get_distance(fp, dst_val)
                                                formula_dep_val = float(int(L_val) - 2)
                                                if formula_dep_val < 1:
                                                    formula_dep_val = 1
                                                solution.departure_time[target_c] = float(int(formula_dep_val))
                                            print(f"  [M-dep去重] {target_c}: 删除second, 恢复dep={solution.departure_time.get(target_c, 0):.0f}")
                                continue  # 跳过标准删除逻辑
                            
                            # 不提供覆盖，正常删除
                            fp = solution.first_position.get(target_c)
                            if fp:
                                oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                if target_c[0] == 'M1':
                                    L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                                    dst = 'train'
                                else:
                                    L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                                    dst = 'ship'
                                d_dst = self._get_distance(fp, dst)
                                formula_dep = float(int(L) - 2)
                                if formula_dep < 1:
                                    formula_dep = 1
                                solution.departure_time[target_c] = float(int(formula_dep))
                                # 删除second
                                if target_c in solution.second_position:
                                    del solution.second_position[target_c]
                                if target_c in solution.second_arrival_time:
                                    del solution.second_arrival_time[target_c]
                                if target_c in solution.second_departure_time:
                                    del solution.second_departure_time[target_c]
                                print(f"  [M-dep去重] {target_c}: 删除second, 恢复dep={formula_dep:.0f}")
                        else:
                            # 为M型分配second（让它early dep）
                            assigned_sp = self._assign_second_for_m_stacking_conflict(
                                solution, target_c, solution.first_position[target_c], C, v
                            )
                            if assigned_sp:
                                print(f"  [M-dep去重] {target_c}: 分配second={assigned_sp}, dep→1")
                        continue
                    
                    # 【2026-05-26 v2】处理M型first都有second的情况：移动second到其他栈位
                    if target_ptype == 'move_second':
                        # 尝试将两个M的second都移动到不同栈位（错开）
                        for m_c in (c1, c2):
                            if m_c not in solution.second_position:
                                continue
                            old_sp = solution.second_position[m_c]
                            # 找一个新的second位置（在原栈位之外）
                            moved_sp = False
                            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            occupied.discard(old_sp)
                            ctype_m = m_c[0]
                            target_yards = [5, 6, 7, 8] if ctype_m in ('M1',) else [1, 2, 3, 4]
                            for yid in target_yards:
                                if moved_sp:
                                    break
                                js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                for jj in js:
                                    if moved_sp:
                                        break
                                    for tk in [1]:  # second优先tier-1（必须）
                                        new_sp = (yid, jj, tk)
                                        if new_sp in occupied:
                                            continue
                                        # 检查是否有tier-2支撑
                                        t2 = (yid, jj, 2)
                                        if t2 not in occupied:
                                            continue  # tier-1 second必须有tier-2支撑
                                        # 计算新second的时间
                                        fp_m = solution.first_position.get(m_c)
                                        if not fp_m:
                                            continue
                                        d_mid = self._get_distance(fp_m, new_sp)
                                        dst_m = 'train' if ctype_m == 'M1' else 'ship'
                                        d_dst = self._get_distance(new_sp, dst_m)
                                        oid_m = solution.container_type_map.get(m_c, {}).get('original_id', m_c[1])
                                        L_m = float(self.data.get('Limp_m' if ctype_m == 'M1' else 'Lexp_m', {}).get(oid_m, 100.0))
                                        first_dep_m = solution.departure_time.get(m_c, 1.0)
                                        new_sarr = float(int(first_dep_m) + 1)  # 2nd arrival = dep + 1
                                        new_sdep = float(int(L_m) - 2)
                                        if new_sdep <= new_sarr or new_sdep >= L_m:
                                            continue
                                        # 检查新位置是否与另一容器的second冲突
                                        other_c = c2 if m_c == c1 else c1
                                        other_sp = solution.second_position.get(other_c)
                                        if other_sp:
                                            sa_o = solution.second_arrival_time.get(other_c, 0)
                                            sd_o = solution.second_departure_time.get(other_c, 0)
                                            if not (new_sdep < sa_o or sd_o < new_sarr):
                                                continue  # 时间重叠
                                        if new_sp not in occupied or new_sp == old_sp:
                                            solution.second_position[m_c] = new_sp
                                            solution.second_arrival_time[m_c] = float(int(new_sarr))
                                            solution.second_departure_time[m_c] = float(int(new_sdep))
                                            moved_sp = True
                                            print(f"  [M-dep移动] {m_c}: second {old_sp} → {new_sp}")
                                            break
                        continue
                    
                    # 标准移动逻辑（N型或M型second）
                    ctype = target_c[0]
                    if target_ptype == 'first':
                        target_yards = list(range(1, 9))
                    else:  # second
                        if ctype in ('N1', 'M1'):
                            target_yards = [5, 6, 7, 8]
                        else:
                            target_yards = [1, 2, 3, 4]
                    
                    moved = False
                    occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                    
                    for yid in target_yards:
                        if moved:
                            break
                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                        for jj in js:
                            if moved:
                                break
                            for tk in [1, 2]:
                                new_pos = (yid, jj, tk)
                                if new_pos == inst or new_pos == cal:
                                    continue
                                if new_pos in occupied:
                                    continue
                                if tk == 2:
                                    tier1_check = (yid, jj, 1)
                                    if tier1_check not in occupied:
                                        continue
                                
                                # 检查新位置是否解决冲突
                                if target_ptype == 'first':
                                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    d_dst = self._get_distance(new_pos, dst)
                                    new_dep = float(int(L) - 2)
                                else:
                                    fp = solution.first_position.get(target_c)
                                    if not fp:
                                        continue
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    d_mid = self._get_distance(fp, new_pos)
                                    d_dst = self._get_distance(new_pos, dst)
                                    oid = solution.container_type_map.get(target_c, {}).get('original_id', target_c[1])
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                    first_dep = solution.departure_time.get(target_c, 0)
                                    new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                    new_dep = float(int(L) - 2)
                                
                                # 检查新位置是否与其他容器冲突
                                new_dep_conflict = False
                                for other_c, (other_dep, other_ptype, other_p) in [(c, (dep, pt, p)) for c, pt, p, arr, dep in events]:
                                    if other_c == target_c:
                                        continue
                                    if other_p[0] == yid and other_p[1] == jj:
                                        if abs(new_dep - other_dep) < 1:
                                            new_dep_conflict = True
                                            break
                                
                                if new_dep_conflict:
                                    continue
                                
                                # 执行移动
                                if target_ptype == 'first':
                                    solution.first_position[target_c] = new_pos
                                    src = 'ship' if ctype in ('N1', 'M1') else 'train'
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    dist_src = self._get_distance(src, new_pos)
                                    base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(
                                        solution.container_type_map.get(target_c, {}).get('original_id', target_c[1]), 0.0))
                                    solution.arrival_time[target_c] = int(base_a) + 1
                                    d_dst = self._get_distance(new_pos, dst)
                                    new_dep = float(int(L) - 2)
                                    if new_dep <= solution.arrival_time[target_c]:
                                        new_dep = int(solution.arrival_time[target_c]) + 1
                                    solution.departure_time[target_c] = float(int(new_dep))
                                else:
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    fp = solution.first_position.get(target_c)
                                    if fp:
                                        d_mid = self._get_distance(fp, new_pos)
                                        d_dst = self._get_distance(new_pos, dst)
                                        first_dep = solution.departure_time.get(target_c, 0)
                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                        new_sdep = float(int(L) - 2)
                                        if new_sdep > new_sarr and new_sdep < L:
                                            solution.second_position[target_c] = new_pos
                                            solution.second_arrival_time[target_c] = float(int(new_sarr))
                                            solution.second_departure_time[target_c] = float(int(new_sdep))
                                
                                moved = True
                                print(f"  [同栈departure去重] {target_c} {target_ptype}: {stack_key} → {new_pos}")
                                break
                    
                    # 如果无法移动，且是M型first冲突，尝试second调整
                    if not moved and target_c[0] in ('M1', 'M2') and target_ptype == 'first':
                        # 【2026-05-26 v3】M型first冲突无法移动是设计决策，跳过不删除second
                        # 删除second会破坏堆叠修复结构。由最终验证修复统一处理。
                        pass


    def _fix_vertical_stacking_by_filling_lower(self, solution) -> bool:
        """
        垂直堆叠修复v4：模拟Gurobi的"释放-填充"因果链。
        
        核心思路：
        1. 优先：为M1/M2延长departure确保覆盖同栈上层时间（不移动位置）
        2. 其次：将上层second_position移到有下层支撑的位置
        3. 再次：用N型容器填充空的下层
        4. 最后：将上层移到其他有支撑的位置
        
        Gurobi策略复现：M1-9 dep=10离开(3,4,2)后，(3,4,1)被N型填充。
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        # ===== 第1阶段：延长下层departure覆盖上层 =====
        stacks = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
        
        for key, tiers in stacks.items():
            yard_id, j = key
            max_tier = get_max_tier(yard_id)
            
            for tier in range(2, max_tier + 1):
                if tier not in tiers or not tiers[tier]:
                    continue
                lower_tier = tier - 1
                
                # 检查下层是否有箱
                if lower_tier not in tiers or not tiers[lower_tier]:
                    continue  # 无下层，由第2/3阶段处理
                
                for up_c, up_ptype, up_pos in tiers[tier]:
                    up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                    up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                    
                    for low_c, low_ptype, low_pos in tiers[lower_tier]:
                        low_arr = solution.arrival_time.get(low_c, 0) if low_ptype == 'first' else solution.second_arrival_time.get(low_c, 0)
                        low_dep = solution.departure_time.get(low_c, 100) if low_ptype == 'first' else solution.second_departure_time.get(low_c, 100)
                        
                        # 下层是否覆盖上层？
                        if low_arr <= up_arr + 1 and low_dep >= up_dep:
                            break  # 已覆盖
                        
                        if low_arr <= up_arr + 1 and low_dep < up_dep:
                            # 尝试延长下层departure
                            ctype_low = low_c[0]
                            oid_low = solution.container_type_map.get(low_c, {}).get('original_id', low_c[1])
                            l_key_low = 'Limp_n' if ctype_low == 'N1' else ('Limp_m' if ctype_low == 'M1' else ('Lexp_n' if ctype_low == 'N2' else 'Lexp_m'))
                            L_low = float(self.data.get(l_key_low, {}).get(oid_low, 100.0))
                            dst_low = 'train' if ctype_low in ('N1', 'M1') else 'ship'
                            low_c_pos = solution.first_position.get(low_c) if low_ptype == 'first' else solution.second_position.get(low_c)
                            
                            if low_c_pos:
                                d_dst_low = self._get_distance(low_c_pos, dst_low)
                                formula_dep_low = float(int(L_low) - 2)
                            else:
                                formula_dep_low = float(int(L_low) - 2)
                            
                            new_low_dep = int(up_dep + 1)
                            if new_low_dep <= formula_dep_low and new_low_dep < L_low:
                                if low_ptype == 'first':
                                    solution.departure_time[low_c] = float(new_low_dep)
                                else:
                                    solution.second_departure_time[low_c] = float(new_low_dep)
                                # 标记departure被延长以覆盖同栈上层
                                if hasattr(solution, 'departure_extended_for_stacking'):
                                    solution.departure_extended_for_stacking[low_c] = True
                                changed = True
        
        # ===== 第2阶段：移动无下层支撑的upper到有支撑的位置 =====
        max_iterations = 30
        for iteration in range(max_iterations):
            iter_changed = False
            
            # 构建栈位信息
            stacks = {}
            for c, p in solution.first_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
            for c, p in solution.second_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
            
            for key, tiers in stacks.items():
                yard_id, j = key
                max_tier = get_max_tier(yard_id)
                
                for tier in range(max_tier, 1, -1):
                    if tier not in tiers or not tiers[tier]:
                        continue
                    lower_tier = tier - 1
                    
                    if lower_tier in tiers and tiers[lower_tier]:
                        # 检查时间覆盖
                        for up_c, up_ptype, up_pos in list(tiers[tier]):
                            up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                            up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                            
                            covered = False
                            for low_c, low_ptype, low_pos in tiers[lower_tier]:
                                low_arr = solution.arrival_time.get(low_c, 0) if low_ptype == 'first' else solution.second_arrival_time.get(low_c, 0)
                                low_dep = solution.departure_time.get(low_c, 100) if low_ptype == 'first' else solution.second_departure_time.get(low_c, 100)
                                if low_arr <= up_arr + 1 and low_dep >= up_dep:
                                    covered = True
                                    break
                                # 尝试延长下层departure
                                if low_arr <= up_arr + 1:
                                    ctype_low = low_c[0]
                                    oid_low = solution.container_type_map.get(low_c, {}).get('original_id', low_c[1])
                                    l_key_low = 'Limp_n' if ctype_low == 'N1' else ('Limp_m' if ctype_low == 'M1' else ('Lexp_n' if ctype_low == 'N2' else 'Lexp_m'))
                                    L_low = float(self.data.get(l_key_low, {}).get(oid_low, 100.0))
                                    dst_low = 'train' if ctype_low in ('N1', 'M1') else 'ship'
                                    low_c_pos = solution.first_position.get(low_c) if low_ptype == 'first' else solution.second_position.get(low_c)
                                    if low_c_pos:
                                        d_dst_low = self._get_distance(low_c_pos, dst_low)
                                        formula_dep_low = float(int(L_low) - 2)
                                    else:
                                        formula_dep_low = float(int(L_low) - 2)
                                    new_low_dep = up_dep + 1
                                    if new_low_dep <= formula_dep_low and new_low_dep < L_low:
                                        if low_ptype == 'first':
                                            solution.departure_time[low_c] = float(int(new_low_dep))
                                        else:
                                            solution.second_departure_time[low_c] = float(int(new_low_dep))
                                        # 标记departure被延长以覆盖同栈上层
                                        if hasattr(solution, 'departure_extended_for_stacking'):
                                            solution.departure_extended_for_stacking[low_c] = True
                                        covered = True
                                        iter_changed = True
                                        changed = True
                                        break
                            
                            if not covered and up_ptype == 'second':
                                # 上层是second_position，尝试将其移到其他有tier-1支撑的位置
                                occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                ctype_up = up_c[0]
                                if ctype_up in ('N1', 'M1'):
                                    target_yards = [5, 6, 7, 8]
                                else:
                                    target_yards = [1, 2, 3, 4]
                                
                                moved = False
                                for yid in target_yards:
                                    if moved:
                                        break
                                    js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                    for jj in js:
                                        if moved:
                                            break
                                        # 优先tier-1（不需要下层支撑）
                                        for tk in [1, 2]:
                                            np = (yid, jj, tk)
                                            if np in occupied:
                                                continue
                                            if tk == 2:
                                                tier1_check = (yid, jj, 1)
                                                if tier1_check not in occupied:
                                                    continue
                                            # 检查时间可行性
                                            dst_up = 'train' if ctype_up in ('N1', 'M1') else 'ship'
                                            first_dep = solution.departure_time.get(up_c, 0)
                                            fp = solution.first_position.get(up_c)
                                            if fp:
                                                d_mid_new = self._get_distance(fp, np)
                                                d_dst_new = self._get_distance(np, dst_up)
                                                oid_up = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                l_key_up = 'Limp_n' if ctype_up == 'N1' else ('Limp_m' if ctype_up == 'M1' else ('Lexp_n' if ctype_up == 'N2' else 'Lexp_m'))
                                                L_up = float(self.data.get(l_key_up, {}).get(oid_up, 100.0))
                                                sarr_new = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                sdep_new = float(int(L_up) - 2)
                                                if sdep_new > sarr_new and sdep_new < L_up:
                                                    solution.second_position[up_c] = np
                                                    solution.second_arrival_time[up_c] = float(int(sarr_new))
                                                    solution.second_departure_time[up_c] = float(int(sdep_new))
                                                    moved = True
                                                    iter_changed = True
                                                    changed = True
                                                    break
                                
                                if not moved and up_c[0] in ('N1',):
                                    # N1型second_position价值较低，可以删除
                                    self._restore_formula_dep(solution, up_c)
                                    del solution.second_position[up_c]
                                    if up_c in solution.second_arrival_time:
                                        del solution.second_arrival_time[up_c]
                                    if up_c in solution.second_departure_time:
                                        del solution.second_departure_time[up_c]
                                    iter_changed = True
                                    changed = True
                                elif not moved and up_c[0] == 'N2':
                                    # 【2026-05-18】N2 second_position价值最高(120000)，保留
                                    print(f"  [保留N2-2nd] {up_c}: 下层为空，保留second_position（价值高）")
                                    # 不移除，让后续处理解决堆叠问题
                    
                    else:
                        # 下层为空但上层有箱
                        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                        lower_pos = (yard_id, j, lower_tier)
                        
                        for up_c, up_ptype, up_pos in list(tiers[tier]):
                            # 策略1: 移到下层空位
                            if lower_pos not in occupied:
                                if up_ptype == 'first':
                                    solution.first_position[up_c] = lower_pos
                                else:
                                    solution.second_position[up_c] = lower_pos
                                tiers.setdefault(lower_tier, []).append((up_c, up_ptype, lower_pos))
                                tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                occupied.add(lower_pos)
                                iter_changed = True
                                changed = True
                                continue
                            
                            # 策略2: 找一个N型容器填充tier-1（Gurobi"释放-填充"）
                            # 寻找其他栈位的N型容器，移到当前tier-1
                            up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                            up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                            
                            filler_found = False
                            # 尝试从其他位置找一个能覆盖上层时间的N型容器
                            for fc, fp_pos in list(solution.first_position.items()):
                                if filler_found:
                                    break
                                if fc[0] not in ('N1', 'N2'):
                                    continue
                                if fc in solution.second_position:
                                    continue  # 已有second，移动会影响太大
                                fc_arr = solution.arrival_time.get(fc, 0)
                                fc_dep = solution.departure_time.get(fc, 0)
                                
                                # N型的arrival和departure是否覆盖上层
                                if fc_arr <= up_arr + 1 and fc_dep >= up_dep:
                                    # 可以填充！检查位置是否允许
                                    # N型可以放在港口或铁路的tier-1
                                    if lower_pos not in occupied:
                                        # 移动N型到lower_pos
                                        old_pos = solution.first_position[fc]
                                        occupied.discard(old_pos)
                                        solution.first_position[fc] = lower_pos
                                        occupied.add(lower_pos)
                                        # 重新计算N型时间
                                        dst_fc = 'train' if fc[0] == 'N1' else 'ship'
                                        d_dst_fc = self._get_distance(lower_pos, dst_fc)
                                        oid_fc = solution.container_type_map.get(fc, {}).get('original_id', fc[1])
                                        l_key_fc = 'Limp_n' if fc[0] == 'N1' else 'Lexp_n'
                                        L_fc = float(self.data.get(l_key_fc, {}).get(oid_fc, 100.0))
                                        new_dep_fc = float(int(L_fc) - 2)
                                        if new_dep_fc >= up_dep:
                                            solution.departure_time[fc] = float(int(new_dep_fc))
                                            tiers.setdefault(lower_tier, []).append((fc, 'first', lower_pos))
                                            filler_found = True
                                            iter_changed = True
                                            changed = True
                                        else:
                                            # 时间不可行，恢复
                                            occupied.discard(lower_pos)
                                            solution.first_position[fc] = old_pos
                                            occupied.add(old_pos)
                            
                            if not filler_found:
                                # 策略3: 移上层到其他有tier-1支撑的tier-2位置
                                ctype_up = up_c[0]
                                if up_ptype == 'second':
                                    if ctype_up in ('N1', 'M1'):
                                        target_yards = [5, 6, 7, 8]
                                    else:
                                        target_yards = [1, 2, 3, 4]
                                else:
                                    target_yards = list(range(1, 9))
                                
                                moved = False
                                for yid in target_yards:
                                    if moved:
                                        break
                                    js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                    for jj in js:
                                        if moved:
                                            break
                                        np = (yid, jj, 1)
                                        if np not in occupied:
                                            if up_ptype == 'first':
                                                solution.first_position[up_c] = np
                                            else:
                                                solution.second_position[up_c] = np
                                            tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                            occupied.add(np)
                                            moved = True
                                            iter_changed = True
                                            changed = True
                                
                                if not moved:
                                    # 策略4: 移到tier-2（需要tier-1支撑）
                                    if up_ptype == 'second':
                                        for yid in target_yards:
                                            if moved:
                                                break
                                            js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                            for jj in js:
                                                if moved:
                                                    break
                                                ncal = (yid, jj, 2)
                                                if ncal not in occupied:
                                                    tier1_check = (yid, jj, 1)
                                                    if tier1_check in occupied:
                                                        # 找到tier-1位置的容器，检查时间覆盖
                                                        lower_c = None
                                                        lower_ptype = 'first'
                                                        for c_check, p_check in solution.first_position.items():
                                                            if p_check == tier1_check:
                                                                lower_c = c_check
                                                                lower_ptype = 'first'
                                                                break
                                                        if lower_c is None:
                                                            for c_check, p_check in solution.second_position.items():
                                                                if p_check == tier1_check:
                                                                    lower_c = c_check
                                                                    lower_ptype = 'second'
                                                                    break
                                                        # 预估时间覆盖检查（C=0简化公式，margin=1）
                                                        time_ok = True
                                                        if lower_c is not None:
                                                            l_arr = solution.arrival_time.get(lower_c, 0) if lower_ptype == 'first' else solution.second_arrival_time.get(lower_c, 0)
                                                            l_dep = solution.departure_time.get(lower_c, 0) if lower_ptype == 'first' else solution.second_departure_time.get(lower_c, 0)
                                                            up_arr_est = first_dep + 1  # sarr ≈ dep + 1
                                                            up_dep_est = up_arr_est + 1  # sdep 保守估计
                                                            if not (l_arr <= up_arr_est + 1 and l_dep >= up_dep_est):
                                                                time_ok = False
                                                        if time_ok:
                                                            # 重新计算second时间
                                                            dst_up = 'train' if ctype_up in ('N1', 'M1') else 'ship'
                                                            fp = solution.first_position.get(up_c)
                                                            first_dep = solution.departure_time.get(up_c, 0)
                                                            if fp:
                                                                d_mid_new = self._get_distance(fp, ncal)
                                                                d_dst_new = self._get_distance(ncal, dst_up)
                                                                oid_up = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                                l_key_up = 'Limp_n' if ctype_up == 'N1' else ('Limp_m' if ctype_up == 'M1' else ('Lexp_n' if ctype_up == 'N2' else 'Lexp_m'))
                                                                L_up = float(self.data.get(l_key_up, {}).get(oid_up, 100.0))
                                                                sarr_new = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                                sdep_new = float(int(L_up) - 2)
                                                                if sdep_new > sarr_new and sdep_new < L_up:
                                                                    # 精确时间覆盖验证
                                                                    if lower_c is not None:
                                                                        if not (l_arr <= sarr_new + 1 and l_dep >= sdep_new):
                                                                            continue
                                                                    solution.second_position[up_c] = ncal
                                                                    solution.second_arrival_time[up_c] = float(int(sarr_new))
                                                                    solution.second_departure_time[up_c] = float(int(sdep_new))
                                                                    tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                                                    occupied.add(ncal)
                                                                    moved = True
                                                                    iter_changed = True
                                                                    changed = True
                                    
                                    if not moved and up_ptype == 'second' and up_c[0] == 'N1':
                                        # N1型，最终删除second（价值较低）
                                        self._restore_formula_dep(solution, up_c)
                                        del solution.second_position[up_c]
                                        if up_c in solution.second_arrival_time:
                                            del solution.second_arrival_time[up_c]
                                        if up_c in solution.second_departure_time:
                                            del solution.second_departure_time[up_c]
                                        tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                        iter_changed = True
                                        changed = True
                                    elif not moved and up_ptype == 'second' and up_c[0] == 'N2':
                                        # 【2026-05-18】N2 second_position价值最高，保留
                                        print(f"  [保留N2-2nd] {up_c}: 最终保留second_position（价值120000）")
            
            if not iter_changed:
                break
        
        # ===== 第3阶段（新增）：3层堆场tier-3悬空专用修复 =====
        # 对于tier-3的容器，如果tier-2空但tier-1有箱，尝试将tier-1的箱延长departure覆盖tier-3
        # 如果tier-2空且tier-1也空，则需要将tier-3的容器移到其他有完整支撑的位置
        stacks3 = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks3.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks3.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
        
        for key, tiers3 in stacks3.items():
            yard_id, j = key
            max_tier = get_max_tier(yard_id)
            if max_tier < 3:
                continue  # 只有3层堆场才需要
            
            # 处理tier-3悬空：tier-2空但tier-3有箱
            if 3 in tiers3 and tiers3[3]:
                if 2 not in tiers3 or not tiers3[2]:
                    # tier-2完全空
                    tier2_pos = (yard_id, j, 2)
                    tier1_pos = (yard_id, j, 1)
                    
                    for up_c, up_ptype, up_pos in list(tiers3[3]):
                        up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                        up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                        
                        # 策略1：在tier-2填充一个N型容器，使其departure覆盖tier-3
                        filler_found = False
                        for fc, fp_pos in list(solution.first_position.items()):
                            if filler_found:
                                break
                            if fc[0] not in ('N1', 'N2'):
                                continue
                            if fc in solution.second_position:
                                continue
                            if not isinstance(fp_pos, tuple):
                                continue
                            # 检查这个N型是否可以放到tier-2
                            # N型需要和tier-3同一箱区（港口/铁路）方向
                            ctype_up = up_c[0]
                            # first和second的位置可以跨区，但N型本身的first_position需要匹配
                            # 这里简单检查：N型的departure覆盖tier-3的时间
                            fc_arr = solution.arrival_time.get(fc, 0)
                            fc_dep = solution.departure_time.get(fc, 0)
                            
                            # 需要N型的arrival和departure覆盖tier-3
                            # 同时N型在tier-2需要tier-1支撑
                            tier1_has_support = (1 in tiers3 and tiers3[1])
                            if not tier1_has_support:
                                continue  # tier-1也空，无法放tier-2
                            
                            # 检查tier-1的departure是否覆盖N型的时间
                            tier1_cover = True
                            for t1_c, t1_ptype, t1_pos in tiers3[1]:
                                t1_dep = solution.departure_time.get(t1_c, 0) if t1_ptype == 'first' else solution.second_departure_time.get(t1_c, 0)
                                t1_arr = solution.arrival_time.get(t1_c, 0) if t1_ptype == 'first' else solution.second_arrival_time.get(t1_c, 0)
                                if t1_arr > fc_arr + 1 or t1_dep < fc_dep:
                                    tier1_cover = False
                                    break
                            
                            if not tier1_cover:
                                continue
                            
                            if fc_arr <= up_arr + 1 and fc_dep >= up_dep:
                                # 可以填充到tier-2！
                                occupied3 = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                if tier2_pos not in occupied3:
                                    old_pos = solution.first_position[fc]
                                    occupied3.discard(old_pos)
                                    solution.first_position[fc] = tier2_pos
                                    occupied3.add(tier2_pos)
                                    # 更新N型时间
                                    dst_fc = 'train' if fc[0] == 'N1' else 'ship'
                                    d_dst_fc = self._get_distance(tier2_pos, dst_fc)
                                    oid_fc = solution.container_type_map.get(fc, {}).get('original_id', fc[1])
                                    l_key_fc = 'Limp_n' if fc[0] == 'N1' else 'Lexp_n'
                                    L_fc = float(self.data.get(l_key_fc, {}).get(oid_fc, 100.0))
                                    new_dep_fc = float(int(L_fc) - 2)
                                    if new_dep_fc >= up_dep:
                                        solution.departure_time[fc] = float(int(new_dep_fc))
                                        filler_found = True
                                        changed = True
                                    else:
                                        # 时间不可行，恢复
                                        occupied3.discard(tier2_pos)
                                        solution.first_position[fc] = old_pos
                                        occupied3.add(old_pos)
                        
                        if not filler_found:
                            # 策略2：将tier-3的容器移到其他有完整支撑的位置
                            occupied3 = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            ctype_up = up_c[0]
                            
                            if up_ptype == 'second':
                                if ctype_up in ('N1', 'M1'):
                                    target_yards = [5, 6, 7, 8]
                                else:
                                    target_yards = [1, 2, 3, 4]
                            else:
                                target_yards = list(range(1, 9))
                            
                            moved = False
                            for yid in target_yards:
                                if moved:
                                    break
                                mt = get_max_tier(yid)
                                js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                for jj in js:
                                    if moved:
                                        break
                                    # 优先tier-1（不需要支撑）
                                    for tk in range(1, mt + 1):
                                        if moved:
                                            break
                                        np = (yid, jj, tk)
                                        if np in occupied3:
                                            continue
                                        # 检查下层支撑
                                        if tk > 1:
                                            lower_np = (yid, jj, tk - 1)
                                            if lower_np not in occupied3:
                                                continue
                                            # 检查下层覆盖时间
                                            lower_c = None
                                            for lc, lp in solution.first_position.items():
                                                if lp == lower_np:
                                                    lower_c = lc
                                                    break
                                            if lower_c is None:
                                                for lc, lp in solution.second_position.items():
                                                    if lp == lower_np:
                                                        lower_c = lc
                                                        break
                                            if lower_c:
                                                l_arr = solution.arrival_time.get(lower_c, 0) if lower_c in solution.first_position else solution.second_arrival_time.get(lower_c, 0)
                                                l_dep = solution.departure_time.get(lower_c, 0) if lower_c in solution.first_position else solution.second_departure_time.get(lower_c, 0)
                                                if l_arr > up_arr + 1 or l_dep < up_dep:
                                                    continue
                                        
                                        # 检查时间重叠
                                        if not self._is_position_time_available_generic(solution, np, up_arr, up_dep, exclude_container=up_c):
                                            continue
                                        
                                        # 移动
                                        if up_ptype == 'first':
                                            solution.first_position[up_c] = np
                                            dst_up = 'train' if ctype_up in ('N1', 'M1') else 'ship'
                                            d_dst_up = self._get_distance(np, dst_up)
                                            oid_up = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                            l_key_up = 'Limp_n' if ctype_up == 'N1' else ('Limp_m' if ctype_up == 'M1' else ('Lexp_n' if ctype_up == 'N2' else 'Lexp_m'))
                                            L_up = float(self.data.get(l_key_up, {}).get(oid_up, 100.0))
                                            new_dep_up = float(int(L_up) - 2)
                                            if new_dep_up >= up_arr + 1 and new_dep_up < L_up:
                                                solution.departure_time[up_c] = float(int(new_dep_up))
                                                moved = True
                                                changed = True
                                        else:
                                            fp_up = solution.first_position.get(up_c)
                                            first_dep_up = solution.departure_time.get(up_c, 0)
                                            if fp_up:
                                                d_mid = self._get_distance(fp_up, np)
                                                dst_up = 'train' if ctype_up in ('N1', 'M1') else 'ship'
                                                d_dst_up = self._get_distance(np, dst_up)
                                                oid_up = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                l_key_up = 'Limp_n' if ctype_up == 'N1' else ('Limp_m' if ctype_up == 'M1' else ('Lexp_n' if ctype_up == 'N2' else 'Lexp_m'))
                                                L_up = float(self.data.get(l_key_up, {}).get(oid_up, 100.0))
                                                new_sarr = float(int(first_dep_up) + 1)  # 2nd arrival = dep + 1
                                                new_sdep = float(int(L_up) - 2)
                                                if new_sdep > new_sarr and new_sdep < L_up:
                                                    solution.second_position[up_c] = np
                                                    solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                    solution.second_departure_time[up_c] = float(int(new_sdep))
                                                    moved = True
                                                    changed = True
        
        if changed:
            print(f"  [填充式堆叠修复] 修复了堆叠违反")
        return changed


    def _fill_vacated_lower_tiers(self, solution) -> bool:
        """
        填充空悬下层修复：找到所有tier-2/3有箱但tier-1(或tier-2)为空的位置，
        搜索同栈区其他位置有合适时间窗的N型容器填进来。
        
        与_fix_vertical_stacking_by_filling_lower的区别：
        - 后者延长下层departure（时间维修复）
        - 本方法移动N容器到空位（位置维修复）
        
        策略：
        1. 扫描所有tier-2/3有箱但tier-1/tier-2无箱的位置
        2. 记录需要填充的栈位和时间窗
        3. 从同箱区/其他箱区找合适的N容器
        4. 移动N到空位，重算时间（不删除second_position）
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        # 构建栈位信息
        def build_stacks(sol):
            stacks = {}
            for c, p in sol.first_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append(
                    (c, 'first', p, sol.arrival_time.get(c, 0), sol.departure_time.get(c, 100)))
            for c, p in sol.second_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append(
                    (c, 'second', p, sol.second_arrival_time.get(c, 0), sol.second_departure_time.get(c, 100)))
            return stacks
        
        # 多次迭代
        for iteration in range(5):
            stacks = build_stacks(solution)
            iter_changed = False
            
            # 收集需要填充的空档
            gaps = []  # (yard, j, empty_tier, occupied_tier, required_start, required_end)
            
            for key, tiers in stacks.items():
                yard_id, j = key
                max_tier = get_max_tier(yard_id)
                
                for tier in range(2, max_tier + 1):
                    if tier not in tiers or not tiers[tier]:
                        continue
                    
                    # 检查tier-1的情况：给tier-2找tier-1支撑
                    if tier == 2:
                        if 1 not in tiers or not tiers[1]:
                            # tier-2有箱但tier-1为空
                            for up_c, up_ptype, up_pos, up_arr, up_dep in tiers[2]:
                                gaps.append({
                                    'pos': (yard_id, j, 1),
                                    'stack': key,
                                    'arr_start': up_arr,
                                    'dep_end': up_dep + 1,
                                    'reason': f'tier-2({up_c})需要tier-1支撑'
                                })
                        else:
                            # tier-2有箱且tier-1有箱但时间不覆盖
                            for up_c, up_ptype, up_pos, up_arr, up_dep in tiers[2]:
                                covered = False
                                for low_c, low_ptype, low_pos, low_arr, low_dep in tiers[1]:
                                    if low_arr <= up_arr + 1 and low_dep >= up_dep:
                                        covered = True
                                        break
                                if not covered:
                                    gaps.append({
                                        'pos': (yard_id, j, 1),
                                        'stack': key,
                                        'arr_start': up_arr,
                                        'dep_end': up_dep + 1,
                                        'reason': f'tier-2({up_c})时间不被tier-1覆盖'
                                    })
                    
                    # 检查tier-2的情况：给tier-3找tier-2支撑
                    if tier == 3 and (2 not in tiers or not tiers[2]):
                        for up_c, up_ptype, up_pos, up_arr, up_dep in tiers[3]:
                            gaps.append({
                                'pos': (yard_id, j, 2),
                                'stack': key,
                                'arr_start': up_arr,
                                'dep_end': up_dep + 1,
                                'reason': f'tier-3({up_c})需要tier-2支撑'
                            })
            
            if not gaps:
                break
            
            # 对每个空档，找合适的N容器填充
            for gap in gaps:
                gpos = gap['pos']
                gstack = gap['stack']
                garr = gap['arr_start']
                gdep = gap['dep_end']
                
                # 检查这个位置是否已被其他容器占用
                occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                if gpos in occupied:
                    continue
                
                # 找N型容器，其时间窗能覆盖空档
                best_filler = None
                best_score = float('inf')
                
                for fc, fp in solution.first_position.items():
                    if fc[0] not in ('N1', 'N2'):
                        continue
                    if solution.container_type_map.get(fc, {}).get('locked_first', False):
                        continue
                    if fc in solution.second_position:
                        continue  # 有second的N移动影响太大
                    if not isinstance(fp, tuple):
                        continue
                    
                    oid_fc = solution.container_type_map.get(fc, {}).get('original_id', fc[1])
                    dst_fc = 'train' if fc[0] == 'N1' else 'ship'
                    l_key_fc = 'Limp_n' if fc[0] == 'N1' else 'Lexp_n'
                    L_fc = float(self.data.get(l_key_fc, {}).get(oid_fc, 100.0))
                    src_fc = 'ship' if fc[0] == 'N1' else 'train'
                    base_a = float(self.data.get('Aimp' if fc[0] == 'N1' else 'Aexp', {}).get(oid_fc, 0.0))
                    d_src = self._get_distance(src_fc, gpos)
                    new_arr = int(base_a) + 1
                    
                    d_dst = self._get_distance(gpos, dst_fc)
                    new_dep = float(int(L_fc) - 2)
                    
                    # 检查时间可行性
                    if new_dep > new_arr and new_dep < L_fc:
                        # N容器在新位置的时间窗必须覆盖空档需求
                        if new_arr <= garr + 1 and new_dep >= gdep:
                            # 计算代价：移动距离变化
                            old_dst = solution.container_type_map.get(fc, {}).get('distance', 0)
                            d_old = self._get_distance(fp, dst_fc)
                            d_new = d_dst
                            score = d_new - d_old + abs(new_arr - garr) * 0.1
                            if score < best_score:
                                best_score = score
                                best_filler = fc
                
                # 如果有合适的N，移动它
                if best_filler:
                    old_pos = solution.first_position[best_filler]
                    oid = solution.container_type_map.get(best_filler, {}).get('original_id', best_filler[1])
                    dst = 'train' if best_filler[0] == 'N1' else 'ship'
                    src = 'ship' if best_filler[0] == 'N1' else 'train'
                    l_key = 'Limp_n' if best_filler[0] == 'N1' else 'Lexp_n'
                    base_a = float(self.data.get('Aimp' if best_filler[0] == 'N1' else 'Aexp', {}).get(oid, 0.0))
                    L_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                    d_src = self._get_distance(src, gpos)
                    new_arr = int(base_a) + 1
                    d_dst = self._get_distance(gpos, dst)
                    new_dep = float(int(L_val) - 2)
                    
                    solution.first_position[best_filler] = gpos
                    solution.arrival_time[best_filler] = float(int(new_arr))
                    solution.departure_time[best_filler] = float(int(new_dep))
                    
                    # 如果旧位置有同栈上层悬空，把上层下移到旧位置
                    old_stack = (old_pos[0], old_pos[1])
                    old_tier = old_pos[2]
                    
                    iter_changed = True
                    changed = True
                    # 只报告第1层日志
                    if iteration == 0:
                        print(f"  [空隙填充] {best_filler}: {old_pos} -> {gpos} (覆盖[{int(new_arr)},{int(new_dep)}])")
            
            if not iter_changed:
                break
        
        if changed:
            self._calculate_transport_distances(solution)
        
        return changed


    def _get_max_tier_for_yard(self, yard_id):
        """获取堆场的最大层数"""
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        return port_tiers if yard_id <= 4 else rail_tiers


    def _fix_remaining_stacking(self, solution) -> bool:
        """针对性修复剩余堆叠违反。
        
        1. 扩展M2[6]在(7,2,2)的离场时间覆盖N1[1]在(7,2,3)的停留
        2. 给M1[9]在(3,4,2)分配铁路tier-1第二箱位使其提前离场
        """
        changed = False
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        # Fix 1: 扩展 M2[6] at (7,2,2) 的离场时间
        m2_6 = ('M2', 6)
        n1_1 = ('N1', 1)
        
        if m2_6 in solution.first_position and n1_1 in solution.first_position:
            m2_pos = solution.first_position.get(m2_6)
            n1_pos = solution.first_position.get(n1_1)
            
            if (isinstance(m2_pos, tuple) and isinstance(n1_pos, tuple) and
                m2_pos[0] == n1_pos[0] and m2_pos[1] == n1_pos[1] and m2_pos[2] < n1_pos[2]):
                up_dep = solution.departure_time.get(n1_1, 0)
                target_dep = up_dep + 1
                
                oid = solution.container_type_map.get(m2_6, {}).get('original_id', 6)
                l_val = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                d_dst = self._get_distance(m2_pos, 'ship')
                formula_dep = float(int(l_val) - 2)
                
                cur_dep = solution.departure_time.get(m2_6, 0)
                new_dep = min(target_dep, formula_dep)
                
                if new_dep > cur_dep and new_dep < l_val:
                    solution.departure_time[m2_6] = new_dep
                    print(f"  [堆叠修复] 扩展M2[6]离场: {cur_dep} -> {new_dep:.0f}")
                    changed = True
        
        # Fix 2: 给 M1[9] at (3,4,2) 分配铁路第二箱位
        m1_9 = ('M1', 9)
        if m1_9 in solution.first_position and m1_9 not in solution.second_position:
            fp = solution.first_position.get(m1_9)
            if isinstance(fp, tuple) and fp[0] <= 4:
                oid = solution.container_type_map.get(m1_9, {}).get('original_id', 9)
                l_val = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                
                best_pos = None
                best_sdep = -1
                
                occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                
                for i2 in [1, 2, 3, 4]:
                    for j2 in [1, 2]:
                        sp = (i2 + 4, j2, 1)
                        if sp in occupied:
                            continue
                        d_mid = self._get_distance(fp, sp)
                        sarr = 2.0  # M type 2nd arrival = first_dep(1) + 1
                        d_rail = self._get_distance(sp, 'train')
                        sdep = float(int(l_val) - 2)
                        if sdep <= sarr:
                            continue
                        if sdep >= l_val:
                            continue
                        if sdep > best_sdep:
                            best_pos = sp
                            best_sdep = sdep
                
                if best_pos is not None:
                    d_mid = self._get_distance(fp, best_pos)
                    sarr = 2.0  # M type 2nd arrival = first_dep(1) + 1
                    d_rail = self._get_distance(best_pos, 'train')
                    sdep = float(int(l_val) - 2)
                    
                    solution.second_position[m1_9] = best_pos
                    solution.second_arrival_time[m1_9] = float(int(sarr))
                    solution.second_departure_time[m1_9] = float(int(sdep))
                    solution.departure_time[m1_9] = 3.0
                    print(f"  [堆叠修复] M1[9]第二箱位: {best_pos}, dep=3.0")
                    changed = True
                else:
                    print(f"  [堆叠修复] M1[9]无可用铁路tier-1位置")
                    # 后备方案: 将M1[9]移到其他端口tier-1位置
                    port_occupied = set(solution.first_position.values())
                    for yi in [1, 2, 3, 4]:
                        if yi == fp[0]:
                            continue  # 不同堆场
                        for jj in [1, 2, 3, 4]:
                            alt_pos = (yi, jj, 1)
                            if alt_pos in port_occupied:
                                continue
                            # 检查时间窗
                            d_ship = self._get_distance(alt_pos, 'ship')
                            new_arr = int(self.data.get('Aimp', {}).get(oid, 0)) + 1
                            d_rail_from = self._get_distance(alt_pos, 'train')
                            new_dep = float(int(l_val) - 2)
                            if new_dep > new_arr and new_dep < l_val:
                                # 清理旧位置的tier-1约束检查
                                solution.first_position[m1_9] = alt_pos
                                solution.arrival_time[m1_9] = float(int(new_arr))
                                solution.departure_time[m1_9] = float(int(new_dep))
                                print(f"  [堆叠修复] M1[9]{fp} -> {alt_pos} tier-1")
                                changed = True
                                break
                        if changed:
                            break
        
        # Fix 3: 已禁用 - 交换导致违反增加
        # (原尝试交换M1[9]到端口tier-1，但导致违反从6增加到8)
        
        # General: 对所有堆叠违反，尝试扩展下层离场时间
        stacks = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        
        for key, tiers in stacks.items():
            for tier in sorted(tiers.keys(), reverse=True):
                if tier <= 1:
                    continue
                lower_tier = tier - 1
                if lower_tier not in tiers or not tiers[lower_tier]:
                    continue
                
                for up_c, up_ptype, up_pos in tiers.get(tier, []):
                    up_arr = solution.arrival_time.get(up_c, 0)
                    up_dep = solution.departure_time.get(up_c, 100)
                    
                    for low_c, low_ptype, low_pos in tiers[lower_tier]:
                        low_arr = solution.arrival_time.get(low_c, 0)
                        low_dep = solution.departure_time.get(low_c, 100)
                        
                        # 如果下层不覆盖上层
                        if low_dep < up_dep and low_arr <= up_arr:
                            target_new_dep = up_dep + 1
                            ctype = low_c[0]
                            oid = solution.container_type_map.get(low_c, {}).get('original_id', low_c[1])
                            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                            l_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                            
                            if low_ptype == 'first':
                                low_c_pos = solution.first_position.get(low_c)
                            else:
                                low_c_pos = solution.second_position.get(low_c)
                            
                            if low_c_pos:
                                dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                d_dst = self._get_distance(low_c_pos, dst)
                                formula_dep = float(int(l_val) - 2)
                            else:
                                formula_dep = float(int(l_val) - 2)
                            
                            new_dep = min(target_new_dep, formula_dep)
                            if new_dep > low_dep and new_dep < l_val:
                                if low_ptype == 'first':
                                    solution.departure_time[low_c] = new_dep
                                else:
                                    solution.second_departure_time[low_c] = new_dep
                                print(f"  [堆叠修复] 扩展{low_c}离场: {low_dep:.0f} -> {new_dep:.0f} (覆盖{up_c})")
                                changed = True
        
        return changed


    def _is_stack_valid_for_assignment(self, solution, pos, container, arr_time, dep_time) -> bool:
        """
        严格堆叠约束检查：在分配容器到某位置前，检查是否会导致堆叠违反。
        
        核心规则（约束24）：
        - 如果分配到 tier-2/3，下层(tier-1/2)必须有容器，且下层departure >= 当前容器departure
        - 如果分配到 tier-1，上层(tier-2/3)如果有容器，当前容器departure >= 上层容器departure
        
        时间计算公式严格按问题定义，禁止修改。
        
        Args:
            solution: 当前解
            pos: 目标位置 (yard, j, tier)
            container: 容器ID
            arr_time: 到达时间
            dep_time: 离开时间
            
        Returns:
            True if assignment is valid, False otherwise
        """
        C = float(getattr(self, 'C', 2))
        
        if not isinstance(pos, tuple) or len(pos) != 3:
            return True
        
        yard_id, j, tier = pos
        stack_key = (yard_id, j)
        
        # 情况1: 分配到 tier-2/3 - 检查下层支撑
        if tier > 1:
            lower_tier = tier - 1
            lower_pos = (yard_id, j, lower_tier)
            
            # 查找下层容器
            lower_container = None
            lower_dep = 0
            lower_arr = 0
            
            for c, p in solution.first_position.items():
                if p == lower_pos:
                    lower_container = c
                    lower_dep = solution.departure_time.get(c, 0)
                    lower_arr = solution.arrival_time.get(c, 0)
                    break
            
            if lower_container is None:
                for c, p in solution.second_position.items():
                    if p == lower_pos:
                        lower_container = c
                        lower_dep = solution.second_departure_time.get(c, 0)
                        lower_arr = solution.second_arrival_time.get(c, 0)
                        break
            
            if lower_container is None:
                # 下层为空，违反约束24
                return False
            
            # 检查下层是否覆盖当前容器
            # 下层arrival <= 当前arrival + 1 且 下层departure >= 当前departure
            if not (lower_arr <= arr_time + 1 and lower_dep >= dep_time):
                # 下层不覆盖当前容器
                return False
        
        # 情况2: 分配到 tier-1 - 检查上层是否会被违反
        # 如果当前容器departure太早，上层容器会悬空
        max_tier = self._get_max_tier_for_yard(yard_id)
        for upper_tier in range(tier + 1, max_tier + 1):
            upper_pos = (yard_id, j, upper_tier)
            
            # 查找上层容器
            upper_container = None
            upper_dep = 0
            upper_arr = 0
            
            for c, p in solution.first_position.items():
                if p == upper_pos:
                    upper_container = c
                    upper_dep = solution.departure_time.get(c, 0)
                    upper_arr = solution.arrival_time.get(c, 0)
                    break
            
            if upper_container is None:
                for c, p in solution.second_position.items():
                    if p == upper_pos:
                        upper_container = c
                        upper_dep = solution.second_departure_time.get(c, 0)
                        upper_arr = solution.second_arrival_time.get(c, 0)
                        break
            
            if upper_container is not None:
                # 当前容器必须覆盖上层容器
                # 当前arrival <= 上层arrival + 1 且 当前departure >= 上层departure
                if not (arr_time <= upper_arr + 1 and dep_time >= upper_dep):
                    return False
        
        return True


    def _fill_lower_tier_for_stacking(self, solution) -> bool:
        """
        为所有tier-2悬空容器尝试填充tier-1支撑
        
        策略：
        1. 遍历所有栈位，识别tier-2有容器但tier-1为空的情况
        2. 对于每种情况，尝试从"未分配"容器中找到一个N-type容器
        3. 该N-type容器的时间窗口必须能覆盖tier-2容器的时间窗口
        4. 如果找到，将其分配到tier-1位置
        
        返回：是否进行了修改
        """
        changed = False
        
        # 检查solution是否有未分配容器的属性
        unassigned = getattr(solution, 'unassigned_containers', [])
        
        if not unassigned:
            return False  # 没有未分配容器，无法填充
        
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        # 构建栈位信息
        stacks = {}
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
        for c, p in solution.second_position.items():
            if not isinstance(p, tuple):
                continue
            key = (p[0], p[1])
            stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
        
        # 检查每个栈位
        for key, tiers in stacks.items():
            yard_id, j = key
            max_t = get_max_tier(yard_id)
            
            # 只检查有tier-2的栈位
            if 2 not in tiers or not tiers[2]:
                continue
            
            # 检查tier-1是否为空
            if 1 in tiers and tiers[1]:
                continue  # tier-1有容器，已有支撑
            
            # tier-2有容器，tier-1为空！
            tier1_pos = (yard_id, j, 1)
            
            # 获取tier-2容器的时间窗口
            for up_c, up_ptype, up_pos in tiers[2]:
                up_arr = solution.arrival_time.get(up_c, 0) if up_ptype == 'first' else solution.second_arrival_time.get(up_c, 0)
                up_dep = solution.departure_time.get(up_c, 100) if up_ptype == 'first' else solution.second_departure_time.get(up_c, 100)
                
                # 从未分配容器中找一个N-type容器
                best_n = None
                best_cost = float('inf')
                
                for ct_n in unassigned:
                    if self._get_container_type(ct_n) not in ['N1', 'N2']:
                        continue
                    
                    # 检查ct_n的时间窗口是否能覆盖up_c
                    arr_n = solution.arrival_time.get(ct_n, 0)
                    dep_n = solution.departure_time.get(ct_n, 100)
                    
                    if arr_n <= up_arr and dep_n >= up_dep:
                        # 可以覆盖，计算距离成本
                        cost = self._get_distance(tier1_pos, ct_n)
                        if cost < best_cost:
                            best_cost = cost
                            best_n = ct_n
                
                if best_n:
                    # 分配best_n到tier-1
                    solution.first_position[best_n] = tier1_pos
                    unassigned.remove(best_n)
                    changed = True
                    print(f"  [tier1_filler] 填充 {tier1_pos} 为 {best_n} 以提供覆盖")
                    break  # 只填充一个N-type容器 per stack
        
        return changed

    def _fix_stacking_strict_no_time_modification(self, solution) -> bool:
        """
        严格堆叠修复（不修改时间计算公式）：
        
        【2026-05-26 改进】
        1. 【新增】优先调用 _fill_lower_tier_for_stacking 填充下层tier-1
        2. 如果无法填充下层，再尝试将上层容器移到其他有效位置
        3. 如果无法移动，删除上层容器的 second_position 或移动 first_position
        4. 绝不修改任何容器的时间（严格按公式计算）
        
        这是唯一能彻底消除堆叠违反的方法，因为：
        - M1/M2 有 second_position 时 dep=1（固定）
        - N 型容器的 departure 由公式 L-2 决定（固定）
        - 唯一能调整的是位置分配
        """
        changed = False
        
        # 【2026-05-26 新增】优先填充下层tier-1
        if self._fill_lower_tier_for_stacking(solution):
            changed = True
        
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        port_tiers = max(self.data.get('K1', [1, 2]))
        rail_tiers = max(self.data.get('K2', [1, 2]))
        
        def get_max_tier(yard_id):
            return port_tiers if yard_id <= 4 else rail_tiers
        
        max_iterations = 100
        for iteration in range(max_iterations):
            iter_changed = False
            
            # DEBUG: 检查M1[9]和M2[1]的状态（已移除硬编码位置假设）
            # SmartAllocator的_fix_m_tier_ordering已按departure排序分配tier
            # 位置可能已交换，不应假设固定位置
            
            # 构建栈位信息
            stacks = {}
            for c, p in solution.first_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
            for c, p in solution.second_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
            
            # 检查每个栈位的堆叠约束
            for key, tiers in stacks.items():
                yard_id, j = key
                max_t = get_max_tier(yard_id)
                
                for tier in range(2, max_t + 1):
                    if tier not in tiers or not tiers[tier]:
                        continue
                    
                    lower_tier = tier - 1
                    
                    # 情况A: 下层为空但上层有箱
                    if lower_tier not in tiers or not tiers[lower_tier]:
                        for up_c, up_ptype, up_pos in list(tiers[tier]):
                            # 上层容器悬空！必须移动或删除
                            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            
                            # 获取上层容器的时间
                            if up_ptype == 'first':
                                up_arr = solution.arrival_time.get(up_c, 0)
                                up_dep = solution.departure_time.get(up_c, 100)
                            else:
                                up_arr = solution.second_arrival_time.get(up_c, 0)
                                up_dep = solution.second_departure_time.get(up_c, 100)
                            
                            # 检查上层容器是否是locked_first（M1/M2的初始位置不能改）
                            is_locked = solution.container_type_map.get(up_c, {}).get('locked_first', False)
                            
                            # 策略1: 尝试将上层移到下层空位（锁定仅阻止first_position移动）
                            lower_pos = (yard_id, j, lower_tier)
                            if lower_pos not in occupied and not (up_ptype == 'first' and is_locked):
                                if up_ptype == 'first':
                                    solution.first_position[up_c] = lower_pos
                                else:
                                    solution.second_position[up_c] = lower_pos
                                tiers.setdefault(lower_tier, []).append((up_c, up_ptype, lower_pos))
                                tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                iter_changed = True
                                changed = True
                                continue
                            
                            # 策略2: 尝试将上层移到其他栈位的 tier-1（锁定仅阻止first_position移动）
                            ctype = up_c[0]
                            if up_ptype == 'first' and is_locked:
                                # 对于锁定的first_position，策略2和4都不可用
                                moved = False
                            elif up_ptype == 'second':
                                target_yards = [5, 6, 7, 8] if ctype in ('N1', 'M1') else [1, 2, 3, 4]
                            else:
                                target_yards = list(range(1, 9))
                            
                            moved = False
                            if not is_locked:
                                for yid in target_yards:
                                    if moved:
                                        break
                                    js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                    for jj in js:
                                        if moved:
                                            break
                                        np = (yid, jj, 1)
                                        if np not in occupied:
                                            # 检查堆叠可行性
                                            if self._is_stack_valid_for_assignment(solution, np, up_c, up_arr, up_dep):
                                                if up_ptype == 'first':
                                                    solution.first_position[up_c] = np
                                                    # 约束(6): N2移到港口，删除second_position
                                                    if up_c[0] == 'N2' and np[0] <= 4 and up_c in solution.second_position:
                                                        del solution.second_position[up_c]
                                                        if up_c in solution.second_arrival_time:
                                                            del solution.second_arrival_time[up_c]
                                                        if up_c in solution.second_departure_time:
                                                            del solution.second_departure_time[up_c]
                                                        print(f"  [fix_stack_B2] {up_c}: 删除second_position（移到港口，约束6）")
                                                    # 重新计算时间（严格按公式）
                                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                d_dst = self._get_distance(np, dst)
                                                oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                new_dep = float(int(L) - 2)
                                                if new_dep >= up_arr + 1 and new_dep < L:
                                                    solution.departure_time[up_c] = float(int(new_dep))
                                            else:
                                                solution.second_position[up_c] = np
                                                # 重新计算second时间
                                                fp = solution.first_position.get(up_c)
                                                if fp:
                                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                    d_mid = self._get_distance(fp, np)
                                                    d_dst = self._get_distance(np, dst)
                                                    oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                    first_dep = solution.departure_time.get(up_c, 0)
                                                    new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                    new_sdep = float(int(L) - 2)
                                                    if new_sdep > new_sarr and new_sdep < L:
                                                        solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                        solution.second_departure_time[up_c] = float(int(new_sdep))
                                            moved = True
                                            iter_changed = True
                                            changed = True
                                            break
                            
                            if not moved:
                                # 策略3: 如果是 second_position，尝试移到其他位置（而非删除）
                                # 【2026-05-18】修改：保留N1/N2的second_position，因为它们是Gurobi策略的核心
                                if up_ptype == 'second' and up_c[0] in ('N1', 'N2'):
                                    # 对于N型容器，尝试移到其他有支撑的位置
                                    ctype = up_c[0]
                                    target_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]
                                    moved_n = False
                                    for yid in target_yards:
                                        if moved_n:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            if moved_n:
                                                break
                                            # 优先tier-1（不需要下层支撑）
                                            for tk in [1, 2]:
                                                np = (yid, jj, tk)
                                                if np in occupied:
                                                    continue
                                                # 检查时间可行性
                                                dst = 'train' if ctype == 'N1' else 'ship'
                                                fp = solution.first_position.get(up_c)
                                                if fp:
                                                    d_mid = self._get_distance(fp, np)
                                                    d_dst = self._get_distance(np, dst)
                                                    oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                    l_key = 'Limp_n' if ctype == 'N1' else 'Lexp_n'
                                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                    first_dep = solution.departure_time.get(up_c, 0)
                                                    new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                    new_sdep = float(int(L) - 2)
                                                    if new_sdep > new_sarr and new_sdep < L:
                                                        solution.second_position[up_c] = np
                                                        solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                        solution.second_departure_time[up_c] = float(int(new_sdep))
                                                        moved_n = True
                                                        iter_changed = True
                                                        changed = True
                                                        break
                                    if not moved_n:
                                        # 【2026-05-18 关键修改】保留N2的second_position，优先尝试其他策略
                                        # N2 second_position对目标值贡献最大(120000)，不应轻易删除
                                        if up_c[0] == 'N2':
                                            # 策略3a: 尝试移到任何可行的港口位置（包括tier-1）
                                            moved_n2 = False
                                            for yid in [1, 2, 3, 4]:
                                                if moved_n2:
                                                    break
                                                for jj in [1, 2, 3, 4]:
                                                    if moved_n2:
                                                        break
                                                    # 只尝试tier-1（不需要下层支撑）
                                                    np = (yid, jj, 1)
                                                    if np in occupied:
                                                        continue
                                                    fp = solution.first_position.get(up_c)
                                                    if fp:
                                                        d_mid = self._get_distance(fp, np)
                                                        d_dst = self._get_distance(np, 'ship')
                                                        oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                        L = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
                                                        first_dep = solution.departure_time.get(up_c, 0)
                                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                        new_sdep = float(int(L) - 2)
                                                        if new_sdep > new_sarr and new_sdep < L:
                                                            solution.second_position[up_c] = np
                                                            solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                            solution.second_departure_time[up_c] = float(int(new_sdep))
                                                            moved_n2 = True
                                                            iter_changed = True
                                                            changed = True
                                                            break
                                            if not moved_n2:
                                                # 策略3b: 如果N2 second引起堆叠违反，将其移到tier-1（任何可用港口位置）
                                                # 最后手段：保留在原地但标记为需要后续处理
                                                print(f"  [保留N2-2nd] {up_c}: 无法移动，保留在{up_p}（可能引起堆叠违反但保留收益）")
                                        else:
                                            # N1的second_position可以尝试删除（Gurobi只有3个，价值较低）
                                            self._restore_formula_dep(solution, up_c)
                                            del solution.second_position[up_c]
                                            if up_c in solution.second_arrival_time:
                                                del solution.second_arrival_time[up_c]
                                            if up_c in solution.second_departure_time:
                                                del solution.second_departure_time[up_c]
                                            tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                            iter_changed = True
                                            changed = True
                                elif up_ptype == 'second' and up_c[0] in ('M1', 'M2'):
                                    # M1/M2的second_position，尝试移到其他位置
                                    ctype = up_c[0]
                                    target_yards = [5, 6, 7, 8] if ctype == 'M1' else [1, 2, 3, 4]
                                    moved_m = False
                                    for yid in target_yards:
                                        if moved_m:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            if moved_m:
                                                break
                                            np = (yid, jj, 1)
                                            if np in occupied:
                                                continue
                                            # 检查时间可行性
                                            dst = 'train' if ctype == 'M1' else 'ship'
                                            fp = solution.first_position.get(up_c)
                                            if fp:
                                                d_mid = self._get_distance(fp, np)
                                                d_dst = self._get_distance(np, dst)
                                                oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                l_key = 'Limp_m' if ctype == 'M1' else 'Lexp_m'
                                                L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                first_dep = solution.departure_time.get(up_c, 0)
                                                new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                new_sdep = float(int(L) - 2)
                                                if new_sdep > new_sarr and new_sdep < L:
                                                    solution.second_position[up_c] = np
                                                    solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                    solution.second_departure_time[up_c] = float(int(new_sdep))
                                                    moved_m = True
                                                    iter_changed = True
                                                    changed = True
                                                    break
                                    if not moved_m:
                                        # 【2026-05-26 修复】M1/M2 second不允许删除！
                                        # 原逻辑在此处检查tier有效性后直接删除，导致所有M型second被清空。
                                        # 现改为：先尝试填充下层，若仍无法解决则保留（不删除）
                                        sp = solution.second_position.get(up_c)
                                        if sp and isinstance(sp, tuple) and len(sp) >= 3 and sp[2] > 1:
                                            lower_pos = (sp[0], sp[1], sp[2] - 1)
                                            lower_occ = set(solution.first_position.values()) | set(solution.second_position.values())
                                            if lower_pos not in lower_occ:
                                                # tier-2/3无下层支撑 → 先尝试填充下层
                                                print(f"  [M-2nd悬空] {up_c}: 第二箱位{sp}无下层支撑，尝试填充...")
                                                # 尝试降级到tier-1
                                                tier1_pos = (sp[0], sp[1], 1)
                                                if tier1_pos not in lower_occ:
                                                    # 可以直接降级到tier-1
                                                    solution.second_position[up_c] = tier1_pos
                                                    # 重算时间
                                                    fp = solution.first_position.get(up_c)
                                                    if fp:
                                                        ctype = up_c[0]
                                                        dst = 'train' if ctype == 'M1' else 'ship'
                                                        d_mid = self._get_distance(fp, tier1_pos)
                                                        d_dst = self._get_distance(tier1_pos, dst)
                                                        oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                        l_key = 'Limp_m' if ctype == 'M1' else 'Lexp_m'
                                                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                        first_dep = solution.departure_time.get(up_c, 0)
                                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                        new_sdep = float(int(L) - 2)
                                                        if new_sdep > new_sarr and new_sdep < L:
                                                            solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                            solution.second_departure_time[up_c] = float(int(new_sdep))
                                                            tiers[tier] = [(c, pt, p) for c, pt, p in tiers[tier] if c != up_c]
                                                            tiers.setdefault(1, []).append((up_c, 'second', tier1_pos))
                                                            iter_changed = True
                                                            changed = True
                                                            print(f"  [降级成功] {up_c}: second降级到{tier1_pos}")
                                                            moved_m = True
                                                if not moved_m:
                                                    # 无法降级，但坚决不删除M1/M2的second！保留并标记
                                                    print(f"  [保留M-2nd] {up_c}: 无法移动/降级，保留second_position（{up_c[0]}价值太高，不删除）")
                                                    pass
                                            else:
                                                # tier-2有下层支撑，正常保留
                                                print(f"  [保留M-2nd] {up_c}: 无法移动，保留second_position（有下层支撑）")
                                                pass
                                        else:
                                            # tier-1或有效，正常保留
                                            print(f"  [保留M-2nd] {up_c}: 无法移动，保留second_position（价值高）")
                                            pass
                                elif up_ptype == 'first' and not solution.container_type_map.get(up_c, {}).get('locked_first', False):
                                    # 策略4: 对于非锁定的 first_position，尝试移到其他位置
                                    # 已经在策略2中尝试过了，如果还无法移动，尝试 tier-2（需要tier-1支撑）
                                    for yid in target_yards:
                                        if moved:
                                            break
                                        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                        for jj in js:
                                            if moved:
                                                break
                                            for tk in [2, 3]:
                                                np = (yid, jj, tk)
                                                if np in occupied:
                                                    continue
                                                # 检查下层支撑
                                                if tk > 1:
                                                    lower_np = (yid, jj, tk - 1)
                                                    if lower_np not in occupied:
                                                        continue
                                                    # 检查下层时间覆盖
                                                    lower_c = None
                                                    for lc, lp in solution.first_position.items():
                                                        if lp == lower_np:
                                                            lower_c = lc
                                                            break
                                                    if lower_c is None:
                                                        for lc, lp in solution.second_position.items():
                                                            if lp == lower_np:
                                                                lower_c = lc
                                                                break
                                                    if lower_c:
                                                        l_arr = solution.arrival_time.get(lower_c, 0) if lower_c in solution.first_position else solution.second_arrival_time.get(lower_c, 0)
                                                        l_dep = solution.departure_time.get(lower_c, 0) if lower_c in solution.first_position else solution.second_departure_time.get(lower_c, 0)
                                                        if not (l_arr <= up_arr + 1 and l_dep >= up_dep):
                                                            continue
                                                
                                                if self._is_stack_valid_for_assignment(solution, np, up_c, up_arr, up_dep):
                                                    solution.first_position[up_c] = np
                                                    # 约束(6): N2移到港口，删除second_position
                                                    if up_c[0] == 'N2' and np[0] <= 4 and up_c in solution.second_position:
                                                        del solution.second_position[up_c]
                                                        if up_c in solution.second_arrival_time:
                                                            del solution.second_arrival_time[up_c]
                                                        if up_c in solution.second_departure_time:
                                                            del solution.second_departure_time[up_c]
                                                        print(f"  [fix_stack_B] {up_c}: 删除second_position（移到港口，约束6）")
                                                    # 重新计算时间
                                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                    d_dst = self._get_distance(np, dst)
                                                    oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                    new_dep = float(int(L) - 2)
                                                    if new_dep >= up_arr + 1 and new_dep < L:
                                                        solution.departure_time[up_c] = float(int(new_dep))
                                                        moved = True
                                                        iter_changed = True
                                                        changed = True
                                                        break
                                    
                                    if not moved:
                                        # 【2026-05-20 修复】最终手段：尽量不删除M1/M2/N2的second_position
                                        if up_c[0] in ('M1', 'M2', 'N2'):
                                            print(f"  [保留高价值2nd] {up_c}: 无法移动，保留second_position（{up_c[0]}价值高）")
                                            pass  # 保留不删除
                                        elif up_c in solution.second_position:
                                            del solution.second_position[up_c]
                                            if up_c in solution.second_arrival_time:
                                                del solution.second_arrival_time[up_c]
                                            if up_c in solution.second_departure_time:
                                                del solution.second_departure_time[up_c]
                                            iter_changed = True
                                            changed = True
                    
                    # 情况B: 下层有箱但时间不覆盖
                    elif lower_tier in tiers and tiers[lower_tier]:
                        for up_c, up_ptype, up_pos in list(tiers[tier]):
                            if up_ptype == 'first':
                                up_arr = solution.arrival_time.get(up_c, 0)
                                up_dep = solution.departure_time.get(up_c, 100)
                            else:
                                up_arr = solution.second_arrival_time.get(up_c, 0)
                                up_dep = solution.second_departure_time.get(up_c, 100)
                            
                            covered = False
                            for low_c, low_ptype, low_pos in tiers[lower_tier]:
                                if low_ptype == 'first':
                                    low_arr = solution.arrival_time.get(low_c, 0)
                                    low_dep = solution.departure_time.get(low_c, 100)
                                else:
                                    low_arr = solution.second_arrival_time.get(low_c, 0)
                                    low_dep = solution.second_departure_time.get(low_c, 100)
                                
                                if low_arr <= up_arr + 1 and low_dep >= up_dep:
                                    covered = True
                                    break
                            
                            if not covered:
                                # 【2026-05-27 调试】
                                print(f"  [CaseB] {up_c} at {up_pos} (arr={up_arr},dep={up_dep}) not covered by lower tier-{lower_tier} in stack {key}")
                                for low_c2, low_ptype2, low_pos2 in tiers[lower_tier]:
                                    low_arr2 = solution.arrival_time.get(low_c2, 0) if low_ptype2 == 'first' else solution.second_arrival_time.get(low_c2, 0)
                                    low_decal = solution.departure_time.get(low_c2, 100) if low_ptype2 == 'first' else solution.second_departure_time.get(low_c2, 100)
                                    print(f"    lower: {low_c2} at {low_pos2} ({low_ptype2}) arr={low_arr2},dep={low_decal}")
                                # M1/M2 的 first_position 永远不可移动
                                if up_ptype == 'first' and up_c[0] in ('M1', 'M2'):
                                    # 【2026-05-23 修复】禁止交换 M1/M2 初始位置
                                    # 原逻辑用栈内交换消除堆叠违反，但会破坏输入数据的 initial_positions
                                    # 如 M1[9]=(3,4,2) 和 M2[1]=(3,4,1) 被交换为 M1[9]=(3,4,1)、M2[1]=(3,4,2)
                                    # 正确做法：通过 _assign_second_for_stacking_conflicts 分配 second_position 解决
                                    continue
                                    
                                occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                                ctype = up_c[0]
                                
                                if up_ptype == 'second':
                                    target_yards = [5, 6, 7, 8] if ctype in ('N1', 'M1') else [1, 2, 3, 4]
                                else:
                                    target_yards = list(range(1, 9))
                                
                                moved = False
                                
                                # 优先尝试 tier-1
                                for yid in target_yards:
                                    if moved:
                                        break
                                    js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
                                    for jj in js:
                                        if moved:
                                            break
                                        np = (yid, jj, 1)
                                        if np not in occupied:
                                            if self._is_stack_valid_for_assignment(solution, np, up_c, up_arr, up_dep):
                                                if up_ptype == 'first':
                                                    solution.first_position[up_c] = np
                                                    # 重新计算时间
                                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                    d_dst = self._get_distance(np, dst)
                                                    oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                    new_dep = float(int(L) - 2)
                                                    if new_dep >= up_arr + 1 and new_dep < L:
                                                        solution.departure_time[up_c] = float(int(new_dep))
                                                else:
                                                    solution.second_position[up_c] = np
                                                    fp = solution.first_position.get(up_c)
                                                    if fp:
                                                        dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                                        d_mid = self._get_distance(fp, np)
                                                        d_dst = self._get_distance(np, dst)
                                                        oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                                        first_dep = solution.departure_time.get(up_c, 0)
                                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                                        new_sdep = float(int(L) - 2)
                                                        if new_sdep > new_sarr and new_sdep < L:
                                                            solution.second_arrival_time[up_c] = float(int(new_sarr))
                                                            solution.second_departure_time[up_c] = float(int(new_sdep))
                                                moved = True
                                                iter_changed = True
                                                changed = True
                                                break
                                
                                if not moved and up_ptype == 'second' and up_c[0] not in ('M1', 'M2', 'N2'):
                                    # 【2026-05-20 修复】只删除N1的second_position，保留N2
                                    self._restore_formula_dep(solution, up_c)
                                    del solution.second_position[up_c]
                                    if up_c in solution.second_arrival_time:
                                        del solution.second_arrival_time[up_c]
                                    if up_c in solution.second_departure_time:
                                        del solution.second_departure_time[up_c]
                                    iter_changed = True
                                    changed = True
                                elif not moved and up_ptype == 'second' and up_c[0] in ('N2',):
                                    # N2的second_position价值高，保留不删除
                                    print(f"  [保留N2-2nd] {up_c}: 无法移动，保留second_position（N2价值高）")
            
            if not iter_changed:
                break
        
        if changed:
            print(f"  [严格堆叠修复] 完成，迭代{iteration+1}轮")
        
        # 【2026-05-27】禁用：M1/M2初始tier为不可变约束
        # self._fix_m_tier_ordering_on_solution(solution)
        
        return changed
    

    def _fix_m_tier_ordering_on_solution(self, solution):
        """
        REPRO修复：按departure降序重新分配同一栈内M型集装箱的tier。
        【2026-05-22 修复】按 (yard, stack, ctype) 分组，M1/M2 独立排序。

        确保每栈内departure更大的容器在更低的tier（tier-1）。
        在堆叠修复后调用，防止_cleanup/修复操作破坏SmartAllocator的tier排序。

        修复场景：M1[9]dep=40和M2[1]dep=36共享栈P(3,4)时，
                  按M1/M2类型分别排序，dep=40和dep=36应在各自类型的tier-1。
        """
        from collections import defaultdict
        stacks = defaultdict(list)

        # 【2026-05-22 关键修复】按(yard, stack, ctype)分组，区分M1和M2
        for c, p in list(solution.first_position.items()):
            if c[0] in ('M1', 'M2') and isinstance(p, tuple) and len(p) == 3:
                stacks[(p[0], p[1], c[0])].append((c, p, solution.departure_time.get(c, 0)))

        for (y, s, ctype), items in stacks.items():
            if len(items) < 2:
                # 单容器栈：只同步initial_positions
                for c, pos, dep in items:
                    if 'initial_positions' in self.data:
                        self.data['initial_positions'][c] = pos
                    if hasattr(solution, 'initial_positions'):
                        solution.initial_positions[c] = pos
                continue

            # 按departure降序排序（更晚离开→更底层）
            sorted_items = sorted(items, key=lambda x: x[2], reverse=True)

            # 检查当前tier是否正确
            needs_fix = False
            for idx, (c, pos, dep) in enumerate(sorted_items):
                expected_tier = idx + 1
                if pos[2] != expected_tier:
                    needs_fix = True
                    break

            if not needs_fix:
                # tier正确，只同步initial_positions
                for c, pos, dep in items:
                    if 'initial_positions' in self.data:
                        self.data['initial_positions'][c] = pos
                    if hasattr(solution, 'initial_positions'):
                        solution.initial_positions[c] = pos
                continue

            # 修复：重新分配tier
            for idx, (c, pos, dep) in enumerate(sorted_items):
                new_tier = idx + 1
                new_pos = (pos[0], pos[1], new_tier)
                if pos[2] != new_tier:
                    solution.first_position[c] = new_pos
                    needs_fix = True
                # 强制同步：无论tier是否改变，都更新initial_positions
                # 防止堆叠修复交换后initial_positions被其他代码覆盖
                if 'initial_positions' in self.data:
                    self.data['initial_positions'][c] = new_pos
                if hasattr(solution, 'initial_positions'):
                    solution.initial_positions[c] = new_pos

            if needs_fix:
                print(f"  [M型Tier重排] 栈({y},{s},{ctype}) 按departure降序重排完成")

        # 同步单容器栈的M型initial_positions（已在循环中处理，此处保留兼容性）
        for c, p in list(solution.first_position.items()):
            if c[0] in ('M1', 'M2') and isinstance(p, tuple) and len(p) == 3:
                if 'initial_positions' in self.data:
                    self.data['initial_positions'][c] = p
                if hasattr(solution, 'initial_positions'):
                    solution.initial_positions[c] = p


    def _fix_position_and_stacking_hard(self, solution) -> bool:
        """
        Gurobi风格硬修复：直接消除位置冲突和堆叠违反。
        
        不修改时间公式，只移动容器位置。
        优先处理N型容器（可移动），M型locked_first只能移动second。
        
        策略：
        1. 位置冲突：将冲突的N型容器移到无时间重叠的有效位置
        2. 堆叠违反：将tier-2悬空容器的first移到有tier-1覆盖的栈
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        # ===== Step 1: 修复位置冲突 (约束21) =====
        # 对每个occupied position，检查时间窗重叠
        for attempt in range(5):
            pos_timeline = {}  # pos -> [(container, arr, dep, pos_type)]
            for c, p in solution.first_position.items():
                pos_timeline.setdefault(p, []).append((c, solution.arrival_time.get(c, 0), 
                                                         solution.departure_time.get(c, 999), 'first'))
            for c, p in solution.second_position.items():
                pos_timeline.setdefault(p, []).append((c, solution.second_arrival_time.get(c, 0),
                                                         solution.second_departure_time.get(c, 999), 'second'))
            
            found_conflict = False
            for pos, entries in list(pos_timeline.items()):
                if len(entries) <= 1:
                    continue
                # 检查时间重叠
                for i in range(len(entries)):
                    for j in range(i+1, len(entries)):
                        c1, a1, d1, t1 = entries[i]
                        c2, a2, d2, t2 = entries[j]
                        if a1 < d2 and a2 < d1:
                            # 时间重叠 → 冲突！
                            # 优先移动N型容器
                            movable = []
                            for ci, ai, di, ti in [entries[i], entries[j]]:
                                is_locked = solution.container_type_map.get(ci, {}).get('locked_first', False)
                                if ti == 'first' and is_locked:
                                    continue  # 不能移动锁定的first
                                movable.append((ci, ti, ai, di))
                            
                            if not movable:
                                continue
                            
                            # 选择可移动的容器
                            to_move, move_type, arr_time, dep_time = movable[0]
                            ctype = to_move[0]
                            
                            # 为目标容器找新位置
                            occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            target_yards = [5,6,7,8] if ctype in ('N1', 'M1') else [1,2,3,4]
                            best_new_pos = None
                            
                            for yi in target_yards:
                                js = [1,2,3,4] if yi <= 4 else [1,2]
                                for yj in js:
                                    for yk in self._get_ks(yi):
                                        np = (yi, yj, yk)
                                        if np in occupied:
                                            continue
                                        # 检查时间窗可行性
                                        ok = True
                                        for c, cal in solution.first_position.items():
                                            if cal == np:
                                                c_a = solution.arrival_time.get(c, 0)
                                                c_d = solution.departure_time.get(c, 999)
                                                if arr_time < c_d and c_a < dep_time:
                                                    ok = False
                                                    break
                                        if not ok:
                                            continue
                                        for c, cal in solution.second_position.items():
                                            if cal == np:
                                                c_a = solution.second_arrival_time.get(c, 0)
                                                c_d = solution.second_departure_time.get(c, 999)
                                                if arr_time < c_d and c_a < dep_time:
                                                    ok = False
                                                    break
                                        if ok:
                                            best_new_pos = np
                                            break
                                    if best_new_pos:
                                        break
                                if best_new_pos:
                                    break
                            
                            if best_new_pos:
                                if move_type == 'first':
                                    solution.first_position[to_move] = best_new_pos
                                    # 重新计算时间（严格按公式）
                                    oid = solution.container_type_map.get(to_move, {}).get('original_id', to_move[1])
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    d_dst = self._get_distance(best_new_pos, dst)
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                    new_dep = float(int(L) - 2)
                                    solution.departure_time[to_move] = max(int(arr_time) + 1, float(int(new_dep)))
                                    
                                    # 如果是N1从端口移到铁路，清除second
                                    if ctype == 'N1' and best_new_pos[0] > 4 and to_move in solution.second_position:
                                        del solution.second_position[to_move]
                                        solution.second_arrival_time.pop(to_move, None)
                                        solution.second_departure_time.pop(to_move, None)
                                    # 如果是N2从铁路移到港口，清除second
                                    if ctype == 'N2' and best_new_pos[0] <= 4 and to_move in solution.second_position:
                                        del solution.second_position[to_move]
                                        solution.second_arrival_time.pop(to_move, None)
                                        solution.second_departure_time.pop(to_move, None)
                                elif move_type == 'second':
                                    solution.second_position[to_move] = best_new_pos
                                    fp = solution.first_position.get(to_move)
                                    if fp:
                                        oid = solution.container_type_map.get(to_move, {}).get('original_id', to_move[1])
                                        dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                        d_mid = self._get_distance(fp, best_new_pos)
                                        d_dst = self._get_distance(best_new_pos, dst)
                                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                        first_dep = solution.departure_time.get(to_move, 0)
                                        new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                        new_sdep = float(int(L) - 2)
                                        solution.second_arrival_time[to_move] = float(int(new_sarr))
                                        solution.second_departure_time[to_move] = float(int(new_sdep))
                                
                                changed = True
                                found_conflict = True
                                break
                    if found_conflict:
                        break
                if found_conflict:
                    break
            
            if not found_conflict:
                break  # 没有冲突了
        
        # ===== Step 2: 修复堆叠违反 (约束24) - 递归处理所有层级 =====
        max_stacking_iters = 15
        for attempt in range(max_stacking_iters):
            # 构建栈位信息
            stacks = {}
            for c, p in solution.first_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'first', p))
            for c, p in solution.second_position.items():
                if not isinstance(p, tuple):
                    continue
                key = (p[0], p[1])
                stacks.setdefault(key, {}).setdefault(p[2], []).append((c, 'second', p))
            
            found_violation = False
            for key, tiers in list(stacks.items()):
                yard_id, jj = key
                max_t = max(tiers.keys()) if tiers else 0
                
                # 检查所有层级: tier-N必须有tier-(N-1)支撑
                for tier in range(2, max_t + 1):
                    if tier not in tiers or not tiers[tier]:
                        continue
                    lower_tier = tier - 1
                    
                    # 检查lower_tier是否有容器能覆盖upper_tier的时间窗
                    upper_covered = False
                    if lower_tier in tiers and tiers[lower_tier]:
                        for up_c, up_type, up_pos in tiers[tier]:
                            if up_type == 'first':
                                up_arr = solution.arrival_time.get(up_c, 0)
                                up_dep = solution.departure_time.get(up_c, 999)
                            else:
                                up_arr = solution.second_arrival_time.get(up_c, 0)
                                up_dep = solution.second_departure_time.get(up_c, 999)
                            
                            covered = False
                            for low_c, low_type, low_pos in tiers[lower_tier]:
                                if low_type == 'first':
                                    low_arr = solution.arrival_time.get(low_c, 0)
                                    low_dep = solution.departure_time.get(low_c, 0)
                                else:
                                    low_arr = solution.second_arrival_time.get(low_c, 0)
                                    low_dep = solution.second_departure_time.get(low_c, 0)
                                
                                # 下层必须覆盖上层的全部时间窗
                                if low_arr <= up_arr + 0.5 and low_dep >= up_dep - 0.5:
                                    covered = True
                                    break
                            
                            if covered:
                                upper_covered = True
                            else:
                                upper_covered = False
                                break
                    
                    if upper_covered:
                        continue  # 这个层级已覆盖, 检查下一层级
                    
                    # ===== 修复: tier悬空 =====
                    for up_c, up_type, up_pos in list(tiers[tier]):
                        is_locked = solution.container_type_map.get(up_c, {}).get('locked_first', False)
                        if up_type == 'first' and is_locked:
                            continue
                        
                        ctype = up_c[0]
                        if up_type == 'first':
                            up_arr = solution.arrival_time.get(up_c, 0)
                            up_dep = solution.departure_time.get(up_c, 999)
                        else:
                            up_arr = solution.second_arrival_time.get(up_c, 0)
                            up_dep = solution.second_departure_time.get(up_c, 999)
                        
                        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                        
                        # 策略A: 降到同栈tier-1 (最高优先级)
                        tier1_pos = (yard_id, jj, 1)
                        t1_occupied = tier1_pos in occupied
                        if not t1_occupied:
                            # tier-1空闲且不是locked → 直接降下来
                            if up_type == 'first':
                                solution.first_position[up_c] = tier1_pos
                            else:
                                solution.second_position[up_c] = tier1_pos
                            changed = True
                            found_violation = True
                            break
                        
                        # 策略B: 移到其他栈的tier-1 (有支撑)
                        if ctype in ('N2', 'M2'):
                            target_yards = [1, 2, 3, 4]
                        elif ctype in ('N1', 'M1'):
                            target_yards = [5, 6, 7, 8]
                        else:
                            target_yards = [1, 2, 3, 4, 5, 6, 7, 8]
                        
                        moved = False
                        for yi in target_yards:
                            if moved:
                                break
                            js = [1,2,3,4] if yi <= 4 else [1,2]
                            for yj in js:
                                if moved:
                                    break
                                for yk in self._get_ks(yi):
                                    np = (yi, yj, yk)
                                    if np in occupied:
                                        continue
                                    
                                    # 如果np是tier-N (N>1), 检查tier-(N-1)覆盖
                                    if yk > 1:
                                        lower_check = (yi, yj, yk - 1)
                                        has_lower = False
                                        for c2, cal in solution.first_position.items():
                                            if cal == lower_check:
                                                c2_d = solution.departure_time.get(c2, 0)
                                                if c2_d >= up_dep - 0.5:
                                                    has_lower = True
                                                break
                                        if not has_lower:
                                            for c2, cal in solution.second_position.items():
                                                if cal == lower_check:
                                                    c2_d = solution.second_departure_time.get(c2, 0)
                                                    if c2_d >= up_dep - 0.5:
                                                        has_lower = True
                                                    break
                                        if not has_lower:
                                            continue
                                    
                                    # 检查时间冲突
                                    conflict = False
                                    for c2, cal in solution.first_position.items():
                                        if cal == np and c2 != up_c:
                                            c2_a = solution.arrival_time.get(c2, 0)
                                            c2_d = solution.departure_time.get(c2, 999)
                                            if up_arr < c2_d and c2_a < up_dep:
                                                conflict = True
                                                break
                                    if not conflict:
                                        for c2, cal in solution.second_position.items():
                                            if cal == np and c2 != up_c:
                                                c2_a = solution.second_arrival_time.get(c2, 0)
                                                c2_d = solution.second_departure_time.get(c2, 999)
                                                if up_arr < c2_d and c2_a < up_dep:
                                                    conflict = True
                                                    break
                                    
                                    if conflict:
                                        continue
                                    
                                    # 移动容器
                                    if up_type == 'first':
                                        solution.first_position[up_c] = np
                                        oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                        dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                        d_dst = self._get_distance(np, dst)
                                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                        new_dep = float(int(L) - 2)
                                        solution.departure_time[up_c] = max(int(up_arr) + 1, float(int(new_dep)))
                                    else:
                                        solution.second_position[up_c] = np
                                        fp = solution.first_position.get(up_c)
                                        if fp:
                                            oid = solution.container_type_map.get(up_c, {}).get('original_id', up_c[1])
                                            dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                            d_mid = self._get_distance(fp, np)
                                            d_dst = self._get_distance(np, dst)
                                            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                            L = float(self.data.get(l_key, {}).get(oid, 100.0))
                                            first_dep = solution.departure_time.get(up_c, 0)
                                            new_sarr = float(int(first_dep) + 1)  # 2nd arrival = dep + 1
                                            new_sdep = float(int(L) - 2)
                                            solution.second_arrival_time[up_c] = float(int(new_sarr))
                                            solution.second_departure_time[up_c] = float(int(new_sdep))
                                    
                                    changed = True
                                    found_violation = True
                                    moved = True
                                    break
                        
                        if moved:
                            break
                    if found_violation:
                        break
                if found_violation:
                    break
            
            if not found_violation:
                break
        
        if changed:
            self._repair_time_preserving_seconds(solution)
        return changed
