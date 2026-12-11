
from data_parser import DataParser
from dqn_solver import ContainerYardEnv, DQNAgent
from report_generator import ReportGenerator
import traceback

if __name__ == "__main__":
    try:
        print("="*50)
        print("Starting Debug Run")
        
        parser = DataParser('example6C.txt')
        sets, params, scalars = parser.parse()
        
        env = ContainerYardEnv(sets, params, scalars)
        state, mask = env.reset()
        
        print("Initializing Agent...")
        agent = DQNAgent(env.state_dim, env.action_dim)
        print("Agent Initialized.")
        
        print("Generating Report...")
        state, mask = env.reset()
        agent.epsilon = 1.0 
        
        TOTAL_SLOTS = 48
        
        step_count = 0
        while True:
            c = env.containers[env.current_idx] if env.current_idx < len(env.containers) else None
            if c:
                pass
                # print(f"Step {step_count}: processing container type {c['type']} id {c['id']}")
            
            action = agent.select_action(state, mask)
            if action is None:
                print(f"Action is None, breaking at container {c['id']} ({c['type']}).")
                # Debug why mask is empty
                print(f"Valid inits before mask filter? Let's check environment state.")
                break

            
            c = env.containers[env.current_idx]
            
            second_idx = action % (TOTAL_SLOTS + 1)
            init_idx = action // (TOTAL_SLOTS + 1)
            
            init_yard, _ = env._idx_to_slot(init_idx)
            has_second = (second_idx < TOTAL_SLOTS)
            second_yard = None
            if has_second:
                second_yard, _ = env._idx_to_slot(second_idx)
                
            if c['type'] == 'N2' and init_yard == 'P' and has_second and second_yard == 'R':
                print(f"BUG DETECTED! Container {c['id']} (N2). Init: P, Second: R. Action: {action}")
            
            state, _, done, _, info = env.step(action)
            mask = info['mask']
            step_count += 1
            if done:
                print("Done signal received.")
                break
        
        print(f"Steps executed: {step_count}")
        reporter = ReportGenerator(env)
        reporter.generate('DQN_Result_Report_Debug.txt')
        print("Report generated.")
        
    except Exception as e:
        print(f"An error occurred: {e}")
        traceback.print_exc()
