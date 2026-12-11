#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
DQN求解器主程序 —— 对齐ALNS命令格式与结果输出

使用方式：
    python main.py --data example_bigger.txt --episodes 150
    python main.py --data example6C.txt --episodes 50 --seed 42

结果输出（与ALNS格式对齐）：
    results/<YYYYMMDD_HHMMSS>/
        dqn_result.txt      — 完整约束检查+调度方案报告
        formula_check.txt   — 公式核验清单
"""

import argparse
import logging
import sys
import os
import random

from data_parser import DataParser
from dqn_solver import ContainerYardEnv, DQNAgent
from output import generate_report


def main():
    # 1. 命令行参数解析
    parser = argparse.ArgumentParser(
        description="基于DQN的集装箱港铁联运调度优化求解器",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument('--data', type=str, default='example_bigger.txt',
                        help='数据文件路径 (.txt)')
    parser.add_argument('--episodes', type=int, default=150,
                        help='训练轮数 (默认: 150)')
    parser.add_argument('--seed', type=int, default=None,
                        help='随机种子 (用于结果复现)')
    parser.add_argument('--quiet', action='store_true',
                        help='关闭详细日志，仅输出关键结果')

    args = parser.parse_args()

    # 2. 配置日志
    log_level = logging.WARNING if args.quiet else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='[DQN] %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )

    # 3. 设置随机种子
    if args.seed is not None:
        import numpy as np
        import torch
        np.random.seed(args.seed)
        random.seed(args.seed)
        torch.manual_seed(args.seed)
        logging.info(f"已固定随机种子: {args.seed}")

    # 4. 解析数据
    logging.info(f"正在解析数据: {args.data}")
    data_parser = DataParser(args.data)
    sets, params, scalars = data_parser.parse()

    # 5. 初始化环境
    env = ContainerYardEnv(sets, params, scalars)
    state, mask = env.reset()

    # 6. 初始化 Agent
    agent = DQNAgent(env.state_dim, env.action_dim)

    # 7. 训练循环
    logging.info(f"开始训练 {args.episodes} 轮...")
    for episode in range(args.episodes):
        state, mask = env.reset()
        total_reward = 0
        while True:
            action = agent.select_action(state, mask)
            if action is None:
                break
            next_state, reward, done, _, info = env.step(action)
            agent.store_transition(state, action, reward, next_state, info['mask'], done)
            agent.update()
            state = next_state
            mask = info['mask']
            total_reward += reward
            if done:
                break
        if episode % 10 == 0:
            logging.info(f"  Episode {episode+1}, Reward: {total_reward:.1f}, Epsilon: {agent.epsilon:.3f}")
        agent.update_target()

    # 8. 贪婪策略运行
    logging.info("运行贪婪策略...")
    state, mask = env.reset()
    agent.epsilon = 0.01
    while True:
        action = agent.select_action(state, mask)
        if action is None:
            if env.current_idx < env.n_containers:
                logging.warning(
                    f"[死胡同] 贪婪 rollout 中断: 已决策 {env.current_idx}/{env.n_containers}, "
                    f"剩余 {env.n_containers - env.current_idx} 箱交由 repair 处理")
            break
        state, _, done, _, info = env.step(action)
        mask = info['mask']
        if done:
            break

    # 9. 生成报告（保存到 results/<YYYYMMDD_HHMMSS>/ 目录，与ALNS格式对齐）
    try:
        output_dir = generate_report(env)
    except Exception as e:
        logging.error(f"报告生成失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
