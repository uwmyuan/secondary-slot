"""
解码ALNS算法生成的可行解
"""
import json
import pickle
from container_scheduling.problem import TransportProblem
from container_scheduling.alns.algorithm import ALNSOptimizer

def decode_solution():
    # 加载数据
    with open('data.json', 'r') as f:
        data = json.load(f)

    # 创建问题
    problem = TransportProblem(data)
    alns = ALNSOptimizer(problem, seed=42)

    # 运行优化
    print("运行ALNS算法...")
    best = alns.optimize(max_iterations=100, time_limit=60)
    sol = best['solution']

    print("=" * 80)
    print("铁水联运集装箱调度方案 - 可行解")
    print("=" * 80)
    print()

    # 打印箱位映射说明
    print("【箱位说明】")
    print("  i=1-4: P-1~P-4 (港口箱区)")
    print("  i=5-6: R-1 (铁路箱区1)")
    print("  i=7-8: R-2 (铁路箱区2)")
    print("  j=1-4: 贝位, k=1-2: 层位 (1=下层, 2=上层)")
    print()

    # M1 调度
    print("【M1 进口集装箱】 港口(P) → 铁路(R)")
    print("-" * 80)
    for c in sorted([k for k in sol.container_type_map if k[0] == 'M1']):
        oid = sol.container_type_map[c].get('original_id', c[1])
        fp = sol.first_position[c]
        sp = sol.second_position.get(c)
        dep = sol.departure_time[c]
        L = data.get('Limp_m', {}).get(oid, '?')
        yard_fp = f"P-{fp[0]}" if fp[0] <= 4 else f"R-{1 if fp[0] <= 6 else 2}"
        print(f"  M1[{oid:2s}]: {yard_fp}({fp[1]},{fp[2]})", end="")
        if sp:
            yard_sp = f"P-{sp[0]}" if sp[0] <= 4 else f"R-{1 if sp[0] <= 6 else 2}"
            print(f" → {yard_sp}({sp[1]},{sp[2]}) [dep={int(dep)}, L={L}]")
        else:
            print(f" → 无第二箱位 [dep={int(dep)}, L={L}]")

    print()

    # M2 调度
    print("【M2 出口集装箱】 铁路(R) → 港口(P)")
    print("-" * 80)
    for c in sorted([k for k in sol.container_type_map if k[0] == 'M2']):
        oid = sol.container_type_map[c].get('original_id', c[1])
        fp = sol.first_position[c]
        sp = sol.second_position.get(c)
        dep = sol.departure_time[c]
        L = data.get('Lexp_m', {}).get(oid, '?')
        yard_fp = f"P-{fp[0]}" if fp[0] <= 4 else f"R-{1 if fp[0] <= 6 else 2}"
        print(f"  M2[{oid:2s}]: {yard_fp}({fp[1]},{fp[2]})", end="")
        if sp:
            yard_sp = f"P-{sp[0]}" if sp[0] <= 4 else f"R-{1 if sp[0] <= 6 else 2}"
            print(f" → {yard_sp}({sp[1]},{sp[2]}) [dep={int(dep)}, L={L}]")
        else:
            print(f" → 无第二箱位 [dep={int(dep)}, L={L}]")

    print()

    # N1 调度
    print("【N1 待分配进口集装箱】")
    print("-" * 80)
    for c in sorted([k for k in sol.container_type_map if k[0] == 'N1']):
        oid = sol.container_type_map[c].get('original_id', c[1])
        fp = sol.first_position[c]
        arr = sol.arrival_time[c]
        dep = sol.departure_time[c]
        L = data.get('Limp_n', {}).get(oid, '?')
        A = data.get('Aimp', {}).get(oid, '?')
        yard_fp = f"P-{fp[0]}" if fp[0] <= 4 else f"R-{1 if fp[0] <= 6 else 2}"
        print(f"  N1[{oid:2s}]: {yard_fp}({fp[1]},{fp[2]}) [arr={int(arr)}, dep={int(dep)}, L={L}, A={A}]")

    print()

    # N2 调度
    print("【N2 待分配出口集装箱】")
    print("-" * 80)
    for c in sorted([k for k in sol.container_type_map if k[0] == 'N2']):
        oid = sol.container_type_map[c].get('original_id', c[1])
        fp = sol.first_position[c]
        arr = sol.arrival_time[c]
        dep = sol.departure_time[c]
        L = data.get('Lexp_n', {}).get(oid, '?')
        A = data.get('Aexp', {}).get(oid, '?')
        yard_fp = f"P-{fp[0]}" if fp[0] <= 4 else f"R-{1 if fp[0] <= 6 else 2}"
        print(f"  N2[{oid:2s}]: {yard_fp}({fp[1]},{fp[2]}) [arr={int(arr)}, dep={int(dep)}, L={L}, A={A}]")

    print()

    # 箱区汇总
    print("【箱区作业量汇总】")
    print("-" * 80)
    yards = {'P-1': [], 'P-2': [], 'P-3': [], 'P-4': [], 'R-1': [], 'R-2': []}
    for c, fp in sol.first_position.items():
        i = fp[0]
        if i <= 4:
            yards[f'P-{i}'].append(c)
        elif i <= 6:
            yards['R-1'].append(c)
        else:
            yards['R-2'].append(c)

    for yard, containers in sorted(yards.items()):
        types = {}
        for c in containers:
            t = c[0]
            types[t] = types.get(t, 0) + 1
        type_str = ", ".join([f"{t}×{n}" for t, n in sorted(types.items())])
        print(f"  {yard}: {len(containers)}个 ({type_str})")

    print()
    print("=" * 80)
    print(f"目标函数值: {sol.objective_value:.2f}")
    print("=" * 80)

    return sol

if __name__ == "__main__":
    decode_solution()
