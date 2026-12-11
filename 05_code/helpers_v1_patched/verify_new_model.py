#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
验证解是否满足新模型
新模型时间计算规则：
1. N型集装箱到达时间：ar = A + 1
2. N型集装箱离开时间：dep = L - 2
3. M型集装箱到达时间：ar = 0 (已堆存)
4. M型集装箱离开时间：dep = L - 2
"""

import sys
import os
import re

def parse_data_file(data_file):
    """解析数据文件，提取A和L参数"""
    data = {
        'Aimp_n': {},
        'Aexp_n': {},
        'Limp_n': {},
        'Lexp_n': {},
        'Limp_m': {},
        'Lexp_m': {},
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

def verify_new_model(alns_result_file, data_file, output_file):
    """
    验证ALNS解是否满足新模型
    检查每个集装箱的时间计算是否符合新模型公式
    """
    # 解析数据文件
    data = parse_data_file(data_file)
    
    # 读取ALNS解
    with open(alns_result_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # 验证结果
    verification_results = []
    violations = []
    
    for line_num, line in enumerate(lines, 1):
        # 匹配集装箱信息行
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
            
            # 根据新模型计算期望时间
            if container_type == 'N1':
                # 待分配进口集装箱
                A = data['Aimp_n'].get(cid, 0)
                L = data['Limp_n'].get(cid, 100)
                expected_arr = A + 1
                expected_dep = L - 2
            elif container_type == 'N2':
                # 待分配出口集装箱
                A = data['Aexp_n'].get(cid, 0)
                L = data['Lexp_n'].get(cid, 100)
                expected_arr = A + 1
                expected_dep = L - 2
            elif container_type == 'M1':
                # 已堆存进口集装箱
                L = data['Limp_m'].get(cid, 100)
                expected_arr = 0.0  # 已堆存，到达时间为0
                expected_dep = L - 2
            elif container_type == 'M2':
                # 已堆存出口集装箱
                L = data['Lexp_m'].get(cid, 100)
                expected_arr = 0.0  # 已堆存，到达时间为0
                expected_dep = L - 2
            
            # 检查是否符合新模型
            arr_match = abs(arr - expected_arr) < 0.1
            dep_match = abs(dep - expected_dep) < 0.1
            
            result = {
                'line': line_num,
                'container': f"{container_type}[{cid}]",
                'position': position,
                'actual_arr': arr,
                'expected_arr': expected_arr,
                'arr_match': arr_match,
                'actual_dep': dep,
                'expected_dep': expected_dep,
                'dep_match': dep_match,
            }
            
            verification_results.append(result)
            
            # 记录违反
            if not arr_match or not dep_match:
                violations.append(result)
    
    # 生成验证报告
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("=" * 60 + "\n")
        f.write("新模型验证报告\n")
        f.write("=" * 60 + "\n\n")
        
        f.write(f"ALNS解文件: {alns_result_file}\n")
        f.write(f"数据文件: {data_file}\n")
        f.write(f"验证时间: {os.path.basename(__file__)}\n\n")
        
        f.write("=" * 60 + "\n")
        f.write("验证结果摘要\n")
        f.write("=" * 60 + "\n\n")
        
        total = len(verification_results)
        passed = sum(1 for r in verification_results if r['arr_match'] and r['dep_match'])
        failed = total - passed
        
        f.write(f"总集装箱数: {total}\n")
        f.write(f"通过验证: {passed}\n")
        f.write(f"未通过验证: {failed}\n")
        f.write(f"通过率: {passed/total*100:.2f}%\n\n")
        
        if failed == 0:
            f.write("结论: ALNS解满足新模型！\n")
        else:
            f.write(f"结论: ALNS解不满足新模型！有 {failed} 个集装箱的时间计算不符合新模型。\n")
        
        f.write("\n" + "=" * 60 + "\n")
        f.write("详细验证结果（前20个）\n")
        f.write("=" * 60 + "\n\n")
        
        for r in verification_results[:20]:
            f.write(f"集装箱 {r['container']} @ {r['position']}:\n")
            f.write(f"  到达时间: 实际={r['actual_arr']}, 期望={r['expected_arr']}, {'通过' if r['arr_match'] else '不通过'}\n")
            f.write(f"  离开时间: 实际={r['actual_dep']}, 期望={r['expected_dep']}, {'通过' if r['dep_match'] else '不通过'}\n")
            f.write("\n")
        
        if violations:
            f.write("=" * 60 + "\n")
            f.write(f"违反清单（共 {len(violations)} 个）\n")
            f.write("=" * 60 + "\n\n")
            
            for r in violations:
                f.write(f"集装箱 {r['container']} @ {r['position']}:\n")
                f.write(f"  到达时间: 实际={r['actual_arr']}, 期望={r['expected_arr']}, {'通过' if r['arr_match'] else '不通过'}\n")
                f.write(f"  离开时间: 实际={r['actual_dep']}, 期望={r['expected_dep']}, {'通过' if r['dep_match'] else '不通过'}\n")
                f.write("\n")
    
    print(f"验证报告已生成: {output_file}")
    print(f"总集装箱数: {total}")
    print(f"通过验证: {passed}")
    print(f"未通过验证: {failed}")
    print(f"通过率: {passed/total*100:.2f}%")
    
    return violations

if __name__ == '__main__':
    # ALNS解文件路径
    alns_result = r"C:\Users\admin\WorkBuddy\container\alns1118\results\20260629_155959\alns_result.txt"
    data_file = r"C:\Users\admin\WorkBuddy\container\ganew\example_bigger2.dat"
    output_file = r"C:\Users\admin\WorkBuddy\container\ganew\results\20260629_155959_new_model_verification.txt"
    
    # 创建输出目录
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    # 验证
    violations = verify_new_model(alns_result, data_file, output_file)
    
    print("\n" + "=" * 60)
    if violations:
        print(f"ALNS解不满足新模型！有 {len(violations)} 个违反。")
        print(f"验证报告已保存到: {output_file}")
    else:
        print("ALNS解满足新模型！")
    print("=" * 60)
