# alns0610new 修改计划：突破残余 C23 与约束耦合瓶颈

> 日期：2026-07-22
> 范围：`alns0610new/`（ALNS 集装箱箱位分配求解器）
> 目标：**C21=0, C23=0, C24=0, 未分配=0, 公式不通过=0, 初始箱位不符=0**
> C29（箱区均衡）和 C2（比例）作为软约束，报告但不强制。
> **铁律：不添加任何不存在的约束或规则。**

---

## 1. 当前结果分析

### 1.1 N=30 seed_sweep 结果（10 seeds × seed_0~9）

所有 10 个 seed 结果**完全一致**（确定性收敛到同一个局部极小点）：

| 指标 | 值 | 状态 |
|------|-----|------|
| **C21** (位置唯一性) | **0** | 已达标 |
| **C23** (同栈同时刻互斥) | **1** | **未达标 — 主瓶颈** |
| **C24** (垂直堆叠覆盖) | **0** | 已达标 |
| 未分配集装箱 | **0** | 已达标 |
| 公式不通过 | **0** (321/321=100%) | 已达标 |
| 初始箱位与dat不符 | **0** (初始箱位存在性检查满足) | 已达标 |
| 第二箱位规则(C3-6) | **0** | 已达标 |
| C2 比例 (进口/出口) | 2 违反 | 软约束，已忽略 |
| C29 箱区均衡 | 1 违反 | 软约束，已忽略 |
| 结构性违反 | **1** (grouped_simultaneous_ops_violations) | — |
| 上层悬空 | **无** | — |
| 总运输距离 | 标准化计算 | — |

### 1.2 最新 N=68 bigger2 结果 (20260722_165342)

| 指标 | 值 | 状态 |
|------|-----|------|
| C21-27 bundle | 1 违反 | 未达标 |
| grouped_simultaneous_ops (C23) | 1 | 未达标 |
| 悬空检查 | OK | C24=0 |
| 公式核验 | 321/321 = 100% | 已达标 |
| 初始箱位 | 满足 | 已达标 |
| C2 比例 | 2 违反 | 已忽略 |
| C29 均衡 | 不均衡 | 已忽略 |

### 1.3 历史版本对比

| 版本 | C21 | C23 | C24 | 未分配 | 公式 | 初始 | 状态 |
|------|-----|-----|-----|--------|------|------|------|
| **alns1118** (2026-06-29) | 0 | 0 | 0 | 0 | 0 | 0 | **可行解** |
| alns0610new v36 | 0 | 0 | 6 | 0 | 0 | 0 | 不可行 |
| alns0610new oracle N=30 | 0 | 1 | 0 | 0 | 0 | 0 | 不可行 |
| alns0610new seed_sweep (10 seeds) | 0 | 1 | 0 | 0 | 0 | 0 | 不可行 |

**关键发现**：alns1118（~3,000行）可达可行解，而 alns0610new（~14,000行 + unified_repair）反而卡在 C23=1。复杂度增加不一定带来质量提升。

---

## 2. 根因分析

### 2.1 C23 死锁：N1-4 / N1-5 同栈同时刻 departure

**死锁模式**（工作记忆已记录）：

```
铁路栈 (5,1):
  - N1-4 at (5,1,1), arr=12, dep=L-2=45 (公式锁定，无 second)
  - N1-5 at (5,1,2), arr=15, dep=L-2=45 (公式锁定，无 second)
  → 两者 dep 均为 45，created C23 违反（同栈同时刻操作）
```

**为什么 unified_repair 无法修复**：

1. **oracle 门控太严格**：`_better()` 要求目标约束严格改善 AND 其他约束不恶化。移动 N1-4 或 N1-5 到其他位置必然创建 C24 或 C21 违反（所有 free tier-1 都被占用或无法覆盖）。

2. **`_desperate_break_c23` 的局限**：虽然接受"允许 C23 减、总硬约束不增"的 trade-off，但：
   - 把 N1-4 从 tier-1 移到任何其他栈的 tier-2 → C24+30+（下层无覆盖）
   - 把 N1-5 从 tier-2 移到任何空 tier-1 → 可能在目标栈创建新 C23
   - 对 N1-4/N1-5 尝试所有 8×5×3=120 个位置均无法满足"总硬约束不增"

3. **根本**：oracle 逐步贪心，不允许"先打破再修复"的多步轨迹。alns1118 之所以成功，正是因为它不逐步检查 oracle 门控——暴力移动后全局 `_recalculate_all_times` 强制重新拉平公式。

### 2.2 alns0610new vs alns1118 架构差异

| 维度 | alns1118 (可行) | alns0610new (卡C23=1) |
|------|----------------|---------------------|
| 主程序行数 | ~3,000 | ~13,000 + ~1,100 (unified_repair) |
| 核心修复策略 | `_enforce_feasibility` 循环，5轮 | `unified_constraint_repair` oracle 400轮 |
| 时间重算 | **全局** `_recalculate_all_times` 每轮调用 | **逐箱** per-container recompute only |
| C23 修复 | 暴力搬迁 + 全局重算 | oracle 逐步贪心 + 链式搬迁 + 2-swap |
| 移动接受准则 | 无 oracle 门控，移动后全局修正 | `_better()` oracle 逐步审查 |
| 致命弱点 | 无 | oracle 拒绝"先破后立"的多步修复 |

### 2.3 三个并发问题的耦合关系

```
                    ┌──────────────┐
                    │   C23 死锁   │
                    │ (N1-4/N1-5)  │
                    └──────┬───────┘
                           │
          移动任一个容器 ──→ 产生 C24 (下层覆盖gap)
                           │
          找不到安全位置 ──→ 产生 C21 (位置重叠)
                           │
          改 first position ──→ 初始箱位不符 (if M-type)
                           │
          时间重算不同步 ──→ 公式不通过
```

**正确的同时修复策略**：不应逐约束串行修复，而应执行"破坏-重建"——接受一个会产生 C24/C21 的移动，然后立即启动 C24/C21 修复子循环。这正是 alns1118 `_enforce_feasibility` 的策略。

### 2.4 未分配/公式/初始箱位的保障

这三个指标目前已=0，但**脆弱**——任何 aggressive 移动都可能破坏它们。保障策略：

- **未分配**：在每次移动后立即调用 `alns._assign_all_unassigned_first_positions(sol)` 补位
- **公式不通过**：在每次移动后全局 `_recalculate_all_times`（允许公式自然修复）
- **初始箱位不符**：M-type 第一箱位严格锁死（dat 输入），只在 init repair 中恢复

---

## 3. 修改方案

### 策略总纲：从"逐步 oracle 贪心"改为"破损-修复多轮循环"

核心思想借鉴 alns1118 的成功策略，但保留 alns0610new 的检测和验证能力：

```
while C21>0 or C23>0 or C24>0 或 未分配>0 或 公式>0 或 init>0:
    1. 检测所有违反（ConstraintChecker 全量扫描）
    2. C23修复：接受"破坏性移动"（允许产生 C24/C21 副作用）
    3. C24修复：填下层 gap 或移上层容器到 tier-1
    4. C21修复：解决位置重叠
    5. 公式修复：全局重算所有时间
    6. 未分配修复：补分配
    7. 初始箱位修复：恢复 M-type 到 dat 位置
    8. 如果本轮无任何改进（真正的 deadlock），尝试多步 aggressive 策略
```

### 3.1 Phase A：解除 C23 oracle 门控（核心修改，~2天）

**问题**：`_repair_c23_once` 中的 `_better()` oracle 拒绝所有能打破 C23 的移动。

**修改 `unified_repair.py`**：

1. **新增 `_aggressive_break_c23(sol, data, alns)`** — 当正常 C23 修复全部失败时：
   ```python
   def _aggressive_break_c23(sol, data, alns):
       """暴力打破 C23：接受会产生 C24/C21 的移动，
       但要求新违反数 < 阈值（如 C24_new ≤ 5），
       且移动后立即启动子修复循环。"""
       base = _counts(sol, data)
       confs = detect_c23(sol)
       for (stack, t, items) in confs:
           for c, pos, ptype in items:
               # 跳过 M-type（锁定的）
               # 对每个冲突容器：尝试所有可能的目标位置
               # 接受条件：C23 减少 AND 新总违反 ≤ base_total + 5
               # 移动后立即调用子修复：fix_c24 → fix_c21 → recalc_times
   ```

2. **新增 `_aggressive_relocate_and_repair(sol, c, new_pos, data, alns)`** — 移动后子修复：
   ```python
   def _aggressive_relocate_and_repair(sol, c, new_pos, data, alns):
       """移动容器 c 到 new_pos，然后修复级联破坏。"""
       # 1. 执行移动 + _reconcile_after_first_move
       # 2. 检测新产生的 C24/C21
       # 3. 调用 C24 子修复（填 gap 或再移动）
       # 4. 调用 C21 子修复
       # 5. 全局重算时间
       # 6. 检查是否回到可行状态（或更接近）
   ```

3. **修改主循环**：在 `unified_constraint_repair` 中，当正常修复 blocked 时，调用 aggressive 模式。

### 3.2 Phase B：恢复全局时间重算（~0.5天）

**问题**：alns0610new 的 `unified_repair.py` 明确说"the destructive global _recalculate_all_times is NEVER called"（第29行），但 alns1118 证明全局重算是关键步骤。

**修改**：

1. 在 unified_repair 主循环中，每轮结束时（或每 N 轮）调用全局时间重算：
   ```python
   # unified_repair 主循环末尾
   if rnd % 5 == 0 or cnt['time'] > 0:
       alns._recalculate_all_times(sol)  # 全局刷新所有时间
   ```

2. 保留逐箱 recompute 作为日常使用（轻量），全局重算作为兜底（重量但准确）。

### 3.3 Phase C：集成 alns1118 的 `_enforce_feasibility` 策略（~2天）

**目标**：将 alns1118 经过验证的可行性执行循环移植到 alns0610new。

**修改 `main.py`**：

1. **新增 `_enforce_feasibility_v2(sol, data, alns, C, v, max_rounds=10)`**：
   ```python
   def _enforce_feasibility_v2(sol, data, alns, C, v, max_rounds=10):
       """混合策略：alns1118 的暴力循环 + alns0610new 的 oracle 验证。
       先暴力修复到结构性=0，然后用 oracle 微调。"""
       for rnd in range(max_rounds):
           # Phase 1: 破坏性修复（允许临时违反）
           # 1a. C23 暴力打破：移动冲突容器，不管 C24/C21 副作用
           _aggressive_break_all_c23(sol, data, alns)
           
           # 1b. C24 修复：填隙或重分配
           _enforce_stacking_safety(sol, data, alns, C, v)
           
           # 1c. C21 修复：解决位置重叠
           _enforce_position_uniqueness(sol, data, alns, C, v)
           
           # Phase 2: 全局修正
           # 2a. 全局重算时间
           _recalculate_all_times(sol, data, alns, C, v)
           
           # 2b. 补未分配
           alns._assign_all_unassigned_first_positions(sol)
           
           # 2c. 恢复初始箱位
           _restore_initial_positions(sol, data)
           
           # Phase 3: 验证
           checker = ConstraintChecker(data)
           checker.check_all_constraints(sol)
           structural_v = _count_hard_violations(checker)
           
           if structural_v == 0:
               break
   ```

2. **保留 unified_repair 作为"精修"阶段**：在暴力循环让结构性=0 后，用 oracle 微调距离。

### 3.4 Phase D：C23/C24 联合修复算子（~1.5天）

**目标**：创建一个理解 C23 和 C24 耦合关系的专用算子。

**新增 `operators/c23_c24_joint.py`**：

```python
def fix_c23_c24_joint(sol, data, alns, C, v):
    """联合修复 C23 和 C24。
    核心思路：
    1. 对每个 C23 冲突栈，计算"交换方案"——将两个冲突容器之一与另一个栈的容器交换
    2. 交换后两个栈都需要 C24 覆盖完整
    3. 如果找不到直接交换，尝试"链式搬迁"——A→B, B→C, C→A
    """
    # 1. 检测所有 C23 冲突（同栈同时刻操作）
    # 2. 对每个冲突，生成候选方案：
    #    a. 移动冲突容器到空闲 tier-1（C24 安全）
    #    b. 与另一个栈的同层容器交换（互相覆盖）
    #    c. 链式搬迁（3+ 容器循环移动）
    # 3. 验证每个方案：C23↓ AND C24 不增 AND 公式保持
    # 4. 执行最优方案
```

**关键**：设计"同时交换两个栈的容器"的操作，使得：
- 原栈 A 的 C23 解决（容器移走）
- 新栈 B 的 C24 保持/改善（两容器同时到达不同层，严格互相覆盖）

### 3.5 Phase E：SmartAllocator 初始解优化（~1天）

**目标**：减少初始解的 C23 冲突概率。

**修改 `smart_allocator.py`**：

1. 在分配容器位置时，增加 **C23 预检**：拒绝将两个 dep 相同的 N1 分配到同一栈（即使不同层）。
2. 优先选择"同栈已有容器的 dep 不冲突"的位置。
3. 增加 C23-aware 的 N1/N2 排序策略（按 L 值、按 A 值、按 dep 值多起点搜索，选 C23 最少者）。

### 3.6 Phase F：main.py pipeline 重构（~1天）

**目标**：将当前的 ~20 步顺序管道精简为统一循环。

**修改 `main.py`**：

1. 删除/合并冗余的独立修复步骤（D1~D13）
2. 用 `_enforce_feasibility_v2` 替代所有独立的 constraint-fix 调用
3. 保留 SmartAllocator 初始解 + Gurobi 重建（可选）+ unified_repair 精修

---

## 4. 实施路线图

| 顺序 | Phase | 工期 | 验收标准 |
|------|-------|------|---------|
| **1** | Phase A — 解除 C23 oracle 门控 | 2天 | N=30 C23=0；10 seed sweep 一致 |
| **2** | Phase B — 恢复全局时间重算 | 0.5天 | 公式 100% 通过，无回归 |
| **3** | Phase C — 集成 alns1118 策略 | 2天 | bigger2 实例 C23=0 |
| **4** | Phase D — C23/C24 联合修复 | 1.5天 | 任何合法移动不产生 C24 回归 |
| **5** | Phase E — SmartAllocator C23 预检 | 1天 | 初始解 C23 从 1 降到 0 |
| **6** | Phase F — pipeline 精简 | 1天 | main.py 可读性提升，功能不退化 |

**推荐首发路径**：Phase A → Phase B → Phase C（这 3 步即可达到 C23=0，与 alns1118 持平），然后 Phase D/E/F 锦上添花。

---

## 5. 不添加不存在的规则

所有修改严格基于已定义的约束：

| 约束 | 来源 | 在修复中的使用 |
|------|------|--------------|
| C21 (位置唯一) | 约束(21)，Gurobi MILP | 移动时检查同位置无时间重叠 |
| C23 (同时操作互斥) | 约束(23)，Gurobi MILP | 同栈同时刻不超过1个操作 |
| C24 (垂直堆叠) | 约束(24)，Gurobi MILP | 延迟模型 [arr+1, dep+1) 下层覆盖 |
| C4/C6 (第二箱位规则) | 约束(4,6)，Gurobi MILP | N1铁路无second，N2港口无second |
| 时间公式 | 约束(7-20)，Gurobi MILP | dep=L-2 (无second)，dep∈[min,L-4] (有second) |
| C3/C5 (第二箱位region) | 约束(3,5) | 进口先港后铁，出口先铁后港 |

**绝不添加的伪规则**：
- "C23 豁免" (dep≠L-2 时忽略) — 不存在
- "C24 临时容忍" (tier-2 无覆盖时打分) — 不存在
- "dep 保留" (保留非公式缩短的 dep) — 不存在
- "arr 提前" (arr=A+1 可变) — 不存在
- "handoff 同位置 arr≥前dep+1" — 不存在（2026-06-23 铁律明确禁止）

---

## 6. 验收标准（硬约束全零可行解）

| 维度 | 目标 | 校验方式 |
|------|------|---------|
| C21 位置唯一 | 0 | ConstraintChecker `position_state_violations` |
| C23 同时刻互斥 | 0 | ConstraintChecker `grouped_simultaneous_ops_violations` |
| C24 垂直覆盖 | 0 | ConstraintChecker（延迟模型密集时间扫描） |
| 未分配 | 0 | ConstraintChecker `missing_first_position` |
| 时间/位置/距离公式 | 100% | `formula_check.txt` 全部通过 |
| 初始箱位与dat符合 | 0 | ConstraintChecker `incorrect_initial_position` |
| 第二箱位规则 | 0 | ConstraintChecker `second_position_violations` |
| **C29 均衡** | **报告不强制** | 记录 F=Fmax-Fmin |
| **C2 比例** | **报告不强制** | 记录进口/出口比例 |

**最终判定**：C21=0 AND C23=0 AND C24=0 AND 未分配=0 AND 公式=100% AND 初始箱位不符=0，方为硬约束可行解。

---

## 7. 与 alns1118 的关键差异总结

| 维度 | alns1118 (能可行) | alns0610new (卡C23=1) | 修改后 |
|------|------------------|---------------------|--------|
| C23修复 | 暴力搬迁 + 全局重算 = brutal but effective | oracle逐步贪心 = stuck at deadlock | aggressive break + 子修复 |
| 时间管理 | 全局 `_recalculate_all_times` 每轮 | 逐箱 recompute only | 混合：逐箱 + 定期全局 |
| 可行性循环 | `_enforce_feasibility` 5轮暴力修正 | `unified_constraint_repair` 400轮贪心 | Phase C 集成循环 |
| 移动准则 | 无逐步门控，先破后立 | `_better()` oracle 每步审查 | 正常模式 oracle + 突破模式 aggressive |

---

*本计划基于对 alns0610new/results/seed_sweep_N30 (10 seeds)、alns0610new/results/20260722_165342、alns1118/results/20260629_185103、unified_repair.py、main.py、constraints.py 的完整分析。所有建议修改仅基于已定义的27个约束和Gurobi MILP公式，不添加任何新规则。*
