## 目录结构

| 路径 | 内容 |
| --- | --- |
| `01_results/` | `eqfinal/` 最终等时实验与统计结果 |
| `02_runs/<RUN_ID>/` | 每个 `(算法, 实例, seed)` 的核心证据：`run_manifest.json`、`checkpoint.json`、`verify.json`、算法报告与求解器 yml（公开包已排除 `run.log` 与哈希清单） |
| `03_env/` | `ENV_MANIFEST.json`（解释器、求解器、crace 版本与选项）、`crace_help.txt` |
| `04_state/` | `pipeline_state.json`（各最小恢复单元终态） |
| `05_code/` | 最终形态代码：`*_v1_patched` 各算法版本、`runner_v1` 运行器，另附 `CODE_HASH_VERIFICATION.md` |
| `06_calibration/` | 校准记录及 `calfix/`、`calfinal/` 两轮重校准 |
| `MANIFEST.csv` | 本目录逐文件的相对路径、大小、sha256 |

## CAL 参数校准产物（2026-12-05）

| 路径 | 内容 |
| --- | --- |
| `06_calibration/01_plan/PRE_REGISTRATION.md` | 运行前预注册（目标口径、预算、实例准入口径、已知限制） |
| `06_calibration/03_configs/` | `TUNING_SPACE.json`/`TUNED_PARAMS.json`/`calibration_trials.csv`（190 行）及检查阶段、脚手架试验归档、哈希清单 |
| `06_calibration/03_configs/crace/` | 四算法场景、target runner（.py/.bat）、正式与检查日志；含 crace 1.4.1 launcher 缺陷证据 |
| `06_calibration/02_instances/calibration/` | CAL-S01..S03 校准实例、生成日志与哈希清单 |
| `02_runs/calibration/` | 190 次 crace 试验的隔离目录与逐目录证据 |
| `05_code/runner_v1/` | CAL 脚本：target runner、实例生成、配置生成、参数汇总、证据核验 |
