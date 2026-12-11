"""
清理和修复MixIn

包含方法：
- _cleanup_illegal_positions() - 清理非法位置
- _repair_tier_time_overstay() - 修复tier时间超停
- _repair_position_state_violations() - 修复位置状态违反（从position_repair.py导入）
- _repair_time_calculation_violations() - 修复时间计算违反（从time_repair.py导入）
"""
from typing import Any, Dict, List, Tuple


class CleanupMixin:
    """清理和修复MixIn"""
    
    def _get_cleanup_max_tier(self, yard_id: int) -> int:
        """获取指定堆场的最大层数【v19】"""
        port_tiers = max([int(k) for k in self.data.get('K1', [1, 2, 3])]) if self.data.get('K1') else 3
        rail_tiers = max([int(k) for k in self.data.get('K2', [1, 2, 3])]) if self.data.get('K2') else 3
        return port_tiers if yard_id <= 4 else rail_tiers
    
    def _can_place_upper_tier_cleanup(self, pos: tuple, arr: float, dep: float, solution: Any, exclude_c=None) -> bool:
        """【v19】检查tier≥2位置是否有完整下层覆盖（从SmartAllocator移植）
        
        对任意tier≥2，检查所有下层(tier-N-1至tier-1)是否有容器全程覆盖[arr, dep)。
        """
        yard_id, stack, tier = pos
        if tier < 2:
            return True
        
        # 检查所有下层是否有容器覆盖[arr, dep)
        for check_tier in range(tier - 1, 0, -1):
            lower_pos = (yard_id, stack, check_tier)
            lower_covered = False
            
            # 检查first_position
            for c2, cal in solution.first_position.items():
                if c2 == exclude_c:
                    continue
                if isinstance(cal, tuple) and cal == lower_pos:
                    a2 = solution.arrival_time.get(c2, 0)
                    d2 = solution.departure_time.get(c2, 100)
                    if a2 <= arr and d2 >= dep:
                        lower_covered = True
                        break
            
            # 检查second_position
            if not lower_covered:
                for c2, cal in solution.second_position.items():
                    if c2 == exclude_c:
                        continue
                    if isinstance(cal, tuple) and cal == lower_pos:
                        a2 = solution.second_arrival_time.get(c2, 0)
                        d2 = solution.second_departure_time.get(c2, 100)
                        if a2 <= arr and d2 >= dep:
                            lower_covered = True
                            break
            
            if not lower_covered:
                return False
        
        return True
    
    def _cleanup_illegal_positions(self, solution: Any) -> bool:
        """清理所有不合法的位置：
        1. M1/M2/N1/N2 的 first_position 优先在 tier-1，但允许在 tier-2（只要同栈 tier-1 有箱）
        2. N1/M1 的 second_position 不能在港口
        3. N2/M2 的 second_position 不能在铁路
        """
        changed = False
        
        # 1. 处理非tier-1的 first_position
        for c, p in list(solution.first_position.items()):
            if p[2] != 1:  # 非tier-1
                ctype = c[0]
                # M1/M2 first_position不可移动（locked_first）
                if ctype in ('M1', 'M2'):
                    continue
                
                # 【v21】增强C24检查：支持所有tier≥2（原版只查tier-1→tier-2）
                # 对tier-2: tier-1必须覆盖
                # 对tier-3: tier-2必须覆盖（间接需要tier-1覆盖tier-2）
                stack_has_coverage = False
                direct_lower_tier = p[2] - 1  # 紧邻下层
                for c2, cal in solution.first_position.items():
                    if cal[0] == p[0] and cal[1] == p[1] and cal[2] == direct_lower_tier:
                        c2_arr = solution.arrival_time.get(c2, 0)
                        c2_dep = solution.departure_time.get(c2, 100)
                        c_arr = solution.arrival_time.get(c, 0)
                        c_dep = solution.departure_time.get(c, 100)
                        if c2_arr <= c_arr + 0.01 and c2_dep >= c_dep - 0.01:
                            stack_has_coverage = True
                            break
                if not stack_has_coverage:
                    # 检查second_position是否提供覆盖
                    for c2, cal in solution.second_position.items():
                        if isinstance(cal, tuple) and cal[0] == p[0] and cal[1] == p[1] and cal[2] == direct_lower_tier:
                            c2_arr = solution.second_arrival_time.get(c2, 0)
                            c2_dep = solution.second_departure_time.get(c2, 100)
                            c_arr = solution.arrival_time.get(c, 0)
                            c_dep = solution.departure_time.get(c, 100)
                            if c2_arr <= c_arr + 0.01 and c2_dep >= c_dep - 0.01:
                                stack_has_coverage = True
                                break
                
                # 如果直接下层有覆盖，允许保留
                if stack_has_coverage:
                    continue

                # 【v33】C2维护：N1/M1在铁路堆场(yard>4)且在非tier-1时，
                # 不要移到港口（会破坏C2进口比例），保留原位由后续C24专门修复处理
                if ctype in ('N1', 'M1') and p[0] > 4:
                    print(f"  [cleanup C2保护] 保留 {c} 在铁路 {p} (tier-{p[2]}，下层无覆盖，由C24修复)")
                    continue

                # 同栈 tier-1 无箱或时间不覆盖，需要移到 tier-1
                if ctype in ('M1', 'M2', 'N1', 'N2'):
                    occupied = set(solution.first_position.values())
                    # 【2026-05-27】构建时间占用表，移动前检查时间冲突
                    pos_timeline = {}
                    for c2, cal in solution.first_position.items():
                        if c2 == c or not isinstance(cal, tuple): continue
                        arr2 = solution.arrival_time.get(c2, 0)
                        decal = solution.departure_time.get(c2, 100)
                        pos_timeline.setdefault(cal, []).append((arr2, decal))
                    for c2, cal in solution.second_position.items():
                        if c2 == c or not isinstance(cal, tuple): continue
                        arr2 = solution.second_arrival_time.get(c2, 0)
                        decal = solution.second_departure_time.get(c2, 100)
                        pos_timeline.setdefault(cal, []).append((arr2, decal))

                    c_arr = solution.arrival_time.get(c, 0)
                    c_dep = solution.departure_time.get(c, 100)

                    def _is_time_free(pos, new_arr, new_dep):
                        if pos not in pos_timeline: return True
                        for arr, dep in pos_timeline[pos]:
                            if new_arr < dep and new_dep > arr:
                                return False
                        return True

                    found = False

                    # 首先尝试同堆场的 tier-1
                    for j in range(1, 5 if p[0] <= 4 else 3):
                        new_p = (p[0], j, 1)
                        if new_p not in occupied and _is_time_free(new_p, c_arr, c_dep):
                            solution.first_position[c] = new_p
                            found = True
                            break
                    
                    # 如果同堆场找不到，尝试其他同类型堆场
                    if not found:
                        if ctype in ('N1', 'M1'):
                            # 【v33】C2维护：N1在铁路时优先铁路内tier-1
                            if p[0] > 4:
                                yard_order = list(range(5, 9)) + list(range(1, 5))
                            else:
                                yard_order = list(range(1, 5)) + list(range(5, 9))
                            for yard_id in yard_order:
                                if yard_id == p[0]:
                                    continue
                                for j in range(1, 5 if yard_id <= 4 else 3):
                                    new_p = (yard_id, j, 1)
                                    if new_p not in occupied and _is_time_free(new_p, c_arr, c_dep):
                                        solution.first_position[c] = new_p
                                        found = True
                                        break
                                if found:
                                    break
                        elif ctype == 'N2':
                            # 【v33】C2维护：N2在港口时优先港口靠海(j=1,2)，避免破坏C2出口比例
                            if p[0] <= 4 and p[1] <= 2:
                                # 已在靠海，优先同区域
                                yard_order = list(range(1, 5)) + list(range(5, 9))
                            else:
                                yard_order = list(range(1, 9))
                            for yard_id in yard_order:
                                if yard_id == p[0]:
                                    continue
                                # 港口靠海(j=1,2)优先
                                js = list(range(1, 5 if yard_id <= 4 else 3))
                                if yard_id <= 4 and p[1] <= 2:
                                    js = [1, 2, 3, 4]
                                for j in js:
                                    new_p = (yard_id, j, 1)
                                    if new_p not in occupied and _is_time_free(new_p, c_arr, c_dep):
                                        solution.first_position[c] = new_p
                                        found = True
                                        break
                                if found:
                                    break
                        elif ctype == 'M2':
                            for yard_id in range(1, 9):
                                if yard_id == p[0]:
                                    continue
                                for j in range(1, 5 if yard_id <= 4 else 3):
                                    new_p = (yard_id, j, 1)
                                    if new_p not in occupied and _is_time_free(new_p, c_arr, c_dep):
                                        solution.first_position[c] = new_p
                                        found = True
                                        break
                                if found:
                                    break
                    
                    # 移动后重新计算departure时间
                    if found:
                        oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                        L = float(self.data.get(l_key, {}).get(oid, 100.0))
                        C = float(getattr(self, 'C', 2))
                        v = float(getattr(self, 'v', 6))
                        
                        # 重新计算departure
                        new_p = solution.first_position[c]
                        solution.departure_time[c] = float(int(L) - 2)
                        # 【v22】关键修复：N型移动到新tier-1后必须重算arrival_time
                        # 否则 arrival_time 保持旧值（可能0.0），导致C21/C23大爆发
                        if ctype in ('N1', 'N2'):
                            base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(oid, 0.0))
                            solution.arrival_time[c] = float(int(base_a) + 1)
                        changed = True
                    else:
                        # 【v19】tier-1满了？搜所有tier（2..max）+ C24覆盖检查 + 零未分配兜底
                        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                        occupied.discard(p)  # 排除当前位置
                        found_upper = False
                        ctype = c[0]
                        oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                        l_key = 'Limp_n' if ctype == 'N1' else ('Lexp_n' if ctype == 'N2' else 'Limp_m' if ctype == 'M1' else 'Lexp_m')
                        L_val = float(self.data.get(l_key, {}).get(oid, 100.0))
                        new_dep = float(int(L_val) - 2)
                        base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(oid, 0.0))
                        new_arr = float(int(base_a) + 1) if ctype in ('N1', 'N2') else 0.0
                        if new_dep < new_arr + 1:
                            continue
                        
                        best_upper_pos = None
                        best_upper_tier = 999
                        fallback_pos = None  # 零未分配兜底
                        
                        # 【v33】C2维护：N1在铁路时优先铁路内寻找位置，避免破坏C2比例
                        was_rail = ctype in ('N1', 'M1') and p[0] > 4
                        if ctype in ('N1', 'M1') and p[0] > 4:
                            yard_search_order = list(range(5, 9)) + list(range(1, 5))
                        elif ctype in ('N1', 'M1') and p[0] <= 4:
                            yard_search_order = list(range(1, 5)) + list(range(5, 9))
                        elif ctype == 'N2' and p[0] <= 4:
                            # N2在港口靠海时优先港口靠海(j=1,2)内寻找，避免破坏C2出口比例
                            yard_search_order = list(range(1, 5)) + list(range(5, 9))
                        else:
                            yard_search_order = list(range(1, 9))
                        rail_fallback = None  # 铁路内兜底位置（不满足C24但在铁路内）
                        for yid in yard_search_order:
                            if found_upper: break
                            max_tier = self._get_cleanup_max_tier(yid)
                            js = list(range(1, 5)) if yid <= 4 else list(range(1, 3))
                            for jj in js:
                                if found_upper: break
                                # 从低到高搜所有tier
                                for tier in range(2, max_tier + 1):
                                    target_pos = (yid, jj, tier)
                                    if target_pos in occupied:
                                        continue
                                    # C24检查：下层覆盖
                                    c24_ok = self._can_place_upper_tier_cleanup(target_pos, new_arr, new_dep, solution, exclude_c=c)
                                    if c24_ok:
                                        # 找到C24安全位置，选最底层
                                        if tier < best_upper_tier:
                                            best_upper_pos = target_pos
                                            best_upper_tier = tier
                                    elif fallback_pos is None:
                                        # 记录兜底位置（不满足C24但至少有位置）
                                        fallback_pos = target_pos
                                    # 【v33】C2维护：记录铁路内兜底位置
                                    if was_rail and yid > 4 and rail_fallback is None and not c24_ok:
                                        rail_fallback = target_pos

                        # 优先用C24安全位置
                        if best_upper_pos is not None:
                            solution.first_position[c] = best_upper_pos
                            solution.arrival_time[c] = float(int(new_arr))
                            solution.departure_time[c] = float(int(new_dep))
                            found_upper = True
                            changed = True
                            print(f"  [cleanup-upper C24安全] {c}: {p} → {best_upper_pos} (tier-{best_upper_tier})")
                        elif was_rail and rail_fallback is not None:
                            # 【v33】C2维护：N1从铁路移走时，优先铁路内兜底位置，不移到港口
                            solution.first_position[c] = rail_fallback
                            solution.arrival_time[c] = float(int(new_arr))
                            solution.departure_time[c] = float(int(new_dep))
                            found_upper = True
                            changed = True
                            print(f"  [cleanup-upper 铁路兜底] {c}: {p} → {rail_fallback} (C2维护)")
                        elif fallback_pos is not None:
                            # 【v19】零未分配兜底：用不满足C24的位置，后续修复
                            solution.first_position[c] = fallback_pos
                            solution.arrival_time[c] = float(int(new_arr))
                            solution.departure_time[c] = float(int(new_dep))
                            found_upper = True
                            changed = True
                            print(f"  [cleanup-upper 兜底] {c}: {p} → {fallback_pos} (C24不安全)")
                        
                        if not found_upper:
                            # 真的找不到任何位置
                            print(f"  [cleanup警告] {c} 在 {p} 找不到任何位置，保留原位")
                            changed = True
        
        # 2. 清理不合法的 second_position
        for c, sp in list(solution.second_position.items()):
            ct = c[0]
            fp = solution.first_position.get(c)
            if fp is None:
                del solution.second_position[c]
                changed = True
                continue
            
            # 检查箱类型和位置是否匹配
            is_port_fp = fp[0] <= 4
            is_port_sp = sp[0] <= 4
            
            # 获取时间
            sarr = solution.second_arrival_time.get(c, 0)
            sdep = solution.second_departure_time.get(c, 100)
            farr = solution.arrival_time.get(c, 0)
            fdep = solution.departure_time.get(c, 100)
            
            # 检查是否与同栈的 first_position 时间重叠
            same_stack_first = None
            for c2, cal in solution.first_position.items():
                if c2 == c: continue
                # 同一箱场且相同 (i, j)，且 cal 在 tier-1
                if cal[0] == sp[0] and cal[1] == sp[1] and cal[2] == 1:
                    # 同一栈的 tier-1 有箱
                    same_stack_first = c2
                    break
            
            # Rule 24: 如果 second_position 在非tier-1位置，检查 tier-1 是否有箱
            # 如果 tier-1 为空，违反 Rule 24
            tier1_empty = (sp[2] != 1) and (same_stack_first is None)
            
            should_clear = False
            reason = ""
            
            if ct in ('N1', 'M1'):
                if is_port_fp:  # 初始在港口
                    if is_port_sp:  # second_position 也在港口，违反规则
                        should_clear = True
                        reason = "N1/M1 second_position 在港口"
                    elif sp[2] == 1:  # second_position 在铁路的 tier-1
                        # M1 初始在港口→铁路第二箱位允许在 tier-1
                        if ct == 'M1' and fp and fp[0] <= 4:
                            pass  # 允许
                        else:
                            should_clear = True
                            reason = "N1/M1 second_position 在 tier-1"
                    elif same_stack_first:
                        # 同一栈的 tier-1 有其他箱的 first_position
                        # 对于 M1 的 second_position，需要检查是否与同栈 first_position 时间重叠
                        # M1 使用 early departure (dep=3) 时，通常不会与上层 second_position 时间重叠
                        # 检查时间重叠：如果 second_position 的时间窗与 first_position 不重叠，允许共存
                        other_arr = solution.arrival_time.get(same_stack_first, 0)
                        other_dep = solution.departure_time.get(same_stack_first, 100)
                        # Rule 23: 同栈同时不能有多个箱（时间不能重叠）
                        # second_position 的到达时间应 >= first_position 的离开时间
                        if sarr < other_dep - 0.01:
                            # 时间重叠，发生冲突
                            should_clear = True
                            reason = f"与同栈 first_position {same_stack_first} 时间重叠"
                        # 否则时间不重叠，允许共存
                    elif tier1_empty:
                        # 非tier-1有箱但tier-1为空，违反Rule 24
                        should_clear = True
                        reason = "非tier-1有箱但tier-1为空 (Rule 24)"
                else:  # 初始在铁路，不能有 second_position
                    should_clear = True
                    reason = "N1/M1 初始在铁路"
            elif ct in ('N2', 'M2'):
                if not is_port_fp:  # 初始在铁路
                    if not is_port_sp:  # second_position 也在铁路，违反规则
                        should_clear = True
                        reason = "N2/M2 second_position 在铁路"
                    elif sp[2] == 1:  # second_position 在港口的 tier-1
                        # M2在铁路区的第二箱位可以在港口tier-1
                        # 检查是否有位置冲突（同一位置同一时间有两个容器）
                        pos_ok = True
                        for c2, cal in solution.first_position.items():
                            if cal == sp and c2 != c:
                                arr2 = solution.arrival_time.get(c2, 0)
                                decal = solution.departure_time.get(c2, 100)
                                if sarr < decal and sdep > arr2:
                                    pos_ok = False
                                    break
                        if not pos_ok:
                            should_clear = True
                            reason = "N2/M2 second_position 在 tier-1 与first_position时间冲突"
                    elif same_stack_first:
                        # 同一栈的 tier-1 有其他箱的 first_position，需要检查时间覆盖
                        other_arr = solution.arrival_time.get(same_stack_first, 0)
                        other_dep = solution.departure_time.get(same_stack_first, 100)
                        # Rule 24: T_up ⊆ T_low，即 sarr >= other_arr 且 sdep <= other_dep
                        if not (sarr >= other_arr - 0.01 and sdep <= other_dep + 0.01):
                            should_clear = True
                            reason = f"second_position 时间与同栈 {same_stack_first} 不覆盖"
                    elif tier1_empty:
                        # 非tier-1有箱但tier-1为空，违反Rule 24
                        should_clear = True
                        reason = "非tier-1有箱但tier-1为空 (Rule 24)"
                else:  # 初始在港口，不能有 second_position
                    should_clear = True
                    reason = "N2/M2 初始在港口"
            
            if should_clear:
                # 【2026-05-24 改进】保护为 tier-2 提供覆盖的 N 型 second_position
                # 【2026-05-25 增强】也保护M型second_position，避免过度清理
                skip_delete = False
                
                # 检查该 second_position 的删除是否会导致同栈 tier-2+ 悬空
                if sp[2] == 1:
                    # 该 second_position 在 tier-1，检查同栈 tier-2+ 是否有容器依赖它
                    for c2, cal in list(solution.first_position.items()):
                        if cal[0] == sp[0] and cal[1] == sp[1] and cal[2] > 1:
                            # 同栈有 tier-2+ 的 first_position
                            c2_arr = solution.arrival_time.get(c2, 0)
                            c2_dep = solution.departure_time.get(c2, 100)
                            # 如果当前 second_position 的时间覆盖该 tier-2+ 容器
                            if sarr <= c2_arr + 0.01 and sdep >= c2_dep - 0.01:
                                skip_delete = True
                                reason += " [受保护: 为tier-2+提供覆盖]"
                                break
                    if not skip_delete:
                        for c2, cal in list(solution.second_position.items()):
                            if c2 == c:
                                continue
                            if cal[0] == sp[0] and cal[1] == sp[1] and cal[2] > 1:
                                # 同栈有 tier-2+ 的 second_position
                                c2_arr = solution.second_arrival_time.get(c2, 0)
                                c2_dep = solution.second_departure_time.get(c2, 100)
                                # 如果当前 second_position 的时间覆盖该 tier-2+ 容器
                                if sarr <= c2_arr + 0.01 and sdep >= c2_dep - 0.01:
                                    skip_delete = True
                                    reason += " [受保护: 为tier-2+ second提供覆盖]"
                                    break
                
                # 【2026-05-25 新增】保护M型second_position（避免过度清理）
                if ct in ('M1', 'M2') and not skip_delete:
                    # 检查是否是时间间隙导致的临时违反（如tier-1容器晚到）
                    # 如果是，尝试降级到tier-1而不是删除
                    if sp[2] == 2:
                        # M型second在tier-2，检查tier-1是否有其他M型second
                        tier1_pos = (sp[0], sp[1], 1)
                        tier1_has_other_m = False
                        for c2, cal in solution.second_position.items():
                            if c2 != c and cal == tier1_pos and c2[0] in ('M1', 'M2'):
                                tier1_has_other_m = True
                                break
                        
                        if not tier1_has_other_m:
                            # tier-1没有其他M型second，尝试降级
                            # 检查tier-1是否被占用
                            tier1_occupied = False
                            for c2, cal in solution.first_position.items():
                                if cal == tier1_pos:
                                    tier1_occupied = True
                                    # 检查时间是否兼容
                                    c2_arr = solution.arrival_time.get(c2, 0)
                                    c2_dep = solution.departure_time.get(c2, 100)
                                    if sarr >= c2_dep - 0.01 or sdep <= c2_arr + 0.01:
                                        # 时间不重叠，可以共存
                                        tier1_occupied = False
                                    break
                            for c2, cal in solution.second_position.items():
                                if c2 != c and cal == tier1_pos:
                                    tier1_occupied = True
                                    break
                            
                            if not tier1_occupied:
                                # 降级到tier-1
                                solution.second_position[c] = tier1_pos
                                print(f"  [cleanup降级] {c} second: {sp} → {tier1_pos} (避免删除M型second)")
                                changed = True
                                skip_delete = True
                
                if not skip_delete:
                    del solution.second_position[c]
                    changed = True
                else:
                    print(f"  [cleanup保护] 保留 {c} 的second_position {sp}: {reason}")
        
        return changed
    
    def _repair_tier_time_overstay(self, solution: Any) -> bool:
        """
        修复 tier-2/3 容器超出下层 tier-1 时间覆盖的悬空问题。
        
        策略：对每个超过下层覆盖的 tier-2/3 容器，
        若其 departure > tier-1 departure，将其移到有空闲 tier-1 的其他栈。
        """
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        changed = False
        
        # 按栈分组
        stacks = {}
        for c, p in solution.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {'t1': [], 't2': []})
            if p[2] == 1:
                stacks[key]['t1'].append((c, 'first', solution.arrival_time.get(c, 0), solution.departure_time.get(c, 100)))
            else:
                stacks[key]['t2'].append((c, 'first', solution.arrival_time.get(c, 0), solution.departure_time.get(c, 100)))
        for c, p in solution.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {'t1': [], 't2': []})
            if p[2] == 1:
                stacks[key]['t1'].append((c, 'second', solution.second_arrival_time.get(c, 0), solution.second_departure_time.get(c, 100)))
            else:
                stacks[key]['t2'].append((c, 'second', solution.second_arrival_time.get(c, 0), solution.second_departure_time.get(c, 100)))
        
        # 找出所有超时的 tier-2/3 容器
        overstay_containers = []
        for key, info in stacks.items():
            if not info['t1'] or not info['t2']:
                continue
            for t2_c, t2_pt, t2_arr, t2_dep in info['t2']:
                # 找到覆盖时间最长的 tier-1
                max_t1_dep = max(t[3] for t in info['t1'])
                if t2_dep > max_t1_dep + 0.5:
                    # 超时！记录
                    is_locked = False
                    if t2_pt == 'first' and solution.container_type_map.get(t2_c, {}).get('locked_first'):
                        is_locked = True
                    if not is_locked:
                        overstay_containers.append((t2_c, t2_pt, t2_arr, t2_dep, key))
        
        if not overstay_containers:
            return False
        
        # 对每个超时容器，找空闲的 tier-1 位置
        occupied = set(solution.first_position.values())
        for t2_c, t2_pt, t2_arr, t2_dep, old_key in overstay_containers:
            if t2_c not in solution.first_position and t2_pt == 'first':
                continue
            if t2_pt == 'second' and t2_c not in solution.second_position:
                continue
            
            # 获取当前位置
            if t2_pt == 'first':
                cur_pos = solution.first_position[t2_c]
            else:
                cur_pos = solution.second_position.get(t2_c)
            if cur_pos is None:
                continue
            
            # 在所有堆场找空闲的 tier-1
            found = False
            for yi in range(1, 9):
                if found: break
                for j in range(1, 5 if yi <= 4 else 3):
                    t1_pos = (yi, j, 1)
                    if t1_pos in occupied:
                        continue
                    if t1_pos == cur_pos:
                        continue
                    # 找到空闲 tier-1
                    if t2_pt == 'first':
                        solution.first_position[t2_c] = t1_pos
                        # 约束(6): N2移到港口，删除second_position
                        if t2_c[0] == 'N2' and t1_pos[0] <= 4:
                            if t2_c in solution.second_position:
                                del solution.second_position[t2_c]
                                if t2_c in solution.second_arrival_time:
                                    del solution.second_arrival_time[t2_c]
                                if t2_c in solution.second_departure_time:
                                    del solution.second_departure_time[t2_c]
                    else:
                        solution.second_position[t2_c] = t1_pos
                    found = True
                    changed = True
                    occupied.add(t1_pos)
                    break
        
        return changed
