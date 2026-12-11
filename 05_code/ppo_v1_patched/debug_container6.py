"""
调试: 检查铁路堆场位置对出口集装箱6的可行性
"""
import sys
sys.path.insert(0, '.')

from ppo_data import DataLoader
from ppo_env import YardEnvPPO
import numpy as np

def main():
    loader = DataLoader()
    data = loader.load_example6C("example6C.dat")
    
    env = YardEnvPPO()
    env.reset(data)
    
    print("=" * 60)
    print("检查铁路堆场位置对出口集装箱6的可行性")
    print("=" * 60)
    
    n1_count = len([c for c in env.containers if c.get("type") == "N1"])
    export_6_idx = n1_count + 5
    
    c = env.containers[export_6_idx]
    print(f"出口集装箱6: {c}")
    
    env.idx = export_6_idx
    env.phase = 1
    
    positions = env._all_positions()
    
    # 检查所有位置（包括铁路）
    print(f"\n检查所有位置:")
    for idx, p in enumerate(positions):
        feasible = env._position_feasible(c, p)
        t_ar, t_le = env._compute_times(c, p)
        time_ok = env._time_feasible(c, t_ar, t_le)
        state_ok = env._state_valid(p, t_ar, t_le)
        
        status = "✓" if (feasible and time_ok and state_ok) else "✗"
        if p[0] == "R":  # 只打印铁路位置
            occ = env.occupancy.get(env._key(p), [])
            print(f"  {idx} {p}: feasible={feasible}, time={time_ok}(t_ar={t_ar:.1f},t_le={t_le:.1f}), state={state_ok}, occ={occ} {status}")

if __name__ == "__main__":
    main()
