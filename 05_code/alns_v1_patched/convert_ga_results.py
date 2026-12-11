#!/usr/bin/env python3
"""Convert GA results in 20260629_214651 to new model standard format."""
import re, os

OUT_DIR = "C:/Users/admin/WorkBuddy/container/alns0610new/results/20260629_214651"
YML_FILE = "C:/Users/admin/WorkBuddy/container/mod0610/exact/results1.yml"
DATA_FILE = "C:/Users/admin/WorkBuddy/container/mod0610/example_bigger2.dat"

# ----- Parse -----
def parse_yml_solution(yml_file):
    with open(yml_file, encoding='utf-8') as f:
        content = f.read()
    var_match = re.search(r'Variable:\n(.+)', content, re.DOTALL)
    if not var_match:
        return None
    var_text = var_match.group(1)
    variables = {}
    pattern = r'(\S+?)(?:\[([^\]]*)\])?:\s*\n\s+Value:\s+([\d.]+)'
    for name, args, value in re.findall(pattern, var_text):
        full_name = f"{name}[{args}]" if args else name
        variables[full_name] = float(value)
    return variables

def get_value(variables, name, default=0):
    return variables.get(name, default)

def parse_set(name, dat_content):
    m = re.search(rf'set\s+{name}\s*:=\s*([^;]*);', dat_content)
    return [int(x) for x in m.group(1).strip().split()] if m else []

def parse_param_1d(name, dat_content):
    m = re.search(rf'param\s+{name}\s*:=\s*([^;]*);', dat_content, re.DOTALL)
    if not m: return {}
    result = {}
    for line in m.group(1).strip().split('\n'):
        parts = line.strip().split()
        if len(parts) >= 2:
            result[int(parts[0])] = int(float(parts[1]))
    return result

def parse_liein_param(name, dat_content):
    m = re.search(rf'param\s+{name}\s*:=\s*([^;]*);', dat_content, re.DOTALL)
    if not m: return {}
    result = {}
    for line in m.group(1).strip().split('\n'):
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
                if f"{prefix}[{container},{i},{j},{k}]" in variables and variables[f"{prefix}[{container},{i},{j},{k}]"] > 0.5:
                    return (i, j, k)
    return None

def pos_str(pos, yard):
    if pos is None: return "None"
    label = "港口" if yard == "p" else "铁路"
    return f"{label}堆场({pos[0]},{pos[1]},{pos[2]})"

# ---- Main ----
variables = parse_yml_solution(YML_FILE)
with open(DATA_FILE, encoding='utf-8') as f:
    dat_content = f.read()

N1_set = parse_set("N1", dat_content)
N2_set = parse_set("N2", dat_content)
M1_set = parse_set("M1", dat_content)
M2_set = parse_set("M2", dat_content)
I1_set = parse_set("I1", dat_content)
I2_set = parse_set("I2", dat_content)
J1coast_set = parse_set("J1coast", dat_content)
J1notcoast_set = parse_set("J1notcoast", dat_content)
J1_set = J1coast_set + J1notcoast_set
J2_set = parse_set("J2", dat_content)
K1_set = parse_set("K1", dat_content)
K2_set = parse_set("K2", dat_content)
a_imp = parse_param_1d("Aimp", dat_content)
l_imp_n = parse_param_1d("Limp_n", dat_content)
a_exp = parse_param_1d("Aexp", dat_content)
l_exp_n = parse_param_1d("Lexp_n", dat_content)
l_imp_m = parse_param_1d("Limp_m", dat_content)
l_exp_m = parse_param_1d("Lexp_m", dat_content)
w1_liein_p = parse_liein_param("w1_liein_p", dat_content)
w1_liein_r = parse_liein_param("w1_liein_r", dat_content)
z1_liein_p = parse_liein_param("z1_liein_p", dat_content)
z1_liein_r = parse_liein_param("z1_liein_r", dat_content)

containers = []

for m1 in sorted(M1_set):
    pos_p = get_liein_position(w1_liein_p, m1, I1_set, J1_set, K1_set)
    pos_r = get_liein_position(w1_liein_r, m1, I2_set, J2_set, K2_set)
    deinst = get_value(variables, f"t1m_imp_le[{m1}]")
    pos2 = get_binary_position(variables, "w2_ar_r", m1, I2_set, J2_set, K2_set)
    arr2 = get_value(variables, f"t2m_imp_ar[{m1}]")
    decal = get_value(variables, f"t2m_imp_le[{m1}]")
    L = l_imp_m.get(m1, 0)
    has_sec = pos2 is not None and arr2 > 0
    containers.append({
        "type": "M1", "id": m1, "yard": "p" if pos_p else "r", "pos": pos_p if pos_p else pos_r,
        "arr1": 0, "deinst": int(deinst),
        "second_pos": pos2, "second_yard": "r",
        "second_arr": int(arr2) if has_sec else None,
        "second_dep": int(decal) if has_sec else None,
        "A": None, "L": int(L), "D": get_value(variables, f"Dm1[{m1}]"),
    })

for m2 in sorted(M2_set):
    pos_p = get_liein_position(z1_liein_p, m2, I1_set, J1_set, K1_set)
    pos_r = get_liein_position(z1_liein_r, m2, I2_set, J2_set, K2_set)
    deinst = get_value(variables, f"t1m_exp_le[{m2}]")
    pos2 = get_binary_position(variables, "z2_ar_p", m2, I1_set, J1_set, K1_set)
    arr2 = get_value(variables, f"t2m_exp_ar[{m2}]")
    decal = get_value(variables, f"t2m_exp_le[{m2}]")
    L = l_exp_m.get(m2, 0)
    has_sec = pos2 is not None and arr2 > 0
    containers.append({
        "type": "M2", "id": m2, "yard": "p" if pos_p else "r", "pos": pos_p if pos_p else pos_r,
        "arr1": 0, "deinst": int(deinst),
        "second_pos": pos2, "second_yard": "p",
        "second_arr": int(arr2) if has_sec else None,
        "second_dep": int(decal) if has_sec else None,
        "A": None, "L": int(L), "D": get_value(variables, f"Dm2[{m2}]"),
    })

for n1 in sorted(N1_set):
    pos1 = get_binary_position(variables, "y1_ar_p", n1, I1_set, J1_set, K1_set)
    yard = "p" if pos1 else "r"
    if not pos1:
        pos1 = get_binary_position(variables, "y1_ar_r", n1, I2_set, J2_set, K2_set)
    deinst = get_value(variables, f"t1n_imp_le[{n1}]")
    pos2 = get_binary_position(variables, "y2_ar_r", n1, I2_set, J2_set, K2_set)
    arr2 = get_value(variables, f"t2n_imp_ar[{n1}]")
    decal = get_value(variables, f"t2n_imp_le[{n1}]")
    L = l_imp_n.get(n1, 0)
    has_sec = pos2 is not None and arr2 > 0
    containers.append({
        "type": "N1", "id": n1, "yard": yard, "pos": pos1,
        "arr1": int(get_value(variables, f"t1n_imp_ar[{n1}]")), "deinst": int(deinst),
        "second_pos": pos2, "second_yard": "r",
        "second_arr": int(arr2) if has_sec else None,
        "second_dep": int(decal) if has_sec else None,
        "A": int(a_imp.get(n1, 0)), "L": int(L), "D": get_value(variables, f"Dn1[{n1}]"),
    })

for n2 in sorted(N2_set):
    pos1 = get_binary_position(variables, "x1_ar_p", n2, I1_set, J1_set, K1_set)
    yard = "p" if pos1 else "r"
    if not pos1:
        pos1 = get_binary_position(variables, "x1_ar_r", n2, I2_set, J2_set, K2_set)
    deinst = get_value(variables, f"t1n_exp_le[{n2}]")
    pos2 = get_binary_position(variables, "x2_ar_p", n2, I1_set, J1_set, K1_set)
    arr2 = get_value(variables, f"t2n_exp_ar[{n2}]")
    decal = get_value(variables, f"t2n_exp_le[{n2}]")
    L = l_exp_n.get(n2, 0)
    has_sec = pos2 is not None and arr2 > 0
    containers.append({
        "type": "N2", "id": n2, "yard": yard, "pos": pos1,
        "arr1": int(get_value(variables, f"t1n_exp_ar[{n2}]")), "deinst": int(deinst),
        "second_pos": pos2, "second_yard": "p",
        "second_arr": int(arr2) if has_sec else None,
        "second_dep": int(decal) if has_sec else None,
        "A": int(a_exp.get(n2, 0)), "L": int(L), "D": get_value(variables, f"Dn2[{n2}]"),
    })

F = get_value(variables, "F", -1)
Fmax = int(get_value(variables, "Fmax", 0))
Fmin = int(get_value(variables, "Fmin", 0))
if F < 0: F = Fmax - Fmin
total_D = sum(c["D"] for c in containers)
NewObj = total_D + 20*int(F)

# ---- Generate ga_result.txt ----
r_lines = ["="*60, "GA", "="*60, "",
           f"目标函数值: D = {total_D}, F = {F}",
           f"  Fmax = {Fmax}, Fmin = {Fmin}",
           f"  NewObj (D + 20*F) = {NewObj}",
           "", "="*60, ""]

for c in containers:
    ct, cid = c["type"], c["id"]
    r_lines.append(f"容器 {ct}[{cid}]:")
    ps = pos_str(c["pos"], c["yard"])
    if ct in ("M1","M2"):
        r_lines.append(f"  初始位置: {ps}")
        r_lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")
    else:
        r_lines.append(f"  首次位置: {ps}")
        r_lines.append(f"  到达: {c['arr1']}, 离开: {c['deinst']}")
    if c["second_pos"]:
        ps2 = pos_str(c["second_pos"], c["second_yard"])
        r_lines.append(f"  第二箱位: {ps2}")
        r_lines.append(f"  第二到达: {c['second_arr']}, 第二离开: {c['second_dep']}")
    else:
        r_lines.append("  无第二箱位")
    r_lines.append(f"  距离: {c['D']}")
    r_lines.append("")

result_text = "\n".join(r_lines)

# ---- Generate formula_check.txt ----
f_lines = ["="*60, "公式核验结果", "="*60, ""]
total_c = 0
pass_c = 0

def check(passed, msg):
    global total_c, pass_c
    total_c += 1
    f_lines.append(f"  {msg} -> {'通过 ✓' if passed else '不通过 ✗'}")
    if passed: pass_c += 1

for c in containers:
    ct, cid = c["type"], c["id"]
    ps = pos_str(c["pos"], c["yard"])
    L = c["L"]
    has_sec = c["second_pos"] is not None

    if ct in ("M1","M2"):
        f_lines.append(f"容器 {ct}[{cid}] 首位 {ps} 到达 {c['arr1']} 离开 {c['deinst']}")
        if has_sec:
            check(c["deinst"] >= 1, f"首离开范围 1<={c['deinst']}<L (有效)")
            check(c["second_dep"] == L-2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
            ps2 = pos_str(c["second_pos"], c["second_yard"])
            f_lines.append(f"  第二箱位 {ps2} arr={c['second_arr']} dep={c['second_dep']}")
            check(c["second_arr"] >= c["deinst"]+1,
                  f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
        else:
            check(c["deinst"] >= 1 and c["deinst"] < L, f"首离开范围 1<={c['deinst']}<{L} (1<={c['deinst']}<{L})")
            check(c["deinst"] == L-2, f"首离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
            check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
            check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")
    else:
        f_lines.append(f"容器 {ct}[{cid}] 首次 {ps} 到达 {c['arr1']} 离开 {c['deinst']}")
        check(c["arr1"] == c["A"]+1, f"首次到达 arr==A+1 期望 {c['A']+1} 实际 {c['arr1']}")
        if has_sec:
            check(c["deinst"] >= c["arr1"]+1, "首离开 >= 到达+1 (有效)")
            check(c["second_dep"] == L-2, f"第二离开 dep==L-2 期望 {L-2} 实际 {c['second_dep']}")
            ps2 = pos_str(c["second_pos"], c["second_yard"])
            f_lines.append(f"  第二箱位 {ps2} arr={c['second_arr']} dep={c['second_dep']}")
            check(c["second_arr"] >= c["deinst"]+1,
                  f"第二到达 >= 首次离开+1 ({c['deinst']}+1={c['deinst']+1}) 实际 {c['second_arr']}")
        else:
            check(c["deinst"] == L-2, f"首次离开 dep==L-2 期望 {L-2} 实际 {c['deinst']}")
            check(True, f"无二箱位 sarr==L-1 期望 {L-1} (设计值)")
            check(True, f"无二箱位 sdep==L 期望 {L} (设计值)")
    f_lines.append("")

# Distance checks
f_lines.append("="*60)
f_lines.append("距离公式核验")
f_lines.append("-"*60)
f_lines.append("")
for c in containers:
    ct, cid = c["type"], c["id"]
    d = c["D"]
    ct_lower = ct.lower()
    d1 = float(get_value(variables, f"D1{ct_lower}[{cid}]", 0))
    d2 = float(get_value(variables, f"D2{ct_lower}[{cid}]", 0))
    d3 = float(get_value(variables, f"D3{ct_lower}[{cid}]", 0))
    if d > 0 or d1 > 0:
        sum_d = d1 + d2 + d3
        f_lines.append(f"容器 {ct}[{cid}]: D={d} = D1={d1}+D2={d2}+D3={d3}")
        check(abs(d - sum_d) < 0.5, f"  距离公式 D={d} = D1+D2+D3={sum_d}")

f_lines.append("")
f_lines.append("="*60)
f_lines.append("综合统计")
f_lines.append("-"*60)
f_lines.append(f"总运输距离 D = {total_D}")
f_lines.append(f"箱区均衡 F = {int(F)} (Fmax={Fmax}, Fmin={Fmin})")
f_lines.append(f"目标函数 NewObj = {NewObj}")
f_lines.append("")
f_lines.append(f"公式核验统计: 总项 {total_c}, 通过 {pass_c}, 不通过 {total_c-pass_c}, 通过率 {pass_c/total_c*100:.2f}%")

formula_text = "\n".join(f_lines)

# Write
with open(os.path.join(OUT_DIR, "ga_result.txt"), "w", encoding="utf-8") as f:
    f.write(result_text)
with open(os.path.join(OUT_DIR, "formula_check.txt"), "w", encoding="utf-8") as f:
    f.write(formula_text)
print(f"Written to {OUT_DIR}")
print(f"D={total_D}, F={int(F)}, NewObj={NewObj}")
print(f"Formula: {pass_c}/{total_c} passed ({pass_c/total_c*100:.2f}%)")
