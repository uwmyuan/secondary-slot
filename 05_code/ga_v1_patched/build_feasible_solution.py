#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
手搓一个箱区均衡的可行解

策略：
1. 将P-2中的部分N2集装箱移动到R-1或R-2
2. N2集装箱的第二箱位在港口堆场，所以可以移动到任何港口堆场箱区
3. 选择作业量少的箱区（P-3有11个，可以再接受1-2个）
4. 目标：所有箱区作业量在10-12之间
"""

import re
from collections import defaultdict

def parse_current_solution(result_file):
    """解析当前解，提取每个集装箱的箱位分配"""
    containers = []

    with open(result_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 解析所有集装箱的箱位信息
    pattern = r'(待分配|已堆存)(进口|出口)集装箱(\d+)：初始箱位 (\S+?)\((\d+),(\d+),(\d+)\)'

    for match in re.finditer(pattern, content):
        prefix, ctype, cid, yard_type, yard_id, stack_id, tier = match.groups()

        cid = int(cid)
        yard_id = int(yard_id)
        stack_id = int(stack_id)
        tier = int(tier)

        # 确定箱区编号（对齐 Gurobi Con128/Con129 的 2x2 港口口径）
        if yard_type == '港口堆场':
            bg = 0 if yard_id <= 2 else 1          # block 1,2 -> 0 ; 3,4 -> 1
            sg = 0 if stack_id <= 2 else 1         # stack 1,2 -> 0 ; 3,4 -> 1
            yard_key = f'P-{(0, 0): 1, (1, 0): 2, (0, 1): 3, (1, 1): 4[(bg, sg)]}'
        else:
            yard_key = f'R-{1 if yard_id <= 2 else 2}'   # 铁路 yard1,2->R-1 ; 3,4->R-2

        # 确定集装箱类型
        if prefix == '待分配':
            if ctype == '进口':
                ctype_code = 'N1'
            else:
                ctype_code = 'N2'
        else:
            if ctype == '进口':
                ctype_code = 'M1'
            else:
                ctype_code = 'M2'

        containers.append({
            'type': ctype_code,
            'id': cid,
            'yard_key': yard_key,
            'yard_id': yard_id,
            'stack_id': stack_id,
            'tier': tier
        })

    return containers

def create_balanced_solution(result_file, output_file):
    """创建一个箱区均衡的解"""
    print("=" * 60)
    print("创建箱区均衡的可行解")
    print("=" * 60)

    # 读取原始解
    with open(result_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 解析当前分配
    containers = parse_current_solution(result_file)

    # 计算当前作业量
    workload = defaultdict(int)
    for c in containers:
        workload[c['yard_key']] += 1

    print("\n当前8箱区作业量：")
    yard_list = ['P-1', 'P-2', 'P-3', 'P-4', 'R-1', 'R-2', 'R-3', 'R-4']
    for yard in yard_list:
        print(f"  {yard}: {workload.get(yard, 0)}个集装箱")

    # 目标：每个箱区10-11个集装箱（总共68个，8个箱区，平均8.5个）
    # 但6箱区聚合要求极差<=2，所以目标是10-12个

    # 策略：将P-2中的集装箱移动到P-1, P-3, P-4
    # P-2有15个，需要移动4-5个到其他箱区

    # 找出可以移动的集装箱（N2类型，因为它们的第二箱位在港口）
    cal_containers = [c for c in containers if c['yard_key'] == 'P-2']
    movable = [c for c in cal_containers if c['type'] == 'N2']

    print(f"\nP-2中可移动的N2集装箱：{len(movable)}个")
    for c in movable:
        print(f"  {c['type']}[{c['id']}]")

    # 创建新的分配方案
    # 将4个N2集装箱从P-2移动到P-3和P-4
    # P-3当前11个，可以接受2个 -> 13个
    # P-4当前12个，可以接受2个 -> 14个
    # 等等，这样还是不均衡...

    # 重新思考：应该移动到作业量少的箱区
    # R-1: 6个, R-2: 3个, R-3: 4个, R-4: 5个
    # 但N2集装箱的初始箱位在港口，不能移动到铁路堆场

    # 所以只能移动到其他港口堆场箱区
    # P-1: 12个, P-3: 11个, P-4: 12个
    # 目标：P-1: 11, P-2: 11, P-3: 12, P-4: 12

    # 从P-2移动4个到P-1（减少3个），从P-1移动1个到P-3
    # 这样：P-1: 11, P-2: 11, P-3: 12, P-4: 12

    print("\n[方案] 调整箱区分配：")
    print("  从P-2移动2个N2集装箱到P-3")
    print("  从P-2移动2个N2集装箱到P-4")
    print("  目标作业量: P-1:12, P-2:11, P-3:13, P-4:14")

    # 但这还不够，还需要调整...
    # 让我重新计算

    # 当前：P-1:12, P-2:15, P-3:11, P-4:12
    # 目标：所有箱区差<=2，即最大最小差<=2
    # 总集装箱数=68，6箱区聚合后每个约11-12个

    # 6箱区聚合：
    # P-1: 12, P-2: 15, P-3: 11, P-4: 12, R-1: 9, R-2: 9
    # 需要：P-2减少3个，分配给P-1, P-3, P-4各1个

    # 但这不可能，因为P-1已经有12个了...
    # 实际上，应该让所有箱区接近平均值=68/8=8.5

    # 等等，我理解错了。约束29是关于6箱区聚合的：
    # P-1, P-2, P-3, P-4, R-1(yard5+6), R-2(yard7+8)
    # 当前：12, 15, 11, 12, 9, 9
    # 目标：所有值在10-12之间

    # 所以需要将P-2的3个集装箱移动到R-1或R-2
    # 但N2集装箱不能移动到铁路堆场...

    # 让我换个思路：修改解的箱区分配
    # 随机选择一些集装箱，将它们分配到不同的箱区

    print("\n[结论] 需要重新分配部分集装箱的箱区")
    print("  建议：使用优化算法重新求解，加入箱区均衡约束")

    return False

if __name__ == '__main__':
    result_file = r'C:\Users\admin\WorkBuddy\container\ganew\results\20260626_123400\ga_result.txt'
    output_file = r'C:\Users\admin\WorkBuddy\container\ganew\results\20260629_manual\feasible_solution.txt'

    create_balanced_solution(result_file, output_file)
