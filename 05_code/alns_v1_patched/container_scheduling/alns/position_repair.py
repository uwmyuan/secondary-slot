from solution import Solution
from typing import Any, Tuple, List, Optional
import random


class PositionRepairMixin:
    def _repair_position_state_violations(self, solution: Solution) -> bool:
        changed = False
        # 多轮尝试以解决连锁反应
        for _ in range(5):  # 减少迭代次数避免卡住
            loop_changed = False
            # 1. 修复箱位唯一性（同一时刻两个箱在同一位）
            loop_changed |= self._repair_position_uniqueness(solution)
            # 2. 修复垂直堆叠（悬空）
            loop_changed |= self._repair_vertical_stacking_violations(solution)
            # 3. 修复同时刻操作互斥
            loop_changed |= self._repair_simultaneous_stack_ops(solution)
            # 4. 修复时间重叠冲突（限制迭代次数避免无限循环）
            loop_changed |= self._repair_time_overlap_conflicts(solution)
            
            if loop_changed:
                changed = True
            else:
                break
        return changed

    def _repair_position_uniqueness(self, solution: Solution) -> bool:
        changed = False
        # 统计每个位置在整个时间段内的占用（简单全局排他，Rule 21 的子集）
        pos_map = {} # pos -> list of containers
        for c, p in solution.first_position.items():
            pos_map.setdefault(p, []).append((c, 'first'))
        for c, p in solution.second_position.items():
            pos_map.setdefault(p, []).append((c, 'second'))
            
        for pos, occupants in pos_map.items():
            if len(occupants) > 1:
                # 冲突！保留第一个，移动其他的
                # 优先保留 locked 或 first_position
                occupants.sort(key=lambda x: (solution.container_type_map.get(x[0], {}).get('locked_first', False), x[1]=='first'), reverse=True)
                for i in range(1, len(occupants)):
                    c, ptype = occupants[i]
                    if ptype == 'first' and solution.container_type_map.get(c, {}).get('locked_first'):
                        continue # 不能动
                    alt = self._find_alternative_position(solution, c, ptype, pos)
                    if alt:
                        # 验证新位置的时间窗可行性
                        t_arr = solution.arrival_time.get(c, 0.0)
                        t_dep = solution.departure_time.get(c, 100.0)
                        if ptype == 'second':
                            t_arr = solution.second_arrival_time.get(c, 0.0)
                            t_dep = solution.second_departure_time.get(c, 100.0)
                        alt_ok = True
                        for c_check, p_check in solution.first_position.items():
                            if c_check == c: continue
                            if p_check == alt:
                                a2 = solution.arrival_time.get(c_check, 0.0)
                                d2 = solution.departure_time.get(c_check, 100.0)
                                if not (t_dep + 0.01 < a2 or d2 + 0.01 < t_arr):
                                    alt_ok = False
                                    break
                        if alt_ok:
                            for c_check, p_check in solution.second_position.items():
                                if c_check == c: continue
                                if p_check == alt:
                                    a2 = solution.second_arrival_time.get(c_check, 0.0)
                                    d2 = solution.second_departure_time.get(c_check, 100.0)
                                    if not (t_dep + 0.01 < a2 or d2 + 0.01 < t_arr):
                                        alt_ok = False
                                        break
                        if not alt_ok:
                            continue
                        ctype = c[0]
                        is_port = alt[0] <= 4
                        should_clear_second = False
                        if ptype == 'first':
                            solution.first_position[c] = alt
                            # 约束(6): N2移到港口，删除second_position
                            if ctype == 'N2' and is_port and c in solution.second_position:
                                del solution.second_position[c]
                                if c in solution.second_arrival_time:
                                    del solution.second_arrival_time[c]
                                if c in solution.second_departure_time:
                                    del solution.second_departure_time[c]
                        else:
                            solution.second_position[c] = alt
                            # N1/M1 的 second_position 不能在港口，N2/M2 不能在铁路
                            if ctype in ('N1', 'M1') and is_port:
                                should_clear_second = True
                            elif ctype in ('N2', 'M2') and not is_port:
                                should_clear_second = True
                        if should_clear_second and c in solution.second_position:
                            del solution.second_position[c]
                        changed = True
        return changed

    def _repair_vertical_stacking_violations(self, solution: Solution) -> bool:
        """修复 Rule 24: 下层为空但上层被占用"""
        changed = False
        # 多轮修复
        for _ in range(10):
            loop_changed = False
            # 按 (yard_type, i, j) 分组 - 区分港口和铁路箱场
            stacks = {}
            for c, p in solution.first_position.items():
                if p[0] <= 4:
                    key = ('P', p[0], p[1])
                else:
                    key = ('R', p[0] - 4, p[1])
                stacks.setdefault(key, {})[p[2]] = (c, 'first')
            for c, p in solution.second_position.items():
                if p[0] <= 4:
                    key = ('P', p[0], p[1])
                else:
                    key = ('R', p[0] - 4, p[1])
                stacks.setdefault(key, {})[p[2]] = (c, 'second')
                
            for (yard_type, i, j), layers in stacks.items():
                def make_pos(tier):
                    if yard_type == 'P':
                        return (i, j, tier)
                    else:
                        return (i + 4, j, tier)
                
                if 2 in layers and 1 not in layers:
                    # 只有第2层有箱，第1层空
                    c, ptype = layers[2]
                    ctype = c[0]
                    new_pos = make_pos(1)
                    is_port = new_pos[0] <= 4
                    
                    should_clear = False
                    if ptype == 'second':
                        if ctype in ('N1', 'M1') and is_port:
                            should_clear = True
                        elif ctype in ('N2', 'M2') and not is_port:
                            should_clear = True
                    
                    if should_clear:
                        if c in solution.second_position:
                            del solution.second_position[c]
                        loop_changed = True
                    else:
                        # 检查 new_pos 是否已被其他箱占用（同位置时间冲突）
                        # 如果 tier-1 位置没被占用，直接下移
                        if ptype == 'first':
                            solution.first_position[c] = new_pos
                        else:
                            solution.second_position[c] = new_pos
                        loop_changed = True
                elif 2 in layers and 1 in layers:
                    # 都有箱，检查时间段重叠（Rule 24 要求 T_up 包含于 T_low）
                    up_c, up_ptype = layers[2]
                    low_c, low_ptype = layers[1]
                    
                    # 获取时间
                    def get_times(cc, pt):
                        if pt == 'first': return solution.arrival_time.get(cc, 0), solution.departure_time.get(cc, 100)
                        return solution.second_arrival_time.get(cc, 0), solution.second_departure_time.get(cc, 100)
                    
                    up_arr, up_dep = get_times(up_c, up_ptype)
                    low_arr, low_dep = get_times(low_c, low_ptype)
                    
                    # Rule 24 核心：上层到达必须 >= 下层到达，上层离开必须 <= 下层离开
                    needs_fix = up_arr < low_arr - 0.5 or up_dep > low_dep + 0.5
                    
                    if needs_fix:
                        is_up_locked = up_ptype == 'first' and solution.container_type_map.get(up_c, {}).get('locked_first', False)
                        
                        # 方案1: 移动上层箱到其他空闲的 tier-1 位置
                        if not is_up_locked:
                            moved = self._try_move_to_better_stack(solution, up_c, up_ptype, make_pos(2))
                            if moved:
                                loop_changed = True
                                continue
                        
                        # 方案2: 调整时间（最后的手段）
                        is_low_locked = low_ptype == 'first' and solution.container_type_map.get(low_c, {}).get('locked_first', False)
                        
                        if up_dep > low_dep + 0.5:
                            # 尝试延后下层离开时间
                            if not is_low_locked:
                                new_low_dep = up_dep
                                if low_ptype == 'first':
                                    solution.departure_time[low_c] = new_low_dep
                                else:
                                    solution.second_departure_time[low_c] = new_low_dep
                                loop_changed = True
                            # 或提前上层离开时间
                            elif not is_up_locked:
                                new_up_dep = low_dep
                                if up_ptype == 'first':
                                    solution.departure_time[up_c] = new_up_dep
                                else:
                                    solution.second_departure_time[up_c] = new_up_dep
                                loop_changed = True
                        
                        if up_arr < low_arr - 0.5 and not is_up_locked:
                            new_up_arr = low_arr + 1.0
                            if up_ptype == 'first':
                                solution.arrival_time[up_c] = new_up_arr
                            else:
                                solution.second_arrival_time[up_c] = new_up_arr
                            loop_changed = True
            
            if loop_changed:
                changed = True
            else:
                break
        return changed

    def _repair_simultaneous_stack_ops(self, solution: Solution) -> bool:
        """修复 Rule 23: 同栈同时刻多操作"""
        changed = False
        for _ in range(5):
            loop_changed = False
            stacks = {}
            for c, p in solution.first_position.items():
                # 区分港口和铁路箱场
                if p[0] <= 4:  # 港口
                    k = ('P', p[0], p[1])
                else:  # 铁路
                    k = ('R', p[0] - 4, p[1])
                stacks.setdefault(k, []).append({
                    'c': c, 'tier': p[2], 'type': 'first',
                    'arr': solution.arrival_time.get(c, 0.0),
                    'dep': solution.departure_time.get(c, 100.0)
                })
            for c, p in solution.second_position.items():
                # 区分港口和铁路箱场
                if p[0] <= 4:  # 港口
                    k = ('P', p[0], p[1])
                else:  # 铁路
                    k = ('R', p[0] - 4, p[1])
                stacks.setdefault(k, []).append({
                    'c': c, 'tier': p[2], 'type': 'second',
                    'arr': solution.second_arrival_time.get(c, 0.0),
                    'dep': solution.second_departure_time.get(c, 100.0)
                })

            for key, items in stacks.items():
                if len(items) <= 1: continue
                from collections import defaultdict
                t_groups = defaultdict(list)
                for it in items:
                    if it['arr'] > 0.5: t_groups[round(it['arr'], 2)].append(('arr', it))
                    if it['dep'] < 99.0: t_groups[round(it['dep'], 2)].append(('dep', it))
                
                for t, group in t_groups.items():
                    if len(group) > 1:
                        # 冲突！移走其中一个（非锁定的）
                        # 优先移动 tier=2 的
                        group.sort(key=lambda x: x[1]['tier'], reverse=True)
                        for op, it in group:
                            if it['type'] == 'first' and solution.container_type_map.get(it['c'], {}).get('locked_first'):
                                continue
                            # 构建位置元组: (yard_idx, j, tier)
                            # key 格式: ('P', i, j) 或 ('R', i, j)
                            if key[0] == 'P':
                                yard_idx = key[1]  # i = 1-4
                            else:  # 'R'
                                yard_idx = key[1] + 4  # i = 5-8
                            alt = self._find_alternative_position(solution, it['c'], it['type'], (yard_idx, key[2], it['tier']))
                            if alt:
                                ctype = it['c'][0]
                                is_port = alt[0] <= 4
                                # 检查箱类型和位置是否匹配
                                should_clear_second = False
                                if it['type'] == 'first':
                                    solution.first_position[it['c']] = alt
                                    # 约束(6): N2移到港口，删除second_position
                                    if ctype == 'N2' and is_port and it['c'] in solution.second_position:
                                        del solution.second_position[it['c']]
                                        if it['c'] in solution.second_arrival_time:
                                            del solution.second_arrival_time[it['c']]
                                        if it['c'] in solution.second_departure_time:
                                            del solution.second_departure_time[it['c']]
                                else:
                                    solution.second_position[it['c']] = alt
                                    # N1/M1 的 second_position 不能在港口，N2/M2 不能在铁路
                                    if ctype in ('N1', 'M1') and is_port:
                                        should_clear_second = True
                                    elif ctype in ('N2', 'M2') and not is_port:
                                        should_clear_second = True
                                if should_clear_second and it['c'] in solution.second_position:
                                    del solution.second_position[it['c']]
                                loop_changed = changed = True
                                break
                        if loop_changed: break
                if loop_changed: break
            if not loop_changed: break
        return changed

    def _find_alternative_position(self, solution: Solution, container, ptype, current_pos) -> Optional[Tuple[int, int, int]]:
        """为冲突的集装箱寻找另一个合法位置"""
        ctype = container[0]
        # 确定目标堆场范围
        if (ctype in ('N1', 'M1') and ptype == 'second') or (ctype in ('N1', 'M1') and ptype == 'first' and current_pos[0] > 4):
            yards = [5, 6, 7, 8]
        elif (ctype in ('N2', 'M2') and ptype == 'second') or (ctype in ('N2', 'M2') and ptype == 'first' and current_pos[0] <= 4):
            yards = [1, 2, 3, 4]
        else:
            # 这里的逻辑应与 Rule 4/5 一致
            yards = [1, 2, 3, 4, 5, 6, 7, 8]
            
        forbidden = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        if current_pos in forbidden: forbidden.remove(current_pos)
        
        oid = solution.container_type_map.get(container, {}).get('original_id', container[1])
        
        # 调用绠楁硶绫荤殑 _find_valid_positions (PositionRepairMixin 期待宿主提供此方法)
        if hasattr(self, '_find_valid_positions'):
            # 特别注意：如果是为了解决垂直堆叠而寻找新位置，我们应优先选 tier-1
            avail = self._find_valid_positions(solution, yards, forbidden, ctype, oid)
            if avail:
                # 随机选一个以增加多样性
                return random.choice(avail[:min(5, len(avail))])
        return None

    def _repair_time_overlap_conflicts(self, solution: Solution) -> bool:
        """修复时间重叠导致的箱位冲突：
        当两个集装箱在同一位置的时间窗口重叠时，移动其中一个。
        迭代修复直到没有更多冲突或达到最大迭代次数。
        """
        changed = False
        max_total_moves = 30  # 限制总移动次数
        total_moves = 0
        
        for _outer in range(20):  # 最多20轮迭代
            loop_changed = False
            
            # 收集所有位置占用情况
            pos_occupancy = {}  # pos -> list of (container, start_time, end_time, ptype)
            
            for c, p in solution.first_position.items():
                arr = solution.arrival_time.get(c, 0.0)
                dep = solution.departure_time.get(c, 100.0)
                pos_occupancy.setdefault(p, []).append((c, arr, dep, 'first'))
            
            for c, p in solution.second_position.items():
                arr = solution.second_arrival_time.get(c, 0.0)
                dep = solution.second_departure_time.get(c, 100.0)
                pos_occupancy.setdefault(p, []).append((c, arr, dep, 'second'))
            
            # 检查每个位置的时间重叠
            for pos, occupants in pos_occupancy.items():
                if len(occupants) <= 1:
                    continue
                
                # 按开始时间排序
                occupants.sort(key=lambda x: x[1])
                
                # 检查所有两两组合
                found_conflict = False
                for i in range(len(occupants)):
                    if found_conflict:
                        break
                    for j in range(i + 1, len(occupants)):
                        c1, arr1, deinst, ptype1 = occupants[i]
                        c2, arr2, decal, ptype2 = occupants[j]
                        
                        # 检查时间是否重叠（考虑容差）
                        if not (deinst + 0.01 < arr2 or decal + 0.01 < arr1):
                            # 时间重叠！需要移动其中一个
                            # 优先移动非 locked 的、second_position 的
                            move_first = False
                            if ptype1 == 'first' and solution.container_type_map.get(c1, {}).get('locked_first'):
                                move_first = False  # c1 不能动，移动 c2
                            elif ptype2 == 'first' and solution.container_type_map.get(c2, {}).get('locked_first'):
                                move_first = True  # c2 不能动，移动 c1
                            elif ptype1 == 'second':
                                move_first = True
                            elif ptype2 == 'second':
                                move_first = False
                            else:
                                # 两者都是 first，移动 tier 更高的
                                tier1 = solution.first_position[c1][2]
                                tier2 = solution.first_position[c2][2]
                                move_first = tier1 > tier2
                            
                            target_c = c1 if move_first else c2
                            target_ptype = ptype1 if move_first else ptype2
                            
                            # 寻找替代位置
                            alt = self._find_alternative_position(solution, target_c, target_ptype, pos)
                            if alt:
                                # 验证新位置的时间窗可行性：检查是否与其他容器时间重叠
                                alt_conflict = False
                                t_arr = solution.arrival_time.get(target_c, 0.0)
                                t_dep = solution.departure_time.get(target_c, 100.0)
                                if target_ptype == 'second':
                                    t_arr = solution.second_arrival_time.get(target_c, 0.0)
                                    t_dep = solution.second_departure_time.get(target_c, 100.0)
                                for c_alt, p_alt in solution.first_position.items():
                                    if c_alt == target_c:
                                        continue
                                    if p_alt == alt:
                                        a2 = solution.arrival_time.get(c_alt, 0.0)
                                        d2 = solution.departure_time.get(c_alt, 100.0)
                                        if not (t_dep + 0.01 < a2 or d2 + 0.01 < t_arr):
                                            alt_conflict = True
                                            break
                                if not alt_conflict:
                                    for c_alt, p_alt in solution.second_position.items():
                                        if c_alt == target_c:
                                            continue
                                        if p_alt == alt:
                                            a2 = solution.second_arrival_time.get(c_alt, 0.0)
                                            d2 = solution.second_departure_time.get(c_alt, 100.0)
                                            if not (t_dep + 0.01 < a2 or d2 + 0.01 < t_arr):
                                                alt_conflict = True
                                                break
                                if alt_conflict:
                                    continue
                                ctype = target_c[0]
                                is_port = alt[0] <= 4
                                should_clear = False
                                
                                if target_ptype == 'first':
                                    solution.first_position[target_c] = alt
                                    # 约束(6): N2移到港口，删除second_position
                                    if ctype == 'N2' and is_port and target_c in solution.second_position:
                                        del solution.second_position[target_c]
                                        if target_c in solution.second_arrival_time:
                                            del solution.second_arrival_time[target_c]
                                        if target_c in solution.second_departure_time:
                                            del solution.second_departure_time[target_c]
                                else:
                                    solution.second_position[target_c] = alt
                                    # 检查类型匹配
                                    if ctype in ('N1', 'M1') and is_port:
                                        should_clear = True
                                    elif ctype in ('N2', 'M2') and not is_port:
                                        should_clear = True
                                
                                if should_clear and target_c in solution.second_position:
                                    del solution.second_position[target_c]
                                
                                changed = True
                                loop_changed = True
                                found_conflict = True
                                total_moves += 1
                                break
                
                if loop_changed:
                    # 找到并修复了一个冲突，重建 pos_occupancy 并继续
                    break
            
            if not loop_changed or total_moves >= max_total_moves:
                # 本轮没有修复任何冲突，或达到最大移动次数
                break
        
        return changed

    def get_container_type(self, c): return c[0]

    def _try_move_to_better_stack(self, solution: Solution, container, ptype, current_pos) -> bool:
        """尝试将集装箱移动到另一个更合适的栈位，确保不违反 Rule 24"""
        ctype = container[0]
        is_port_container = ctype in ('N2', 'M2')  # N2/M2 应在港口
        
        # 获取当前时间
        if ptype == 'first':
            c_arr = solution.arrival_time.get(container, 0)
            c_dep = solution.departure_time.get(container, 100)
        else:
            c_arr = solution.second_arrival_time.get(container, 0)
            c_dep = solution.second_departure_time.get(container, 100)
        
        # 收集所有已占用的位置
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # 寻找可用的 tier-1 位置（最好不用 tier-2）
        best_pos = None
        best_score = float('inf')
        
        # 确定搜索范围
        if is_port_container:
            yard_range = range(1, 5)  # 港口
        else:
            yard_range = range(5, 9)  # 铁路
        
        # Phase 1: 扫描 FREE tier-1 positions（现有逻辑）
        for yard_id in yard_range:
            for j in range(1, 5) if yard_id <= 4 else range(1, 3):
                max_tier = self.port_tiers if yard_id <= 4 else self.rail_tiers
                for k in range(1, max_tier + 1):  # 优先 tier-1
                    pos = (yard_id, j, k)
                    if pos == current_pos:
                        continue
                    if pos in occupied:
                        continue
                    
                    # 如果是非tier-1，检查同栈 tier-1 是否有箱且离开时间更晚
                    if k != 1:
                        tier1_pos = (yard_id, j, 1)
                        tier1_container = None
                        tier1_ptype = None
                        for c, p in solution.first_position.items():
                            if p == tier1_pos:
                                tier1_container = c
                                tier1_ptype = 'first'
                                break
                        if tier1_container is None:
                            for c, p in solution.second_position.items():
                                if p == tier1_pos:
                                    tier1_container = c
                                    tier1_ptype = 'second'
                                    break
                        
                        if tier1_container is None:
                            continue  # tier-1 没箱，不能用 tier-2
                        
                        # 检查 tier-1 的离开时间是否晚于 tier-2 的离开时间
                        if tier1_ptype == 'first':
                            t1_dep = solution.departure_time.get(tier1_container, 0)
                        else:
                            t1_dep = solution.second_departure_time.get(tier1_container, 0)
                        
                        if t1_dep < c_dep:
                            continue  # tier-1 的箱会先离开，不能用
                    
                    # 评分：优先 tier-1，然后距离目标
                    score = (k * 100) + abs(yard_id - current_pos[0]) + abs(j - current_pos[1])
                    if score < best_score:
                        best_score = score
                        best_pos = pos
        
        # Phase 2: 如果无空闲位置，检查 OCCUPIED tier-1 的时间复用可能性
        # 条件：占用者离开时间 <= 本容器到达时间，或本容器离开 <= 占用者到达
        if best_pos is None:
            for yard_id in yard_range:
                for j in range(1, 5) if yard_id <= 4 else range(1, 3):
                    pos = (yard_id, j, 1)  # 只检查 tier-1
                    if pos == current_pos:
                        continue
                    # 找到占用该位置的容器
                    occupant = None
                    occ_type = None
                    for c, p in solution.first_position.items():
                        if p == pos:
                            occupant = c
                            occ_type = 'first'
                            break
                    if occupant is None:
                        for c, p in solution.second_position.items():
                            if p == pos:
                                occupant = c
                                occ_type = 'second'
                                break
                    if occupant is None:
                        continue
                    # 不能动 locked 容器
                    if solution.container_type_map.get(occupant, {}).get('locked_first', False):
                        continue
                    # 获取占用者的时间窗
                    if occ_type == 'first':
                        occ_arr = solution.arrival_time.get(occupant, 0)
                        occ_dep = solution.departure_time.get(occupant, 100)
                    else:
                        occ_arr = solution.second_arrival_time.get(occupant, 0)
                        occ_dep = solution.second_departure_time.get(occupant, 100)
                    # 检查时间窗是否不重叠（可以复用）
                    # 条件：占用者在 c_arr 前离开，或占用者在 c_dep 后到达
                    if c_arr >= occ_dep + 0.01 or occ_arr >= c_dep + 0.01:
                        # 时间窗不重叠，可以复用！
                        score = abs(yard_id - current_pos[0]) + abs(j - current_pos[1])
                        if score < best_score:
                            best_score = score
                            best_pos = pos
        
        if best_pos:
            if ptype == 'first':
                solution.first_position[container] = best_pos
                # 约束(6): N2移到港口，删除second_position
                if ctype == 'N2' and best_pos[0] <= 4 and container in solution.second_position:
                    del solution.second_position[container]
                    if container in solution.second_arrival_time:
                        del solution.second_arrival_time[container]
                    if container in solution.second_departure_time:
                        del solution.second_departure_time[container]
            else:
                solution.second_position[container] = best_pos
                # 检查类型匹配
                is_port_new = best_pos[0] <= 4
                if ctype in ('N1', 'M1') and is_port_new:
                    del solution.second_position[container]
                    return True
                elif ctype in ('N2', 'M2') and not is_port_new:
                    del solution.second_position[container]
                    return True
            return True
        
        return False
