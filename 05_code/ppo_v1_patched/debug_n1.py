"""
详细调试：跟踪每个N1集装箱的铁路候选情况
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
    s = env.reset(data)
    
    print("=" * 60)
    print("跟踪N1集装箱分配过程")
    print("=" * 60)
    print(f"N1 总数: {len([c for c in env.containers if c.get('type') == 'N1'])}")
    print(f"目标铁路数量: {(6 + 1) // 2} = 3")
    
    positions = env._all_positions()
    done = False
    step = 0
    
    while not done and step < 50:
        c = env.containers[env.idx]
        
        if c.get("type") == "N1" and env.phase == 1:
            # 检查铁路候选
            railway_ok = 0
            port_ok = 0
            for pidx, p in enumerate(positions):
                if not env._position_feasible(c, p):
                    continue
                t_ar, t_le = env._compute_times(c, p)
                if not env._time_feasible(c, t_ar, t_le):
                    continue
                if not env._state_valid(p, t_ar, t_le):
                    continue
                if p[0] == "R":
                    railway_ok += 1
                else:
                    port_ok += 1
            
            remaining = 6 - (env.n1_railway_count + env.n1_port_count)
            target = 3
            needed = target - env.n1_railway_count
            force_railway = needed > 0 and needed >= remaining
            
            print(f"\nN1-{env.idx+1}: R_count={env.n1_railway_count}, P_count={env.n1_port_count}")
            print(f"  铁路可行: {railway_ok}, 港口可行: {port_ok}")
            print(f"  剩余N1: {remaining}, 还需铁路: {needed}")
            print(f"  强制铁路: {force_railway}")
        
        mask = env.compute_action_mask(s)
        valid = np.where(mask)[0]
        action = valid[0] if len(valid) > 0 else len(positions)
        s, _, done, _ = env.step(action)
        step += 1
    
    print(f"\n最终: N1铁路={env.n1_railway_count}, N1港口={env.n1_port_count}")

if __name__ == "__main__":
    main()
