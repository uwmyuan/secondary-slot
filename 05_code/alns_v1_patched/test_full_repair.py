import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None
sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

def cnt(): return U._counts(sol, data)
before = cnt()
print('BEFORE:', before)
print('C24 gaps:', U.detect_c24(sol, data))
print('C23 confs:', [(s, t) for s, t, _ in U.detect_c23(sol)])

for rnd in range(400):
    c = cnt()
    if all(c[k] == 0 for k in ['c23','c24','c21','sec','miss','init','time']):
        print(f'round {rnd}: ALL HARD ZERO -> stop'); break
    prog = False
    tag = None
    if c['init'] > 0 and U._repair_init_once(sol, data, alns):
        prog, tag = True, f"init->{cnt()['init']}"
    if c['c24'] > 0 and U._repair_c24_once(sol, data, alns):
        prog, tag = True, f"c24->{cnt()['c24']}"
    if c['c23'] > 0 and U._repair_c23_once(sol, data, alns):
        prog, tag = True, f"c23->{cnt()['c23']}"
    if c['c21'] > 0 and U._repair_c21_once(sol, data, alns):
        prog, tag = True, f"c21->{cnt()['c21']}"
    if c['sec'] > 0 and U._repair_sec_once(sol, data, alns):
        prog, tag = True, f"sec->{cnt()['sec']}"
    if prog:
        print(f'round {rnd}: {tag}  full={cnt()}')
    else:
        print(f'round {rnd}: NO PROGRESS full={c}')
        break

after = cnt()
print('AFTER :', after)
print('C24 gaps after:', U.detect_c24(sol, data))
print('C23 confs after:', [(s, t) for s, t, _ in U.detect_c23(sol)])
# also dump a verdict line
hard = {k: after[k] for k in ['c23','c24','c21','sec','miss','init','time']}
print('HARD_SUM', sum(hard.values()), hard)
