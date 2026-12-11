#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
铁水联运集装箱箱位指派和转运调度 ALNS 算法 - Position Conflict算子

从 main.py 重构提取。
"""

def fix_position_conflicts_final(alns, sol, data, C=2, v=6.0):
    """
    最终修复位置冲突(约束21)：
    根据实际计算好的到达/离开时间，重新检查所有位置的时间重叠，
    对存在重叠的位置，移动后到达的集装箱到其他可用位置。
    """
    changed = False
    max_iterations = 50
    
    for iteration in range(max_iterations):
        loop_changed = False
        
        # 构建位置时间占用表：pos -> [(arrival, departure, container, pos_type)]
        pos_timeline = {}
        for c, p in sol.first_position.items():
            arr = sol.arrival_time.get(c, 0)
            dep = sol.departure_time.get(c, 100)
            pos_timeline.setdefault(p, []).append((arr, dep, c, 'first'))
        for c, p in sol.second_position.items():
            sarr = sol.second_arrival_time.get(c, 0)
            sdep = sol.second_departure_time.get(c, 100)
            pos_timeline.setdefault(p, []).append((sarr, sdep, c, 'second'))
        
        # 检查每个位置的时间重叠
        for pos, occupants in pos_timeline.items():
            if len(occupants) <= 1:
                continue
            
            # 按到达时间排序
            occupants.sort(key=lambda x: x[0])
            
            # 检查相邻的集装箱是否有时间重叠
            for i in range(len(occupants) - 1):
                arr1, deinst, c1, ptype1 = occupants[i]
                arr2, decal, c2, ptype2 = occupants[i + 1]
                
                # 检查时间是否重叠（需要至少1个单位间隔）
                if deinst + 1.0 > arr2:
                    # 时间重叠！移动后到达的集装箱
                    target_c = c2
                    target_ptype = ptype2
                    
                    # 不要移动 locked_first 的集装箱
                    if target_ptype == 'first' and sol.container_type_map.get(target_c, {}).get('locked_first', False):
                        continue
                    
                    # 寻找替代位置
                    ctype = target_c[0]
                    occupied_positions = set(list(sol.first_position.values()) + list(sol.second_position.values()))
                    if pos in occupied_positions:
                        occupied_positions.discard(pos)  # 当前要移动的集装箱的位置不算占用
                    
                    # 确定目标堆场范围
                    if ctype in ('N1', 'M1'):
                        if target_ptype == 'first':
                            # N1/M1 first_position 可以去港口或铁路
                            target_yards = list(range(1, 9))
                        else:
                            # second_position 必须在铁路
                            target_yards = list(range(5, 9))
                    else:  # N2, M2
                        if target_ptype == 'first':
                            target_yards = list(range(1, 9))
                        else:
                            # second_position 必须在港口
                            target_yards = list(range(1, 5))
                    
                    # 查找可用位置（优先 tier-1）
                    alt_pos = None
                    for yi in target_yards:
                        if alt_pos:
                            break
                        js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
                        for j in js:
                            p = (yi, j, 1)  # 优先 tier-1
                            if p not in occupied_positions:
                                alt_pos = p
                                break
                    
                    if alt_pos is None:
                        # tier-1 全满，尝试 tier-2
                        for yi in target_yards:
                            if alt_pos:
                                break
                            js = [1, 2, 3, 4] if yi <= 4 else [1, 2]
                            for j in js:
                                p = (yi, j, 2)
                                if p not in occupied_positions:
                                    # 检查同栈 tier-1 是否有箱
                                    tier1p = (yi, j, 1)
                                    has_tier1 = False
                                    for c2, cal in sol.first_position.items():
                                        if cal == tier1p:
                                            has_tier1 = True
                                            break
                                    if not has_tier1:
                                        for c2, cal in sol.second_position.items():
                                            if cal == tier1p:
                                                has_tier1 = True
                                                break
                                    if has_tier1:
                                        alt_pos = p
                                        break
                    
                    if alt_pos:
                        # 移动集装箱
                        if target_ptype == 'first':
                            sol.first_position[target_c] = alt_pos
                            # 检查是否需要清理 second_position
                            if ctype in ('N1', 'M1') and alt_pos[0] > 4 and target_c in sol.second_position:
                                del sol.second_position[target_c]
                        else:
                            sol.second_position[target_c] = alt_pos
                            # 检查箱类型匹配
                            if ctype in ('N1', 'M1') and alt_pos[0] <= 4:
                                del sol.second_position[target_c]
                            elif ctype in ('N2', 'M2') and alt_pos[0] > 4:
                                del sol.second_position[target_c]
                        
                        loop_changed = True
                        changed = True
                        break  # 移一个就够，下一轮再检查其他
            
            if loop_changed:
                break  # 这一轮有修改，下一轮再检查
        
        if not loop_changed:
            break
        
        # 重新计算被移动集装箱的时间
        alns._repair_time_calculation_violations(sol)
    
    return changed



