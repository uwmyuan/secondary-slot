"""
GA输出报告生成器 —— 对齐ALNS格式

公共API：
- generate_report(model_info, best_chrom, output_dir=None) -> str
"""

import os
from datetime import datetime
from typing import Dict, Any

from output.extraction import extract_solution_dict, extract_data_dict
from output.formatters import generate_full_report, generate_formula_check


C = 0
v = 1


def generate_report(model_info: Dict[str, Any], best_chrom, output_dir: str = None) -> str:
    """
    生成报告并保存到 results/<timestamp>/ 目录。

    Args:
        model_info: Pyomo 模型信息字典
        best_chrom: 最优染色体
        output_dir: 输出目录路径（默认自动生成）

    Returns:
        输出目录路径
    """
    sol_dict = extract_solution_dict(model_info, best_chrom)
    data_dict = extract_data_dict(model_info)

    if output_dir is None:
        output_dir = os.path.join("results", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(output_dir, exist_ok=True)

    # 主报告
    report_text = generate_full_report(sol_dict, data_dict, model_info)
    report_file = os.path.join(output_dir, "ga_result.txt")
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report_text)

    # 公式核验清单
    formula_text = generate_formula_check(sol_dict, data_dict, C, v)
    formula_file = os.path.join(output_dir, "formula_check.txt")
    with open(formula_file, 'w', encoding='utf-8') as f:
        f.write(formula_text)

    print(f"报告已保存: {os.path.abspath(report_file)}")
    print(f"公式核验清单已保存: {os.path.abspath(formula_file)}")

    return output_dir
