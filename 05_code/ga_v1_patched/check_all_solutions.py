#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
检查ganew/results文件夹中的所有解，找到真正可行的解
"""

import os
import re
from pathlib import Path

def check_solution(result_dir):
    """检查一个结果文件夹，返回解的可行性和箱区均衡情况"""
    result_file = result_dir / "ga_result.txt"
    if not result_file.exists():
        return None
    
    try:
        with open(result_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 检查是否可行
        feasible = "可行解" in content and "不可行" not in content[:100]
        
        # 提取违反约束总数
        violation_match = re.search(r'违反约束总数:\s*(\d+)', content)
        violations = int(violation_match.group(1)) if violation_match else -1
        
        # 提取箱区作业量极差
        range_match = re.search(r'极差\s*\(F_6\):\s*(\d+)', content)
        frange = int(range_match.group(1)) if range_match else -1
        
        # 检查约束(29)是否满足
        constraint_29 = "约束(29) 不满足" not in content
        
        return {
            'dir': result_dir.name,
            'feasible': feasible,
            'violations': violations,
            'frange': frange,
            'constraint_29': constraint_29
        }
    except:
        return None

def main():
    results_dir = Path("C:/Users/admin/WorkBuddy/container/ganew/results")
    
    print("=" * 80)
    print("检查所有解的可行性和箱区均衡情况")
    print("=" * 80)
    print()
    
    feasible_solutions = []
    
    for d in sorted(results_dir.iterdir()):
        if d.is_dir():
            result = check_solution(d)
            if result:
                # 标记是否真正可行（违反=0 且 箱区均衡满足）
                truly_feasible = (result['violations'] == 0 and result['frange'] <= 2)
                
                if truly_feasible:
                    feasible_solutions.append(result)
                    print(f"[OK] {result['dir']}")
                    print(f"    违反: {result['violations']}, 极差: {result['frange']}, 约束(29): {'满足' if result['constraint_29'] else '不满足'}")
                    print()
                
    print("=" * 80)
    if feasible_solutions:
        print(f"找到 {len(feasible_solutions)} 个真正可行的解（违反=0 且 箱区均衡满足）:")
        print()
        for sol in feasible_solutions:
            print(f"  - {sol['dir']}")
    else:
        print("未找到真正可行的解（违反=0 且 箱区均衡满足）")
        print()
        print("提示: 所有解的箱区作业量极差都 > 2，需要满足约束(29)")
    print("=" * 80)

if __name__ == "__main__":
    main()
