"""Quick test script for M-class container integration"""
import sys
sys.path.insert(0, '.')
from ppo_data import DataLoader
from ppo import YardEnvPPO
import numpy as np

d = DataLoader().load_example6C('example6C.dat')
env = YardEnvPPO()
state = env.reset(d)

print('Total containers:', len(env.containers))
print('Initial M assignments:', len([k for k in env.assignments if env.containers[k[0]].get('type') in ('M1','M2')]))

# Simulate a full episode
done = False
step_count = 0
while not done and step_count < 50:
    mask = env.compute_action_mask(state)
    valid_actions = np.where(mask)[0]
    if len(valid_actions) == 0:
        ctype = env.containers[env.idx].get('type') if env.idx < len(env.containers) else 'done'
        print(f'Step {step_count}: No valid actions for container {env.idx} (type={ctype})')
        break
    action = valid_actions[0]
    state, reward, done, info = env.step(action)
    step_count += 1

print(f'Completed {step_count} steps, done={done}')
print(f'Total assignments: {len(env.assignments)}')

# Count by type
n_types = {}
for k in env.assignments:
    ctype = env.containers[k[0]].get('type')
    n_types[ctype] = n_types.get(ctype, 0) + 1
print(f'Assignments by type: {n_types}')
print(f'F6: {env._compute_F6()}')
