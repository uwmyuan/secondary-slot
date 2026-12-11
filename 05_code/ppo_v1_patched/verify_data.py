"""
验证 example6C.dat 数据解析是否正确
对照 issue1217.txt 中的期望值进行验证
"""

import sys
sys.path.insert(0, '.')

from ppo_data import DataLoader
import numpy as np

def main():
    loader = DataLoader()
    data = loader.load_example6C("example6C.dat")
    
    print("=" * 60)
    print("example6C.dat 距离数据解析验证")
    print("=" * 60)
    
    # 1. 验证 Dship_to_p（船→港口堆场）- numpy 数组
    print("\n【1】Dship_to_p 船→港口堆场距离")
    print("-" * 40)
    dship_to_p = data.get("Dship_to_p")
    print(f"数据类型: {type(dship_to_p)}")
    print(f"数组形状: {dship_to_p.shape}")
    print(f"完整数组:\n{dship_to_p}")
    
    # issue1217.txt 期望值验证 (数组索引 = 原始索引 - 1)
    expected_ship_to_p = {
        (1, 2): 30,   # 索引 [0,1]
        (2, 2): 36,   # 索引 [1,1]
        (4, 4): 36,   # 索引 [3,3]
        (3, 3): 30,   # 索引 [2,2]
        (1, 3): 42,   # 索引 [0,2]
    }
    print("\n期望值 vs 实际解析值:")
    all_pass = True
    for (i, j), expected in expected_ship_to_p.items():
        actual = dship_to_p[i-1, j-1]
        status = "✓" if actual == expected else "✗"
        if actual != expected:
            all_pass = False
        print(f"  Dship_to_p[{i},{j}] = {actual} (期望: {expected}) {status}")
    
    # 2. 验证 Dr_to_train（铁路堆场→列车）- numpy 数组
    print("\n【2】Dr_to_train 铁路堆场→列车距离")
    print("-" * 40)
    dr_to_train = data.get("Dr_to_train")
    print(f"数据类型: {type(dr_to_train)}")
    print(f"数组形状: {dr_to_train.shape}")
    print(f"完整数组:\n{dr_to_train}")
    
    # issue1217.txt 期望：所有都应该是 0
    expected_dr_to_train = {
        (1, 2): 0,
        (3, 2): 0,
        (2, 1): 0,
        (1, 1): 0,
        (4, 1): 0,
    }
    print("\n期望值 vs 实际解析值:")
    for (i, j), expected in expected_dr_to_train.items():
        actual = dr_to_train[i-1, j-1]
        status = "✓" if actual == expected else "✗"
        if actual != expected:
            all_pass = False
        print(f"  Dr_to_train[{i},{j}] = {actual} (期望: {expected}) {status}")
    
    # 3. 验证 Dp_to_r（港口堆场→铁路堆场）- 字典保持不变
    print("\n【3】Dp_to_r 港口堆场→铁路堆场距离")
    print("-" * 40)
    dp_to_r = data.get("Dp_to_r", {})
    print(f"数据类型: {type(dp_to_r)}")
    print(f"数据条目数: {len(dp_to_r)}")
    
    # issue1217.txt 期望值验证 (四元组键)
    expected_dp_to_r = {
        (2, 2, 3, 2): 60,  # 进口集装箱2: 港口(2,2)→铁路(3,2)
        (4, 4, 2, 1): 36,  # 进口集装箱3: 港口(4,4)→铁路(2,1)
        (1, 2, 1, 1): 78,  # 进口集装箱4: 港口(1,2)→铁路(1,1)
        (3, 3, 1, 1): 48,  # 进口集装箱5: 港口(3,3)→铁路(1,1)
        (1, 3, 4, 1): 48,  # 进口集装箱6: 港口(1,3)→铁路(4,1)
    }
    print("\n期望值 vs 实际解析值:")
    for key, expected in expected_dp_to_r.items():
        actual = dp_to_r.get(key, "NOT FOUND")
        status = "✓" if actual == expected else "✗"
        if actual != expected:
            all_pass = False
        print(f"  Dp_to_r{key} = {actual} (期望: {expected}) {status}")

    # 4. 验证 Dship_to_r（船→铁路堆场）
    print("\n【4】Dship_to_r 船→铁路堆场距离")
    print("-" * 40)
    dship_to_r = data.get("Dship_to_r")
    print(f"数据类型: {type(dship_to_r)}")
    print(f"数组形状: {dship_to_r.shape}")
    print(f"完整数组:\n{dship_to_r}")
    
    expected_ship_to_r = {
        (1, 2): 60,
    }
    print("\n期望值 vs 实际解析值:")
    for (i, j), expected in expected_ship_to_r.items():
        actual = dship_to_r[i-1, j-1]
        status = "✓" if actual == expected else "✗"
        if actual != expected:
            all_pass = False
        print(f"  Dship_to_r[{i},{j}] = {actual} (期望: {expected}) {status}")
    
    # 5. 检查 _lookup_distance 的用法 in ppo_env.py
    print("\n【5】_lookup_distance 索引分析")
    print("-" * 40)
    print("ppo_env.py 中 _lookup_distance 的逻辑:")
    print("  if isinstance(table, np.ndarray):")
    print("      i = min(pos[1]-1, table.shape[0]-1)")
    print("      j = min(pos[2]-1, table.shape[1]-1)")
    print("      return float(table[i, j])")
    print("")
    print("问题分析:")
    print("  - pos 格式: ('P' or 'R', 箱区i, 贝位j, 层位k)")
    print("  - 索引使用 pos[1]-1 (箱区) 和 pos[2]-1 (贝位)")
    print("  - 这与 numpy 数组索引一致 ✓")
    
    print("\n" + "=" * 60)
    print("总结")
    print("=" * 60)
    if all_pass:
        print("✓ 所有距离数据解析正确！")
    else:
        print("✗ 存在解析错误，请检查上述详细输出")
    
    # 验证 PPO 输出问题
    print("\n【PPO 输出问题分析】")
    print("-" * 40)
    print("问题：ppo_result.txt 中船→港口距离显示为 0")
    print("原因：ppo_report.py 中 _dist_first() 函数：")
    print("  if c.type == 'N1' and pos[0] == 'R':  # 只处理 N1→铁路")
    print("  if c.type == 'N2' and pos[0] == 'P':  # 只处理 N2→港口")
    print("  return 0.0  # ← N1→港口 返回 0!")
    print("")
    print("修复建议：添加 N1→港口 和 N2→铁路 的处理分支")

if __name__ == "__main__":
    main()
