"""
DQN输出模块：生成与ALNS格式一致的约束检查报告和公式核验清单。

使用方式：
    from output import generate_report
    output_dir = generate_report(env)

输出结构：
    results/<YYYYMMDD_HHMMSS>/
        dqn_result.txt      — 完整约束检查+调度方案报告（对齐 alns_result.txt 格式）
        formula_check.txt   — 公式核验清单
"""

import os
from datetime import datetime

from .extraction import extract_solution_dict, extract_data_dict
from .checkers import classify_violations, verify_formulas, compute_yard_workload, check_stacking_violations
from .formatters import generate_full_report, generate_formula_check
from .repair import repair_solution


def generate_report(env) -> str:
    """
    生成完整报告（约束检查+公式核验），保存到 results/<YYYYMMDD_HHMMSS>/ 目录。

    与ALNS输出对齐：
    - 目录格式: results/<YYYYMMDD_HHMMSS>/
    - 主报告:   dqn_result.txt
    - 公式核验: formula_check.txt

    Args:
        env: ContainerYardEnv 实例（已完成决策）

    Returns:
        输出目录路径
    """
    # 提取数据
    sol_dict = extract_solution_dict(env)
    data_dict = extract_data_dict(env)

    # 后处理修复（时间公式、悬空下移、冲突修复、dep上限）
    n_fixes = repair_solution(sol_dict, data_dict)
    print(f"  [后处理修复] 共修复 {n_fixes} 处违反")

    # 创建输出目录 — 与ALNS一致的 results/<YYYYMMDD_HHMMSS>/ 格式
    # PATCH 2026-12-02: 优先使用 RUN_OUTPUT_ROOT，保证结果写入独立 run 目录。
    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    root = os.environ.get("RUN_OUTPUT_ROOT") or script_dir
    results_dir = os.path.join(root, "results")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(results_dir, timestamp)
    if os.path.exists(out_dir):
        raise FileExistsError(f"REFUSED_EXISTING: {out_dir}")
    os.makedirs(out_dir, exist_ok=True)

    # 生成主报告 (dqn_result.txt，对齐 ALNS 的 alns_result.txt 格式)
    report_text = generate_full_report(sol_dict, data_dict, model_info={})
    report_path = os.path.join(out_dir, "dqn_result.txt")
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_text)

    # 生成公式核验清单 (formula_check.txt，与ALNS同名同格式)
    formula_text = generate_formula_check(sol_dict, data_dict, c_val=0, v_val=1)
    formula_path = os.path.join(out_dir, "formula_check.txt")
    with open(formula_path, 'w', encoding='utf-8') as f:
        f.write(formula_text)

    print(f"\n完成! 结果已保存到: {report_path}")
    print(f"公式核验清单已保存到: {formula_path}")

    return out_dir
