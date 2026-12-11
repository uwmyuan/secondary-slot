# CALFINAL 预注册：PPO 参数校准（与 EQFINAL 一致的内存直连多起点路径）

## 1. 触发与裁定

CALFIX 保留了原 CAL 的两阶段口径，即先把 `ppo_result.txt` 重建为 env 再做局部搜索。路径对比证明该重建会引入 `C21=8,C23=2,C24=5`，局部搜索最多降到 `C21=1`，因此 10/30 试验仍被 `1e9` 罚顶，精英均值不可解释。CALFIX 的隔离证据全部保留。

用户裁定启动 CALFINAL，按与 EQFINAL 一致的内存路径重跑。本预注册在任何 CALFINAL 试验运行之前写定。

**运行前修正（2026-12-09 15:08 UTC，仍在任何正式试验之前）**：首次 `crace --check` 暴露两个 target runner 问题。其一，`run_ppo_multistart_seed.py` 的子种子为 `seed*100003+k`，crace 原始种子会使其超出 numpy 64 位传统随机种子上限而抛异常；target runner 现按 `seed % 40000` 映射后再传入，并在 trial CSV 的 `note` 中记录 `SEED_MAPPED=原值->映射值`。其二，`make_trial_dir` 会追加算法名，原设置导致目录多嵌套一层 `ppo/ppo`；现已改为根 `04_runs/calibration_calfinal`。失败的 3 次检查试验、CSV 与检查日志已整体归档到带时间戳的目录，不删除、不覆盖。上述修正不改变参数域、实例、目标函数或预算。

## 2. 冻结口径

- 工具：`crace 1.4.1`；场景 `03_configs/crace/ppo_calfinal/`，`maxExperiments=30`、`maxTime=0`、`seed=20261205`、`parallel=0`、`firstTest=3`、`eachTest=1`、`confidence=0.95`。
- 目标：最小化 `D + 20*F`，权重 20 不可调；解析失败或六项硬指标非零返回 `1e9`；C29 不二次惩罚。
- 参数域：`--max-pass` 整数 `(10,120)`，与 CAL/CALFIX 完全相同，不扩区间、不增参数。
- 校准实例：CAL-S01..S03，哈希见 `INSTANCE_MANIFEST.csv`，与测试集零交集。
- 搜索路径：直接调用 EQFINAL 已验证的 `05_code/ppo_v1_patched/run_ppo_multistart_seed.py`，单次试验墙钟预算固定 60 秒，与 EQFINAL 的等时预算一致；该脚本在内存中反复 rollout 并对当前最优 env 直接调用 `local_search(max_pass=参数值)`，**不经过报告重建**。这是 inference-time multi-start，不是 per-instance 训练，须在论文中如实披露。
- 唯一变化相对于 CALFIX：把校准 target 从「报告重建 + LS」改为「内存直连多起点 + LS」，并固定 60 秒预算。实例、参数域、预算次数、随机种子、目标函数与惩罚规则均不变。

## 3. 隔离路径

| 产物 | CALFINAL 路径 | 只读保留 |
| --- | --- | --- |
| crace 场景 | `03_configs/crace/ppo_calfinal/` | `ppo/`、`ppo_calfix/` |
| 试验记录 | `03_configs/calibration_trials_calfinal.csv` | `calibration_trials*.csv` |
| 隔离试验目录 | `04_runs/calibration_calfinal/ppo/` | `04_runs/calibration*/` |
| 精英参数 | `03_configs/TUNED_PARAMS_CALFINAL.json` | `TUNED_PARAMS.json`、`TUNED_PARAMS_CALFIX.json` |

目标已存在且内容不同即拒绝覆盖。

## 4. 完成门禁与后续规则

- 正式输出显示预算耗尽、`experimentsUsedSoFar=30`。
- `calibration_trials_calfinal.csv` 恰好 30 行，trial 目录 30 个，逐目录 SHA256SUMS 全部通过。
- 如实记录 `capped` 数。若仍有罚顶，直接登记，不得删行、换种子或放宽硬指标。
- EQFINAL 已冻结 `max_pass=57`。若 CALFINAL 精英不同，**不回写 EQFINAL、不替换其证据**；只能另立预注册的敏感性实验。若精英仍为 57，则 EQFINAL 口径获得与自身搜索路径一致的校准支持。
- 完成前不得引用 CALFINAL 数字；完成后原 CAL/CALFIX 的 WEAK EVIDENCE 记录仍作为历史证据保留。
