# CALFIX 预注册：PPO 参数校准（加载器修复后重跑）

## 1. 触发与性质

原 CAL 的 PPO 校准走 `run_ppo_seed.py → ppo_data.DataLoader`。该加载器忽略 dat 位置记录第 6 字段 `val`，把 `val=0` 占位行当成占用，造成 C21 残留。30 次正式试验中 10 次因硬指标被 `1e9` 罚顶，`TUNED_PARAMS.json` 中 PPO 精英均值 `333334364.66667` 是污染值，`max_pass=57` 被标注为 `WEAK EVIDENCE`。这与 EQ 的 PPO 不可行是同一个根因，现已在 `ppo_v1_patched` 修复。

CALFIX 是同一预注册协议下的口径修正重跑，不是重新调参、不是扩大参数域、不是改目标函数。原 CAL 全部文件保留只读。

## 2. 冻结口径（与原 CAL 逐项一致）

- 工具：`crace 1.4.1`，`C:\ProgramData\anaconda3\Scripts\crace.exe`。
- 目标：最小化 `D + 20*F`，权重 20 不是可调参数；解析失败或六项硬指标非零返回 `1e9`；C29 不二次惩罚，仍由 F 承担。
- 参数域：`--max-pass` 整数 `(10, 120)`，来自冻结的 `TUNING_SPACE.json`，不扩区间、不增参数。
- 校准实例：`CAL-S01/S02/S03`，由冻结生成器 seed 2001/2002/2003 生成，哈希见 `INSTANCE_MANIFEST.csv`；与测试集零交集。
- 预算：`maxExperiments=30`，`maxTime=0`，`seed=20261205`，`parallel=0`，`firstTest=3`，`eachTest=1`，`confidence=0.95`。运行中不提高预算。
- 启动方式：`cd 03_configs/crace/ppo_calfix && crace --scenario scenario.txt`。不使用已确认有缺陷的 `targetRunnerLauncher`，继续用 `.bat` 直连 target runner，不修改已安装 crace 包。

唯一变化：`target_ppo_calfix.py` 把 trial 输出重定向到 CALFIX 专属路径，并使用修复后的 `ppo_data.py`。算法、实例、参数、预算、随机种子与目标全部不变。

## 3. 隔离路径

| 产物 | CALFIX 路径 | 原 CAL 路径（只读） |
| --- | --- | --- |
| crace 场景 | `03_configs/crace/ppo_calfix/` | `03_configs/crace/ppo/` |
| 试验记录 | `03_configs/calibration_trials_calfix.csv` | `03_configs/calibration_trials.csv` |
| 隔离试验目录 | `04_runs/calibration_calfix/ppo/` | `04_runs/calibration/ppo/` |
| 参数精英 | `03_configs/TUNED_PARAMS_CALFIX.json` | `03_configs/TUNED_PARAMS.json` |

任何目标路径已存在且内容不同即拒绝覆盖。

## 4. 完成门禁与后续规则

- `formal_stdout.txt` 显示预算耗尽，`experimentsUsedSoFar=30`，并给出最终精英配置。
- `calibration_trials_calfix.csv` 恰好 30 行，每行有实例哈希、参数、D、F、目标与耗时；每个 trial 目录有 `SHA256SUMS.txt`，核验全部通过。
- 记录 `capped` 数量。若修复后仍出现大量 `1e9`，如实登记，不得删行或换种子。
- EQFINAL 已在 `EQFINAL_SPEC.md` 中冻结 `max_pass=57`。CALFIX 结果**不回写 EQFINAL、不替换其证据**；若精英不再是 57，只能另立预注册的 PPO 单项敏感性实验，不能事后改 EQFINAL 口径。
- 完成前不得引用 CALFIX 数字作为调参质量结论；完成后仍须保留原 CAL 的 `WEAK EVIDENCE` 标注作为历史记录。

本预注册在任何 CALFIX 试验运行之前写定。
