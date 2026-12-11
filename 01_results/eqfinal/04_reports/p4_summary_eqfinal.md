# EQFINAL 等时实验结果摘要（PPO 加载口径修复后）

## 1. 修复性质

EQFINAL 只修复数据加载器对 dat 第 6 字段 `val` 的忽略，使 M1/M2 初始位置与 ALNS 侧口径一致。算法结构、目标函数、权重、实例、种子、60 秒预算与预注册统计方案均未改。原 EQ 证据全部保留，本节不撤回其负面结论。

## 2. 完成情况与可行性

- EQFINAL 有效单元：1200 / 1200
- EQ 有效单元：1200 / 1200

| 算法 | EQ 可行/总数 | EQFINAL 可行/总数 |
| --- | --- | --- |
| alns | 270/300 | 240/300 |
| ga | 0/300 | 0/300 |
| dqn | 1/300 | 2/300 |
| ppo_ms | 0/300 | 300/300 |

## 3. 距离配对检验

| 指标 | 基线 | 配对数 | 检验 | p_holm | 方向 |
| --- | --- | --- | --- | --- | --- |
| D | alns | 240 | paired_t | 1.2483641867549105e-102 | PPO_better |
| F | alns | 240 | wilcoxon | 5.210323571160647e-37 | PPO_better |
| D | ga | 0 | NOT_TESTABLE |  | insufficient_feasible_pairs |
| F | ga | 0 | NOT_TESTABLE |  | insufficient_feasible_pairs |
| D | dqn | 2 | NOT_TESTABLE |  | insufficient_feasible_pairs |
| F | dqn | 0 | NOT_TESTABLE |  | insufficient_feasible_pairs |

## 4. 可行性检验

| 基线 | 双方可行 | 仅PPO可行 | 仅基线可行 | 均不可行 | p_holm |
| --- | --- | --- | --- | --- | --- |
| alns | 240 | 60 | 0 | 0 | 1.734723475976807e-18 |
| ga | 0 | 300 | 0 | 0 | 2.945456079178636e-90 |
| dqn | 2 | 298 | 0 | 0 | 7.854549544476363e-90 |

## 5. 可宣称与不可宣称

EQFINAL 用于修正比较口径，不用于事后挑选有利结果。EQ 与 EQFINAL 的相对差异须按上表如实呈现。只有在距离检验实际显著且方向支持时，才可写「PPO 距离更优」；否则无论 PPO 可行性如何改善，均不得声称距离显著优势。加载口径修复不等于算法结构改变，论文中须同时披露两轮结果。

原 EQ 距离检验不可检验的组数：6/6。
