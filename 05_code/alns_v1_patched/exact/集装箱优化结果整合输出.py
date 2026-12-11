# -*- coding: utf-8 -*-
"""
集装箱优化结果整合输出脚本
整合所有已有功能，输出一个完整的可读txt文件
包含：目标函数值、已堆存进口/出口集装箱、待分配进口/出口集装箱的详细信息
"""

import re
from datetime import datetime

def parse_variables_from_file(input_file):
    """
    从yml结果文件中解析所有变量
    返回: variables字典 {变量名: {参数元组: 值}}
    """
    variables = {}
    
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        print(f"✅ 成功读取输入文件：{input_file}")
    except FileNotFoundError:
        print(f"❌ 错误：找不到文件 '{input_file}'")
        return variables
    except Exception as e:
        print(f"❌ 读取文件时发生错误：{e}")
        return variables

    # 解析每一行
    i = 0
    while i < len(lines):
        line1 = lines[i].strip()
        line2 = lines[i+1].strip() if (i+1) < len(lines) else ""

        # 匹配格式：variable_name[1,2,3,4,5]:
        match = re.match(r'(\w+)\[(\d+(?:,\d+)*)\]:', line1)
        if match and line2.startswith("Value:"):
            var_name = match.group(1)
            params = tuple(map(int, match.group(2).split(',')))
            try:
                value = float(line2.split(":", 1)[1].strip())
            except:
                value = 1.0  # 默认为1

            if var_name not in variables:
                variables[var_name] = {}
            variables[var_name][params] = value

            i += 2  # 跳过两行
        else:
            # 处理单个变量（如目标函数值）
            if ':' in line1:
                var_name = line1.split(':', 1)[0].strip()
                if line2.startswith("Value:"):
                    try:
                        value = float(line2.split(":", 1)[1].strip())
                        variables[var_name] = value
                    except:
                        pass
                    i += 2
                else:
                    i += 1
            else:
                i += 1

    print(f"✅ 成功解析 {sum(len(v) if isinstance(v, dict) else 1 for v in variables.values())} 个变量。")
    return variables

def extract_objective_values(variables):
    """
    提取目标函数相关的值
    """
    D_value = variables.get('D', 0)
    Fmax_value = variables.get('Fmax', 0)
    Fmin_value = variables.get('Fmin', 0)
    range_value = Fmax_value - Fmin_value
    
    return {
        'total_distance': D_value,
        'max_workload': Fmax_value,
        'min_workload': Fmin_value,
        'workload_range': range_value
    }

def process_stored_import_containers(variables):
    """
    处理已堆存进口集装箱
    """
    # 提取所有出现的进口集装箱编号 n
    all_n = set()
    for var_name in ['w1_let_p', 'w1_let_r', 'w2_art_r', 'w2_let_r']:
        for params in variables.get(var_name, {}):
            if len(params) >= 2:
                all_n.add(params[1])  # n 是第2个参数

    all_n = sorted(all_n)
    containers_info = []

    for n in all_n:
        # 查找路径信息
        w1_let_p = None
        w2_art_r = None
        w2_let_r = None
        w1_let_r_direct = None

        for params, val in variables.get('w1_let_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                w1_let_p = params
                break

        for params, val in variables.get('w2_art_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                w2_art_r = params
                break

        for params, val in variables.get('w2_let_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                w2_let_r = params
                break

        for params, val in variables.get('w1_let_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                w1_let_r_direct = params
                break

        # 生成路径描述
        if w1_let_p and w2_art_r and w2_let_r:
            t = w1_let_p[0]; i, j, k = w1_let_p[2], w1_let_p[3], w1_let_p[4]
            tp = w2_art_r[0]; i2, j2, k2 = w2_art_r[2], w2_art_r[3], w2_art_r[4]
            tpp = w2_let_r[0]
            route_info = (f"已堆存进口集装箱{n}：初始箱位 港口堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 铁路堆场（{i2},{j2},{k2}）| "
                         f"到达时刻 {tp} | 离开时刻 {tpp}")
        elif w1_let_p:
            t = w1_let_p[0]; i, j, k = w1_let_p[2], w1_let_p[3], w1_let_p[4]
            route_info = (f"已堆存进口集装箱{n}：初始箱位 港口堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 铁路堆场 None")
        elif w1_let_r_direct:
            t = w1_let_r_direct[0]; i, j, k = w1_let_r_direct[2], w1_let_r_direct[3], w1_let_r_direct[4]
            route_info = (f"已堆存进口集装箱{n}：初始箱位 铁路堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 None")
        else:
            route_info = f"已堆存进口集装箱{n}：信息不完整"

        # 提取距离信息
        D2_val = None
        D3_val = None
        for params, val in variables.get('D2m1', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D2_val = val
                break
        for params, val in variables.get('D3m1', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D3_val = val
                break

        if D3_val is not None and D2_val is not None:
            dist_info = f"从初始箱位到第二箱位的运输距离：{D3_val} | 从第二箱位到列车的运输距离：{D2_val}"
        elif D3_val is not None and D2_val is None:
            dist_info = f"从初始箱位到第二箱位的运输距离：{D3_val} | 从第二箱位到列车的运输距离：0"
        elif D3_val is None and D2_val is None:
            dist_info = "从初始箱位到列车的运输距离：0"
        elif D3_val is None and D2_val is not None:
            dist_info = f"从初始箱位到列车的运输距离：{D2_val}"

        # 总运输距离
        Dm_val = None
        for params, val in variables.get('Dm1', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                Dm_val = val
                break
        total_dist = Dm_val if Dm_val is not None else 0

        containers_info.append({
            'container_id': n,
            'route_info': route_info,
            'distance_info': dist_info,
            'total_distance': total_dist
        })

    return containers_info

def process_stored_export_containers(variables):
    """
    处理已堆存出口集装箱
    """
    # 提取所有出现的出口集装箱编号 n
    all_n = set()
    for var_name in ['z1_let_r', 'z1_let_p', 'z2_art_p', 'z2_let_p']:
        for params in variables.get(var_name, {}):
            if len(params) >= 2:
                all_n.add(params[1])  # n 是第2个参数

    all_n = sorted(all_n)
    containers_info = []

    for n in all_n:
        # 查找路径信息
        z1_let_r = None
        z2_art_p = None
        z2_let_p = None
        z1_let_p_direct = None

        for params, val in variables.get('z1_let_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                z1_let_r = params
                break

        for params, val in variables.get('z2_art_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                z2_art_p = params
                break

        for params, val in variables.get('z2_let_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                z2_let_p = params
                break

        for params, val in variables.get('z1_let_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                z1_let_p_direct = params
                break

        # 生成路径描述
        if z1_let_r and z2_art_p and z2_let_p:
            t = z1_let_r[0]; i, j, k = z1_let_r[2], z1_let_r[3], z1_let_r[4]
            tp = z2_art_p[0]; i2, j2, k2 = z2_art_p[2], z2_art_p[3], z2_art_p[4]
            tpp = z2_let_p[0]
            route_info = (f"已堆存出口集装箱{n}：初始箱位 铁路堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 港口堆场（{i2},{j2},{k2}）| "
                         f"到达时刻 {tp} | 离开时刻 {tpp}")
        elif z1_let_r:
            t = z1_let_r[0]; i, j, k = z1_let_r[2], z1_let_r[3], z1_let_r[4]
            route_info = (f"已堆存出口集装箱{n}：初始箱位 铁路堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 港口堆场 None")
        elif z1_let_p_direct:
            t = z1_let_p_direct[0]; i, j, k = z1_let_p_direct[2], z1_let_p_direct[3], z1_let_p_direct[4]
            route_info = (f"已堆存出口集装箱{n}：初始箱位 港口堆场（{i},{j},{k}）| "
                         f"到达时刻 0 | 离开时刻 {t} | "
                         f"第二箱位 None")
        else:
            route_info = f"已堆存出口集装箱{n}：信息不完整"

        # 提取距离信息
        D2_val = None
        D3_val = None
        for params, val in variables.get('D2m2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D2_val = val
                break
        for params, val in variables.get('D3m2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D3_val = val
                break

        if D3_val is not None and D2_val is not None:
            dist_info = f"从初始箱位到第二箱位的运输距离：{D3_val} | 从第二箱位到船的运输距离：{D2_val}"
        elif D3_val is not None and D2_val is None:
            dist_info = f"从初始箱位到第二箱位的运输距离：{D3_val} | 从第二箱位到船的运输距离：0"
        elif D3_val is None and D2_val is None:
            dist_info = "从初始箱位到船的运输距离：0"
        elif D3_val is None and D2_val is not None:
            dist_info = f"从初始箱位到船的运输距离：{D2_val}"

        # 总运输距离
        Dm_val = None
        for params, val in variables.get('Dm2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                Dm_val = val
                break
        total_dist = Dm_val if Dm_val is not None else 0

        containers_info.append({
            'container_id': n,
            'route_info': route_info,
            'distance_info': dist_info,
            'total_distance': total_dist
        })

    return containers_info

def process_pending_export_containers(variables):
    """
    处理待分配出口集装箱
    """
    # 提取所有出现的集装箱编号 n
    all_n = set()
    for var_name in ['x1_art_r', 'x1_let_r', 'x1_art_p', 'x1_let_p', 'x2_art_p', 'x2_let_p']:
        for params in variables.get(var_name, {}):
            if len(params) >= 2:
                all_n.add(params[1])  # n 是第2个参数

    all_n = sorted(all_n)
    containers_info = []

    for n in all_n:
        # 查找路径信息
        x1_art_r = None
        x1_let_r = None
        x2_art_p = None
        x2_let_p = None
        x1_art_p = None
        x1_let_p = None

        for params, val in variables.get('x1_art_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x1_art_r = params
                break
        for params, val in variables.get('x1_let_r', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x1_let_r = params
                break
        for params, val in variables.get('x2_art_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x2_art_p = params
                break
        for params, val in variables.get('x2_let_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x2_let_p = params
                break
        for params, val in variables.get('x1_art_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x1_art_p = params
                break
        for params, val in variables.get('x1_let_p', {}).items():
            if val == 1 and len(params) >= 2 and params[1] == n:
                x1_let_p = params
                break

        # 生成路径描述
        if x1_art_r and x1_let_r and x2_art_p and x2_let_p:
            t = x1_art_r[0]; i, j, k = x1_art_r[2], x1_art_r[3], x1_art_r[4]
            tp = x1_let_r[0]
            tpp = x2_art_p[0]; i2, j2, k2 = x2_art_p[2], x2_art_p[3], x2_art_p[4]
            tppp = x2_let_p[0]
            route_info = (f"待分配出口集装箱{n}：初始箱位 铁路堆场（{i},{j},{k}）| "
                         f"到达时刻 {t} | 离开时刻 {tp} | "
                         f"第二箱位 港口堆场（{i2},{j2},{k2}）| "
                         f"到达时刻 {tpp} | 离开时刻 {tppp}")
        elif x1_art_r and x1_let_r:
            t = x1_art_r[0]; i, j, k = x1_art_r[2], x1_art_r[3], x1_art_r[4]
            tp = x1_let_r[0]
            route_info = (f"待分配出口集装箱{n}：初始箱位 铁路堆场（{i},{j},{k}）| "
                         f"到达时刻 {t} | 离开时刻 {tp} | "
                         f"第二箱位 港口堆场 None")
        elif x1_art_p and x1_let_p:
            t = x1_art_p[0]; i, j, k = x1_art_p[2], x1_art_p[3], x1_art_p[4]
            tp = x1_let_p[0]
            route_info = (f"待分配出口集装箱{n}：初始箱位 港口堆场（{i},{j},{k}）| "
                         f"到达时刻 {t} | 离开时刻 {tp} | "
                         f"第二箱位 None")
        else:
            route_info = f"待分配出口集装箱{n}：信息不完整"

        # 提取距离信息
        D1_val = None
        D2_val = None
        D3_val = None

        for params, val in variables.get('D1n2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D1_val = val
                break
        for params, val in variables.get('D2n2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D2_val = val
                break
        for params, val in variables.get('D3n2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                D3_val = val
                break

        dist_parts = []
        if D1_val is not None:
            dist_parts.append(f"从列车到初始箱位的运输距离：{D1_val}")
        else:
            dist_parts.append("从列车到初始箱位的运输距离：0")

        if D3_val is not None and D2_val is not None:
            dist_parts.append(f"从初始箱位到第二箱位的运输距离：{D3_val}")
            dist_parts.append(f"从第二箱位到船的运输距离：{D2_val}")
        elif D3_val is not None:
            dist_parts.append(f"从初始箱位到第二箱位的运输距离：{D3_val}")
            if D2_val is not None:
                dist_parts.append(f"从第二箱位到船的运输距离：{D2_val}")
        elif D2_val is not None:
            dist_parts.append(f"从初始箱位到船的运输距离：{D2_val}")

        dist_info = " | ".join(dist_parts)

        # 总运输距离
        Dn_val = None
        for params, val in variables.get('Dn2', {}).items():
            if len(params) >= 1 and params[0] == n and val != 0:
                Dn_val = val
                break
        total_dist = Dn_val if Dn_val is not None else 0

        containers_info.append({
            'container_id': n,
            'route_info': route_info,
            'distance_info': dist_info,
            'total_distance': total_dist
        })

    return containers_info

def process_pending_import_containers(variables):
    """
    处理待分配进口集装箱
    """
    # 提取路径变量
    y1_art_p = {}
    y1_let_p = {}
    y1_art_r = {}
    y1_let_r = {}
    y2_art_r = {}
    y2_let_r = {}

    def parse_variable_name(var_name):
        match = re.match(r'([a-zA-Z0-9_]+)\[(\d+),(\d+),(\d+),(\d+)(?:,(\d+))?\]', var_name)
        if match:
            prefix = match.group(1)
            groups = match.groups()[1:]
            indices = []
            for group in groups:
                if group is not None:
                    try:
                        indices.append(int(group))
                    except (ValueError, TypeError):
                        continue
            return prefix, tuple(indices)
        return None

    # 解析y变量
    for var_name, var_dict in variables.items():
        if isinstance(var_dict, dict):
            for params, val in var_dict.items():
                if val == 1 and len(params) >= 2:
                    n = params[1]
                    if var_name == 'y1_art_p' and len(params) >= 5:
                        t, _, i_val, j, k = params[:5]
                        y1_art_p[n] = (t, i_val, j, k)
                    elif var_name == 'y1_let_p' and len(params) >= 2:
                        t, _ = params[:2]
                        y1_let_p[n] = (t,)
                    elif var_name == 'y1_art_r' and len(params) >= 5:
                        t, _, i_val, j, k = params[:5]
                        y1_art_r[n] = (t, i_val, j, k)
                    elif var_name == 'y1_let_r' and len(params) >= 2:
                        t, _ = params[:2]
                        y1_let_r[n] = (t,)
                    elif var_name == 'y2_art_r' and len(params) >= 5:
                        t, _, i_val, j, k = params[:5]
                        y2_art_r[n] = (t, i_val, j, k)
                    elif var_name == 'y2_let_r' and len(params) >= 2:
                        t, _ = params[:2]
                        y2_let_r[n] = (t,)

    # 提取距离变量
    D1n1 = {}
    D2n1 = {}
    D3n1 = {}
    Dn1 = {}

    for var_name in ['D1n1', 'D2n1', 'D3n1', 'Dn1']:
        for params, val in variables.get(var_name, {}).items():
            if len(params) >= 1 and val != 0:
                n = params[0]
                if var_name == 'D1n1':
                    D1n1[n] = val
                elif var_name == 'D2n1':
                    D2n1[n] = val
                elif var_name == 'D3n1':
                    D3n1[n] = val
                elif var_name == 'Dn1':
                    Dn1[n] = val

    # 生成容器信息
    container_entries = []

    # 类型1：起始于港口堆场
    n_from_port = set(y1_art_p.keys()) & set(y1_let_p.keys())
    for n in n_from_port:
        t1, i1, j1, k1 = y1_art_p[n]
        t2, = y1_let_p[n]
        has_rail = (n in y2_art_r) and (n in y2_let_r)
        if has_rail:
            t3, i2, j2, k2 = y2_art_r[n]
            t4, = y2_let_r[n]
            route_info = (
                f"待分配进口集装箱{n}：初始箱位 港口堆场（{i1},{j1},{k1}）| "
                f"到达时刻 {t1} | 离开时刻 {t2} | "
                f"第二箱位 铁路堆场（{i2},{j2},{k2}）| "
                f"到达时刻 {t3} | 离开时刻 {t4}"
            )
        else:
            route_info = (
                f"待分配进口集装箱{n}：初始箱位 港口堆场（{i1},{j1},{k1}）| "
                f"到达时刻 {t1} | 离开时刻 {t2} | "
                f"第二箱位 None"
            )

        d1 = D1n1.get(n, 0)
        d2 = D2n1.get(n, 0)
        d3 = D3n1.get(n, 0)
        dist_info = ""

        if d1 != 0:
            if d3 != 0 and d2 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到第二箱位的运输距离：{d3:.0f} | "
                           f"从第二箱位到列车的运输距离：{d2:.0f}")
            elif d3 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到第二箱位的运输距离：{d3:.0f} | "
                           f"从第二箱位到列车的运输距离：0")
            elif d2 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到列车的运输距离：{d2:.0f}")
            else:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到列车的运输距离：0")

        total_distance = Dn1.get(n, 0.0)
        container_entries.append((n, route_info, dist_info, total_distance))

    # 类型2：起始于铁路堆场（排除已在港口起始中的）
    n_from_rail = set(y1_art_r.keys()) & set(y1_let_r.keys())
    n_from_rail_only = n_from_rail - set(y1_art_p.keys())

    for n in n_from_rail_only:
        t1, i1, j1, k1 = y1_art_r[n]
        t2, = y1_let_r[n]
        route_info = (
            f"待分配进口集装箱{n}：初始箱位 铁路堆场（{i1},{j1},{k1}）| "
            f"到达时刻 {t1} | 离开时刻 {t2} | "
            f"第二箱位 None"
        )

        d1 = D1n1.get(n, 0)
        d2 = D2n1.get(n, 0)
        d3 = D3n1.get(n, 0)
        dist_info = ""

        if d1 != 0:
            if d3 != 0 and d2 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到第二箱位的运输距离：{d3:.0f} | "
                           f"从第二箱位到列车的运输距离：{d2:.0f}")
            elif d3 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到第二箱位的运输距离：{d3:.0f} | "
                           f"从第二箱位到列车的运输距离：0")
            elif d2 != 0:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到列车的运输距离：{d2:.0f}")
            else:
                dist_info = (f"从船到初始箱位的运输距离：{d1:.0f} | "
                           f"从初始箱位到列车的运输距离：0")

        total_distance = Dn1.get(n, 0.0)
        container_entries.append((n, route_info, dist_info, total_distance))

    # 按集装箱编号排序并转换为标准格式
    containers_info = []
    for n, route_info, dist_info, total_distance in sorted(container_entries, key=lambda x: x[0]):
        containers_info.append({
            'container_id': n,
            'route_info': route_info,
            'distance_info': dist_info,
            'total_distance': total_distance
        })

    return containers_info

def main():
    """
    主函数：整合所有功能，输出完整的可读txt文件
    """
    # ========== 配置文件路径 ==========
    input_file = r"results 923 1152.txt"  # 修改为您的输入文件路径
    output_file = r"集装箱优化结果完整报告.txt"  # 输出文件路径
    alns_like_output = r"alns_result_exact.txt"  # 生成与 alns_result_strict.txt 格式一致的输出
    
    print("🚀 开始处理集装箱优化结果...")
    
    # 解析变量
    variables = parse_variables_from_file(input_file)
    if not variables:
        print("❌ 无法解析变量，程序退出")
        return
    
    # 提取各部分信息
    print("📊 提取目标函数值...")
    objective_values = extract_objective_values(variables)
    
    print("📦 处理已堆存进口集装箱...")
    stored_import = process_stored_import_containers(variables)
    
    print("📦 处理已堆存出口集装箱...")
    stored_export = process_stored_export_containers(variables)
    
    print("📦 处理待分配出口集装箱...")
    pending_export = process_pending_export_containers(variables)
    
    print("📦 处理待分配进口集装箱...")
    pending_import = process_pending_import_containers(variables)
    
    # 写入完整报告
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            # 标题
            f.write("=" * 80 + "\n")
            f.write("                    集装箱优化结果完整报告\n")
            f.write("=" * 80 + "\n\n")
            
            # 目标函数值
            f.write("【目标函数值】\n")
            f.write("-" * 40 + "\n")
            f.write(f"总运输距离目标值：{objective_values['total_distance']}\n")
            f.write(f"箱区工作量最大值：{objective_values['max_workload']}\n")
            f.write(f"箱区工作量最小值：{objective_values['min_workload']}\n")
            f.write(f"箱区工作量极差：{objective_values['workload_range']}\n\n")
            
            # 已堆存进口集装箱
            if stored_import:
                f.write("【已堆存进口集装箱详情】\n")
                f.write("-" * 40 + "\n")
                for idx, container in enumerate(stored_import):
                    f.write(f"{container['route_info']}\n")
                    f.write(f"{container['distance_info']}\n")
                    f.write(f"总运输距离：{container['total_distance']}\n")
                    if idx < len(stored_import) - 1:
                        f.write("\n")
                f.write("\n")
            
            # 已堆存出口集装箱
            if stored_export:
                f.write("【已堆存出口集装箱详情】\n")
                f.write("-" * 40 + "\n")
                for idx, container in enumerate(stored_export):
                    f.write(f"{container['route_info']}\n")
                    f.write(f"{container['distance_info']}\n")
                    f.write(f"总运输距离：{container['total_distance']}\n")
                    if idx < len(stored_export) - 1:
                        f.write("\n")
                f.write("\n")
            
            # 待分配出口集装箱
            if pending_export:
                f.write("【待分配出口集装箱详情】\n")
                f.write("-" * 40 + "\n")
                for idx, container in enumerate(pending_export):
                    f.write(f"{container['route_info']}\n")
                    f.write(f"{container['distance_info']}\n")
                    f.write(f"总运输距离：{container['total_distance']}\n")
                    if idx < len(pending_export) - 1:
                        f.write("\n")
                f.write("\n")
            
            # 待分配进口集装箱
            if pending_import:
                f.write("【待分配进口集装箱详情】\n")
                f.write("-" * 40 + "\n")
                for idx, container in enumerate(pending_import):
                    f.write(f"{container['route_info']}\n")
                    f.write(f"{container['distance_info']}\n")
                    f.write(f"总运输距离：{container['total_distance']}\n")
                    if idx < len(pending_import) - 1:
                        f.write("\n")
                f.write("\n")
            
            # 统计信息
            f.write("【统计信息】\n")
            f.write("-" * 40 + "\n")
            f.write(f"已堆存进口集装箱数量：{len(stored_import)}\n")
            f.write(f"已堆存出口集装箱数量：{len(stored_export)}\n")
            f.write(f"待分配出口集装箱数量：{len(pending_export)}\n")
            f.write(f"待分配进口集装箱数量：{len(pending_import)}\n")
            f.write(f"集装箱总数量：{len(stored_import) + len(stored_export) + len(pending_export) + len(pending_import)}\n")
            
            f.write("\n" + "=" * 80 + "\n")
            f.write("                        报告生成完成\n")
            f.write("=" * 80 + "\n")
        
        print(f"✅ 完整报告已生成：{output_file}")
        print(f"📊 统计信息：")
        print(f"   - 已堆存进口集装箱：{len(stored_import)} 个")
        print(f"   - 已堆存出口集装箱：{len(stored_export)} 个")
        print(f"   - 待分配出口集装箱：{len(pending_export)} 个")
        print(f"   - 待分配进口集装箱：{len(pending_import)} 个")
        print(f"   - 集装箱总数：{len(stored_import) + len(stored_export) + len(pending_export) + len(pending_import)} 个")
        
    except Exception as e:
        print(f"❌ 写入输出文件时出错：{e}")

    # 生成与 alns_result_strict.txt 格式一致的输出
    try:
        # 统计数量
        m1_count = len(stored_import)
        m2_count = len(stored_export)
        n2_count = len(pending_export)
        n1_count = len(pending_import)
        total_count = m1_count + m2_count + n1_count + n2_count
        # 距离成本
        distance_cost = float(objective_values.get('total_distance', 0.0))
        # 箱区统计（6键）：使用 F1/F2
        f1_1 = int(variables.get('F1', {}).get((1,), 0)) if isinstance(variables.get('F1'), dict) else int(variables.get('F1', 0))
        f1_2 = int(variables.get('F1', {}).get((2,), 0)) if isinstance(variables.get('F1'), dict) else int(variables.get('F1', 0))
        f1_3 = int(variables.get('F1', {}).get((3,), 0)) if isinstance(variables.get('F1'), dict) else int(variables.get('F1', 0))
        f1_4 = int(variables.get('F1', {}).get((4,), 0)) if isinstance(variables.get('F1'), dict) else int(variables.get('F1', 0))
        f2_1 = int(variables.get('F2', {}).get((1,), 0)) if isinstance(variables.get('F2'), dict) else int(variables.get('F2', 0))
        f2_2 = int(variables.get('F2', {}).get((2,), 0)) if isinstance(variables.get('F2'), dict) else int(variables.get('F2', 0))
        zone_list6 = [f1_1, f1_2, f1_3, f1_4, f2_1, f2_2]
        fmax = int(objective_values.get('max_workload', 0))
        fmin = int(objective_values.get('min_workload', 0))
        diff6 = int(fmax - fmin)
        total_objective = float(distance_cost) + float(diff6)

        with open(alns_like_output, 'w', encoding='utf-8') as f:
            # 标头：约束检查（来源外部结果，不进行程序校验）
            f.write("===== 约束检查结果 =====\n\n")
            f.write("约束检查结果: 未校验（来源 exact）\n")
            f.write("违反约束总数: 未知\n\n")
            f.write("===== 详细约束违反情况 =====\n\n")
            f.write("本文件由外部优化结果整合生成，未进行程序化约束校验。\n\n")

            # 解决方案
            f.write("===== 集装箱调度解决方案 =====\n\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

            # 分配统计
            f.write("===== 集装箱分配统计 =====\n")
            f.write(f"已堆存进口集装箱 (类型 M1): {m1_count} 个\n")
            f.write(f"已堆存出口集装箱 (类型 M2): {m2_count} 个\n")
            f.write(f"待分配进口集装箱 (类型 N1): {n1_count} 个\n")
            f.write(f"待分配出口集装箱 (类型 N2): {n2_count} 个\n")
            f.write(f"所有集装箱总数: {total_count} 个\n\n")

            # 详细分配方案
            f.write("===== 详细分配方案 =====\n\n")

            # N1
            f.write("--- 待分配进口集装箱(N1) ---\n")
            for c in pending_import:
                f.write(f"{c['route_info'].replace('（','(').replace('）',')')}\n")
                f.write(f"           {c['distance_info'].replace('运输距离','距离')}\n")
                f.write(f"           总运输距离：{c['total_distance']}\n\n")

            # N2
            f.write("--- 待分配出口集装箱(N2) ---\n")
            for c in pending_export:
                f.write(f"{c['route_info'].replace('（','(').replace('）',')')}\n")
                f.write(f"           {c['distance_info'].replace('运输距离','距离')}\n")
                f.write(f"           总运输距离：{c['total_distance']}\n\n")

            # M1
            f.write("--- 已堆存进口集装箱(M1) ---\n")
            for c in stored_import:
                f.write(f"{c['route_info'].replace('（','(').replace('）',')')}\n")
                f.write(f"           {c['distance_info'].replace('运输距离','距离')}\n")
                f.write(f"           总运输距离：{c['total_distance']}\n\n")

            # M2
            f.write("--- 已堆存出口集装箱(M2) ---\n")
            for c in stored_export:
                f.write(f"{c['route_info'].replace('（','(').replace('）',')')}\n")
                f.write(f"           {c['distance_info'].replace('运输距离','距离')}\n")
                f.write(f"           总运输距离：{c['total_distance']}\n\n")

            # 总运输距离
            f.write(f"\n总运输距离: {distance_cost}\n\n")

            # 目标函数详细分解（6箱区）
            f.write("===== 目标函数详细分解 =====\n")
            f.write(f"距离成本 (D): {distance_cost}\n\n")
            f.write("[6箱区聚合] 口径（P-1..P-4，R-1..R-2[铁路两组]）\n")
            f.write(f"  各箱区作业箱量: {zone_list6}\n")
            f.write(f"  最大作业箱量 (Fmax_6): {fmax}\n")
            f.write(f"  最小作业箱量 (Fmin_6): {fmin}\n")
            f.write(f"  极差 (F_6): {diff6}\n")
            f.write(f"\n总目标函数值: {total_objective}\n")
            f.write(f"  = 距离成本 ({distance_cost}) + 箱区作业箱量差异_聚合6键 ({diff6})\n\n")

            # 垂直堆叠核查（来源结果未提供）
            f.write("===== 垂直堆叠核查 =====\n")
            f.write("来源结果未提供垂直堆叠核查数据\n")

        print(f"✅ 已生成与 alns_result_strict.txt 格式一致的文档：{alns_like_output}")
    except Exception as e:
        print(f"❌ 生成 alns 格式文档失败：{e}")

if __name__ == "__main__":
    main()
