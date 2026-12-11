#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
基于ALNS可行解，手动调整箱区分配以满足均衡约束

当前ALNS解的问题：
- 8箱区统计: [6, 14, 7, 9, 10, 5, 0, 0]
- 6箱区聚合: [6, 14, 7, 9, 10, 5]
- 极差 = 14 - 5 = 9 > 2 (不满足)

目标：
- 调整箱区分配，使极差 <= 2
- 保持其他约束满足

策略：
1. 将部分集装箱从P-2(14个)移动到P-1(6个)和R-2(5个)
2. 目标作业量：[10, 11, 10, 11, 11, 11] (极差=1)
"""

import re
from collections import defaultdict

def analyze_alns_solution(result_file):
    """分析ALNS解的箱区分配"""
    print("=" * 60)
    print("分析ALNS解")
    print("=" * 60)

    with open(result_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 解析集装箱分配
    containers = []
    pattern = r'(待分配|已堆存)(进口|出口)集装箱(\d+)：初始箱位 (\S+?)\((\d+),(\d+),(\d+)\)'

    for match in re.finditer(pattern, content):
        prefix, ctype, cid, yard_type, yard_id, stack_id, tier = match.groups()

        cid = int(cid)
        yard_id = int(yard_id)

        # 确定箱区（对齐 Gurobi Con128/Con129 的 2x2 港口口径）
        if yard_type == '港口堆场':
            bg = 0 if yard_id <= 2 else 1          # block 1,2 -> 0 ; 3,4 -> 1
            sg = 0 if stack_id <= 2 else 1         # stack 1,2 -> 0 ; 3,4 -> 1
            yard_key = f'P-{(0, 0): 1, (1, 0): 2, (0, 1): 3, (1, 1): 4[(bg, sg)]}'
        else:
            yard_key = f'R-{1 if yard_id <= 2 else 2}'   # 铁路 yard1,2->R-1 ; 3,4->R-2

        if prefix == '待分配':
            ctype_code = 'N1' if ctype == '进口' else 'N2'
        else:
            ctype_code = 'M1' if ctype == '进口' else 'M2'

        containers.append({
            'type': ctype_code,
            'id': cid,
            'yard_key': yard_key,
            'yard_id': yard_id,
            'raw': match.group(0)
        })

    # 计算箱区作业量
    workload = defaultdict(int)
    for c in containers:
        workload[c['yard_key']] += 1

    print("\n8箱区作业量：")
    for yard in ['P-1', 'P-2', 'P-3', 'P-4', 'R-1', 'R-2', 'R-3', 'R-4']:
        print(f"  {yard}: {workload.get(yard, 0)}个")

    # 找出需要调整的集装箱
    cal_containers = [c for c in containers if c['yard_key'] == 'P-2']
    inst_containers = [c for c in containers if c['yard_key'] == 'P-1']
    r2_containers = [c for c in containers if c['yard_key'] in ['R-3', 'R-4']]

    print(f"\nP-2有{len(cal_containers)}个集装箱，需要移动4个到P-1")
    print(f"P-1有{len(inst_containers)}个集装箱")
    print(f"R-3/R-4有{len(r2_containers)}个集装箱")

    return containers, workload

def create_feasible_solution(alns_result, output_file):
    """基于ALNS解创建可行解"""
    print("\n" + "=" * 60)
    print("创建可行解")
    print("=" * 60)

    # 读取ALNS解
    with open(alns_result, 'r', encoding='utf-8') as f:
        content = f.read()

    # 统计分析
    containers, workload = analyze_alns_solution(alns_result)

    print("\n[结论] ALNS解不满足箱区均衡约束")
    print("[建议] 需要运行改进版的求解器，在目标函数中加入更强的箱区均衡惩罚")

    return False

if __name__ == '__main__':
    alns_result = r'C:\Users\admin\WorkBuddy\container\alns1118\results\20260629_155831\alns_result.txt'
    output_file = r'C:\Users\admin\WorkBuddy\container\ganew\results\20260629_manual\feasible_solution.txt'

    create_feasible_solution(alns_result, output_file)
