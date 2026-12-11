#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
铁水联运集装箱箱位指派和转运调度 ALNS 算法 - Export Ratio算子

从 main.py 重构提取。
"""

def fix_export_ratio_main(alns, sol, data):
    """
    修复出口比例约束：确保J1coast数量 ≥ 0.5 * 港口出口总数
    J1coast := j=1,2; J1notcoast := j=3,4
    """
    print("  [出口比例修复] 开始...")
    
    # 统计当前出口箱在港口的分布
    n2_port_coast = 0      # j=1,2
    n2_port_notcoast = 0   # j=3,4
    export_containers = []  # (container, position, is_coast)
    
    for container, pos in sol.first_position.items():
        if container[0] in ('N2', 'M2'):
            is_port = pos[0] <= 4
            is_coast = pos[1] in [1, 2] if is_port else False
            
            if is_port:
                if is_coast:
                    n2_port_coast += 1
                else:
                    n2_port_notcoast += 1
                export_containers.append((container, pos, is_coast))
    
    total_port = n2_port_coast + n2_port_notcoast
    if total_port == 0:
        print("  [出口比例修复] 无港口出口箱")
        return 0
    
    print(f"    当前: J1coast={n2_port_coast}, J1notcoast={n2_port_notcoast}, 港口总数={total_port}")
    
    # 需要至少一半在J1coast
    needed_coast = (total_port + 1) // 2  # 向上取整
    
    if n2_port_coast >= needed_coast:
        print(f"    J1coast数量已满足: {n2_port_coast} >= {needed_coast}")
        return 0
    
    to_move = needed_coast - n2_port_coast
    print(f"    需要移动 {to_move} 个出口箱到J1coast")
    
    occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
    moved = 0
    
    # 从J1notcoast移动（优先）
    for container, pos, is_coast in export_containers:
        if moved >= to_move:
            break
        if is_coast:
            continue  # 只移动J1notcoast的
        
        # 找J1coast的可用位置 (tier-1优先)
        found = False
        for yid in [1, 2, 3, 4]:
            if found:
                break
            for j in [1, 2]:  # J1coast
                if found:
                    break
                # 只使用tier-1，避免引入堆叠违反
                for k in [1]:
                    np = (yid, j, k)
                    if np not in occupied:
                        # 如果k>1，检查下层是否有箱
                        if k > 1:
                            lower_pos = (yid, j, k-1)
                            has_lower = lower_pos in occupied
                            if not has_lower:
                                continue
                        
                        # 检查移动是否会引入新的堆叠违规
                        # 如果k>1，确保下层在整个时间段都有箱覆盖
                        will_introduce_violation = False
                        if k > 1:
                            lower_pos = (yid, j, k-1)
                            # 检查下层是否有箱
                            has_lower = False
                            lower_dep = 0
                            for c2, cal in sol.first_position.items():
                                if cal == lower_pos:
                                    has_lower = True
                                    lower_dep = sol.departure_time.get(c2, 0)
                                    break
                            if not has_lower:
                                for c2, cal in sol.second_position.items():
                                    if cal == lower_pos:
                                        has_lower = True
                                        lower_dep = sol.second_departure_time.get(c2, 0)
                                        break
                            if not has_lower:
                                will_introduce_violation = True
                            else:
                                # 检查下层departure是否覆盖上层departure
                                upper_dep = sol.departure_time.get(container, 100)
                                if lower_dep <= upper_dep:
                                    will_introduce_violation = True
                                    print(f"      跳过{np}：下层departure({lower_dep}) <= 上层departure({upper_dep})")
                        
                        if will_introduce_violation:
                            continue  # 跳过这个位置，找下一个
                        
                        # 移动集装箱
                        old_pos = sol.first_position[container]
                        sol.first_position[container] = np
                        occupied.remove(old_pos)
                        occupied.add(np)
                        
                        # 保留 second_position（仅当仍在有效位置时）
                        if container in sol.second_position:
                            sp = sol.second_position[container]
                            if sp in occupied and sp != np:
                                # second_position 已被其他箱占用，删除
                                del sol.second_position[container]
                        
                        moved += 1
                        found = True
                        print(f"    移动 {container} 从 {old_pos} 到 {np}")
                        break
    
    print(f"  [出口比例修复] 移动了 {moved} 个出口箱到J1coast")
    return moved



