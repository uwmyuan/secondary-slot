# ALNS算子设计详细描述

## 算子架构概览

ALNS采用Mixin类继承架构，算子定义分散在多个Mixin模块中：

| 层级 | 基类 (`ContainerSchedulingALNS`) | 增强类 (`EnhancedALNS`) |
|------|---|---|
| Destroy算子 | `DestroyOpsMixin` | +`ViolationAwareDestroyMixin`, `DestroyOpsEnhancedMixin`, `ConstraintAwareOperatorsMixin` |
| Repair算子 | `RepairOpsMixin`, `GurobiInspiredRepairMixin` | +`RepairOpsEnhancedMixin`, `GurobiStyleMixin`, `ConstraintAwareOperatorsMixin`, `CSCAllocatorMixin` |
| 辅助系统 | `SelectionMixin`, `MetricsMixin` | +`TimeWindowGraphMixin`, `StackingSafeAllocMixin`, `ConflictResolutionMixin` |

### 算子列表

**基类Destroy算子（8个）**：`random_remove`, `worst_remove`, `related_remove`, `m1_second_aware`, `ratio_swap`, `coordinated_restart_destroy`, `n1_rail_quota`, `joint_second_reservation`

**增强Destroy算子（+9个）**：`violation_aware`, `gurobi_joint_destroy`, `ratio_balancing_destroy`, `topa`, `sfa`, `mdd`, `n_stacking_aware`, `n_conflict_aware`, `n_coverage_aware`

**基类Repair算子（10个）**：`greedy_insert`, `regret_insert`, `m1_second_aware`, `ratio_swap`, `early_departure_batch`, `n2_port_ratio`, `coordinated_restart_repair`, `gurobi_inspired`, `n1_rail_quota`, `joint_second_reservation`

**增强Repair算子（+4个）**：`gurobi_joint_repair`, `ratio_balancing_repair`, `ucfr`, `ipgr`, `n_constraint_aware`

---

## 一、Destroy算子（破坏算子）

### 1. random_remove

**目标**：随机移除一定比例的容器，产生解的多样性。

**算法**：
1. 收集所有可移除容器（排除`locked_first`的M1/M2）
2. 计算移除数量 `n = max(1, int(len(containers) * percentage))`
3. `random.sample()` 随机选取n个容器
4. 删除其 `first_position`、`second_position`、`arrival_time`、`departure_time`、`second_arrival_time`、`second_departure_time`

**参数**：`percentage`（浮点数，如0.15表示移除15%）

---

### 2. worst_remove

**目标**：移除目标函数贡献最大的容器。当前为简化实现。

**算法**：
1. 收集可移除容器
2. 取前 `num_to_remove` 个（按列表顺序，未做真正的worst评分）
3. 删除位置和时间数据

**参数**：`percentage`

**注**：当前实现是占位符，未按真实worst-score排序。

---

### 3. related_remove

**目标**：移除空间或时间上相关的容器。当前为简化实现。

**算法**：同 `worst_remove` 的简化逻辑。

**参数**：`percentage`

**注**：当前实现是占位符，未按relatedness排序。

---

### 4. m1_second_aware

**目标**：优先移除占用了M1所需铁路第二箱位的N1容器，为M1腾出空间。

**算法**：
1. 找到所有在港口区（yard≤4）且没有第二箱位的M1容器
2. 统计铁路区已占用位置数
3. 如果空闲铁路位 < 需要第二箱位的M1数，计算需移除的铁路N1数量
4. 移除铁路N1容器（最多 `need_free * 2` 个）

**参数**：`percentage`（默认0.15）

**设计思路**：M1在港口需要铁路第二箱位，但N1可能已占用这些位置。此算子解决M1第二箱位空间不足问题。

---

### 5. ratio_swap

**目标**：当N1铁路/港口比例 < 1.0时，移除港口侧N1以强制重新分配到铁路。

**算法**：
1. 统计N1在铁路 vs 港口的数量
2. 如果 ratio < 1.0，收集港口侧N1（排除locked）
3. 移除 `max(2, total * percentage)` 个港口N1

**参数**：`percentage`（默认0.1）

---

### 6. coordinated_restart_destroy

**目标**：Gurobi风格的全局重建破坏。清除所有N型箱位和M型第二箱位，仅保留M1/M2的first_position。

**算法**：
1. 收集所有N1/N2容器，删除 `first_position` + 所有时间
2. 收集所有M1/M2容器，仅删除 `second_position` + 第二箱位时间
3. 保留M1/M2的 `first_position`（locked）

**参数**：`percentage`（默认0.3，但实际全部清除N）

**配对**：与 `coordinated_restart_repair` 配对使用

---

### 7. n1_rail_quota

**目标**：REPRO算子。当N1铁路/港口比例不达标时，激进清除港口N1和M第二箱位，强制配额感知重建。

**算法**：
1. 如果 ratio >= 1.0，退化为 `ratio_swap_destroy`
2. 否则：
   - 移除所有港口N1的 `first_position`
   - 移除所有M1/M2的 `second_position`（恢复公式dep）
   - 移除约1/3的铁路N1（按dep降序排列，优先移除晚离港的）

**参数**：`percentage`（默认0.35）

**配对**：与 `n1_rail_quota` repair配对

---

### 8. joint_second_reservation

**目标**：清除所有N1/N2的first_position和所有第二箱位（包括M），为联合第二箱位预留重建做准备。

**算法**：
1. 移除所有N1/N2的 `first_position` + `second_position` + 时间
2. 移除所有M1/M2的 `second_position` + 第二箱位时间

**参数**：`percentage`（默认0.25）

**配对**：与 `joint_second_reservation` repair配对

---

### 9. topa（Time-Optimal Position Allocation）

**目标**：按时间公式偏离度评分，移除偏离最大的N型容器。

**算法**：
1. 对每个N1/N2容器，计算公式期望dep：`L - C - 1 - d/v`
2. 计算偏离度 = |actual_dep - expected_dep|
3. 按偏离度降序排列，移除前 `percentage` 的容器

**参数**：`percentage`（默认0.15）

**设计思路**：时间公式偏离大的容器可能是位置分配不当的，重新分配可能找到更好的位置。

---

### 10. sfa（Stack Fitness Awareness）

**目标**：按栈适应度评分，移除堆叠冲突最严重的容器。

**算法**：
1. 按 (yard, j) 分组容器
2. 对每个同时有tier-1和tier-2的栈，计算适应度 = `max(tier-1 dep) - min(tier-2 arr)`
3. 将栈适应度赋给每个容器
4. 按适应度升序排列（最低=最有问题），移除前 `percentage`

**参数**：`percentage`（默认0.12）

**设计思路**：适应度低的栈意味着上层容器到达早于下层容器离开，存在堆叠冲突风险。

---

### 11. mdd（Minimum Departure Disruption）

**目标**：优先移除dep最晚的N型容器，因为晚离港的容器时间窗更宽、更容易重新放置。

**算法**：
1. 收集N1/N2容器
2. 按dep降序排列
3. 移除前 `percentage`

**参数**：`percentage`（默认0.12）

---

### 12. violation_aware

**目标**：元算子。分析当前约束违反情况，调度到违反类型特定的移除策略。

**算法**：
1. 调用 `_analyze_violations(solution)`，运行6种违反检测器：
   - stacking（堆叠违反）
   - simultaneous（同时操作违反）
   - time_calculation（时间计算违反）
   - position_state（位置状态违反）
   - ratio（比例违反）
   - balance（均衡违反）
2. 识别主要违反类型
3. 调度到对应策略：
   - `_destroy_stacking_violators`：移除堆叠冲突栈的上层容器
   - `_destroy_simultaneous_violators`：移除同时操作栈中的一个容器
   - `_destroy_time_violators`：按时间违反类型移除（dep过短移上层N，dep过长/到达不匹配移违反容器本身）
   - `_destroy_position_conflicts`：移除位置重叠的容器
   - `_destroy_ratio_violators`：移除港口N1或非海岸N2
   - `_destroy_balance_violators`：移除最重载箱区的N容器
4. 无违反时退化为 `_random_destroy_fallback`

**参数**：`percentage`（默认0.2）

---

### 13. gurobi_joint_destroy

**目标**：移除所有N1/N2箱位和30%的M1/M2第二箱位，为Gurobi联合重建做准备。

**算法**：
1. 移除所有N1/N2的 `first_position` + `second_position` + 时间
2. 随机抽取30%的M1/M2 `second_position` 并移除

**参数**：`percentage`（N移除不受此参数影响）

---

### 14. ratio_balancing_destroy

**目标**：移除违反比例约束的N型容器。

**算法**：
1. 计算N1铁路/港口比例亏缺和N2海岸比例亏缺
2. 移除亏缺数量的违反容器（港口N1、非海岸N2）
3. 无比例违反时，从N1港口+非海岸N2中随机采样

**参数**：`percentage`

---

### 15. n_stacking_aware

**目标**：4级优先级的堆叠违反移除。

**算法**：
1. **Priority 1**：tier-2+容器，其tier-1完全为空
2. **Priority 2**：tier-2+容器，tier-1有时间间隙（上层到达早于下层）
3. **Priority 3**：同栈dep冲突（两个容器在C+1时间内同时离港）
4. **Priority 4**：一般堆叠违反
5. 也检查M型 `second_position` 的堆叠冲突
6. 合并去重后按优先级排序，移除前 `percentage`
7. 保护 `locked_first` 的M容器

**参数**：`percentage`

---

### 16. n_conflict_aware

**目标**：移除存在位置-时间冲突的N容器。

**算法**：
1. 构建N1/N2位置→容器映射
2. 检测同一位置上时间窗重叠的容器对
3. 从冲突容器中随机选取移除

**参数**：`percentage`

---

### 17. n_coverage_aware

**目标**：移除下层覆盖不足的容器（包括M第二箱位覆盖问题）。

**算法**：
1. 检查N型 `first_position` tier-2+的下层覆盖质量
2. 检查M型 `second_position` tier-2+的下层覆盖
3. 评分：tier-1为空 = -100，时间间隙 = -50
4. M第二箱位移除时恢复公式dep
5. 按覆盖评分升序排列（最差覆盖优先），移除前 `percentage`

**参数**：`percentage`

---

## 二、Repair算子（修复算子）

### 1. greedy_insert

**目标**：贪心插入，N1优先tier-1，支持两两交换和时间窗感知搜索。

**算法**：
1. 分离未分配容器：N1优先，N2次之（按dep降序），然后其他
2. N1目标铁路堆场[5-8]；N2根据港口比例动态选择目标区域
3. 时间窗感知位置搜索（`_available_time_window_positions()`），回退到物理空位搜索
4. 堆叠安全过滤：tier-2+仅在tier-1有容器覆盖时间窗时允许
5. N1限制为tier-1；N2在tier-2/3时检查下层dep覆盖
6. **两两交换**：如果N2找不到合适的tier-2/3位置，尝试与tier-1上的N容器交换（双方都受益）
7. 通过 `_select_optimal_first_position()` 选择最优位置，计算arr/dep时间
8. 需要时分配第二箱位（M1/N1港口→铁路，M2/N2铁路→港口）

---

### 2. regret_insert

**目标**：后悔值插入。可选位置少的容器后悔值高，优先插入。

**算法**：
1. 对每个未分配容器，统计目标堆场的可用位置数
2. 后悔值 = `max(0, 100 - num_available_positions)`，越高越优先
3. 按后悔值降序排列后贪心插入
4. N2有特殊的J1coast偏好逻辑
5. 使用 `_select_optimal_first_position()` 加箱区负载均衡
6. 分配第二箱位和修正时间

---

### 3. m1_second_aware（repair侧）

**目标**：先为M1分配铁路第二箱位，再插入其余容器，防止N1抢占M1所需位置。

**算法**：
1. 遍历港口M1容器，找最近的可用铁路第二箱位（含时间可行性检查）
2. 分配第二箱位 + 设置提前离港
3. 调用 `_greedy_insert()` 插入剩余容器
4. 调用 `_repair_time_calculation_violations()` 修正时间

---

### 4. ratio_swap（repair侧）

**目标**：比例修复在destroy侧完成，repair侧直接委托给 `_greedy_insert()`。

---

### 5. early_departure_batch

**目标**：强制M1/M2使用提前离港（dep=C+1=3）并批量分配第二箱位。同时为N1/N2分配第二箱位。

**算法**：
1. 清除所有M1/M2 `second_position`
2. 港口M1：找最近铁路第二箱位（可行性：sdep > sarr + C + 0.5，sdep < L），设dep=C+1
3. 铁路M2：找最近港口第二箱位，同上
4. 调用 `_repair_time_calculation_violations()`

---

### 6. n2_port_ratio

**目标**：修复N2港口J1coast比例。为铁路N2分配J1coast第二箱位。

**算法**：
1. 统计当前coast/port N2，如果coast ≥ 50%的port数，提前返回
2. 对每个无第二箱位的铁路N2，优先尝试J1coast（j=1,2）位置，然后非海岸港口位置
3. 时间可行性检查：sdep > sarr + C + 0.5 且 sdep < L

---

### 7. coordinated_restart_repair

**目标**：Gurobi风格全局重建修复。按正确顺序重建：M1提前+第二→M2提前+第二→N1首箱（铁路优先）→N2首箱（港口J1coast优先）→N1/N2第二。

**算法**：
1. 调用 `_early_departure_batch_assign()`
2. 调用 `_greedy_insert()` 插入剩余容器
3. 调用 `_n2_port_ratio_repair()`
4. 调用 `_repair_time_calculation_violations()`

**配对**：与 `coordinated_restart_destroy` 配对

---

### 8. gurobi_inspired

**目标**：Gurobi风格6步有序分配。

**算法**：
1. **Step 1**：M1提前离港 + 铁路第二箱位（避免同栈冲突）
2. **Step 2**：M2提前离港 + 港口第二箱位（避免同栈冲突）
3. **Step 3**：N1分配到铁路（确保铁路/港口 ≥ 1）
4. **Step 4**：N2分配到港口（确保≥50%在港口）
5. **Step 5**：N2铁路→港口第二箱位
6. **Step 6**：N1港口→铁路第二箱位
7. 如有变化，重新计算时间

---

### 9. n1_rail_quota（repair侧）

**目标**：REPRO修复。配额感知N1插入，确保铁路≥港口。

**算法**：
1. M1提前离港 + 铁路第二箱位（同 `early_departure_batch`）
2. M2提前离港 + 港口第二箱位
3. N1配额感知插入：每次插入前检查铁路/港口比例，如果铁路<港口，强制铁路；时间窗搜索+回退物理空位；N1优先tier-1
4. N2正常插入（港口优先）
5. 时间重算

**配对**：与 `n1_rail_quota` destroy配对

---

### 10. joint_second_reservation（repair侧）

**目标**：REPRO修复。预先为M容器预留第二箱位，再插入N，防止N抢占M所需位置。

**算法**：
1. 收集所有需要第二箱位的M（M1港口→铁路，M2铁路→港口）
2. 清除所有M第二箱位，预计算每个M的最优第二箱位（含时间可行性）
3. 分配M第二箱位 + 提前离港
4. N1/N2配额感知贪心插入，跳过已预留位置
5. 时间重算

**配对**：与 `joint_second_reservation` destroy配对

---

### 11. ratio_balancing_repair

**目标**：分配未分配N容器以修复比例违反。N1优先铁路，N2优先J1coast。

**算法**：
1. 计算N1铁路/港口亏缺和N2海岸亏缺
2. 将未分配N1优先分配到铁路堆场（至亏缺数）
3. 将未分配N2优先分配到J1coast（j=1,2）
4. 剩余容器分配到任意可用位置
5. 每次分配检查：时间可行性、同栈dep安全（两个容器dep间隔≥C）、tier-2/3需要tier-1时间覆盖

---

### 12. ucfr（Uncovered First-priority Coverage Repair）

**目标**：N1优先tier-1、覆盖感知tier-2/3的修复。

**算法**：
1. 排序未分配：N1优先，N2次之
2. 对每个容器，位置评分：tier-1 = +100，tier-2有下层覆盖 = +50，tier-2无下层覆盖 = -50
3. 选择最佳评分位置
4. 剩余未分配回退到 `_greedy_insert()`

---

### 13. ipgr（Initial Position Guided Repair）

**目标**：以初始位置为软约束，靠近原始放置的位置评分更高。

**算法**：
1. 对每个未分配容器，查找 `initial_positions` 中的原始位置
2. 位置评分：同栈同层 = +200，同栈不同层 = +50，同堆场不同列 = +20
3. 选择最佳评分位置
4. 剩余未分配回退到 `_greedy_insert()`

---

### 14. n_constraint_aware

**目标**：约束安全的位置选择，重新分配所有未分配N容器。

**算法**：
1. 对每个未分配N1/N2，调用 `_find_best_constraint_safe_position()`
2. 位置搜索：遍历目标堆场，通过时间窗图检查M占用、时间冲突、tier-2+的下层覆盖
3. 按距离（源+目标）评分，tier-1奖励（-10）
4. 每次分配后重新计算所有N时间

---

### 15. gurobi_joint_repair

**目标**：联合分配，M1/M2提前离港+第二箱位，N2港口第二箱位。改进版Gurobi启发式。

**算法**：
1. `_assign_m1_early_departure_second_v2`：计算可行dep（非硬编码C+1）、同栈冲突避免、tier-2悬挂防护（必要时移到tier-1）、时间窗占用检查
2. `_assign_m2_early_departure_second_v2`：同上改进
3. `_assign_n2_port_second_v3`：V4目标11个N2港口第二箱位、J1coast优先、计算first_dep范围、时间窗检查、tier-1偏好

---

## 三、自适应选择机制

### AdaptiveOperatorSelector

**数据结构**：`OperatorStats` — 跟踪每个算子的评分、使用次数、成功次数、违反减少次数、连续失败次数、上次使用迭代、每种违反类型的修复成功/总次数。

**选择方法**：`select_operators(current_violations, temperature_ratio)` 返回 (destroy, repair) 对。

1. 通过 `_get_dominant_violation()` 识别主要违反类型（加权优先级：position_state=100 > time=90 > stacking=80 > simultaneous=70 > ratio=60 > balance=50）
2. 计算每个算子权重：
   - 基础评分（带衰减）
   - 违反类型亲和度加成（历史上减少该违反类型的算子 +20 × affinity）
   - 新近度惩罚（20轮内使用过的算子被惩罚）
   - 连续失败惩罚
   - 探索加成（temperature > 0.5 时随机噪声）
3. 轮盘赌选择

**评分更新**：`update_scores(...)`:
- 新全局最优：+50
- 目标改善：+15
- 违反减少：+25
- 无改善：-2
- 更新违反类型亲和度：某违反类型减少时，destroy和repair算子都获得该类型的affinity +1
- 评分衰减（因子0.95，连续失败≥3时平方衰减）

**初始评分加成**：`violation_aware`=25, `ratio_balancing_destroy`=25, `gurobi_joint_repair`=25, `ratio_balancing_repair`=25, `n1_rail_quota`=35, `joint_second_reservation`=35, `n_stacking_aware`=30, `n_conflict_aware`=30, `n_coverage_aware`=30, `n_constraint_aware`=30

### 多阶段搜索

增强ALNS每50轮循环探索/开发/精炼阶段，调整destroy/repair权重。

---

## 四、位置选择启发式

### 首箱位选择：`_select_optimal_first_position()`

使用 `_first_balanced_score_util()` 评分，考虑：
- 类别偏好惩罚
- 箱区负载（8键）
- 铁路组均衡（6键聚合）
- 范围硬/软惩罚
- 层高
- 冲突密度
- 海岸比例惩罚

### 第二箱位选择：`_select_optimal_second_position()`

使用 `_second_composite_score_util()`，权重：
- 30% 运输距离
- 20% 箱区因子
- 10% 等待惩罚
- 20% 组惩罚
- 10% 范围惩罚
- 10% 冲突惩罚

含时间窗滑动搜索。

---

## 五、SA接受准则

- 标准模拟退火：新成本<当前则接受，否则以概率 exp(-δ/T) 接受
- 增强版增加堆叠违反铁律：如果堆叠违反增加且温度<100，始终拒绝

---

## 六、辅助系统

### TimeWindowGraphMixin

- `_build_time_window_graph(solution)`：构建位置→[(arr, dep+C+1, container, type)]的活跃时间窗追踪
- `_check_time_conflict(graph, pos, arr, dep)`：重叠检查
- `_check_lower_coverage(graph, lower_pos, arr, dep)`：下层是否覆盖上层整个时间窗
- `_get_tier1_gaps()`：找tier-1位置的空闲时间间隙
- `_is_pos_occupied_by_m()`：检查M容器是否占用某位置

### StackingSafeAllocMixin

- `_ensure_lower_coverage(solution)`：修复tier-2+缺乏下层覆盖的容器。三策略：(1)延长下层dep, (2)移动上层容器, (3)用未分配N填充下层

### ConflictResolutionMixin

- `_detect_and_resolve_conflicts(solution)`：三阶段冲突解决：(1)位置-时间冲突重定位, (2)堆叠冲突通过`_ensure_lower_coverage`, (3)同时操作解决（当前禁用）

### CSCAllocatorMixin

- `_allocate_constraint_satisfaction(solution)`：CSP风格全局N分配器，含域计算、迭代贪心分配+冲突修复（最多10轮）。也有 `_csp_backtracking_search()` 方法（含前向检查和有限回溯），但主路径使用迭代修复

### ConstraintAwareNAllocMixin

- `_allocate_n_constraint_aware(solution)`：V3两轮分配器。Pass 1：tier-2+带下层覆盖检查。Pass 2：剩余分配到tier-1

---

## 七、算子配对关系

| Destroy | 常用Repair配对 | 说明 |
|---------|--------------|------|
| `random_remove` | `greedy_insert` / `regret_insert` | 通用探索 |
| `worst_remove` | `greedy_insert` | 通用探索 |
| `related_remove` | `greedy_insert` | 通用探索 |
| `m1_second_aware` | `m1_second_aware` | M1第二箱位专项 |
| `ratio_swap` | `ratio_swap` | 比例修复专项 |
| `coordinated_restart_destroy` | `coordinated_restart_repair` | 全局重建配对 |
| `n1_rail_quota` | `n1_rail_quota` | REPRO配额配对 |
| `joint_second_reservation` | `joint_second_reservation` | REPRO联合预留配对 |
| `violation_aware` | 自适应选择 | 元算子，按违反类型自动选repair |
| `topa` / `sfa` / `mdd` | `greedy_insert` / `regret_insert` | 时间/堆叠专项 |
| `n_stacking_aware` | `n_constraint_aware` | 堆叠约束专项配对 |
| `n_conflict_aware` | `n_constraint_aware` | 冲突约束专项配对 |
| `n_coverage_aware` | `n_constraint_aware` | 覆盖约束专项配对 |
| `gurobi_joint_destroy` | `gurobi_joint_repair` | Gurobi联合重建配对 |
| `ratio_balancing_destroy` | `ratio_balancing_repair` | 比例均衡配对 |
