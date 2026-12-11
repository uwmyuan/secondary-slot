#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
铁水联运集装箱箱位指派和转运调度 ALNS 算法 - Vertical Stacking算子

从 main.py 重构提取。
"""

def fix_vertical_stacking_main(alns, sol, data):
    """
    主动修复垂直堆叠约束(24)：
    - 对于任意层k>1，如果第k层被占用，则第k-1层必须被占用且时间覆盖第k层
    - 支持任意层数（K1/K2可能为3层或更多）
    - 处理时间轴上的动态悬空（中间时间段下层离开导致上层悬空）
    """
    changed = True
    iteration = 0
    max_iterations = 100
    C = float(data.get('C', 2))
    v = float(data.get('v', 6))
    port_tiers = max(data.get('K1', [1, 2]))
    rail_tiers = max(data.get('K2', [1, 2]))
    print(f"  [堆叠修复] 港口层数={port_tiers}, 铁路层数={rail_tiers}")
    
    def get_max_tier(yard_id):
        return port_tiers if yard_id <= 4 else rail_tiers
    
    while changed and iteration < max_iterations:
        changed = False
        iteration += 1
        
        # 按栈位分组 (yard_id, j) -> {tier: [(container, ptype, pos)]}
        stacks = {}
        for c, p in sol.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {})
            tier = p[2]
            stacks[key].setdefault(tier, []).append((c, 'first', p))
        
        for c, p in sol.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {})
            tier = p[2]
            stacks[key].setdefault(tier, []).append((c, 'second', p))
        
        # 处理每个栈位
        for key, tiers in stacks.items():
            yard_id, j = key
            max_tier = get_max_tier(yard_id)
            
            # ===== 从高层到低层检查每一层 =====
            for tier in range(max_tier, 1, -1):  # 从最高层到第2层
                if tier not in tiers:
                    continue  # 当前层没有箱
                
                lower_tier = tier - 1
                
                # 调试输出
                has_lower = lower_tier in tiers and tiers[lower_tier]
                if not has_lower:
                    up_c, up_ptype, up_pos = tiers[tier][0]
                    print(f"    [堆叠] 栈位({yard_id},{j}): tier-{tier}={up_c}/{up_ptype} 但tier-{lower_tier}为空 - 尝试修复")
                
                # 情况1: 当前层有箱但下层为空 -> 必须修复
                if lower_tier not in tiers or not tiers[lower_tier]:
                    for c, ptype, pos in tiers[tier]:
                        # 优先策略：将当前层移到下层
                        new_pos = (yard_id, j, lower_tier)
                        
                        # 检查下层是否被占用
                        lower_occupied = False
                        for c2, cal in sol.first_position.items():
                            if cal == new_pos:
                                lower_occupied = True
                                break
                        for c2, cal in sol.second_position.items():
                            if cal == new_pos:
                                lower_occupied = True
                                break
                        
                        if not lower_occupied:
                            # 可以移到下层
                            if ptype == 'first':
                                sol.first_position[c] = new_pos
                            else:
                                sol.second_position[c] = new_pos
                            changed = True
                        else:
                            # 下层被占用，尝试移到其他栈位的tier-1
                            moved = _move_container_to_available_tier1(sol, c, ptype, yard_id, j, data, C, v)
                            if moved:
                                changed = True
                            elif ptype == 'second':
                                # 如果还是找不到位置，删除这个集装箱的second_position
                                if c in sol.second_position:
                                    del sol.second_position[c]
                                    changed = True
                
                # 情况2: 当前层和下层都有箱，检查时间覆盖
                elif lower_tier in tiers and tiers[lower_tier]:
                    for up_c, up_ptype, up_pos in tiers[tier]:
                        # 获取当前层的时间
                        if up_ptype == 'first':
                            up_arr = sol.arrival_time.get(up_c, 0)
                            up_dep = sol.departure_time.get(up_c, 100)
                        else:
                            up_arr = sol.second_arrival_time.get(up_c, 0)
                            up_dep = sol.second_departure_time.get(up_c, 100)
                        
                        # 找能覆盖当前层的下层箱
                        best_low = None
                        best_coverage = -1
                        
                        for low_c, low_ptype, low_pos in tiers[lower_tier]:
                            if low_ptype == 'first':
                                low_arr = sol.arrival_time.get(low_c, 0)
                                low_dep = sol.departure_time.get(low_c, 100)
                            else:
                                low_arr = sol.second_arrival_time.get(low_c, 0)
                                low_dep = sol.second_departure_time.get(low_c, 100)
                            
                            # 计算覆盖程度
                            coverage = min(up_dep, low_dep) - max(up_arr, low_arr)
                            if coverage > best_coverage:
                                best_coverage = coverage
                                best_low = (low_c, low_ptype, low_arr, low_dep)
                        
                        # 如果覆盖不足，延长下层的departure
                        if best_low and best_coverage < (up_dep - up_arr):
                            low_c, low_ptype, low_arr, low_dep = best_low
                            new_low_dep = up_dep + 1
                            
                            # 检查是否超出时间窗
                            ctype = low_c[0]
                            oid = sol.container_type_map[low_c].get('original_id', low_c[1])
                            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                            L = float(data.get(l_key, {}).get(oid, 100.0))
                            
                            if new_low_dep < L:
                                if low_ptype == 'first':
                                    sol.departure_time[low_c] = new_low_dep
                                else:
                                    sol.second_departure_time[low_c] = new_low_dep
                                changed = True
                            else:
                                # 无法延长，尝试移动上层箱
                                is_up_locked = up_ptype == 'first' and sol.container_type_map.get(up_c, {}).get('locked_first', False)
                                if not is_up_locked:
                                    moved = _move_container_to_available_tier1(sol, up_c, up_ptype, yard_id, j, data, C, v)
                                    if moved:
                                        changed = True
                        
                        # 情况3: 检查时间轴上的动态悬空
                        # 下层先离开，上层还在
                        for low_c, low_ptype, low_pos in tiers[lower_tier]:
                            if low_ptype == 'first':
                                low_arr = sol.arrival_time.get(low_c, 0)
                                low_dep = sol.departure_time.get(low_c, 100)
                            else:
                                low_arr = sol.second_arrival_time.get(low_c, 0)
                                low_dep = sol.second_departure_time.get(low_c, 100)
                            
                            # 检查是否存在中间悬空
                            if low_dep < up_dep - 0.5 and low_dep > up_arr + 0.5:
                                # 发现悬空！优先延长下层departure
                                is_low_locked = low_ptype == 'first' and sol.container_type_map.get(low_c, {}).get('locked_first', False)
                                
                                fixed = False
                                if not is_low_locked:
                                    new_low_dep = up_dep + 1
                                    ctype = low_c[0]
                                    oid = sol.container_type_map[low_c].get('original_id', low_c[1])
                                    l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                                    L = float(data.get(l_key, {}).get(oid, 100.0))
                                    
                                    if new_low_dep < L:
                                        if low_ptype == 'first':
                                            sol.departure_time[low_c] = new_low_dep
                                        else:
                                            sol.second_departure_time[low_c] = new_low_dep
                                        changed = True
                                        fixed = True
                                
                                if not fixed:
                                    # 尝试方案B: 提前上层离开时间
                                    is_up_locked = up_ptype == 'first' and sol.container_type_map.get(up_c, {}).get('locked_first', False)
                                    if not is_up_locked:
                                        new_up_dep = low_dep - 1
                                        if new_up_dep > up_arr:
                                            if up_ptype == 'first':
                                                sol.departure_time[up_c] = new_up_dep
                                            else:
                                                sol.second_departure_time[up_c] = new_up_dep
                                            changed = True
                                            fixed = True
                                
                                if not fixed:
                                    # 尝试方案C: 移动上层到其他位置
                                    is_up_locked = up_ptype == 'first' and sol.container_type_map.get(up_c, {}).get('locked_first', False)
                                    if not is_up_locked:
                                        moved = _move_container_to_available_tier1(sol, up_c, up_ptype, yard_id, j, data, C, v)
                                        if moved:
                                            changed = True
                                            fixed = True
                                
                                if not fixed:
                                    # 尝试方案D: 移动下层到其他位置（如果下层不是locked）
                                    if not is_low_locked:
                                        moved = _move_container_to_available_tier1(sol, low_c, low_ptype, yard_id, j, data, C, v)
                                        if moved:
                                            changed = True
    
    # 全部修复完成后，对移动过的集装箱重新计算时间
    alns._repair_time_calculation_violations(sol)
    
    return iteration



def _move_container_to_available_tier1(sol, container, ptype, current_yard, current_j, data, C, v):
    """将集装箱移动到同堆场或其他堆场的可用tier-1位置"""
    ctype = container[0]
    occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
    
    # 确定目标堆场范围
    if ptype == 'second':
        if ctype in ('N1', 'M1'):
            yards = [5, 6, 7, 8]
        else:
            yards = [1, 2, 3, 4]
    else:
        if ctype in ('N1', 'M1'):
            yards = list(range(1, 9))
        else:
            yards = list(range(1, 9))
    
    # 优先同yard的其他j
    for jj in [1, 2, 3, 4] if current_yard <= 4 else [1, 2]:
        if jj == current_j:
            continue
        np = (current_yard, jj, 1)
        if np not in occupied:
            if ptype == 'first':
                sol.first_position[container] = np
            else:
                sol.second_position[container] = np
            return True
    
    # 然后其他yard
    for yid in yards:
        if yid == current_yard:
            continue
        js = [1, 2, 3, 4] if yid <= 4 else [1, 2]
        for jj in js:
            np = (yid, jj, 1)
            if np not in occupied:
                if ptype == 'first':
                    sol.first_position[container] = np
                else:
                    sol.second_position[container] = np
                return True
    
    return False



def fix_specific_stacking_main(alns, sol, data):
    """
    针对所有3层堆叠违规的精确修复：
    扫描所有港口堆场的栈位，修复下层为空但上层被占用的问题
    """
    print("  [特定堆叠修复] 开始...")
    changed = False
    extended_containers = {}  # container -> (old_dep, new_dep, ptype)
    C = float(data.get('C', 2))
    v = float(data.get('v', 6))
    
    # 获取港口最大层数
    port_tiers = max(data.get('K1', [1, 2]))
    
    # 按栈位分组 (yard_id, j) -> {tier: [(container, ptype, pos)]}
    stacks = {}
    for c, p in sol.first_position.items():
        key = (p[0], p[1])
        stacks.setdefault(key, {})
        stacks[key].setdefault(p[2], []).append((c, 'first', p))
    
    for c, p in sol.second_position.items():
        key = (p[0], p[1])
        stacks.setdefault(key, {})
        stacks[key].setdefault(p[2], []).append((c, 'second', p))
    
    # 处理每个有问题的栈位
    for key, tiers in stacks.items():
        yard_id, j = key
        if yard_id > 4:
            continue  # 只处理港口堆场
        
        for tier in range(2, port_tiers + 1):  # 从tier-2开始检查
            if tier not in tiers:
                continue
            
            lower_tier = tier - 1
            
            # 检查下层是否有箱
            if lower_tier not in tiers or not tiers[lower_tier]:
                # 下层为空但上层有箱 - 违规！
                for up_c, up_ptype, up_pos in tiers[tier]:
                    print(f"    [堆叠修复] 违规: ({yard_id},{j},{lower_tier})空, ({yard_id},{j},{tier})被{up_c}占用")
                    
                    # 策略1: 将上层移下来（如果下层真的为空）
                    occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
                    np = (yard_id, j, lower_tier)
                    
                    if np not in occupied:
                        # 直接移下来
                        if up_ptype == 'first':
                            sol.first_position[up_c] = np
                        else:
                            sol.second_position[up_c] = np
                        # 保留 second_position（仅当仍在有效位置时）
                        if up_c in sol.second_position and up_ptype == 'first':
                            sp = sol.second_position[up_c]
                            if sp in occupied and sp != np:
                                # second_position 已被其他箱占用，删除
                                del sol.second_position[up_c]
                        changed = True
                        print(f"      将{up_c}从tier-{tier}移到tier-{lower_tier}")
                    else:
                        # 策略2: 找其他可用位置（优先tier-1）
                        moved = False
                        
                        # 先尝试同yard的其他j
                        for jj in [1, 2, 3, 4]:
                            if jj == j:
                                continue
                            if moved:
                                break
                            for kk in range(1, port_tiers + 1):
                                ncal = (yard_id, jj, kk)
                                if ncal not in occupied:
                                    # 如果kk>1，检查下层是否有箱
                                    if kk > 1:
                                        lower_ncal = (yard_id, jj, kk-1)
                                        if lower_ncal not in occupied:
                                            continue
                                    
                                    if up_ptype == 'first':
                                        sol.first_position[up_c] = ncal
                                    else:
                                        sol.second_position[up_c] = ncal
                                    # 保留 second_position（仅当仍在有效位置时）
                                    if up_c in sol.second_position and up_ptype == 'first':
                                        sp = sol.second_position[up_c]
                                        if sp in occupied and sp != ncal:
                                            del sol.second_position[up_c]
                                    moved = True
                                    changed = True
                                    print(f"      将{up_c}移到{ncal}")
                                    break
                        
                        # 如果同yard没有位置，尝试其他yard
                        if not moved:
                            for yid in [1, 2, 3, 4]:
                                if yid == yard_id or moved:
                                    break
                                for jj in [1, 2, 3, 4]:
                                    if moved:
                                        break
                                    for kk in range(1, port_tiers + 1):
                                        ncal = (yid, jj, kk)
                                        if ncal not in occupied:
                                            if kk > 1:
                                                lower_ncal = (yid, jj, kk-1)
                                                if lower_ncal not in occupied:
                                                    continue
                                            
                                            if up_ptype == 'first':
                                                sol.first_position[up_c] = ncal
                                            else:
                                                sol.second_position[up_c] = ncal
                                            # 保留 second_position（仅当仍在有效位置时）
                                            if up_c in sol.second_position and up_ptype == 'first':
                                                sp = sol.second_position[up_c]
                                                if sp in occupied and sp != ncal:
                                                    del sol.second_position[up_c]
                                            moved = True
                                            changed = True
                                            print(f"      将{up_c}移到{ncal}")
                                            break
                        
                        if not moved:
                            print(f"      警告: 无法为{up_c}找到可用位置")
            else:
                # 下层有箱，检查时间覆盖
                for up_c, up_ptype, up_pos in tiers[tier]:
                    up_arr = sol.arrival_time.get(up_c, 0) if up_ptype == 'first' else sol.second_arrival_time.get(up_c, 0)
                    up_dep = sol.departure_time.get(up_c, 100) if up_ptype == 'first' else sol.second_departure_time.get(up_c, 100)
                    
                    # 找覆盖最差的时间段
                    worst_low = None
                    worst_gap = -1
                    
                    for low_c, low_ptype, low_pos in tiers[lower_tier]:
                        low_arr = sol.arrival_time.get(low_c, 0) if low_ptype == 'first' else sol.second_arrival_time.get(low_c, 0)
                        low_dep = sol.departure_time.get(low_c, 100) if low_ptype == 'first' else sol.second_departure_time.get(low_c, 100)
                        
                        # 计算覆盖缺口
                        if low_dep < up_dep:
                            gap = up_dep - low_dep
                            if gap > worst_gap:
                                worst_gap = gap
                                worst_low = (low_c, low_ptype, low_dep)
                    
                    if worst_low and worst_gap > 0:
                        low_c, low_ptype, low_dep = worst_low
                        # 尝试延长下层departure
                        new_low_dep = up_dep + 1
                        
                        # 获取L值
                        ctype = low_c[0]
                        oid = sol.container_type_map[low_c].get('original_id', low_c[1])
                        l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
                        L = float(data.get(l_key, {}).get(oid, 100.0))
                        
                        # 计算formula值限制
                        dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                        if low_ptype == 'first':
                            low_c_pos = sol.first_position.get(low_c)
                        else:
                            low_c_pos = sol.second_position.get(low_c)
                        
                        if low_c_pos:
                            d_dst = alns._get_distance(low_c_pos, dst)
                            formula_dep = int(L) - 2
                        else:
                            formula_dep = int(L) - 2
                        
                        # 延长departure不能超过L值和formula值
                        if new_low_dep < L and new_low_dep <= formula_dep:
                            # 保存旧的departure
                            old_dep = sol.departure_time.get(low_c) if low_ptype == 'first' else sol.second_departure_time.get(low_c)
                            if low_ptype == 'first':
                                sol.departure_time[low_c] = new_low_dep
                            else:
                                sol.second_departure_time[low_c] = new_low_dep
                            changed = True
                            extended_containers[low_c] = (old_dep, new_low_dep, low_ptype)
                            print(f"      延长{low_c}的departure到{new_low_dep}以覆盖{up_c}（formula={formula_dep}）")
                        else:
                            # 无法延长，尝试移动上层（优先）
                            is_up_locked = sol.container_type_map.get(up_c, {}).get('locked_first', False)
                            moved = False
                            if not is_up_locked:
                                moved = _move_container_to_available_tier1(sol, up_c, up_ptype, yard_id, j, data, C, v)
                                if moved:
                                    changed = True
                                    print(f"      移动{up_c}到其他位置")
                            if is_up_locked or not moved:
                                # 上层无法移动，尝试移动下层（如果下层不是locked）
                                is_low_locked = sol.container_type_map.get(low_c, {}).get('locked_first', False)
                                moved_low = False
                                if not is_low_locked:
                                    moved_low = _move_container_to_available_tier1(sol, low_c, low_ptype, yard_id, j, data, C, v)
                                    if moved_low:
                                        changed = True
                                        print(f"      移动{low_c}到其他位置")
                                if not moved_low:
                                    # 计算formula值，限制延长不超过formula
                                    dst = 'train' if ctype in ('N1', 'M1') else 'ship'
                                    if low_ptype == 'first':
                                        low_c_pos = sol.first_position.get(low_c)
                                    else:
                                        low_c_pos = sol.second_position.get(low_c)
                                    
                                    if low_c_pos:
                                        d_dst = alns._get_distance(low_c_pos, dst)
                                        formula_dep = int(L) - 2
                                    else:
                                        formula_dep = int(L) - 2
                                    
                                    if new_low_dep <= formula_dep:
                                        # 可以延长，不超过formula值
                                        old_dep = sol.departure_time.get(low_c) if low_ptype == 'first' else sol.second_departure_time.get(low_c)
                                        if low_ptype == 'first':
                                            sol.departure_time[low_c] = new_low_dep
                                        else:
                                            sol.second_departure_time[low_c] = new_low_dep
                                        changed = True
                                        extended_containers[low_c] = (old_dep, new_low_dep, low_ptype)
                                        print(f"      延长{low_c}的departure到{new_low_dep}（<=formula={formula_dep}）")
                                    else:
                                        print(f"      跳过：延长{low_c}到{new_low_dep}会超过formula值{formula_dep}")
    
    # 注意：不在这里调用 _repair_time_calculation_violations
    # 因为会覆盖延长的departure时间
    # 时间重算由调用方统一处理
    
    return changed, extended_containers



def force_aggressive_stacking_fix(alns, sol, data):
    """
    [Aggressive Vertical Stacking Fix] Fix all tier-2/3 without tier-1 support.
    
    Strategy: Scan each stack. When tier-2/3 is occupied but tier-1 is empty:
      a. Move to same-stack tier-1
      b. Move to same-yard other column tier-1  
      c. Move to other yard tier-1
    """
    import sys
    C = float(data.get('C', 2))
    v = float(data.get('v', 6))
    
    changed = True
    iteration = 0
    max_iters = 200
    
    while changed and iteration < max_iters:
        changed = False
        iteration += 1
        occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
        
        # Build position timeline
        pos_timeline = {}
        for cc, p in sol.first_position.items():
            arr = sol.arrival_time.get(cc, 0)
            dep = sol.departure_time.get(cc, 0)
            pos_timeline.setdefault(p, []).append((arr, dep, cc, 'first'))
        for cc, p in sol.second_position.items():
            sarr = sol.second_arrival_time.get(cc, 0)
            sdep = sol.second_departure_time.get(cc, 0)
            pos_timeline.setdefault(p, []).append((sarr, sdep, cc, 'second'))
        
        # Group by stack
        stacks = {}
        for p, entries in pos_timeline.items():
            key = (p[0], p[1])
            stacks.setdefault(key, {})
            stacks[key][p[2]] = entries
        
        targets_to_move = []
        
        for key, tiers in stacks.items():
            yard, col = key
            max_tier = max(tiers.keys()) if tiers else 1
            for tier in range(2, max_tier + 1):
                if tier not in tiers:
                    continue
                lower = tier - 1
                if lower in tiers and tiers[lower]:
                    continue  # Lower tier has container, OK
                # Lower empty but upper occupied -> violation
                for (arr, dep, cc, ptype) in tiers[tier]:
                    targets_to_move.append((key, tier, cc, ptype))
        
        if not targets_to_move:
            break
        
        # Process each target
        for (key, tier, cc, ptype) in targets_to_move:
            yard, col = key
            current_pos = (yard, col, tier)
            # Check if container is still at original position
            if ptype == 'first' and sol.first_position.get(cc) != current_pos:
                continue
            if ptype == 'second' and sol.second_position.get(cc) != current_pos:
                continue
            
            # Strategy 1: Move to same-stack tier-1
            ninst = (yard, col, tier - 1)
            if ninst not in occupied:
                if ptype == 'first':
                    sol.first_position[cc] = ninst
                else:
                    sol.second_position[cc] = ninst
                occupied.add(ninst)
                changed = True
                continue
            
            # Strategy 2: Move to same-yard other column tier-1
            placed = False
            js = list(range(1, 5)) if yard <= 4 else [1, 2]
            for jj in js:
                if jj == col or placed:
                    continue
                ncal = (yard, jj, 1)
                if ncal not in occupied:
                    if ptype == 'first':
                        sol.first_position[cc] = ncal
                    else:
                        sol.second_position[cc] = ncal
                    occupied.add(ncal)
                    placed = True
                    changed = True
                    break
                # Try tier-2 (requires tier-1 occupied)
                ncalt2 = (yard, jj, 2)
                lower2 = (yard, jj, 1)
                if ncalt2 not in occupied and lower2 in occupied:
                    if ptype == 'first':
                        sol.first_position[cc] = ncalt2
                    else:
                        sol.second_position[cc] = ncalt2
                    occupied.add(ncalt2)
                    placed = True
                    changed = True
                    break
            
            if placed:
                continue
            
            # Strategy 3: Move to other yard tier-1
            for yid in range(1, 9):
                if yid == yard or placed:
                    continue
                js2 = list(range(1, 5)) if yid <= 4 else [1, 2]
                for jj in js2:
                    if placed:
                        break
                    neq = (yid, jj, 1)
                    if neq not in occupied:
                        if ptype == 'first':
                            sol.first_position[cc] = neq
                        else:
                            sol.second_position[cc] = neq
                        occupied.add(neq)
                        placed = True
                        changed = True
                        break
                    neqt2 = (yid, jj, 2)
                    lower3 = (yid, jj, 1)
                    if neqt2 not in occupied and lower3 in occupied:
                        if ptype == 'first':
                            sol.first_position[cc] = neqt2
                        else:
                            sol.second_position[cc] = neqt2
                        occupied.add(neqt2)
                        placed = True
                        changed = True
                        break
        
        if changed:
            alns._calculate_transport_distances(sol)
            try:
                alns._repair_time_calculation_violations(sol)
            except:
                pass
    
    return iteration


