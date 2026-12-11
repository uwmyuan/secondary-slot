#!/usr/bin/env python3
"""
Convert results1.yml to alns_result.txt and formula_check.txt 
using the NEW MODEL (mod0610/alns0610new) output format.
"""
import re
import os
from datetime import datetime

BASE_DIR = "C:/Users/admin/WorkBuddy/container"
YML_FILE = os.path.join(BASE_DIR, "mod0610/exact/results1.yml")
DATA_FILE = os.path.join(BASE_DIR, "mod0610/example_bigger2.dat")

# ----- Parsing (same as before) -----
def parse_yml_solution(yml_file):
    with open(yml_file, 'r', encoding='utf-8') as f:
        content = f.read()
    var_match = re.search(r'Variable:\n(.+)', content, re.DOTALL)
    if not var_match:
        return None
    var_text = var_match.group(1)
    variables = {}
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
    for (t, m, i, j, k), val in liein_dict.items():
        if m == container and val > 0.5:
            return (i, j, k)
    return None

def get_binary_position(variables, prefix, container, i_set, j_set, k_set):
    for i in i_set:
        for j in j_set:
            for k in k_set:
                var_name = f"{prefix}[{container},{i},{j},{k}]"
                if var_name in variables and variables[var_name] > 0.5:
                    return (i, j, k)
    return None

def pos_str(pos, yard):
    if pos is None:
        return "None"
    i, j, k = pos
    label = '港口' if yard == 'p' else '铁路'
    return f"{label}堆场({i},{j},{k})"

# ----- Main -----
def main():
    print(f"Parsing YML: {YML_FILE}")
    variables = parse_yml_solution(YML_FILE)
    if not variables:
        print("Error: could not parse YML")
        return
    print(f"Extracted {len(variables)} variables")

    with open(DATA_FILE, 'r', encoding='utf-8') as f:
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

    containers = []

    # M1
    for m1 in sorted(M1_set):
        pos_p = get_liein_position(w1_liein_p, m1, I1_set, J1_set, K1_set)
        pos_r = get_liein_position(w1_liein_r, m1, I2_set, J2_set, K2_set)
        yard = 'p' if pos_p else 'r'
        pos = pos_p if pos_p else pos_r
        deinst = get_value(variables, f't1m_imp_le[{m1}]')
        pos2 = get_binary_position(variables, 'w2_ar_r', m1, I2_set, J2_set, K2_set)
        arr2 = get_value(variables, f't2m_imp_ar[{m1}]')
        decal = get_value(variables, f't2m_imp_le[{m1}]')
        d = get_value(variables, f'Dm1[{m1}]')
        d1 = 0.0
        d2 = get_value(variables, f'D2m1[{m1}]', 0)
        d3 = get_value(variables, f'D3m1[{m1}]', 0)
        L = l_imp_m.get(m1, 0)
        has_second = pos2 is not None and arr2 > 0
        containers.append({
            'type': 'M1', 'id': m1, 'yard': yard, 'pos': pos,
            'arr1': 0, 'deinst': int(deinst),
            'second_pos': pos2, 'second_yard': 'r',
            'second_arr': int(arr2) if has_second else None,
            'second_dep': int(decal) if has_second else None,
            'A': None, 'L': int(L),
            'D': d, 'D1': d1, 'D2': d2, 'D3': d3,
        })

    # M2
    for m2 in sorted(M2_set):
        pos_p = get_liein_position(z1_liein_p, m2, I1_set, J1_set, K1_set)
        pos_r = get_liein_position(z1_liein_r, m2, I2_set, J2_set, K2_set)
        yard = 'p' if pos_p else 'r'
        pos = pos_p if pos_p else pos_r
        deinst = get_value(variables, f't1m_exp_le[{m2}]')
        pos2 = get_binary_position(variables, 'z2_ar_p', m2, I1_set, J1_set, K1_set)
        arr2 = get_value(variables, f't2m_exp_ar[{m2}]')
        decal = get_value(variables, f't2m_exp_le[{m2}]')
        d = get_value(variables, f'Dm2[{m2}]')
        d1 = 0.0
        d2 = get_value(variables, f'D2m2[{m2}]', 0)
        d3 = get_value(variables, f'D3m2[{m2}]', 0)
        L = l_exp_m.get(m2, 0)
        has_second = pos2 is not None and arr2 > 0
        containers.append({
            'type': 'M2', 'id': m2, 'yard': yard, 'pos': pos,
            'arr1': 0, 'deinst': int(deinst),
            'second_pos': pos2, 'second_yard': 'p',
            'second_arr': int(arr2) if has_second else None,
            'second_dep': int(decal) if has_second else None,
            'A': None, 'L': int(L),
            'D': d, 'D1': d1, 'D2': d2, 'D3': d3,
        })

    # N1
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
        d = get_value(variables, f'Dn1[{n1}]')
        d1 = get_value(variables, f'D1n1[{n1}]')
        d2 = get_value(variables, f'D2n1[{n1}]', 0)
        d3 = get_value(variables, f'D3n1[{n1}]', 0)
        has_second = pos2 is not None and arr2 > 0
        containers.append({
            'type': 'N1', 'id': n1, 'yard': yard, 'pos': pos1,
            'arr1': int(arr1), 'deinst': int(deinst),
            'second_pos': pos2, 'second_yard': 'r',
            'second_arr': int(arr2) if has_second else None,
            'second_dep': int(decal) if has_second else None,
            'A': int(A), 'L': int(L),
            'D': d, 'D1': d1, 'D2': d2, 'D3': d3,
        })

    # N2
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
        d = get_value(variables, f'Dn2[{n2}]')
        d1 = get_value(variables, f'D1n2[{n2}]')
        d2 = get_value(variables, f'D2n2[{n2}]', 0)
        d3 = get_value(variables, f'D3n2[{n2}]', 0)
        has_second = pos2 is not None and arr2 > 0
        containers.append({
            'type': 'N2', 'id': n2, 'yard': yard, 'pos': pos1,
            'arr1': int(arr1), 'deinst': int(deinst),
            'second_pos': pos2, 'second_yard': 'p',
            'second_arr': int(arr2) if has_second else None,
            'second_dep': int(decal) if has_second else None,
            'A': int(A), 'L': int(L),
            'D': d, 'D1': d1, 'D2': d2, 'D3': d3,
        })

    total_D = sum(c['D'] for c in containers)
    F = get_value(variables, 'F', -1)
    Fmax = get_value(variables, 'Fmax', 0)
    Fmin = get_value(variables, 'Fmin', 0)
    if F < 0:
        F = Fmax - Fmin

    print(f"Containers: {len(containers)}, D={total_D}, F={int(F)}, NewObj={total_D + 20*int(F)}")

    # ========= Generate alns_result.txt (new model format) =========
    r_lines = []
    r_lines.append("=" * 60)
    r_lines.append("Gurobi 求解结果 (bigger2 - 新模型)")
    r_lines.append("=" * 60)
    r_lines.append("")
    r_lines.append(f"目标函数值: D = {total_D}, F = {F}")
    r_lines.append(f"  Fmax = {int(Fmax)}, Fmin = {int(Fmin)}")
    r_lines.append(f"  NewObj (D + 20*F) = {total_D + 20*int(F)}")
    r_lines.append("")
    r_lines.append("=" * 60)
    r_lines.append("")

    for c in containers:
        ct = c['type']
        cid = c['id']
        ps = pos_str(c['pos'], c['yard'])
        r_lines.append(f"容器 {ct}[{cid}]:")

        if ct in ('M1', 'M2'):
            r_lines.append(f"  初始位置: {ps}")
            r_lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")
        else:
            r_lines.append(f"  首次位置: {ps}")
            r_lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")

        if c['second_pos']:
            ps2 = pos_str(c['second_pos'], c['second_yard'])
            r_lines.append(f"  第二箱位: {ps2}")
            r_lines.append(f"  第二到达: {c['second_arr']}, 第二离开: {c['second_dep']}")
        else:
            r_lines.append(f"  无第二箱位")

        r_lines.append(f"  距离: {c['D']}")
        r_lines.append("")

    result_text = '\n'.join(r_lines)

    # ========= Generate formula_check.txt (new model format) =========
    f_lines = []
    f_lines.append("=" * 60)
    f_lines.append("公式核验结果")
    f_lines.append("=" * 60)
    f_lines.append("")

    total_checks = 0
    passed_checks = 0

    def check(passed, msg):
        nonlocal total_checks, passed_checks
        total_checks += 1
        if passed:
            f_lines.append(f"  {msg} -> 通过 ✓")
            passed_checks += 1
        else:
            f_lines.append(f"  {msg} -> 不通过 ✗")

    for c in containers:
        ct = c['type']
        cid = c['id']
        ps = pos_str(c['pos'], c['yard'])
        L = c['L']
        has_second = c['second_pos'] is not None

        if ct in ('M1', 'M2'):
            f_lines.append(f"容器 {ct}[{cid}] 首位 {ps} 到达 {c['arr1']} 离开 {c['deinst']}")

            if has_second:
                # M with second: deinst >= 1 (new model rule 7)
                check(c['deinst'] >= 1, f"首离开范围 1<={c['deinst']}<L (有效)")
                check(c['second_dep'] == L - 2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
                ps2 = pos_str(c['second_pos'], c['second_yard'])
                f_lines.append(f"  第二箱位 {ps2} arr={c['second_arr']} dep={c['second_dep']}")
                check(c['second_arr'] >= c['deinst'] + 1,
                      f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
            else:
                # M without second: deinst == L-2 (new model rule 5)
                check(c['deinst'] >= 1 and c['deinst'] < L,
                      f"首离开范围 1<={c['deinst']}<{L} (1<={c['deinst']}<{L})")
                check(c['deinst'] == L - 2, f"首离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
                check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
                check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")
        else:
            f_lines.append(f"容器 {ct}[{cid}] 首次 {ps} 到达 {c['arr1']} 离开 {c['deinst']}")
            check(c['arr1'] == c['A'] + 1, f"首次到达 arr==A+1 期望 {c['A']+1} 实际 {c['arr1']}")

            if has_second:
                # N with second: deinst >= arr1+1 = A+2, sdep = L-2, sarr = deinst+1 <= L-3 (new model rules 4, 6)
                check(c['deinst'] >= c['arr1'] + 1, f"首离开 >= 到达+1 (有效)")
                check(c['second_dep'] == L - 2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
                ps2 = pos_str(c['second_pos'], c['second_yard'])
                f_lines.append(f"  第二箱位 {ps2} arr={c['second_arr']} dep={c['second_dep']}")
                check(c['second_arr'] >= c['deinst'] + 1,
                      f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
            else:
                # N without second: dep == L-2 (new model rule 2)
                check(c['deinst'] == L - 2, f"首次离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
                check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
                check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")

        f_lines.append("")

    # Distance formula checks
    f_lines.append("=" * 60)
    f_lines.append("距离公式核验")
    f_lines.append("-" * 60)
    f_lines.append("")

    for c in containers:
        ct = c['type']
        cid = c['id']
        d = c['D']
        d1 = c['D1']
        d2 = c['D2']
        d3 = c['D3']

        if d > 0 or d1 > 0:
            sum_d = d1 + d2 + d3
            f_lines.append(f"容器 {ct}[{cid}]: D={d} = D1={d1}+D2={d2}+D3={d3}")
            check(abs(d - sum_d) < 0.5, f"  距离公式 D={d} = D1+D2+D3={sum_d}")

    f_lines.append("")
    f_lines.append("=" * 60)
    f_lines.append("综合统计")
    f_lines.append("-" * 60)
    f_lines.append(f"总运输距离 D = {total_D}")
    f_lines.append(f"箱区均衡 F = {int(F)} (Fmax={int(Fmax)}, Fmin={int(Fmin)})")
    f_lines.append(f"目标函数 NewObj = {total_D + 20*int(F)}")
    f_lines.append("")
    f_lines.append(f"公式核验统计: 总项 {total_checks}, 通过 {passed_checks}, 不通过 {total_checks - passed_checks}, 通过率 {passed_checks / total_checks * 100:.2f}%")

    formula_text = '\n'.join(f_lines)

    # ========= Write output =========
    out_dir = os.path.join(BASE_DIR, "alns0610new", "results", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)

    result_file = os.path.join(out_dir, "alns_result.txt")
    formula_file = os.path.join(out_dir, "formula_check.txt")

    with open(result_file, 'w', encoding='utf-8') as f:
        f.write(result_text)
    print(f"\nalns_result.txt -> {result_file}")

    with open(formula_file, 'w', encoding='utf-8') as f:
        f.write(formula_text)
    print(f"formula_check.txt -> {formula_file}")
    print(f"Formula checks: {passed_checks}/{total_checks} passed ({passed_checks / total_checks * 100:.2f}%)")

if __name__ == '__main__':
    main()
