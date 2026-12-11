"""run_cases.py — batch-solve all 52 cases in 2nd_test_720, output results to
each case folder. Uses alns0610new/main.py with 500 ALNS iterations, then copies
the key output files (alns_result.txt, formula_check.txt) into the case folder
alongside the .dat file.

Supports two folder naming conventions:
  (1) "(2nd, F, D)=(5, 4, 3890)" — explicit (2nd, F, D) tuple
  (2) "big_2nd=3_20x4_D3866" — 2nd=3, F=4 (from "x4"), D=3866 (from "_D3866")
"""
import os, sys, subprocess, shutil, time, re

BASE_DIR = r"C:\Users\admin\Desktop\Tests\2nd_test_720 - 副本"
ALNS_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(ALNS_DIR, 'results')


def parse_case_params(case_name):
    """Extract (second_pos, F, D) from folder name.
    Returns (second_pos, F, D) or (None, None, None) if unparseable.
    """
    # Pattern 1: "(2nd, F, D)=(5, 4, 3890)"
    m1 = re.search(r'\(2nd,\s*F,\s*D\)=\((\d+),\s*(\d+),\s*(\d+)\)', case_name)
    if m1:
        return int(m1.group(1)), int(m1.group(2)), int(m1.group(3))

    # Pattern 2: "big_2nd=3_20x4_D3866"
    m2 = re.search(r'big_2nd=(\d+)_\d+x(\d+)_D(\d+)', case_name)
    if m2:
        return int(m2.group(1)), int(m2.group(2)), int(m2.group(3))

    return None, None, None


# ---- collect all example_bigger2.dat files ----
cases = []
for root, dirs, files in os.walk(BASE_DIR):
    for f in files:
        if f == 'example_bigger2.dat':
            case_dir = os.path.dirname(os.path.join(root, f))
            cases.append((os.path.join(root, f), case_dir))

print(f"Found {len(cases)} cases")
print("=" * 60)

ok = 0; fail = 0; t0 = time.time()
for i, (dat_path, case_dir) in enumerate(cases):
    case_name = os.path.basename(case_dir)
    parent = os.path.basename(os.path.dirname(case_dir))
    label = f"{parent}/{case_name}"
    print(f"\n[{i+1}/{len(cases)}] {label}  ... ", end="", flush=True)

    env = dict(os.environ)
    env['PYTHONHASHSEED'] = '0'
    env['ALNS_SEED'] = '20260722'

    # Parse CLI params from folder name
    snd, F, D = parse_case_params(case_name)
    cmd = [sys.executable, 'main.py', '--data', dat_path,
           '--iterations', '500', '--no_gurobi']
    if snd is not None:
        cmd += ['--second-pos', str(snd)]
    if F is not None:
        cmd += ['--F', str(F)]
    if D is not None:
        cmd += ['--D', str(D)]

    # Record existing results before run
    before_dirs = set()
    if os.path.isdir(RESULTS_DIR):
        before_dirs = {d for d in os.listdir(RESULTS_DIR)
                       if os.path.isdir(os.path.join(RESULTS_DIR, d))}

    try:
        r = subprocess.run(cmd, cwd=ALNS_DIR, env=env,
                           capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        print("TIMEOUT")
        fail += 1
        continue
    except Exception as e:
        print(f"ERROR: {e}")
        fail += 1
        continue

    # Find the new results dir
    after_dirs = set()
    if os.path.isdir(RESULTS_DIR):
        after_dirs = {d for d in os.listdir(RESULTS_DIR)
                      if os.path.isdir(os.path.join(RESULTS_DIR, d))}

    new_dirs = after_dirs - before_dirs
    copied = False
    if new_dirs:
        new_dir = sorted(new_dirs)[-1]
        src_dir = os.path.join(RESULTS_DIR, new_dir)
        for fn in ['alns_result.txt', 'formula_check.txt']:
            src = os.path.join(src_dir, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(case_dir, fn))
                copied = True

    if copied:
        total_hard = "?"
        for line in r.stdout.splitlines():
            if '总违反数(硬约束)' in line:
                total_hard = line.split(':')[-1].strip()
                break
        params_str = ""
        if snd is not None:
            params_str = f"  [2nd={snd},F={F},D={D}]"
        print(f"OK  hard={total_hard}{params_str}")
        ok += 1
    else:
        print("OK (no results dir)")
        ok += 1

elapsed = time.time() - t0
print(f"\n{'='*60}")
print(f"Done: {ok} OK, {fail} FAIL  in {elapsed/60:.1f} min")
