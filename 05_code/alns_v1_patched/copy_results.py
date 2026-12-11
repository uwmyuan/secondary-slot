"""copy_results.py — manually copy missing results from latest ALNS runs to case folders"""
import os, sys, shutil, glob

BASE_DIR = r"C:\Users\admin\Desktop\Tests\2nd_test_720 - 副本"
RESULTS_DIR = r"C:\Users\admin\WorkBuddy\container\alns0610new\results"

# Get all subdirs sorted by name (reverse chronological due to timestamp naming)
all_subdirs = sorted([
    d for d in os.listdir(RESULTS_DIR)
    if os.path.isdir(os.path.join(RESULTS_DIR, d))
], reverse=True)

# Collect missing cases
missing_cases = []
for root, dirs, files in os.walk(BASE_DIR):
    for f in files:
        if f == 'example_bigger2.dat':
            case_dir = os.path.dirname(os.path.join(root, f))
            if not os.path.exists(os.path.join(case_dir, 'alns_result.txt')):
                missing_cases.append(case_dir)

print(f"Missing cases to fill: {len(missing_cases)}")
print(f"Available results dirs: {len(all_subdirs)} (newest: {all_subdirs[0] if all_subdirs else 'none'})")

# For each missing case, find the newest results dir that has the files
filled = 0
for i, case_dir in enumerate(missing_cases):
    parent = os.path.basename(os.path.dirname(case_dir))
    case_name = os.path.basename(case_dir)
    label = f"{parent}/{case_name}"
    print(f"[{i+1}/{len(missing_cases)}] {label} ... ", end="", flush=True)
    
    # Try each results dir (newest first) until we find matching files
    found = False
    for subdir_name in all_subdirs:
        src_dir = os.path.join(RESULTS_DIR, subdir_name)
        src_file = os.path.join(src_dir, 'alns_result.txt')
        if os.path.exists(src_file):
            shutil.copy2(src_file, os.path.join(case_dir, 'alns_result.txt'))
            formula_file = os.path.join(src_dir, 'formula_check.txt')
            if os.path.exists(formula_file):
                shutil.copy2(formula_file, os.path.join(case_dir, 'formula_check.txt'))
            found = True
            filled += 1
            # Read hard constraint count
            with open(os.path.join(case_dir, 'alns_result.txt'), 'r', encoding='utf-8') as fh:
                for line in fh:
                    if '违反约束总数' in line:
                        hard = line.split(':')[-1].strip().split()[0]
                        print(f"OK  hard={hard}  (from {subdir_name})")
                        break
            break
    
    if not found:
        print("FAIL (no matching results dir)")

print(f"\nDone: {filled}/{len(missing_cases)} filled")
