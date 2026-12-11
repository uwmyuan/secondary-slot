"""run_missing.py — re-run only the cases that are missing alns_result.txt"""
import os, sys, subprocess, shutil, time

BASE_DIR = r"C:\Users\admin\Desktop\Tests\2nd_test_720 - 副本"
ALNS_DIR = os.path.dirname(os.path.abspath(__file__))

# collect all .dat files whose folder is missing alns_result.txt
cases = []
for root, dirs, files in os.walk(BASE_DIR):
    for f in files:
        if f == 'example_bigger2.dat':
            case_dir = os.path.dirname(os.path.join(root, f))
            if not os.path.exists(os.path.join(case_dir, 'alns_result.txt')):
                cases.append((os.path.join(root, f), case_dir))

print(f"Missing cases: {len(cases)}")
if not cases:
    print("All cases already have results!")
    sys.exit(0)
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

    try:
        r = subprocess.run(
            [sys.executable, 'main.py', '--data', dat_path,
             '--iterations', '500', '--no_gurobi'],
            cwd=ALNS_DIR, env=env,
            capture_output=True, text=True, timeout=600,
        )
    except subprocess.TimeoutExpired:
        print("TIMEOUT")
        fail += 1
        continue
    except Exception as e:
        print(f"ERROR: {e}")
        fail += 1
        continue

    # find the latest results/ dir
    results_root = os.path.join(ALNS_DIR, 'results')
    copied = False
    if os.path.isdir(results_root):
        subdirs = sorted([d for d in os.listdir(results_root)
                          if os.path.isdir(os.path.join(results_root, d))])
        if subdirs:
            latest = os.path.join(results_root, subdirs[-1])
            for fn in ['alns_result.txt', 'formula_check.txt']:
                src = os.path.join(latest, fn)
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(case_dir, fn))
                    copied = True

    if copied:
        total_hard = "?"
        for line in r.stdout.splitlines():
            if '总违反数(硬约束)' in line:
                total_hard = line.split(':')[-1].strip()
                break
        print(f"OK  hard={total_hard}")
        ok += 1
    else:
        print("OK (no results dir)")
        ok += 1

elapsed = time.time() - t0
print(f"\n{'='*60}")
print(f"Done: {ok} OK, {fail} FAIL  in {elapsed/60:.1f} min")
