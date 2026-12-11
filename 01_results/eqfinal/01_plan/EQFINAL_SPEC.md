# EQFINAL 补充阶段规格（PPO 加载口径修复后的全量等时重跑）

## 1. 触发原因与裁定

2026-12-09 的 EQ/P4 显示 PPO 可行性 0/300，全部残留 C21=1。此前「加 ALNS 迭代微调」的路径无效。定位到根因不是搜索能力，而是数据加载缺陷：

- dat 中 `w1_liein_p` / `w1_liein_r` / `z1_liein_p` / `z1_liein_r` 的第 6 字段 `val` 是占用标志。生成器以 `val=0` 写入占位行。
- 冻结的 `ppo_data.py::_parse_positions()` 忽略第 6 字段，把 `w1_liein_r` 的占位行 `0 1 1 1 1 0` 当成 M1-1 占用，覆盖其正确初始位置 `("P",1,2,1)` 为 `("R",1,1,1)`，与 M2-4 产生不可避免的 C21 同槽冲突。
- ALNS 侧按 `val > 0.5` 判断占用，因此四类算法在 EQ 中并未读同一份初始布局。这是比较口径错误，须修正后重跑。

用户裁定：**修加载 bug + 全量重跑**。

## 2. 修改范围（严格限定）

| 文件 | 修改 | 影响 |
| --- | --- | --- |
| `05_code/ppo_v1_patched/ppo_data.py` | `_parse_positions()` 只接受 `val>0` 记录，返回仍为 4 元组 | PPO 全部路径 |
| `05_code/ppo_v1_patched/ppo.py` | 同一修复（训练入口内的重复 loader） | 训练路径，EQFINAL 不使用，防止缺陷复活 |

未修改：ALNS/GA/DQN 代码、实例文件、30 个种子、60 秒预算、统计方案、任何 `*_v1` 冻结快照。目标函数 `D+20F` 与权重 20 未改。未新增任何业务约束。

修复前文件归档于 `archives/eqfinal_code_originals_20261209T053605Z/`（原文件 SHA256：`ppo_data.py` = `cd8c2061...`，`ppo.py` = `64fd14e3...`）。

## 3. 修复核验（运行前，只读）

脚本：`05_code/runner_v1/verify_eqfinal_loader.py`，产物 `06_reports/eqfinal_loader_verification.20261209T053625Z.json/.md`。

以直接解析 dat `val>0` 为地面真相，10 个测试实例的 M1 初始位置错配数均由修复前 1 降为修复后 0；M2 均无错配。单种子 seed=1 加一次 `max_pass=57` 局部搜索后，9 个实例六项硬指标全零；`TEST-L01` 仍残留 C21=1。该实例的问题属于搜索层面，不是加载口径问题，须在多起点全量运行中如实统计，不得挑选有利种子。

## 4. 与 EQ 的隔离

- 运行阶段标识 `EQFINAL`，run 目录名前缀 `EQFINAL__`，与原 `EQ__` 目录共存，不删除、不重命名、不覆盖。
- 进度文件 `04_state/eqfinal_progress.jsonl`，独立于 `eq_progress.jsonl`。
- 汇总与统计写入新文件名，带 EQFINAL 标识与时间戳，不覆盖 `per_run_summary_eq.csv`、`stats_results.csv`、`stats_feasibility.csv`。
- 实例、种子、预算沿用冻结文件，`BUDGETS.csv` SHA256 = `fb9bc039cf50bafdb905422d96d604751c954949dbbfe7a395a105a09d47255d`，EQFINAL 不改写。

## 5. 执行口径

与 EQ 完全一致：10 实例 × 30 种子 × 4 算法 = 1200 单元，内部墙钟预算 `B=60s`。PPO 仍为 inference-time multi-start rollout + 一次局部搜索（`max_pass=57`），不是 per-instance 训练。ALNS `--iterations 20000`、GA `--iterations 2000`、DQN `--episodes 600`，保证墙钟上限是先触发的停止准则。

单元状态以 run 目录 `verify.json` 为地面真相，进程返回码仅作诊断。最小恢复单元 `(算法, 实例, seed)`，支持断点续跑；`--fresh` 只归档进度文件。

并行度默认 6，外部分区兜底预算在 65 秒基础上加 25 秒，避免 EQ 中出现的 247 个假性外部超时。并行只影响调度效率，不改变单单元内部 60 秒预算。已知限制：统一 runner 的 `04_state/pipeline_state.json` 是共享文件，多进程并发写入可能丢失部分辅助索引条目；EQFINAL 的完成判定只依赖各 run 目录的 `verify.json` 与 `eqfinal_progress.jsonl`，不依赖该索引，故不影响统计地面真相。

## 6. 统计与披露

沿用 `06_reports/stats_plan.md`（bootstrap seed 20261208 不变）。配对单位为 `(实例, 种子)`，指标 D 与 F，Shapiro-Wilk + 配对 t 或 Wilcoxon + Holm，可行性另用 McNemar/Fisher。若 PPO 可行样本仍不足，距离检验继续写 `NOT_TESTABLE`，不得改变预注册规则以迁就结果。

P4 结论必须同时报告 EQ 与 EQFINAL，说明修复的是加载口径而非算法结构，且不声称 PPO 在距离上显著更优，除非检验实际支持。
