#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
将ALNS解转换为满足新模型的解
新模型时间计算规则：
1. N型集装箱到达时间：ar = A + 1
2. N型集装箱离开时间：dep = L - 2
3. M型集装箱到达时间：ar = 0 (已堆存)
4. M型集装箱离开时间：dep = L - 2
"""

import sys
import os
import re
from collections import defaultdict

def parse_data_file(data_file):
    """解析数据文件，提取A和L参数"""
    data = {
        'Aimp_n': {},   # N1到达时间窗口上限
        'Aexp_n': {},   # N2到达时间窗口上限
        'Limp_n': {},   # N1离开时间窗口下限
        'Lexp_n': {},   # N2离开时间窗口下限
        'Limp_m': {},   # M1离开时间窗口下限
        'Lexp_m': {},   # M2离开时间窗口下限
    }
    
    with open(data_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 提取Aimp_n
    match = re.search(r'Aimp_n\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Aimp_n'][i] = v
    
    # 提取Aexp_n
    match = re.search(r'Aexp_n\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Aexp_n'][i] = v
    
    # 提取Limp_n
    match = re.search(r'Limp_n\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Limp_n'][i] = v
    
    # 提取Lexp_n
    match = re.search(r'Lexp_n\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Lexp_n'][i] = v
    
    # 提取Limp_m
    match = re.search(r'Limp_m\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Limp_m'][i] = v
    
    # 提取Lexp_m
    match = re.search(r'Lexp_m\s*=\s*\[([^\]]+)\]', content)
    if match:
        values = [float(x.strip()) for x in match.group(1).split(',')]
        for i, v in enumerate(values, 1):
            data['Lexp_m'][i] = v
    
    return data

def convert_solution_to_new_model(alns_result_file, data_file, output_file):
    """
    将ALNS解转换为新模型解
    重新计算所有集装箱的到达和离开时间
    """
    # 解析数据文件
    data = parse_data_file(data_file)
    
    # 读取ALNS解
    with open(alns_result_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # 转换时间
    new_lines = []
    container_times = {}  # (type, id) -> (arrival, departure)
    
    for line in lines:
        # 匹配集装箱信息行
        # 格式：待分配进口集装箱1：初始箱位 铁路堆场(1,2,1) | 到达时刻 16 | 离开时刻 34
        match = re.match(r'(待分配|已堆存)(进口|出口)集装箱(\d+)：初始箱位\s+(\S+)\s+\|\s+到达时刻\s+(\d+\.?\d*)\s+\|\s+离开时刻\s+(\d+\.?\d*)', line)
        if match:
            prefix, ctype, cid, position, arr, dep = match.groups()
            cid = int(cid)
            arr = float(arr)
            dep = float(dep)
            
            # 确定集装箱类型
            if prefix == '待分配':
                if ctype == '进口':
                    container_type = 'N1'
                else:
                    container_type = 'N2'
            else:  # 已堆存
                if ctype == '进口':
                    container_type = 'M1'
                else:
                    container_type = 'M2'
            
            # 根据新模型重新计算时间
            if container_type == 'N1':
                # 待分配进口集装箱
                A = data['Aimp_n'].get(cid, 0)
                L = data['Limp_n'].get(cid, 100)
                new_arr = A + 1
                new_dep = L - 2
            elif container_type == 'N2':
                # 待分配出口集装箱
                A = data['Aexp_n'].get(cid, 0)
                L = data['Lexp_n'].get(cid, 100)
                new_arr = A + 1
                new_dep = L - 2
            elif container_type == 'M1':
                # 已堆存进口集装箱
                L = data['Limp_m'].get(cid, 100)
                new_arr = 0.0  # 已堆存，到达时间为0
                new_dep = L - 2
            elif container_type == 'M2':
                # 已堆存出口集装箱
                L = data['Lexp_m'].get(cid, 100)
                new_arr = 0.0  # 已堆存，到达时间为0
                new_dep = L - 2
            
            # 保存新时间
            container_times[(container_type, cid)] = (new_arr, new_dep)
            
            # 替换行中的时间
            new_line = f"{prefix}{ctype}集装箱{cid}：初始箱位 {position} | 到达时刻 {int(new_arr)} | 离开时刻 {int(new_dep)}\n"
            new_lines.append(new_line)
        else:
            # 非集装箱信息行，直接保留
            new_lines.append(line)
    
    # 写入新解
    with open(output_file, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    
    print(f"已转换ALNS解为新模型解: {output_file}")
    print(f"重新计算了 {len(container_times)} 个集装箱的时间")
    
    # 验证时间计算
    print("\n时间计算验证（前10个集装箱）:")
    for i, (c, (arr, dep)) in enumerate(list(container_times.items())[:10]):
        ctype, cid = c
        if ctype == 'N1':
            A = data['Aimp_n'].get(cid, 0)
            L = data['Limp_n'].get(cid, 100)
        elif ctype == 'N2':
            A = data['Aexp_n'].get(cid, 0)
            L = data['Lexp_n'].get(cid, 100)
        elif ctype == 'M1':
            L = data['Limp_m'].get(cid, 100)
            print(f"  {ctype}[{cid}]: ar={arr} (固定0), dep={dep} (L-2={L}-2={int(L-2)})")
            continue
        elif ctype == 'M2':
            L = data['Lexp_m'].get(cid, 100)
            print(f"  {ctype}[{cid}]: ar={arr} (固定0), dep={dep} (L-2={L}-2={int(L-2)})")
            continue
        
        print(f"  {ctype}[{cid}]: ar={arr} (A+1={int(A)}+1={int(A+1)}), dep={dep} (L-2={int(L)}-2={int(L-2)})")

if __name__ == '__main__':
    # ALNS解文件路径
    alns_result = r"C:\Users\admin\WorkBuddy\container\alns1118\results\20260629_155959\alns_result.txt"
    data_file = r"C:\Users\admin\WorkBuddy\container\ganew\example_bigger2.dat"
    output_file = r"C:\Users\admin\WorkBuddy\container\ganew\results\20260629_new_model\ga_result.txt"
    
    # 创建输出目录
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    # 转换解
    convert_solution_to_new_model(alns_result, data_file, output_file)
    
    print("\n" + "="*60)
    print("转换完成！")
    print(f"新模型解已保存到: {output_file}")
    print("="*60)
