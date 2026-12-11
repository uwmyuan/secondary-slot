# 实验协议：quality-vs-time 曲线（INST-10 第三项）

**目标算例**: `C:\Users\admin\WorkBuddy\container\mod0610\example_bigger2.dat`（68 TEU、135 间隔、86.1% 占用率，即 Table 5 大算例）
**日期**: 2026-10-21　**状态**: 待用户确认后执行
**原则**: 遵守"历史结果不覆盖"——所有输出写入新目录，不触碰既有 results/ 与历史 yml/报告。

---

## A. ALNS 多预算扫描

- **入口**: `C:\Users\admin\WorkBuddy\container\alns0610new\main.py`
  ```
  python main.py --data C:\Users\admin\WorkBuddy\container\mod0610\example_bigger2.dat --iterations N --no_gurobi
  ```
- **预算口径**: main.py 以 `--iterations` 为预算，无 wall-clock 上限参数。二选一：
  1. **推荐**：给 main.py 增加 `--time_limit <秒>`（主循环内 `time.monotonic()` 检查，超限即中止并返回当前最优可行解），改动约 10 行；
  2. 近似：以迭代数标定时间（先跑 `--iterations 500` 记录 wall time，再线性折算）——精度差，不推荐写入论文。
- **预算序列（wall-clock）**: `0.6 ms, 0.1 s, 1 s, 5 s, 10 s, 30 s, 58 s`
  （0.6 ms = PPO 单窗推理时间；58 s = 论文 Appendix B 的 ALNS 窗口级预算，两端对齐 Table 5 口径）
- **重复**: 每预算 **5 个随机种子**（若 main.py 无 `--seed` 参数需补充），共 35 runs。
- **记录字段**: wall time（s）、总运输距离 D（m）、箱区极差 F（TEU）、结构性违反数、可行性。
- **解析**: `results/<timestamp>/alns_result.txt` → 复用/改造 `parse2.py` / `parse3.py` 提取 D 与 F；汇总为 `qvt_alns.csv`。

## B. PPO 同预算多采样

- **入口**: `C:\Users\admin\WorkBuddy\container\pponew\drl\ppo_train.py`（`train_with_curriculum_and_search(dat_path, episodes=...)`）
- **checkpoint**: ⚠️ 待确认——`logdir="runs/ppo"` 下是否有 68-TEU（example_bigger2.dat）对应权重；全项目未搜到 `.pt/.pth`。**若无持久化权重，先重训一次（≈4.5 min，2,000 episodes）**——这与论文刚写入的 per-instance 范式一致，重训本身合法且可在论文中如实说明。
- **采样方案**: 加载策略后对同一实例做 k 次独立 rollout，`k = 1, 10, 100, 1000`：
  - 每次 rollout 记录推理耗时与最终 D/F/可行性；
  - 报告 **mean±std** 与 **best-of-k 曲线**（横轴 = k × 单次 rollout 等效时间）；
  - 推理计时报含/不含环境步进两个口径（回应 R1-M5.3 的计时口径质疑）。
- **产出**: `qvt_ppo.csv`。

## C. 图形与论文插入

- **图**: x 轴 log-scale 计算时间（s），y 轴总运输距离（m）；ALNS 曲线（5 种子误差带）+ PPO best-of-k 曲线（误差带）+ Gurobi incumbent 3930 m 水平虚线（Table 5 已回填口径）。
- **论文位置**: 5.1 节新增一句引用（图号顺延现有 Fig. 1–8）："Fig. X compares solution quality against the per-window computation budget for the 68-TEU case; the PPO policy reaches its reported quality within milliseconds, whereas the ALNS approaches comparable quality only at budgets of tens of seconds."
- **预先声明两种结果都可接受**（防 cherry-picking）：
  - 若 ALNS 在 ≥5 s 预算即逼近 4098 而 PPO 恒在 3936 附近 → 结论"毫秒级预算达到 ALNS 数十秒的质量"；
  - 若 ALNS 58 s 内逼近 3936 → 如实报告 PPO 质量优势收窄，速度优势仍在 10⁵ 倍量级。
  - 无论哪种结果都写入论文。

## D. 待确认项（执行前必须澄清）

1. ⚠️ **ALNS 原始 Table 5 run 是否使用了 Gurobi warm-start**（main.py 默认 warm-start，`--no_gurobi` 关闭）——曲线配置必须与 Table 5 的 ALNS 配置一致，否则两处数字不可比。
2. **PPO checkpoint / logdir** 位置（`runs/ppo` 是否存在于 pponew 运行目录；权重命名规则）。
3. **main.py 是否已有 `--seed`** 与 `--time_limit` 参数；若无，需小改（预计 <30 行）。

## E. 预计耗时

ALNS 35 runs（30 s + 58 s 档各 5 次 ≈ 8 min，其余秒级）+ PPO 重训 4.5 min + 采样 4 档（1,000 rollouts 实测后定，估 <10 min）+ 汇总绘图。**总计 < 30 min**，全程可断点续跑（每 run 独立落盘 CSV）。
