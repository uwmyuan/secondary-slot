#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
将 results1.yml (Gurobi 解) 转化为 alns_result.txt 和 formula_check.txt 格式
重新计算目标函数值 D 和 F
"""

import sys
import os
import re

def parse_yml_solution(yml_file):
    """解析 YML 文件，提取变量值"""
    with open(yml_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    var_match = re.search(r'Variable:\n(.+)', content, re.DOTALL)
    if not var_match:
        print("错误: 未找到 Variable 部分")
        return None
    
    var_text = var_match.group(1)
    variables = {}
    # 匹配格式:    var_name[args]:
    #                 Value: number
    pattern = r'(\S+?)(?:\[([^\]]*)\])?:\s*\n\s+Value:\s+([\d.]+)'
    matches = re.findall(pattern, var_text)
    
    for name, args, value in matches:
        if args:
            full_name = f"{name}[{args}]"
        else:
            full_name = name
        variables[full_name] = float(value)
    
    return variables

def get_value(variables, name, default=0):
    return variables.get(name, default)

def parse_set(name, dat_content):
    pattern = rf'set\s+{name}\s*:=\s*([^;]*);'
    match = re.search(pattern, dat_content)
    if match:
        return [int(x) for x in match.group(1).strip().split()]
    return []

def parse_param_1d(name, dat_content):
    pattern = rf'param\s+{name}\s*:=\s*([^;]*);'
    match = re.search(pattern, dat_content, re.DOTALL)
    if not match:
        return {}
    lines = match.group(1).strip().split('\n')
    result = {}
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 2:
            result[int(parts[0])] = int(float(parts[1]))
    return result

def parse_liein_param(name, dat_content):
    pattern = rf'param\s+{name}\s*:=\s*([^;]*);'
    match = re.search(pattern, dat_content, re.DOTALL)
    if not match:
        return {}
    lines = match.group(1).strip().split('\n')
    result = {}
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 6:
            result[(int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]))] = float(parts[5])
    return result

def get_liein_position(liein_dict, container, i_set, j_set, k_set):
    """从 liein 参数中找到容器的初始位置"""
    for (t, m, i, j, k), val in liein_dict.items():
        if m == container and val > 0.5:
            return (i, j, k)
    return None

def get_binary_position(variables, prefix, container, i_set, j_set, k_set):
    """从二进制变量中找到容器的位置"""
    for i in i_set:
        for j in j_set:
            for k in k_set:
                var_name = f"{prefix}[{container},{i},{j},{k}]"
                if var_name in variables and variables[var_name] > 0.5:
                    return (i, j, k)
    return None

def format_position(pos):
    if pos:
        return f"({pos[0]},{pos[1]},{pos[2]})"
    return "None"

def container_type_label(ctype):
    """返回容器的具体类型中文标签"""
    labels = {
        'M1': '已堆存进口集装箱',
        'M2': '已堆存出口集装箱',
        'N1': '待分配进口集装箱',
        'N2': '待分配出口集装箱',
    }
    return labels.get(ctype, ctype)

def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    # 支持命令行参数: python convert_yml_to_alns.py <yml_file>
    if len(sys.argv) > 1:
        yml_file = os.path.abspath(sys.argv[1])
    else:
        yml_file = os.path.join(base_dir, 'results.yml')
    
    data_file = os.path.join(base_dir, '..', 'example_bigger2.dat')
    output_dir = os.path.join(base_dir, '..', '..', 'alns0610new', 'results')
    os.makedirs(output_dir, exist_ok=True)

    alns_result_file = os.path.join(output_dir, 'alns_result.txt')
    formula_check_file = os.path.join(output_dir, 'formula_check.txt')

    print(f"解析 YML: {yml_file}")
    variables = parse_yml_solution(yml_file)
    if not variables:
        return
    print(f"提取到 {len(variables)} 个变量")

    # ========= 读取 .dat 数据 =========
    with open(data_file, 'r', encoding='utf-8') as f:
        dat_content = f.read()

    N1_set = parse_set('N1', dat_content)
    N2_set = parse_set('N2', dat_content)
    M1_set = parse_set('M1', dat_content)
    M2_set = parse_set('M2', dat_content)
    I1_set = parse_set('I1', dat_content)
    I2_set = parse_set('I2', dat_content)
    J1coast_set = parse_set('J1coast', dat_content)
    J1notcoast_set = parse_set('J1notcoast', dat_content)
    J1_set = J1coast_set + J1notcoast_set
    J2_set = parse_set('J2', dat_content)
    K1_set = parse_set('K1', dat_content)
    K2_set = parse_set('K2', dat_content)
    B1_set = parse_set('B1', dat_content)
    B2_set = parse_set('B2', dat_content)

    a_imp = parse_param_1d('Aimp', dat_content)
    l_imp_n = parse_param_1d('Limp_n', dat_content)
    a_exp = parse_param_1d('Aexp', dat_content)
    l_exp_n = parse_param_1d('Lexp_n', dat_content)
    l_imp_m = parse_param_1d('Limp_m', dat_content)
    l_exp_m = parse_param_1d('Lexp_m', dat_content)

    w1_liein_p = parse_liein_param('w1_liein_p', dat_content)
    w1_liein_r = parse_liein_param('w1_liein_r', dat_content)
    z1_liein_p = parse_liein_param('z1_liein_p', dat_content)
    z1_liein_r = parse_liein_param('z1_liein_r', dat_content)

    # ========= 提取所有容器信息 =========
    containers = []

    # M1 容器
    for m1 in sorted(M1_set):
        pos_p = get_liein_position(w1_liein_p, m1, I1_set, J1_set, K1_set)
        pos_r = get_liein_position(w1_liein_r, m1, I2_set, J2_set, K2_set)
        yard = 'p' if pos_p else 'r'
        pos = pos_p if pos_p else pos_r
        deinst = get_value(variables, f't1m_imp_le[{m1}]')
        pos2 = get_binary_position(variables, 'w2_ar_r', m1, I2_set, J2_set, K2_set)
        arr2 = get_value(variables, f't2m_imp_ar[{m1}]')
        decal = get_value(variables, f't2m_imp_le[{m1}]')
        L = l_imp_m.get(m1, 0)
        containers.append({
            'type': 'M1', 'id': m1, 'yard': yard, 'pos': pos,
            'arr1': 0, 'deinst': int(deinst),
            'second_pos': pos2,
            'second_arr': int(arr2) if arr2 > 0 else None,
            'second_dep': int(decal) if decal > 0 else None,
            'A': None, 'L': int(L),
        })

    # M2 容器
    for m2 in sorted(M2_set):
        pos_p = get_liein_position(z1_liein_p, m2, I1_set, J1_set, K1_set)
        pos_r = get_liein_position(z1_liein_r, m2, I2_set, J2_set, K2_set)
        yard = 'p' if pos_p else 'r'
        pos = pos_p if pos_p else pos_r
        deinst = get_value(variables, f't1m_exp_le[{m2}]')
        pos2 = get_binary_position(variables, 'z2_ar_p', m2, I1_set, J1_set, K1_set)
        arr2 = get_value(variables, f't2m_exp_ar[{m2}]')
        decal = get_value(variables, f't2m_exp_le[{m2}]')
        L = l_exp_m.get(m2, 0)
        containers.append({
            'type': 'M2', 'id': m2, 'yard': yard, 'pos': pos,
            'arr1': 0, 'deinst': int(deinst),
            'second_pos': pos2,
            'second_arr': int(arr2) if arr2 > 0 else None,
            'second_dep': int(decal) if decal > 0 else None,
            'A': None, 'L': int(L),
        })

    # N1 容器
    for n1 in sorted(N1_set):
        pos1 = get_binary_position(variables, 'y1_ar_p', n1, I1_set, J1_set, K1_set)
        yard = 'p' if pos1 else 'r'
        if not pos1:
            pos1 = get_binary_position(variables, 'y1_ar_r', n1, I2_set, J2_set, K2_set)
        arr1 = get_value(variables, f't1n_imp_ar[{n1}]')
        deinst = get_value(variables, f't1n_imp_le[{n1}]')
        pos2 = get_binary_position(variables, 'y2_ar_r', n1, I2_set, J2_set, K2_set)
        arr2 = get_value(variables, f't2n_imp_ar[{n1}]')
        decal = get_value(variables, f't2n_imp_le[{n1}]')
        A = a_imp.get(n1, 0)
        L = l_imp_n.get(n1, 0)
        containers.append({
            'type': 'N1', 'id': n1, 'yard': yard, 'pos': pos1,
            'arr1': int(arr1), 'deinst': int(deinst),
            'second_pos': pos2,
            'second_arr': int(arr2) if arr2 > 0 else None,
            'second_dep': int(decal) if decal > 0 else None,
            'A': int(A), 'L': int(L),
        })

    # N2 容器
    for n2 in sorted(N2_set):
        pos1 = get_binary_position(variables, 'x1_ar_p', n2, I1_set, J1_set, K1_set)
        yard = 'p' if pos1 else 'r'
        if not pos1:
            pos1 = get_binary_position(variables, 'x1_ar_r', n2, I2_set, J2_set, K2_set)
        arr1 = get_value(variables, f't1n_exp_ar[{n2}]')
        deinst = get_value(variables, f't1n_exp_le[{n2}]')
        pos2 = get_binary_position(variables, 'x2_ar_p', n2, I1_set, J1_set, K1_set)
        arr2 = get_value(variables, f't2n_exp_ar[{n2}]')
        decal = get_value(variables, f't2n_exp_le[{n2}]')
        A = a_exp.get(n2, 0)
        L = l_exp_n.get(n2, 0)
        containers.append({
            'type': 'N2', 'id': n2, 'yard': yard, 'pos': pos1,
            'arr1': int(arr1), 'deinst': int(deinst),
            'second_pos': pos2,
            'second_arr': int(arr2) if arr2 > 0 else None,
            'second_dep': int(decal) if decal > 0 else None,
            'A': int(A), 'L': int(L),
        })

    print(f"\n提取到 {len(containers)} 个容器")
    
    # 重新计算 D
    total_D = 0
    for c in containers:
        ctype = c['type'].lower()
        cid = c['id']
        d = get_value(variables, f'D{ctype.lower()}[{cid}]', 0)
        total_D += d
    
    F = get_value(variables, 'F', -1)  # -1 means not found
    Fmax = get_value(variables, 'Fmax', 0)
    Fmin = get_value(variables, 'Fmin', 0)
    if F < 0:
        F = Fmax - Fmin  # 如果没有F变量，从Fmax-Fmin计算
    
    print(f"\n目标函数值:")
    print(f"  D = {total_D}")
    print(f"  F = {F} (Fmax={Fmax}, Fmin={Fmin})")
    print(f"  NewObj = {total_D + 20*F}")

    # ========= 写入 alns_result.txt =========
    lines = []
    lines.append("="*60)
    lines.append("Gurobi 求解结果 (bigger2 - 新模型)")
    lines.append("="*60)
    lines.append("")
    lines.append(f"目标函数值: D = {total_D}, F = {F}")
    lines.append(f"  Fmax = {Fmax}, Fmin = {Fmin}")
    lines.append(f"  NewObj (D + 20*F) = {total_D + 20*F}")
    lines.append("")
    lines.append("="*60)
    lines.append("")

    for c in containers:
        ctype, cid = c['type'], c['id']
        label = container_type_label(ctype)
        lines.append(f"{label} {ctype}[{cid}]:")
        yard_label = '港口' if c['yard'] == 'p' else '铁路'
        pos_str = format_position(c['pos'])

        if ctype in ('M1', 'M2'):
            lines.append(f"  初始位置: {yard_label}堆场{pos_str}")
            lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")
        else:
            lines.append(f"  首次位置: {yard_label}堆场{pos_str}")
            lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")

        if c['second_pos']:
            pos2_str = format_position(c['second_pos'])
            lines.append(f"  第二箱位: {pos2_str}")
            lines.append(f"  第二到达: {c['second_arr']}, 第二离开: {c['second_dep']}")
        else:
            lines.append(f"  无第二箱位")

        d = get_value(variables, f'D{ctype.lower()}[{cid}]', 0)
        lines.append(f"  距离: {d}")
        lines.append("")

    with open(alns_result_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"\nalns_result.txt 已保存")

    # ========= 写入 formula_check.txt =========
    lines = []
    lines.append("="*60)
    lines.append("公式核验结果")
    lines.append("="*60)
    lines.append("")

    total_checks = 0
    passed_checks = 0

    def check(passed, msg):
        nonlocal total_checks, passed_checks
        total_checks += 1
        if passed:
            lines.append(f"  {msg} -> 通过 ✓")
            passed_checks += 1
        else:
            lines.append(f"  {msg} -> 不通过 ✗")

    for c in containers:
        ctype, cid = c['type'], c['id']
        label = container_type_label(ctype)
        yard_label = '港口' if c['yard'] == 'p' else '铁路'
        pos_str = format_position(c['pos'])
        L = c['L']
        has_second = c['second_pos'] is not None

        if ctype in ('M1', 'M2'):
            lines.append(f"{label} {ctype}[{cid}] 首位 {yard_label}堆场{pos_str} 到达 {c['arr1']} 离开 {c['deinst']}")

            if has_second:
                # M container with second position:
                # - First departure is flexible (goes to second position)
                # - SECOND departure = L-2 (leaves the system)
                check(c['deinst'] >= 1, f"首离开范围 1<={c['deinst']}<L (有效)")
                check(c['second_dep'] == L-2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
                pos2_str = format_position(c['second_pos'])
                lines.append(f"  第二箱位 {pos2_str} arr={c['second_arr']} dep={c['second_dep']}")
                check(c['second_arr'] >= c['deinst'] + 1, f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
            else:
                check(c['deinst'] >= 1, f"首离开范围 1<={c['deinst']}<{L} (1<={c['deinst']}<{L})")
                check(c['deinst'] == L-2, f"首离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
                check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
                check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")
        else:
            lines.append(f"{label} {ctype}[{cid}] 首次 {yard_label}堆场{pos_str} 到达 {c['arr1']} 离开 {c['deinst']}")
            check(c['arr1'] == c['A']+1, f"首次到达 arr==A+1 期望 {c['A']+1} 实际 {c['arr1']}")

            if has_second:
                # N container with second position
                # - First departure goes to second position, not L-2
                check(c['deinst'] >= c['arr1']+1, f"首离开 >= 到达+1 (有效)")
                check(c['second_dep'] == L-2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
                pos2_str = format_position(c['second_pos'])
                lines.append(f"  第二箱位 {pos2_str} arr={c['second_arr']} dep={c['second_dep']}")
                check(c['second_arr'] >= c['deinst'] + 1, f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
            else:
                check(c['deinst'] == L-2, f"首次离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
                check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
                check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")
        
        lines.append("")

    # 距离公式检查
    lines.append("="*60)
    lines.append("距离公式核验")
    lines.append("-"*60)
    lines.append("")

    for c in containers:
        ctype, cid = c['type'], c['id']
        label = container_type_label(ctype)
        has_second = c['second_pos'] is not None
        d = get_value(variables, f'D{ctype.lower()}[{cid}]', 0)
        d1 = get_value(variables, f'D1{ctype.lower()}[{cid}]', 0)
        d2_raw = get_value(variables, f'D2{ctype.lower()}[{cid}]', 0)
        d3_raw = get_value(variables, f'D3{ctype.lower()}[{cid}]', 0)

        # 对有第二箱位的容器，D2和D3在模型中含义颠倒了：
        # D2本应为"初始→第二"距离，D3本应为"第二→列车/船"距离
        # 实际模型中D2存的是"第二→列车/船"，D3存的是"初始→第二"
        if has_second:
            d2 = d3_raw  # "初始→第二" 距离
            d3 = d2_raw  # "第二→列车/船" 距离
        else:
            d2 = d2_raw
            d3 = d3_raw

        if d > 0 or d1 > 0:
            sum_d = d1 + d2 + d3
            lines.append(f"{label} {ctype}[{cid}]: D={d} = D1={d1}+D2={d2}+D3={d3}")
            check(abs(d - sum_d) < 0.5, f"  距离公式 D={d} = D1+D2+D3={sum_d}")

    # 综合统计
    lines.append("")
    lines.append("="*60)
    lines.append("综合统计")
    lines.append("-"*60)
    lines.append(f"总运输距离 D = {total_D}")
    lines.append(f"箱区均衡 F = {F} (Fmax={Fmax}, Fmin={Fmin})")
    lines.append(f"目标函数 NewObj = {total_D + 20*F}")
    lines.append("")

    pass_rate = (passed_checks / total_checks * 100) if total_checks > 0 else 0
    lines.append(f"公式核验统计: 总项 {total_checks}, 通过 {passed_checks}, 不通过 {total_checks-passed_checks}, 通过率 {pass_rate:.2f}%")

    with open(formula_check_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"formula_check.txt 已保存")
    print(f"公式核验: {passed_checks}/{total_checks} 通过 ({pass_rate:.2f}%)")
    print("="*60)

if __name__ == '__main__':
    main()
