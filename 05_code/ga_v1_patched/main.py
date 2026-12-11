#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
遗传算法求解器主程序 —— 对齐ALNS命令格式

使用方式：
    python main.py --data example_small2.dat --iterations 100 --pop 40 --seed 42
    python main.py --data example_bigger2.dat --iterations 300 --pop 80 --seed 42
"""

import argparse
import logging
import sys
import os
import random

from data_loader import load_model_and_data
from ga_solver import GASolver
from output import generate_report


def main():
    # 1. 命令行参数解析 —— 对齐 ALNS 风格
    parser = argparse.ArgumentParser(
        description="基于遗传算法的集装箱港铁联运调度优化求解器",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument('--data', type=str, required=True,
                        help='数据文件路径 (.dat 或 .txt)')
    parser.add_argument('--iterations', type=int, default=300,
                        help='迭代代数 (默认: 300)')
    parser.add_argument('--pop', type=int, default=80,
                        help='种群大小 (默认: 80)')
    parser.add_argument('--pc', type=float, default=0.8,
                        help='交叉概率 (默认: 0.8)')
    parser.add_argument('--pm', type=float, default=0.05,
                        help='变异概率 (默认: 0.05)')
    parser.add_argument('--penalty', type=float, default=1e6,
                        help='初始惩罚系数 (默认: 1000000)')
    parser.add_argument('--seed', type=int, default=None,
                        help='随机种子 (用于结果复现)')
    parser.add_argument('--quiet', action='store_true',
                        help='关闭详细日志，仅输出关键结果')

    args = parser.parse_args()

    # 2. 配置日志
    log_level = logging.WARNING if args.quiet else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='[%(levelname)s] %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )

    # 3. 设置随机种子（可选）
    if args.seed is not None:
        import numpy as np
        np.random.seed(args.seed)
        random.seed(args.seed)
        logging.info(f"已固定随机种子: {args.seed}")

    # 4. 定位 model.py（与 main.py 同目录）
    script_dir = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(script_dir, 'model.py')
    if not os.path.exists(model_path):
        logging.error(f"模型文件未找到: {model_path}")
        sys.exit(1)

    # 5. 加载模型与数据
    logging.info("正在加载模型与数据...")
    try:
        model_info = load_model_and_data(model_path, args.data)
        logging.info(f"模型加载成功 | 变量: {model_info['n_vars']} | 约束实例: {model_info['n_cons']}")
    except Exception as e:
        logging.error(f"数据加载失败: {e}")
        sys.exit(1)

    # 6. 初始化并运行遗传算法
    logging.info("正在初始化遗传算法...")
    try:
        ga = GASolver(
            model_info=model_info,
            pop_size=args.pop,
            generations=args.iterations,
            pc=args.pc,
            pm=args.pm,
            penalty_base=args.penalty,
            log_interval=50 if not args.quiet else args.iterations
        )
        best_chrom, best_obj, best_viol, is_feasible = ga.run()
    except Exception as e:
        logging.error(f"遗传算法运行失败: {e}")
        sys.exit(1)

    # 7. 结果输出
    logging.info("\n" + "=" * 50)
    if is_feasible:
        logging.info("成功找到可行解！")
    else:
        logging.warning(f"算法结束，当前最优解约束违反量: {best_viol:.4f}")
        logging.warning("建议：增大 --iterations / 调整 --penalty / 检查模型约束逻辑")

    logging.info(f"目标函数值: {best_obj:.2f}")
    logging.info("=" * 50)

    # 8. 生成报告（保存到 results/<timestamp>/ 目录）
    try:
        output_dir = generate_report(model_info, best_chrom)
        logging.info(f"结果报告目录: {os.path.abspath(output_dir)}")
    except Exception as e:
        logging.error(f"报告生成失败: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
