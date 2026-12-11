"""Export Gurobi-init solution to alns_result.txt + formula_check.txt format."""
import sys, os, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import DataLoader
from constraints import ConstraintChecker
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn

# Load
with open('results/gurobi_init_20260624_154821.pkl', 'rb') as f:
    sol = pickle.load(f)
data = DataLoader('mod0610/example_bigger2.dat').data
sol.data = data

# Distances
alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0, enable_adaptive=False, enable_violation_aware=False)
alns._calculate_transport_distances(sol)

ts = '20260624_155200'
out_dir = f'results/{ts}'
os.makedirs(out_dir, exist_ok=True)

# Formula check
mn.generate_formula_check(sol, data, 0, 1.0)
fc_path = os.path.join(out_dir, 'formula_check.txt')
if os.path.exists('formula_check.txt'):
    os.rename('formula_check.txt', fc_path)

# Result file
result_path = os.path.join(out_dir, 'alns_result.txt')
with open(result_path, 'w', encoding='utf-8') as f:
    old_stdout = sys.stdout
    sys.stdout = f
    
    print('='*60)
    print('Gurobi(4080) 初始解 + ALNS Pipeline 解决方案')
    print('='*60)
    
    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    checker.print_constraint_check_results()
    
    # Formula check in result
    mn.verify_formulas(sol, data, 0, 1.0)
    
    print()
    print('='*60)
    print('集装箱调度解决方案')
    print('='*60)
    
    for ctype, label, atype in [
        ('N1', '待分配进口集装箱', '待分配进口'), 
        ('N2', '待分配出口集装箱', '待分配出口'),
        ('M1', '已堆存进口集装箱', '已堆存进口'), 
        ('M2', '已堆存出口集装箱', '已堆存出口')
    ]:
        print(f'\n--- {label}({ctype}) ---')
        for cid in sorted(k[1] for k in sol.first_position if k[0]==ctype):
            k = (ctype, cid)
            fp = sol.first_position.get(k)
            arr = sol.arrival_time.get(k, 0)
            dep = sol.departure_time.get(k, 0)
            
            if fp and fp[0] > 4:
                yard_s = f'铁路堆场({fp[0]-4},{fp[1]},{fp[2]})'
            else:
                yard_s = f'港口堆场({fp[0]},{fp[1]},{fp[2]})'
            
            print(f'{label}{cid}：初始箱位 {yard_s} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}')
            
            sp = sol.second_position.get(k)
            if sp:
                sarr = sol.second_arrival_time.get(k, 0)
                sdep = sol.second_departure_time.get(k, 0)
                if sp[0] > 4:
                    sp_s = f'铁路堆场({sp[0]-4},{sp[1]},{sp[2]})'
                else:
                    sp_s = f'港口堆场({sp[0]},{sp[1]},{sp[2]})'
                print(f'          第二箱位 {sp_s} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}')
                if ctype in ('N1', 'N2'):
                    d_src = alns._get_distance('ship' if ctype=='N1' else 'train', fp)
                    d_12 = alns._get_distance(fp, sp)
                    d_dst = alns._get_distance(sp, 'train' if ctype=='N1' else 'ship')
                    td = sol.transport_distance.get(k, d_src+d_12+d_dst)
                    print(f'          从{"船" if ctype=="N1" else "列车"}到初始箱位的距离：{d_src:.2f} | 从初始箱位到第二箱位的距离：{d_12:.2f} | 从第二箱位到{"列车" if ctype=="N1" else "船"}的距离：{d_dst:.2f}')
                    print(f'          总运输距离：{td:.1f}')
                elif ctype == 'M1':
                    d_12 = alns._get_distance(fp, sp)
                    d_dst = alns._get_distance(sp, 'train')
                    print(f'          从初始箱位到第二箱位的距离：{d_12:.2f} | 从第二箱位到列车的距离：{d_dst:.2f}')
                    td = sol.transport_distance.get(k, d_12+d_dst)
                    print(f'          总运输距离：{td:.1f}')
                elif ctype == 'M2':
                    d_12 = alns._get_distance(fp, sp)
                    d_dst = alns._get_distance(sp, 'ship')
                    print(f'          从初始箱位到第二箱位的距离：{d_12:.2f} | 从第二箱位到船的距离：{d_dst:.2f}')
                    td = sol.transport_distance.get(k, d_12+d_dst)
                    print(f'          总运输距离：{td:.1f}')
            else:
                print(f'          第二箱位 None')
                if ctype in ('N1', 'N2'):
                    d_src = alns._get_distance('ship' if ctype=='N1' else 'train', fp)
                    d_dst = alns._get_distance(fp, 'train' if ctype=='N1' else 'ship')
                    td = sol.transport_distance.get(k, d_src+d_dst)
                    print(f'          从{"船" if ctype=="N1" else "列车"}到初始箱位的距离：{d_src:.2f} | 从初始箱位到{"列车" if ctype=="N1" else "船"}的距离：{d_dst:.2f}')
                    print(f'          总运输距离：{td:.1f}')
                else:
                    d_dst = alns._get_distance(fp, 'train' if ctype=='M1' else 'ship')
                    print(f'          从初始箱位到{"列车" if ctype=="M1" else "船"}的距离：{d_dst:.2f}')
                    print(f'          总运输距离：{d_dst:.1f}')
    
    total_d = sum(sol.transport_distance.values())
    print(f'\n总运输距离: {total_d:.1f}')
    
    # Yard balance
    print(f'\n===== 目标函数详细分解 =====')
    print(f'距离成本 (D): {total_d:.1f}')
    
    # C29 yard balance
    yard_counts = {}
    for k, fp in sol.first_position.items():
        if not isinstance(fp, tuple): continue
        yk = ('P', fp[0], fp[1]) if fp[0] <= 4 else ('R', fp[0]-4, fp[1])
        yard_counts[yk] = yard_counts.get(yk, 0) + 1
    for k, sp in sol.second_position.items():
        if not isinstance(sp, tuple): continue
        yk = ('P', sp[0], sp[1]) if sp[0] <= 4 else ('R', sp[0]-4, sp[1])
        yard_counts[yk] = yard_counts.get(yk, 0) + 1
    
    yard_vals = {}
    for (yard_type, block, stack), cnt in yard_counts.items():
        key = f'{yard_type}-{block}'
        yard_vals[key] = yard_vals.get(key, 0) + cnt
    
    fmax = max(yard_vals.values()) if yard_vals else 0
    fmin = min(yard_vals.values()) if yard_vals else 0
    print(f'箱区作业量极差: {fmax - fmin}')
    print(f'约束(29): Fmax - Fmin = {fmax-fmin} {"满足" if fmax-fmin <= 2 else "不满足"}')
    
    sys.stdout = old_stdout

print(f'Output: {out_dir}')
print(f'  {result_path}')
print(f'  {fc_path}')
