import os, sys, pickle as _pk
sys.path.insert(0, '.')
import unified_repair as U
import main; main.ConstraintChecker._print = lambda s, m: None

sol, data, alns = _pk.load(open('sol_pre_repair_fresh.pkl', 'rb'))
C, v = 0.0, 1.0

before = U._counts(sol, data)
print('BEFORE:', before)
print('C24 gaps:', U.detect_c24(sol, data))
print('C23 confs:', [(s, t) for s, t, _ in U.detect_c23(sol)])

# manual instrumented loop
for rnd in range(400):
    cnt = U._counts(sol, data)
    if cnt['c23']==0 and cnt['c24']==0 and cnt['c21']==0 and cnt['sec']==0 and cnt['miss']==0 and cnt['init']==0 and cnt['time']==0:
        print(f'round {rnd}: ALL ZERO -> stop'); break
    prog = False
    if cnt['c24']>0:
        if U._repair_c24_once(sol, data, alns):
            prog = True
            print(f'round {rnd}: C24 repair -> {U._counts(sol,data)["c24"]}')
    if cnt['c23']>0:
        if U._repair_c23_once(sol, data, alns):
            prog = True
            print(f'round {rnd}: C23 repair -> {U._counts(sol,data)["c23"]}')
    if not prog:
        print(f'round {rnd}: no progress, cnt={cnt}')
        break

after = U._counts(sol, data)
print('AFTER :', after)
print('C24 gaps after:', U.detect_c24(sol, data))
print('C23 confs after:', [(s, t) for s, t, _ in U.detect_c23(sol)])
