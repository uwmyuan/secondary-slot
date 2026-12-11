import os
from data_parser import DataParser
from dqn_solver import ContainerYardEnv, DQNAgent
import numpy as np

parser = DataParser('example_bigger.txt')
sets, params, scalars = parser.parse()
env = ContainerYardEnv(sets, params, scalars)
state, mask = env.reset()
agent = DQNAgent(env.state_dim, env.action_dim)
agent.epsilon = 1.0

steps = 0
done = False
while not done:
    action = agent.select_action(state, mask)
    if action is None:
        c = env.containers[env.current_idx]
        print(f"Stopped at step {steps}, container {c['type']}{c['id']}")
        
        # Debug why mask is empty
        print(f"Debugging mask for {c['type']}{c['id']}")
        occupancy_map = env._build_occupancy_map()
        init_yard, init_slot = c['init_yard'], c['init_slot']
        print(f"Init: {init_yard}{init_slot}")
        
        top_key = (init_yard, init_slot[0], init_slot[1], init_slot[2]+1)
        if top_key in occupancy_map:
            print(f"Top container: {occupancy_map[top_key]}")
        
        bot_key = (init_yard, init_slot[0], init_slot[1], init_slot[2]-1)
        if bot_key in occupancy_map:
            print(f"Bottom container: {occupancy_map[bot_key]}")
        
        valid_seconds = env._get_valid_rail_slots() + [env.state_dim - 6] if init_yard == 'P' else env._get_valid_port_slots() + [env.state_dim - 6]
        TOTAL_SLOTS = env.state_dim - 6
        for s_idx in valid_seconds:
            has_second = (s_idx < TOTAL_SLOTS)
            sec_yard = None
            sec_slot_val = None
            if has_second:
                sec_yard, sec_slot_val = env._idx_to_slot(s_idx)
            t_arr, t_dep, t_arr2, t_decal = env._predict_times(c, init_yard, init_slot, has_second, sec_yard, sec_slot_val, occupancy_map)
            
            time_ok = env._check_time_validity(c, init_yard, init_slot, has_second, sec_yard, sec_slot_val, t_arr, t_dep, t_arr2, t_decal)
            safe_leave = env._is_safe_to_leave(occupancy_map, init_yard, init_slot, t_dep)
            col_free1 = env._is_collision_free(occupancy_map, init_yard, init_slot, t_arr, t_dep)
            col_free2 = env._is_collision_free(occupancy_map, sec_yard, sec_slot_val, t_arr2, t_decal) if has_second else True
            suinst = env._is_supported(occupancy_map, init_yard, init_slot, t_arr, t_dep)
            sucal = env._is_supported(occupancy_map, sec_yard, sec_slot_val, t_arr2, t_decal) if has_second else True
            
            print(f"Sec={sec_yard}{sec_slot_val if has_second else 'None'} | "
                  f"t=({t_arr},{t_dep},{t_arr2},{t_decal}) | "
                  f"TimeOK={time_ok}, SafeLeave={safe_leave}, ColFree={col_free1},{col_free2}, Sup={suinst},{sucal}")
        break
    c_curr = env.containers[env.current_idx]
    state, _, done, _, info = env.step(action)
    mask = info['mask']
    steps += 1
    
print(f"Finished {steps} steps out of {env.n_containers}")
