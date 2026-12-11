"""
调试 ppo_report 的 _dist_first 调用
"""
import sys
sys.path.insert(0, '.')

from ppo_data import DataLoader
from ppo_env import YardEnvPPO

def main():
    loader = DataLoader()
    data = loader.load_example6C("example6C.dat")
    
    env = YardEnvPPO()
    env.reset(data)
    
    # 定义 _dist_first 的调试版本
    def _dist_first_debug(c, pos, data):
        print(f"  _dist_first 调用: c.type={c.get('type')}, pos={pos}")
        # N1进口集装箱：从船出发
        if c.get("type") == "N1":
            if pos[0] == "R":  # 初始箱位在铁路堆场
                result = env._lookup_distance(data.get("Dship_to_r"), pos)
                print(f"    -> 分支 N1+R: Dship_to_r, 结果={result}")
                return result
            elif pos[0] == "P":  # 初始箱位在港口堆场
                result = env._lookup_distance(data.get("Dship_to_p"), pos)
                print(f"    -> 分支 N1+P: Dship_to_p, 结果={result}")
                return result
        # N2出口集装箱：从列车出发
        if c.get("type") == "N2":
            if pos[0] == "P":  # 初始箱位在港口堆场
                result = env._lookup_distance(data.get("Dtrain_to_p"), pos)
                print(f"    -> 分支 N2+P: Dtrain_to_p, 结果={result}")
                return result
            elif pos[0] == "R":  # 初始箱位在铁路堆场
                result = env._lookup_distance(data.get("Dtrain_to_r"), pos)
                print(f"    -> 分支 N2+R: Dtrain_to_r, 结果={result}")
                return result
        print("    -> 默认返回 0.0")
        return 0.0
    
    print("=" * 60)
    print("模拟 ppo_report 中的调用流程")
    print("=" * 60)
    
    # 模拟 assignments 中的数据 (基于最新结果)
    test_assignments = {
        (0, 1): (('R', 1, 2, 1), 16.0, 44.0),
        (1, 1): (('P', 4, 4, 1), 14.0, 41.0),
        (1, 2): (('R', 3, 2, 1), 43.0, 45.0),
        (2, 1): (('P', 1, 2, 1), 16.0, 31.0),
        (2, 2): (('R', 1, 1, 1), 33.0, 41.0),
    }
    
    containers = [
        {"type": "N1"},
        {"type": "N1"},
        {"type": "N1"},
    ]
    
    print("\n测试集装箱距离计算:")
    for idx in range(3):
        c = containers[idx]
        first = test_assignments.get((idx, 1))
        second = test_assignments.get((idx, 2))
        pos1 = first[0] if first else None
        pos2 = second[0] if second else None
        
        print(f"\n进口集装箱{idx+1}:")
        print(f"  pos1 = {pos1}")
        print(f"  pos2 = {pos2}")
        
        d_first = _dist_first_debug(c, pos1, env.data) if pos1 else 0.0
        print(f"  d_first = {d_first}")

if __name__ == "__main__":
    main()
