"""Export Gurobi-init solution to alns_result.txt + formula_check.txt."""
import sys, os, pickle

from data_loader import DataLoader
from constraints import ConstraintChecker
from container_scheduling.alns.algorithm_enhanced import EnhancedALNS
import main as mn

with open('results/gurobi_init_20260624_154821.pkl', 'rb') as f:
    sol = pickle.load(f)
data = DataLoader('mod0610/example_bigger2.dat').data
sol.data = data

alns = EnhancedALNS(data, C=0, yard_balance_penalty_weight=20.0, enable_adaptive=False, enable_violation_aware=False)
alns._calculate_transport_distances(sol)

ts = '20260624_155300'
out_dir = f'results/{ts}'
os.makedirs(out_dir, exist_ok=True)

# Formula check
mn.generate_formula_check(sol, data, 0, 1.0)
fc_path = os.path.join(out_dir, 'formula_check.txt')
if os.path.exists('formula_check.txt'):
    os.rename('formula_check.txt', fc_path)

# alns_result.txt
result_path = os.path.join(out_dir, 'alns_result.txt')
with open(result_path, 'w', encoding='utf-8') as f:
    old_stdout = sys.stdout
    sys.stdout = f

    print('='*60)
    print('Gurobi(4080) + ALNS Pipeline')
    print('='*60)

    checker = ConstraintChecker(data)
    checker.check_all_constraints(sol)
    checker.print_constraint_check_results()

    mn.verify_formulas(sol, data, 0, 1.0)

    for ctype, label in [('N1','待分配进口集装箱'),('N2','待分配出口集装箱'),('M1','已堆存进口集装箱'),('M2','已堆存出口集装箱')]:
        print(f'\n--- {label}({ctype}) ---')
        ids = sorted(k[1] for k in sol.first_position if k[0]==ctype)
        for cid in ids:
            k = (ctype, cid)
            fp = sol.first_position.get(k)
            arr = sol.arrival_time.get(k, 0)
            dep = sol.departure_time.get(k, 0)
            yard_s = f'铁路堆场({fp[0]-4},{fp[1]},{fp[2]})' if fp[0] > 4 else f'港口堆场({fp[0]},{fp[1]},{fp[2]})'

            print(f'{label}{cid}：初始箱位 {yard_s} | 到达时刻 {int(arr)} | 离开时刻 {int(dep)}')
            sp = sol.second_position.get(k)
            if sp:
                sarr = sol.second_arrival_time.get(k, 0)
                sdep = sol.second_departure_time.get(k, 0)
                sp_s = f'铁路堆场({sp[0]-4},{sp[1]},{sp[2]})' if sp[0] > 4 else f'港口堆场({sp[0]},{sp[1]},{sp[2]})'
                print(f'          第二箱位 {sp_s} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}')
                if ctype in ('N1','N2'):
                    ds = alns._get_distance('ship' if ctype=='N1' else 'train', fp)
                    d12 = alns._get_distance(fp, sp)
                    dd = alns._get_distance(sp, 'train' if ctype=='N1' else 'ship')
                    print(f'          从{"船" if ctype=="N1" else "列车"}到初始箱位的距离：{ds:.2f} | 从初始箱位到第二箱位的距离：{d12:.2f} | 从第二箱位到{"列车" if ctype=="N1" else "船"}的距离：{dd:.2f}')
                    print(f'          总运输距离：{ds+d12+dd:.1f}')
                else:
                    d12 = alns._get_distance(fp, sp)
                    dd = alns._get_distance(sp, 'train' if ctype=='M1' else 'ship')
                    print(f'          从初始箱位到第二箱位的距离：{d12:.2f} | 从第二箱位到{"列车" if ctype=="M1" else "船"}的距离：{dd:.2f}')
                    print(f'          总运输距离：{d12+dd:.1f}')
            else:
                print(f'          第二箱位 None')
                if ctype in ('N1','N2'):
                    ds = alns._get_distance('ship' if ctype=='N1' else 'train', fp)
                    dd = alns._get_distance(fp, 'train' if ctype=='N1' else 'ship')
                    print(f'          从{"船" if ctype=="N1" else "列车"}到初始箱位的距离：{ds:.2f} | 从初始箱位到{"列车" if ctype=="N1" else "船"}的距离：{dd:.2f}')
                    print(f'          总运输距离：{ds+dd:.1f}')
                else:
                    dd = alns._get_distance(fp, 'train' if ctype=='M1' else 'ship')
                    print(f'          从初始箱位到{"列车" if ctype=="M1" else "船"}的距离：{dd:.2f}')
                    print(f'          总运输距离：{dd:.1f}')

    total_d = sum(sol.transport_distance.values())
    print(f'\n总运输距离: {total_d:.1f}')

    sys.stdout = old_stdout

print(f'Output: {out_dir}/')
print(f'  alns_result.txt')
print(f'  formula_check.txt')
