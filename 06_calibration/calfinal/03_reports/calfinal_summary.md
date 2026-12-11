# CALFINAL：与 EQFINAL 同路径的 PPO 校准结果摘要

## 1. 执行与核验

按 `00_plan/CALFINAL_SPEC.md` 运行，校准 target 直接调用 EQFINAL 已验证的 `run_ppo_multistart_seed.py`，固定 60 秒墙钟预算、内存 env 多起点 rollout 后直接局部搜索，不经过报告重建。30 次正式试验预算耗尽完成。

核验 `calfinal_verification.20261209T154143Z.json/.md` 全部通过：30 行 trial 对应 30 个隔离目录，120 条逐目录哈希通过，无缺失、无进程失败，`capped=0`、`failed=0`。crace 退出码 1 是该版本预算耗尽后的既有行为，正式输出完整。

运行前检查阶段有两次尝试，均已归档保留：第一次因 crace 种子使多起点子种子超出 numpy 32 位种子上限且目录多嵌套一层而全部返回 `1e9`，归档为 `calibration_trials_calfinal.check_phase_failed.20261209T150827Z.csv` 与 `_check_phase_failed_20261209T150827Z/`；修正种子映射（`seed % 40000`）和目录根后，第二次检查 3 次试验全部返回真实目标 1512，归档为 `calibration_trials_calfinal.check_phase.20261209T151141Z.csv` 与 `_check_phase_20261209T151141Z/`。正式校准从空表开始。

## 2. 三轮 PPO 校准对照

| 项目 | CAL（原） | CALFIX（加载器修复） | CALFINAL（EQFINAL 内存路径） |
| --- | --- | --- | --- |
| 搜索路径 | 报告重建 + LS | 报告重建 + LS | 内存多起点 + LS，60 秒 |
| 试验数 | 30 | 30 | 30 |
| 精英配置 | `max_pass=57` | `max_pass=57` | `max_pass=57` |
| 精英均值目标 | 333334364.67 | 333334403.33 | **1502.66667** |
| 被 1e9 罚顶 | 10/30 | 10/30 | **0/30** |
| 真实目标范围 | 1538–1556 | 1598–1612 | 1454–1560 |

CALFINAL 的精英均值是可解释的真实目标，没有惩罚污染。三轮的精英配置一致，均为 `max_pass=57`，因此 EQFINAL 预注册冻结的 57 获得与自身搜索路径一致的校准支持，无需事后修改 EQFINAL 的任何结果或文件。

## 3. 结论边界

CALFINAL 只校准 `max_pass`，不新增业务约束，不改目标函数 `D+20F` 与权重 20，不改变 EQFINAL 的等时结果。CAL 与 CALFIX 的 WEAK EVIDENCE 记录继续保留为历史证据，CALFINAL 是对它们的口径修正补充，不是覆盖。

PPO 多起点路径是 inference-time multi-start，不是 per-instance 训练，论文中须继续如实披露。校准集仍只有 3 个小规模实例，推荐参数只在该校准集与所跑路径上有意义。

哈希清单 `06_reports/SHA256SUMS.calfinal.*.txt`，精英参数 `03_configs/TUNED_PARAMS_CALFINAL.json`。
