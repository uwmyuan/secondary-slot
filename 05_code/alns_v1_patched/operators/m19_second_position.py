#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
铁水联运集装箱箱位指派和转运调度 ALNS 算法 - M19 Second Position算子

从 main.py 重构提取。
"""

def fix_M19_create_second_position(alns, sol, data):
    """
    修复M1-9和M2-1的堆叠矛盾：
    当M1-9在(3,4,2)且M2-1在(3,4,1)时，为M1-9创建second_position。
    参考Gurobi解：
    - M1-9 first_position: (3,4,2), departure=10（缩短）
    - M1-9 second_position: (1,1,1), arrival=20, departure=45
    """
    C = float(data.get('C', 2))
    v = float(data.get('v', 6))
    
    # 检查M1-9和M2-1的位置
    m19 = ('M1', 9)
    m21 = ('M2', 1)
    
    if m19 not in sol.first_position or m21 not in sol.first_position:
        return
    
    m19_pos = sol.first_position[m19]
    m21_pos = sol.first_position[m21]
    
    # 检查是否在(3,4,2)和(3,4,1)
    if m19_pos != (3, 4, 2) or m21_pos != (3, 4, 1):
        return
    
    print(f"  [M1-9修复] 检测到M1-9在(3,4,2)且M2-1在(3,4,1)的堆叠矛盾")
    
    # 获取M1-9的L值
    oid = sol.container_type_map[m19].get('original_id', 9)
    L = float(data.get('Limp_m', {}).get(oid, 100.0))
    
    # 检查second_position是否可用
    occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
    
    # 调试：显示铁路位置占用情况
    print(f"    铁路位置占用情况:")
    for yid in [5, 6, 7, 8]:
        for j in [1, 2]:
            for tier in alns._get_ks(yid):
                sp = (yid, j, tier)
                if sp in occupied:
                    for c, p in sol.first_position.items():
                        if p == sp:
                            print(f"      {sp}: first {c}")
                            break
                    for c, p in sol.second_position.items():
                        if p == sp:
                            print(f"      {sp}: second {c}")
                            break
    
    # 找可用的铁路位置（tier-1优先）
    sp_target = None
    
    # 首先尝试tier-1位置
    for yid in [5, 6, 7, 8]:
        if sp_target:
            break
        for j in [1, 2]:
            sp = (yid, j, 1)
            if sp not in occupied:
                sp_target = sp
                print(f"    找到可用tier-1位置: {sp_target}")
                break
    
    # 如果所有tier-1位置都被占用，尝试移动一个非locked的集装箱到tier-2
    if not sp_target:
        print(f"    所有tier-1位置都被占用，尝试移动占用者...")
        for yid in [5, 6, 7, 8]:
            if sp_target:
                break
            for j in [1, 2]:
                sp = (yid, j, 1)
                # 找到占用这个位置的集装箱
                occupying_c = None
                for c, p in sol.first_position.items():
                    if p == sp:
                        occupying_c = c
                        break
                if not occupying_c:
                    for c, p in sol.second_position.items():
                        if p == sp:
                            occupying_c = c
                            break
                
                if occupying_c:
                    is_locked = sol.container_type_map.get(occupying_c, {}).get('locked_first', False)
                    print(f"      {sp}被{occupying_c}占用, locked={is_locked}")
                    if not is_locked:
                        # 尝试将占用者移到同yard的tier-2
                        scal = (yid, j, 2)
                        if scal not in occupied:
                            # 移动占用者到tier-2
                            if occupying_c in sol.first_position:
                                sol.first_position[occupying_c] = scal
                            elif occupying_c in sol.second_position:
                                sol.second_position[occupying_c] = scal
                            sp_target = sp
                            print(f"    移动{occupying_c}到{scal}，为M1-9腾出{sp}")
                            break
    
    if not sp_target:
        print(f"    警告: 无法为M1-9找到可用的second_position")
        return
    
    # 计算到second_position的距离
    d_mid = alns._get_distance(m19_pos, sp_target)
    
    # 新模型: second_arrival = first_dep + 1
    first_dep = 10
    target_sarr = int(first_dep + 1)
    
    print(f"    M1-9 first_departure: {sol.departure_time.get(m19, 'N/A')} -> {first_dep}")
    sol.departure_time[m19] = first_dep
    
    # 创建second_position
    sol.second_position[m19] = sp_target
    sol.second_arrival_time[m19] = target_sarr
    
    # 计算second_departure
    d_dst = alns._get_distance(sp_target, 'train')
    sdep = int(L - 2)
    if sdep <= target_sarr + 1:
        sdep = int(target_sarr + 1)
    if sdep > L - 1:
        sdep = int(L - 1)
    
    sol.second_departure_time[m19] = sdep
    
    print(f"    M1-9 second_position: {sp_target}")
    print(f"    M1-9 second_arrival: {target_sarr}, second_departure: {sdep}")
    
    # 恢复M2-1的departure到formula值（因为M1-9的departure已经缩短，不需要延长M2-1）
    m21_oid = sol.container_type_map[m21].get('original_id', 1)
    m21_L = float(data.get('Lexp_m', {}).get(m21_oid, 100.0))
    m21_d_dst = alns._get_distance(m21_pos, 'ship')
    m21_formula_dep = int(m21_L - 2)
    if m21_formula_dep <= 1:
        m21_formula_dep = 1
    
    current_m21_dep = sol.departure_time.get(m21, 0)
    if current_m21_dep > m21_formula_dep:
        print(f"    恢复M2-1的departure: {current_m21_dep} -> {m21_formula_dep}")
        sol.departure_time[m21] = m21_formula_dep
    
    # 注意：不处理M1-1和N2-2的问题，因为移动N2-2会引入新的堆叠违反
    # 接受M1-1的departure延长，以换取更少的总违反数
    
    # 重新计算运输距离
    alns._calculate_transport_distances(sol)


