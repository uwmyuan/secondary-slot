"""run_missing2.py — re-run missing cases with correct param parsing"""
import os, sys, subprocess, shutil, re

BASE_DIR = r"C:\Users\admin\Desktop\Tests\2nd_test_720 - 副本"
ALNS_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(ALNS_DIR, 'results')

def parse_params(case_name):
    m1 = re.search(r'\(2nd,\s*F,\s*D\)=\((\d+),\s*(\d+),\s*(\d+)\)', case_name)
    if m1:
        return int(m1.group(1)), int(m1.group(2)), int(m1.group(3))
    m2 = re.search(r'big_2nd=(\d+)_\d+x(\d+)_D(\d+)', case_name)
    if m2:
        return int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
    return None, None, None

# Collect missing cases
cases = []
for root, dirs, files in os.walk(BASE_DIR):
    for f in files:
        if f == 'example_bigger2.dat':
            case_dir = os.path.dirname(os.path.join(root, f))
            if not os.path.exists(os.path.join(case_dir, 'alns_result.txt')):
                cases.append((os.path.join(root, f), case_dir))

print(f"Missing: {len(cases)}")
if not cases:
    print("All done!")
    sys.exit(0)

env = dict(os.environ)
env['PYTHONHASHSEED'] = '0'
env['ALNS_SEED'] = '20260722'

ok = 0; fail = 0
for i, (dat_path, case_dir) in enumerate(cases):
    case_name = os.path.basename(case_dir)
    parent = os.path.basename(os.path.dirname(case_dir))
    label = f"{parent}/{case_name}"
    
    snd, F, D = parse_params(case_name)
    print(f"[{i+1}/{len(cases)}] {label} (2nd={snd},F={F},D={D}) ... ", end="", flush=True)
    
    cmd = [sys.executable, 'main.py', '--data', dat_path,
           '--iterations', '500', '--no_gurobi']
    if snd is not None:
        cmd += ['--second-pos', str(snd)]
    if F is not None:
        cmd += ['--F', str(F)]
    if D is not None:
        cmd += ['--D', str(D)]
    
    before = set()
    if os.path.isdir(RESULTS_DIR):
        before = {d for d in os.listdir(RESULTS_DIR) if os.path.isdir(os.path.join(RESULTS_DIR, d))}
    
    try:
        r = subprocess.run(cmd, cwd=ALNS_DIR, env=env, capture_output=True, text=True, timeout=600)
    except:
        print("TIMEOUT/ERROR")
        fail += 1
        continue
    
    after = set()
    if os.path.isdir(RESULTS_DIR):
        after = {d for d in os.listdir(RESULTS_DIR) if os.path.isdir(os.path.join(RESULTS_DIR, d))}
    
    new_dirs = after - before
    if new_dirs:
        new_dir = sorted(new_dirs)[-1]
        src_dir = os.path.join(RESULTS_DIR, new_dir)
        for fn in ['alns_result.txt', 'formula_check.txt']:
            src = os.path.join(src_dir, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(case_dir, fn))
        # read hard
        with open(os.path.join(case_dir, 'alns_result.txt'), 'r', encoding='utf-8') as fh:
            hard = "?"
            for line in fh:
                if '违反约束总数(硬约束)' in line:
                    hard = line.split(':')[-1].strip()
                    break
        print(f"OK hard={hard}")
        ok += 1
    else:
        print("FAIL (no results)")
        fail += 1

print(f"\nDone: {ok} OK, {fail} FAIL")
