#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
铁水联运集装箱箱位指派和转运调度 ALNS 算法 - Yard Balance算子

从 main.py 重构提取。
"""

def fix_yard_balance_main(alns, sol, data):
    """
    修复箱区作业量均衡约束(29)：
    确保6箱区（P-1..P-4, R-1..R-2）的作业量差值≤2
    增强版：同时考虑移动second_position来平衡铁路箱区
    """
    changed = True
    iteration = 0
    max_iterations = 300
    C = float(data.get('C', 2))
    v = float(data.get('v', 6))
    
    while changed and iteration < max_iterations:
        changed = False
        iteration += 1
        
        wl = alns._compute_yard_workload(sol)
        fmax = max(wl.values())
        fmin = min(wl.values())
        
        if fmax - fmin <= 2:
            break
        
        # 找最大和最小箱区
        max_z = max(wl, key=wl.get)
        min_z = min(wl, key=wl.get)
        print(f"    [均衡] 迭代{iteration}: Fmax={fmax}({max_z}), Fmin={fmin}({min_z}), 差={fmax-fmin}")
        
        moved = False
        
        # 确定目标箱区的 yard id 列表
        # 根据2×2网格映射：P-1->[1,2](j=1,2), P-2->[3,4](j=1,2), P-3->[1,2](j=3,4), P-4->[3,4](j=3,4)
        if min_z == 'P-1':
            target_yards = [1, 2]
            target_j = [1, 2]
        elif min_z == 'P-2':
            target_yards = [3, 4]
            target_j = [1, 2]
        elif min_z == 'P-3':
            target_yards = [1, 2]
            target_j = [3, 4]
        elif min_z == 'P-4':
            target_yards = [3, 4]
            target_j = [3, 4]
        elif min_z == 'R-1':
            target_yards = [5, 6]
            target_j = [1, 2]
        else:  # R-2
            target_yards = [7, 8]
            target_j = [1, 2]
        
        occupied = set(list(sol.first_position.values()) + list(sol.second_position.values()))
        
        # ===== 策略1: 从最大箱区移 N2 的 first_position 到最小箱区 =====
        if not moved:
            candidates = [(c, p) for c, p in sol.first_position.items() if c[0] == 'N2' and alns._yard_key(p) == max_z]
            for c, p in list(sol.first_position.items()):
                if moved:
                    break
                if c[0] != 'N2':
                    continue
                yk = alns._yard_key(p)
                if yk != max_z:
                    continue
                
                if min_z.startswith('P-'):
                    for yid in target_yards:
                        if moved:
                            break
                        for j in target_j:
                            if moved:
                                break
                            for k in alns._get_ks(yid):
                                np = (yid, j, k)
                                # 确保目标位置属于目标箱区
                                if alns._yard_key(np) != min_z:
                                    continue
                                if np not in occupied:
                                    sol.first_position[c] = np
                                    # 保留 second_position（仅当仍在有效位置时）
                                    if c in sol.second_position:
                                        sp = sol.second_position[c]
                                        if sp in occupied and sp != np:
                                            # second_position 已被其他箱占用，删除
                                            del sol.second_position[c]
                                    moved = True
                                    changed = True
                                    break
                else:
                    # 目标在铁路（N2移到铁路不太理想，但可行）
                    for yid in target_yards:
                        if moved:
                            break
                        for jj in target_j:
                            if moved:
                                break
                            for k in alns._get_ks(yid):
                                np = (yid, jj, k)
                                # 确保目标位置属于目标箱区
                                if alns._yard_key(np) != min_z:
                                    continue
                                if np not in occupied:
                                    sol.first_position[c] = np
                                    # 保留 second_position（仅当仍在有效位置时）
                                    if c in sol.second_position:
                                        sp = sol.second_position[c]
                                        if sp in occupied and sp != np:
                                            # second_position 已被其他箱占用，删除
                                            del sol.second_position[c]
                                    moved = True
                                    changed = True
                                    break
        
        # ===== 策略2: 从最大箱区移 N1 的 first_position 到最小箱区 =====
        if not moved:
            for c, p in list(sol.first_position.items()):
                if moved:
                    break
                if c[0] != 'N1':
                    continue
                yk = alns._yard_key(p)
                if yk != max_z:
                    continue
                
                valid_target_yards = target_yards if min_z.startswith('R-') else target_yards
                valid_target_j = target_j if min_z.startswith('P-') else [1, 2]
                for yid in valid_target_yards:
                    if moved:
                        break
                    for jj in valid_target_j:
                        if moved:
                            break
                        for k in alns._get_ks(yid):
                            np = (yid, jj, k)
                            # 确保目标位置属于目标箱区
                            if alns._yard_key(np) != min_z:
                                continue
                            if np not in occupied:
                                # N1移到港口：second_position 仍在铁路，不需要删除
                                # 只检查 first_position 的时间可行性
                                if yid <= 4:
                                    oid = sol.container_type_map[c].get('original_id', c[1])
                                    L = float(data.get('Limp_n', {}).get(oid, 100.0))
                                    d_dst = alns._get_distance(np, 'train')
                                    est_dep = int(L) - 2
                                    if est_dep < 5:
                                        continue
                                
                                sol.first_position[c] = np
                                moved = True
                                changed = True
                                break
        
        # ===== 策略3: 从最大箱区移任意集装箱的 second_position 到最小箱区 =====
        # second_position 对所有类型都计入工作量
        if not moved:
            for c, p in list(sol.second_position.items()):
                if moved:
                    break
                ctype = c[0]
                yk = alns._yard_key(p)
                if yk != max_z:
                    continue
                
                # 确定目标范围（根据集装箱类型）
                if ctype in ('N1', 'M1'):
                    # 进口集装箱的second_position必须在铁路
                    valid_yards = target_yards if min_z.startswith('R-') else [5, 6, 7, 8]
                else:
                    # 出口集装箱的second_position必须在港口
                    valid_yards = target_yards if min_z.startswith('P-') else [1, 2, 3, 4]
                
                valid_target_yards = target_yards if min_z.startswith('R-') else target_yards
                valid_target_j = target_j if min_z.startswith('P-') else [1, 2]
                for yid in valid_target_yards:
                    if moved:
                        break
                    for jj in valid_target_j:
                        if moved:
                            break
                        for k in alns._get_ks(yid):
                            np = (yid, jj, k)
                            # 确保目标位置属于目标箱区
                            if alns._yard_key(np) != min_z:
                                continue
                            if np not in occupied:
                                # 对于M1/M2，直接移动
                                if ctype in ('M1', 'M2'):
                                    sol.second_position[c] = np
                                    moved = True
                                    changed = True
                                    break
                                
                                # 对于N1/N2，检查时间可行性
                                if ctype == 'N1':
                                    oid = sol.container_type_map[c].get('original_id', c[1])
                                    L = float(data.get('Limp_n', {}).get(oid, 100.0))
                                    fp = sol.first_position.get(c)
                                    if fp:
                                        d_mid = alns._get_distance(fp, np)
                                        dep = sol.departure_time.get(c, 0)
                                        est_sarr = int(dep) + 1
                                        d_dst = alns._get_distance(np, 'train')
                                        est_sdep = int(L) - 2
                                        if est_sdep > est_sarr:
                                            sol.second_position[c] = np
                                            sol.second_arrival_time[c] = int(est_sarr)
                                            sol.second_departure_time[c] = int(est_sdep)
                                            moved = True
                                            changed = True
                                            break
                                elif ctype == 'N2':
                                    oid = sol.container_type_map[c].get('original_id', c[1])
                                    L = float(data.get('Lexp_n', {}).get(oid, 100.0))
                                    fp = sol.first_position.get(c)
                                    if fp:
                                        d_mid = alns._get_distance(fp, np)
                                        dep = sol.departure_time.get(c, 0)
                                        est_sarr = int(dep) + 1
                                        d_dst = alns._get_distance(np, 'ship')
                                        est_sdep = int(L) - 2
                                        if est_sdep > est_sarr:
                                            sol.second_position[c] = np
                                            sol.second_arrival_time[c] = int(est_sarr)
                                            sol.second_departure_time[c] = int(est_sdep)
                                            moved = True
                                            changed = True
                                            break
        
        if not moved:
            # 所有策略都失败，无法继续优化
            print(f"    [均衡] 所有策略失败，无法继续优化")
            break
    
    return iteration



