"""seed_sweep_v2.py — N=30, 10 seeds (0..9). Save results to
results/seed_sweep_N30/seed_N/ + summary.csv"""
import os, sys, subprocess, shutil, re, time

ALNS_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.path.join(ALNS_DIR, 'results', 'seed_sweep_N30')
# clear previous run
if os.path.isdir(OUT_ROOT):
    import glob as _g
    for d in _g.glob(os.path.join(OUT_ROOT, 'seed_*')):
        shutil.rmtree(d, ignore_errors=True)
os.makedirs(OUT_ROOT, exist_ok=True)

print(f"Output root: {OUT_ROOT}")
print("=" * 60)

summary_lines = ["seed,pre_hard,post_hard,post_c24,formula_violations"]
TIMESTAMP_RE = re.compile(r'^\d{8}_\d{6}$')

for seed in range(10):
    seed_dir = os.path.join(OUT_ROOT, f'seed_{seed}')
    os.makedirs(seed_dir, exist_ok=True)

    env = dict(os.environ)
    env['PYTHONHASHSEED'] = '0'
    env['ALNS_SEED'] = str(seed)

    label = f"seed={seed:>2}"
    print(f"[{seed+1}/10] {label}  ... ", end="", flush=True)
    t0 = time.time()

    try:
        r = subprocess.run(
            [sys.executable, 'main.py', '--data', 'example_bigger2.dat',
             '--iterations', '30', '--no_gurobi'],
            cwd=ALNS_DIR, env=env,
            capture_output=True, text=True, timeout=300,
        )
    except subprocess.TimeoutExpired:
        print("TIMEOUT")
        summary_lines.append(f"{seed},TIMEOUT,,,")
        continue

    elapsed = time.time() - t0

    # ---- parse [repair] pre/post hard counts ----
    pre_hard = post_hard = "?"
    for line in r.stdout.splitlines():
        m = re.search(r'\[repair\]\s+pre:\s+hard=(\d+)', line)
        if m: pre_hard = m.group(1)
        m = re.search(r'\[repair\]\s+post:\s+hard=(\d+)', line)
        if m: post_hard = m.group(1)

    # ---- find the actual latest run dir (timestamp format only) ----
    results_root = os.path.join(ALNS_DIR, 'results')
    run_dirs = []
    if os.path.isdir(results_root):
        for d in os.listdir(results_root):
            if TIMESTAMP_RE.match(d):
                run_dirs.append(d)
    run_dirs.sort()
    if run_dirs:
        latest = os.path.join(results_root, run_dirs[-1])
        for fn in ['alns_result.txt', 'formula_check.txt']:
            src = os.path.join(latest, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(seed_dir, fn))

    # ---- parse C24 (upper-tier unsupported) from alns_result.txt ----
    # Use "共 N 个上层箱位悬空" (the separate report function's count),
    # NOT the checker's "堆叠违反数量" (which can disagree — known discrepancy).
    c24_post = "?"
    formula_viols = 0
    ar_path = os.path.join(seed_dir, 'alns_result.txt')
    ar_text = ""
    if os.path.exists(ar_path):
        with open(ar_path, 'r', encoding='utf-8', errors='replace') as f:
            ar_text = f.read()
        m = re.search(r'共\s+(\d+)\s+个上层箱位悬空', ar_text)
        if m: c24_post = m.group(1)
        elif '无上层悬空' in ar_text:
            c24_post = "0"
        for pat in [r'时间计算约束违反[：:]\s*(\d+)', r'时间窗约束违反[数]?[：:]\s*(\d+)']:
            for fm in re.finditer(pat, ar_text):
                formula_viols += int(fm.group(1))

    print(f"OK  pre={pre_hard}  post={post_hard}  c24={c24_post}  formula={formula_viols}  ({elapsed:.0f}s)")
    summary_lines.append(f"{seed},{pre_hard},{post_hard},{c24_post},{formula_viols}")

# ---- write summary ----
summary_path = os.path.join(OUT_ROOT, 'summary.csv')
with open(summary_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(summary_lines) + '\n')

print(f"\n{'='*60}")
print(f"Done. Summary: {summary_path}")
for line in summary_lines:
    print("  ", line)
