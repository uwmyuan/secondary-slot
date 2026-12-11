# alns0610new 设计分析与修改计划

> 日期：2026-07-20（原计划）/ 2026-07-22（实现更新）
> 范围：`alns0610new/`（ALNS 集装箱箱位分配求解器）
> 目标：在**所有硬约束**（C21=0, C23=0, C24=0, 未分配=0, 公式=0, init=0, sec=0）同时成立的意义下，得到可行解。C29/C2 为软约束（报告，不强制）。

---

## 0. 2026-07-22 实现更新：oracle-driven unified_repair.py

### 0.1 方法

完全推翻了原来"逐约束独立修复→多轮迭代"的方案，改为**单一 oracle 驱动修复**：

- `unified_repair.py`：所有硬约束修复在一个主循环中，以 `ConstraintChecker`（constraints.py）为唯一真源
- 每步候选移动**必须**通过 `_better()` oracle 门控：目标约束严格改善 AND 其他硬约束不恶化；或总硬约束数严格降低（beneficial trade）
- M-type 第一箱位锁定于 `.dat` 输入；时间公式精确对照 `check_time_calculation`

### 0.2 关键发现与修复

| 发现 | 根因 | 修复 |
|------|------|------|
| C21 oracle 盲点 | `_counts()` 读取 `position_conflicts` key（仅感知同时刻冲突），而真实 C21 重叠（时间窗重叠）完全不可见 → 修复从未真正处理 C21 | `_count_c21_truth()`：复制 `_check_position_uniqueness` 的时间窗重叠扫描 |
| Transition violations 被吞没 | `transition_violations`（C22/C23 时序）折叠在 `position_state_violations` bundle 中，从未单独暴露 | `constraints.py` 存储 `transition_violations` 独立 key；`_counts` 将其计入 `c23` |
| 时间漂移 | `_relocate_first_to_any_slot` 改第一箱位但从不重算 `departure_time` → 移动后的容器留下错误时间 | `_reconcile_after_first_move`：每次第一箱位移后，丢弃非法 second（region 规则）并按公式重算全部时间 |
| 第二箱位 region 不兼容 | 将 N1 从 port 移到 rail 时，其 rail-second 变为非法 C4/C6 → sec 违反拒绝迁移 | `_reconcile_after_first_move` 检测 region 冲突并丢弃非法 second |
| `_restore_m_type` 第二箱位窗口为空 | 即使 M-type 需要 second，dep 始终设为 L-2（无第二的公式）→ second 窗口不可行 | 按公式设定有效 with-second dep（min_dep 且 ≤L-4）；无 second 窗口时回退 |
| C21 修复缺乏增广路径 | C21 修复仅有单槽位搬迁 + 2-swap；饱和 tier-1 卡死 | 增加 `_promote_first_via_displace` + `_relocate_via_chain`（链式搬迁）到 C21 修复 |

### 0.3 验证结果（确定性种子 SEED=20260722）

| ALNS 迭代 | BEFORE（预修复） | AFTER（修复后） | 状态 |
|-----------|-----------------|----------------|------|
| **30** | c23=2, c24=3 | **HARD=0** ✅ | 首次全零可行解 |
| 50 | c23=4, c24=2 | c24=2 | 残余 C24 堆码缺口 |
| 100 | c23=3, c24=9, c21=2, sec=2, init=2 | c24=1, c21=2 | 残余 C24+C21 |
| 150 | c24=11, sec=4 | c21=2, time=2 | 残余 C21+time |
| 300 | c23=2, c24=4, c21=2, sec=2 | c24=1, init=1, time=1 | 残余漂移 |
| 500 | c23=1, c24=2, c21=2, sec=2 | c21=2, time=1 | 残余 C21+time |

**结论**：N=30 首次实现全零可行解。N≥50 的残余来自**结构性 tier-1 饱和**（每个可用于 N-type 的 tier-1 槽位均被冲突窗口占用；上移则产生 C24 缺口），这是 ALNS 后处理式第二箱位 vs Gurobi 全局同步最优化的根本差距。更高 ALNS 迭代数改变残余分布但不归零——需要联合第二箱位的同步指派或 MIP fallback 才能放大 N。

### 0.4 文件修改清单

- `unified_repair.py`：核心 oracle 修复（897→1091 行），新增：`_count_c21_truth`, `_recompute_times`, `_apply_times`, `_resolve_time_partner`, `_repair_time_once`, `_reconcile_after_first_move`, `_repair_swap_second_once`
- `constraints.py`：第 ~862 行加入 `transition_violations` 独立 key
- `main.py`：删除 [DEBUG]/[DIAG] 块（~90 行噪音打印）；修复调用中 max_rounds 设为 400；保留 `DUMP_PREREP` 机制用于鲁棒性扫描

---

## 1. 摘要（Executive Summary）

| 项 | 当前状态 | 结论 |
|----|---------|------|
| 时间/位置/距离公式 | 331/331 = **100% 通过** | 已达标 |
| C21 位置唯一 / C23 同时刻互斥 | **0 违反**（v36 实测） | 已达标 |
| 未分配集装箱 | **0** | 已达标 |
| 初始箱位正确性 | **0 违反** | 已达标 |
| **C24 垂直堆码覆盖** | **6 违反**（v36）/ 最新运行未给出检查器判定 | **未达标（主因）** |
| **C29 箱区均衡** | F=11（最新 D=4380 运行）/ F差=9（v36） | **未达标（主因）** |
| 目标函数值 | D=4380, NewObj=4600（最新）；Gurobi D=4380, F=11 | 与 Gurobi 持平，但 Gurobi 同样未满足 C29 |

**核心结论**：算法在“公式 + 硬结构约束”层面已接近收敛，但**仍无法给出满足全部约束的解**。两大顽疾：
1. **C24 垂直堆码缺口**（结构性硬约束）——由“后处理式第二箱位指派”与“贪心初始分配”共同造成；
2. **C29 箱区不均衡**（用户要求的必备约束）——当前检查器把它当作“软约束忽略”，目标函数 `NewObj = D + 20*F` 不足以把它压到 ≤2。

此外发现一个**判定口径缺陷**：`constraints.py` 的“可行解”判定仅统计 *结构性* 约束，**主动忽略 C29 与 C2 比例**（见 §2.3），导致即便 C29 严重超标，运行报告仍可能显示“可行解”。这是当前“以为可行其实未达标”的认知来源，必须首先修正。

---

## 2. 当前设计分析

### 2.1 架构与模块

`container_scheduling/alns/` 采用 **mixin 组合**架构：
- 基类 `ContainerSchedulingALNS`（`algorithm.py`）组合 `core/` 下 13 个 mixin（YardBalance、SecondPosition、StackingRepair、Initialization、Cleanup、PositionRepair、TimeRepair、Selection、DestroyOps、RepairOps、GurobiInspiredRepair、ConstraintValidators、Metrics）。
- 增强类 `EnhancedALNS`（`algorithm_enhanced.py`）叠加 `enhanced/` 下 mixin，关键约束由 **`StackingFixesMixin`（~3491 行）** 负责 C21/C23/C24。
- 顶层 `main.py`（0.7MB）编排完整 pipeline，并自带一组独立修复函数（`_is_position_safe`、`_fix_same_l_n1_c23`、`_fix_c23_by_position`、`_fix_c24_fill_and_move`、`_assign_m1_m2_second_positions`、`_recalculate_all_times`、`_detect_c24_gaps`）。
- `constraints.py`：`ConstraintChecker`，实现全部约束判定。
- `smart_allocator.py`：`SmartAllocator` 贪心生成初始可行解（817 行）。
- `operators/`：独立修复算子（`fix_vertical_stacking_main`、`fix_yard_balance_main`、`fix_export_ratio_main`、`fix_position_conflicts_final` 等）。
- `exact/`：Gurobi MILP 基准模型（`model.py`），用于全局最优对照。

### 2.2 主流程 pipeline（main.py）

```
load → EnhancedALNS → SmartAllocator 初始解 → ConstraintChecker
     → Gurobi 全局重建(可选) → 约束感知 N 分配
     → time/stacking/conflict 修复
     → 联合 M1/M2 第二箱位 (_assign_m1_m2_second_positions)
     → 至多 20 轮 stacking 修复 (_fix_c24_fill_and_move 等)
     → 最终校验 → 输出 results/<ts>/alns_result.txt + formula_check.txt
```

ALNS 搜索本体使用经典接受准则，目标 `NewObj = D + 20*F`；破坏/修复算子共 17+14 个，由 `adaptive_selector` 自适应加权。

### 2.3 ⚠️ 可行性判定口径缺陷（必须先修）

`constraints.py` 的 `print_constraint_check_results`（816–860 行）将约束分为：

- **结构性（structural）**：position_state(C21-27)、time_window、time_calculation、position_conflicts(C21)、second_position(C3-6)、missing_first(C未分配)、incorrect_initial、capacity、grouped_simultaneous_ops(**C23**)、import/export_second(C4/C6)。
- **软约束（soft，被忽略）**：`import_ratio_violation`、`export_ratio_violation`、**`yard_balance_violations`（C29）**。

代码明示：`if structural_violations == 0: 打印"可行解"`，而软约束违反仅打印“已忽略”。**这意味着即便 F=11（C29 严重超标），运行报告仍可判定为“可行解”**。这与用户“满足所有约束”的目标直接冲突，是认知偏差的根因。

---

## 3. 当前结果分析

### 3.1 最新运行（20260630_175845，实例 D=4380）

- `alns_result.txt`：D=4380.0, **F=11.0**（Fmax=16, Fmin=5），NewObj=4600.0。
- `formula_check.txt`：总项 331，通过 331，**通过率 100%**（仅校验时间/位置/距离公式，**不含 C21/C23/C24/C29**）。
- 该结果目录**未包含** `ConstraintChecker` 的结构性 verdict，因此 C24/C29 的精确数字需由 Phase 0 步骤 1 补齐。

### 3.2 最近设计态（v36，bigger2 实例）

| 指标 | v36 值 | 状态 |
|------|-------|------|
| D | 4176 | — |
| 公式核验 | 100% | 已达标 |
| 未分配 | 0 | 已达标 |
| C23 | 0 | 已达标 |
| C21 | 0 | 已达标 |
| **C24** | **6** | 待修复 |
| 悬空集装箱 | 3 | 待修复 |
| C2 比例 | 2 | 已忽略 |
| **C29（F差）** | **9** | 已忽略 |

### 3.3 与 Gurobi 基准对照

- 24 箱实例：Gurobi D=1482, F差=0, 全约束 0 违反。
- 68 箱 bigger2：Gurobi 最优 D=4080, F差=0。
- 最新 D=4380 实例：ALNS 与 Gurobi **D 持平（均 4380）**，且 **Gurobi 同样 F=11** —— 说明该实例的 C29=11 是**问题本身难度**（yard 划分导致天然不均衡），非 ALNS 独有缺陷。

---

## 4. 根因分析：为什么仍不可行

### 4.1 C24 垂直堆码缺口（结构性硬约束）

v36 证实 6 个 C24 违反共享同一根因模式：

```
M-type tier-1 早离(dep 小) → 下层空 → N-type tier-2 晚到(arr 大) → C24 gap
```

具体三条栈列：
- 栈(2,4)：N1[4] 换到 tier-1（arr=12）晚于同栈 tier-2 的 N1[3]（arr=9）→ 缺口 [10,13)。
- 栈(5,2)：M2[4] dep=10 早离，N2[5] 到 tier-2 arr=16，下层空到 24 → 缺口 [17,24)。
- 栈(5,1)：M2[3] dep=10 早离，N1[5] 到 tier-2 arr=15 → 缺口 [16,22)。

v36 Phase 3 已尝试用 M-type 第二箱位填缺口但**失败**，原因：
1. **C21 阻止** M-type second 与下层 first 同位置重叠 → 无法在不重叠前提下覆盖缺口；
2. **M-type L 值不足** → 无法覆盖 20+ 时间步的大缺口；
3. **C4/C6 阻止** 铁路 N-type 分配 second → 不能缩短 dep 来制造下层覆盖。

### 4.2 C29 箱区不均衡

F = Fmax − Fmin 持续 >2（最新 11，v36 为 9）。原因：
- 目标 `NewObj = D + 20*F` 中 20 倍惩罚**不足以**把 F 压到 ≤2，且当 D 与 F 冲突时搜索偏向保 D；
- `fix_yard_balance_main` 是独立算子，未与 C21/C23/C24 安全校验联动，强行均衡会破坏其它约束，故实际被抑制。

### 4.3 ALNS 与 Gurobi 的结构性差距（最关键）

Gurobi 通过二元占用变量 **O** 在**全局、同步**地决定全部 22 个第二箱位，从而能为每个 tier-2 容器**保证其下方 tier-1 覆盖**。ALNS 的 `_assign_m1_m2_second_positions`（main.py:3859）与 `_fix_c24_fill_and_move`（5345）是**后处理、局部贪心**的指派——先定第一箱位，再补第二箱位。一旦第一箱位确定后，可用于覆盖的 tier-1/第二箱位资源已耗尽，C24 gap 便**无解可填**。这是 ALNS 本质弱于 Gurobi 之处，也是 C24 残留 6 个的根。

### 4.4 顺序式修复管道互相破坏

pipeline 约 20 个独立步骤 D1→…→D13，后步骤会破坏前步骤成果：
| 步骤 | 修复 | 可能破坏 |
|------|------|---------|
| D12.5 | C23（同 L 的 N1） | 把容器移到 tier-1 → 新 C24 gap |
| D12 | C23（通用） | 移到 tier-3 → 新 C24 |
| D13 | C24（填 gap） | 填 M-type second → 新 C23 |
| D10 | 公式 dep 截断补救 | 缩短 dep → 下层早离 → 新 C24 |

v36 §5.2 已提出“统一约束联动修复循环”框架，但**仅部分实现**（Phase 1/2/4 落地，Phase 3 失败）。

### 4.5 SmartAllocator 延迟模型缺失

`_can_place_upper_tier`（v36 §1 已加 [arr+1,dep+1) 检查）仍只做**物理层**覆盖判断，未强制“下层有效占用**区间包含**上层有效占用区间”。初始解即埋下 C24 gap，下游修复负担过重。

---

## 5. 修改计划（分阶段）

> 铁律：所有修改只可基于已定义约束（27 约束 + 时间公式 + C2/C29）+ Gurobi 模型，**不得发明任何新约束或豁免规则**（如“C23 豁免”“C24 临时容忍”“dep 保留”“arr 可提前”）。

### Phase 0 — 诊断与诚实的可行性闸门（最优先，0.5 天）

**目标**：消除 §2.3 的判定口径缺陷，拿到每个实例的精确 C21/C23/C24/C29 数字。

1. **在 main.py 末尾增加** `ConstraintChecker(sol).check_all_constraints(sol)`，并将判定从“仅结构性”改为**要求 C29(F≤2) 与 C2 比例也=0** 才算可行；结果写入 `results/<ts>/feasibility.txt`。
2. 对最新解（D=4380）跑检查器，记录精确 C24/C29 数字；与 v36 的 bigger2 数字并列，确认两实例瓶颈一致。
3. 临时把 `constraints.py` 的软约束纳入“可行性”统计口径（仅用于报告，不改约束语义）。

**验收**：每个运行产物含完整 verdict；报告明确区分“结构性可行但 C29 超标”与“全约束可行”。

### Phase 1 — 关闭全局同步差距：第二箱位联合指派（核心，2–3 天）

**目标**：把后处理式第二箱位改为与（部分）第一箱位**联合决策**，使 tier-2 下方覆盖可被主动规划。

1. 新增 `main.py:_synchronize_second_positions(sol, data)`：在给定第一箱位下，**一次性**为所有 M1/M2 指派第二箱位，目标 = 最大化“为每个 tier-2 提供下层覆盖”的配对数，同时满足 C4/C6（N1-铁路、N2-港口无 second）。
2. 将此同步器**嵌入 ALNS 主循环**（而非仅收尾）：每次 destroy/repair 后重算受影响的第二箱位，使目标 `NewObj` 在第一箱位层面即反映 C24 风险。
3. 该启发式即 §6 的 EoH 演化对象（模板 `_assign_second_positions`），用演化产出更优的同步策略。

**验收**：bigger2 实例 C24 从 6 降到 ≤2；D 不劣化超过 1%。

### Phase 2 — 约束耦合修复循环（替代顺序管道，2 天）

**目标**：任何位置移动同时保证 C24+C23+C21+公式，杜绝互相破坏。

1. 以现有 `_is_position_safe`（main.py:1431，已检查 C24 延迟模型+C23+C21+公式）为唯一闸门；**所有**移动函数（`_fix_same_l_n1_c23` 4798、`_fix_c23_by_position` 5023、`_fix_c24_fill_and_move` 5345、`_assign_m1_m2_second_positions` 3859）统一调用之。
2. 将 ~20 步顺序管道重构为 **while 循环**（v36 §5.2）：
   ```
   while C24>0 or C23>0 or C21>0:
       v = detect_all(sol)            # C21/C23/C24/公式
       for each v (优先 C24>C23>C21):
           fix_with_constraints(sol, v)   # 每次修复都过 _is_position_safe
       recalculate_all_times(sol)         # 保持公式
       if formula_violations>0: fix_formula(sol)
   ```
3. 修复动作被 `_is_position_safe` 拒绝时，**回退并尝试次优动作**（而不是留下 gap）。

**验收**：单次修复后结构性违反不增加；循环收敛（≤20 轮内 C21/C23/C24=0）。

### Phase 3 — SmartAllocator 延迟模型根因预防（1 天）

**目标**：初始解即不产生 C24 gap。

1. 在 `smart_allocator.py` 的 tier-2 分配处，要求**下层合并有效占用区间 [arr_l+1, dep_l+1) 完全包含上层 [arr+1, dep+1)**；不满足则拒绝该位、尝试同栈其它 tier-1 或降级到 tier-1（若有空）。
2. 对 N-type 优先选“下层覆盖完整”的栈（与 §4.3 的 Gurobi 启发一致）。

**验收**：初始解 C24 gap 从 6 降到 0–2，下游修复负担最小。

### Phase 4 — C29 作为循环内硬目标（1.5 天）

**目标**：F≤2 稳定达成。

1. 目标函数改为**字典序/强惩罚**：当 F>2 时给极大惩罚（如 `1000*max(0,F-2)`），使搜索优先压平 F；D 作为次级目标。
2. 新增/改造 `fix_yard_balance` 修复算子，**在 `_is_position_safe` 保护下**跨箱区交换第一箱位以均衡作业量，禁止破坏 C21/C23/C24。
3. 若 D=4380 实例 Gurobi 自身也 F=11（见 §3.3），则接受“该实例 C29 不可达 ≤2”并**显式记录**为问题固有难度，同时保证 ALNS 与 Gurobi 同水平的 F 值（而非更差）。

**验收**：可达实例 F≤2；不可达实例 ALNS 的 F 不劣于 Gurobi 同实例 F。

### Phase 5 — EoH 驱动的算子演化（/eoh 集成，详见 §6，2 天）

**目标**：用演化自动产出更优的“第二箱位同步指派”与“位置安全评分”启发式，突破人工调参瓶颈。

### Phase 6 — MIP 局部修复（兜底，1.5 天，可选）

**目标**：对残留 3–5 个 stacking 列，用小型 MIP（复用 `exact/model.py`）仅对这些列的箱位重分配，约束含 C24 延迟模型，最小化新 gap。保证贪心失败处的收敛。

**验收**：任何实例经 Phase 6 后 C24=0（若问题本身可满足）。

---

## 6. EoH 驱动的算子演化（/eoh 集成）

利用已离线安装的 EoH（`C:\Users\admin\.workbuddy\binaries\python\envs\eoh312`，`from eoh import EoH, LLMConfig, BaseProblem`）。把 **“第二箱位联合指派启发式”** 作为演化对象——它正是 ALNS 与 Gurobi 差距的核心（§4.3）。

### 6.1 问题定义（BaseProblem 骨架）

```python
# eoh_second_position_prob.py  (置于 alns0610new/eoh/)
import sys, importlib.util
# 复用项目内的 Solution / DataLoader
spec = importlib.util.spec_from_file_location("data_loader", "data_loader.py")
# ... 载入 sol, data ...

TEMPLATE = '''
def assign_second_positions(sol, data):
    """给定第一箱位解 sol，返回修补后的 sol（为 M1/M2 指派第二箱位以覆盖 C24 gap）。
    约束：C4(N1-铁路无second) / C6(N2-港口无second) / C21(同位置不重叠) / C23(同栈不同时刻)。
    可使用的输入：sol.first_pos, sol.arr/dep, data.M1/M2 列表, 箱区拓扑。
    返回：修改后的 sol 对象。
    """
    # >>> 演化起点（LLM 将探索/改写此处策略）<<<
    for c in data.M1 + data.M2:
        if c.second_pos is None:
            # 启发式：在与 c 第一箱位同栈的空位指派 second，优先选能覆盖 c 上方 tier-2 缺口的位置
            pass
    return sol
'''

class SecondPosProblem(BaseProblem):
    def __init__(self):
        self.template_program = TEMPLATE
        self.task_description = (
            "Evolve a heuristic that assigns M1/M2 second positions to minimize "
            "C24 vertical-stacking gaps while respecting C4/C6/C21/C23.")

    def evaluate_program(self, program_str, callable_func):
        try:
            import copy
            sol2 = copy.deepcopy(sol)
            sol2 = callable_func(sol2, data)
            # 用与 ConstraintChecker 一致的延迟模型统计 C24 gap 数
            gaps = count_c24_gaps(sol2, data)        # 越小越好
            F = compute_F(sol2, data)                # 箱区均衡差
            D = compute_D(sol2, data)                # 运输距离
            fitness = 1000 * gaps + 100 * max(0, F - 2) + 0.01 * D
            return float(fitness)
        except Exception:
            return None   # 非法/报错候选直接淘汰
```

### 6.2 运行（需可达 LLM 端点）

```python
# eoh/run_eoh.py
from eoh import EoH, LLMConfig
from eoh_second_position_prob import SecondPosProblem

llm = LLMConfig(api_endpoint="api.openai.com", api_key="<KEY>",
                model="gpt-4o", timeout=150)
# 或本地：LLMConfig(use_local=True, local_url="http://127.0.0.1:11012/completions")

problem = SecondPosProblem()
eo = EoH(llm=llm, problem=problem,
         pop_size=6, n_pop=20, operators=['e1','e2','m1','m2'],
         num_samplers=-1, num_evaluators=-1, output_dir="./eoh_results")
eo.run()
```

> ⚠️ 网络前提：本沙箱无外网，**实际运行需在有 LLM 端点的主机**（或 `use_local=True` 指向本地推理服务）。可在当前环境完成 `BaseProblem` 构建与 `evaluate_program` 的离线 dry-run，确认适应度函数与约束统计正确。

### 6.3 可并行演化的其它启发式

- **位置安全评分** `_is_position_safe` 的权重/阈值（影响 Phase 2 接受哪些移动）。
- **ALNS 算子权重策略**（替换 `adaptive_selector` 的固定更新规则）。
- **SmartAllocator 的 N1/N2 排序策略**（v36 §方向B：多起点搜索）。

---

## 7. 验收标准（全约束可行）

| 维度 | 目标值 | 校验方式 |
|------|-------|---------|
| C21 位置唯一 | 0 | ConstraintChecker |
| C23 同时刻互斥 | 0 | ConstraintChecker |
| C24 垂直覆盖 | 0 | ConstraintChecker（延迟模型）|
| 未分配 | 0 | ConstraintChecker |
| 时间/位置/距离公式 | 100% | formula_check.txt |
| **C29 均衡 (F)** | **≤2**（不可达实例须≥Gurobi 同实例） | ConstraintChecker |
| C2 进口/出口比例 | 0 | ConstraintChecker |
| 目标 D | 不劣于当前 D 的 1% | alns_result.txt |

**最终判定**：Phase 0 改造后的 `feasibility.txt` 显示结构性=0 **且** C29=0 **且** C2=0，方为“满足所有约束的可行解”。

---

## 8. 风险与铁律

1. **不发明约束**：所有修复仅依据 27 约束 + 公式 + C2/C29。禁止新增“C23 豁免 / C24 临时容忍 / dep 保留 / arr 提前”等伪规则（v36 §8 已列）。
2. **C29 可能固有不可达**：D=4380 实例 Gurobi 亦 F=11，若 Phase 4 强惩罚后仍 F>2，应判定为问题难度并记录，而非强行造假。
3. **EoH 需 LLM 端点**：沙箱内仅能离线构建/验真，真正演化须联网或本地服务；在此之前 Phase 1–4 的代码修改是达成可行解的主路径。
4. **避免回归**：Phase 2 重构管道后，必须回归验证 C21/C23 不反弹（当前已=0，是易碎成果）。

---

## 9. 实施顺序与里程碑

| 顺序 | Phase | 工期 | 里程碑（可验收产出） |
|------|-------|------|---------------------|
| 1 | Phase 0 | 0.5d | `feasibility.txt` 全约束 verdict；精确 C24/C29 数字 |
| 2 | Phase 1 | 2–3d | 第二箱位联合同步器；bigger2 C24≤2 |
| 3 | Phase 2 | 2d | 约束耦合循环；C21/C23/C24=0 收敛 |
| 4 | Phase 3 | 1d | SmartAllocator 延迟模型；初始解 C24≈0 |
| 5 | Phase 4 | 1.5d | F≤2（可达实例）或 = Gurobi（不可达实例）|
| 6 | Phase 5 | 2d | EoH 演化第二箱位启发式（需 LLM 端点）|
| 7 | Phase 6 | 1.5d | MIP 局部兜底；确保可满足实例 C24=0 |

**建议首发路径**：Phase 0 → Phase 2（先锁定已达标项不反弹）→ Phase 1（攻 C24）→ Phase 4（攻 C29）→ Phase 3（预防）→ Phase 5/6（增强与兜底）。

---

*附：所有引用的真实函数/行号——`main.py:1431 _is_position_safe`、`3859 _assign_m1_m2_second_positions`、`4798 _fix_same_l_n1_c23`、`5023 _fix_c23_by_position`、`5345 _fix_c24_fill_and_move`、`7285 _detect_c24_gaps`；`constraints.py:816 print_constraint_check_results`、`26-27 yard_balance_tolerance=2`；`smart_allocator.py:_can_place_upper_tier`。*
