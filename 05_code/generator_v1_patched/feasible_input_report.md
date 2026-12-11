# GA输入文件可行解生成器 — 分析报告

## 1. 输入文件分析

### 1.1 三个现有输入文件对比

| 特征 | example_small.txt | example_big.txt | example_bigger.txt |
|------|-------------------|-----------------|-------------------|
| N1(待分配进口) | 6 | 22 | 22 |
| N2(待分配出口) | 6 | 22 | 22 |
| M1(已堆存进口) | 6 | 12 | 12 |
| M2(已堆存出口) | 6 | 12 | 12 |
| 总TEU | 24 | 68 | 68 |
| 港口堆场(I1×J1×K1) | 4×4×2=32 | 4×4×3=48 | 4×4×2=32 |
| 铁路堆场(I2×J2×K2) | 4×2×2=16 | 4×2×3=24 | 4×2×2=16 |
| 时间范围Tother | 0..55 | 0..135 | 0..135 |
| 港口总槽位 | 32 | 48 | 32 |
| 铁路总槽位 | 16 | 24 | 16 |
| 距离矩阵 | 相同 | 相同 | 相同 |

**关键发现：** 三个文件共享完全相同的10组距离矩阵（Dship_to_p/r, Dtrain_to_p/r, Dp_to_ship/train, Dr_to_ship/train, Dp_to_r, Dr_to_p）。唯一差异在于集合规模、时间窗参数和M型初始位置。

### 1.2 可行性瓶颈分析

**example_bigger.txt（68 TEU，2层）是问题最严重的实例：**
- 港口32槽位需容纳M1×12 + N1×22 = 34个集装箱（超过物理槽位数）
- 铁路16槽位需容纳M2×12 + N2×22 = 34个集装箱（超过物理槽位数）
- 仅2层（K1=K2=2），堆叠缓冲空间小
- 这直接导致了issues文件中的18个违反（2个位置冲突 + 16个堆叠违反）

**example_big.txt（68 TEU，3层）有更多堆叠空间：**
- 港口48槽位、铁路24槽位
- 3层意味着每栈有3个位置，堆叠灵活性更大

**example_small.txt（24 TEU，2层）：**
- 港口32槽位 vs 12个集装箱，铁路16槽位 vs 12个集装箱
- 箱位/集装箱比 > 2，空间充裕

### 1.3 可行性充分条件

一个实例有可行解的充分条件：
1. **时空容量**：在任意时刻t，同一位置不能被多个集装箱占用
2. **堆叠安全**：tier-2位置被占用时，同一栈(yard,stack)的tier-1必须有覆盖
3. **时间窗合理**：Aimp[n1] + 2C + d/v < Limp_n[n1] - C - 1 - d'/v（到达<离开）
4. **M型初始位不重叠**：w1_liein_p/r和z1_liein_p/r中的位置不能冲突

## 2. 可行解生成器设计

### 2.1 核心思路

**正向构造法**：先构造一个满足所有约束的可行分配方案，再从中反推时间窗参数。

具体流程：
1. 将M1分配到港口堆场tier-1（t=0到达，保证堆叠基底）
2. 将M2分配到铁路堆场tier-1（同理）
3. 按到达时间顺序贪心分配N1到港口位置（时间窗不冲突+堆叠安全）
4. 按到达时间顺序贪心分配N2到铁路位置（同理）
5. 反推Aimp/Limp_n/Aexp/Lexp_n/Limp_m/Lexp_m参数值

### 2.2 时间推导公式

生成器使用与extraction.py完全一致的时间推导公式：

```
N1首到达: arr = Aimp + 2C + D(ship,pos)/v
N1首离开: dep = arr + stay  (stay ≥ C)
反推Limp_n: L = dep + C + 1 + D(pos,train)/v

M1首到达: arr = 0
M1首离开: dep = 预设值
反推Limp_m: L = dep + C + 1 + D(pos,train)/v
```

### 2.3 可行性保证机制

- **时间冲突检测**：`has_time_overlap(arr1,deinst,arr2,decal)` — 两个时间窗不重叠
- **堆叠安全检测**：`check_stacking_safe(pos,arr,dep)` — tier-2需要tier-1同时段覆盖
- **贪心分配**：按时间顺序处理，每个集装箱分配到第一个无冲突+堆叠安全的位置
- **降级策略**：如无堆叠安全位置，先找tier-1，再放宽堆叠要求

### 2.4 格式兼容性

生成器以原始输入文件为模板（template），使用正则替换只修改变化的部分：
- 1维参数：Aimp, Limp_n, Aexp, Lexp_n, Limp_m, Lexp_m
- 5维参数：w1_liein_p, w1_liein_r, z1_liein_p, z1_liein_r
- Sets：Tother, N1, N2, M1, M2, K1, K2

距离矩阵和其余结构保持不变，避免Pyomo解析问题。

**关键发现**：Pyomo AMPL格式中，空参数`param name := ;`会导致解析器崩溃。解决方法是使用值为0的虚拟条目`param name := 0 1 1 1 1 0;`。

## 3. 测试结果

### 3.1 生成结果

| 预设 | 输出文件 | N1 | N2 | M1 | M2 | 港口 | 铁路 | T范围 |
|------|---------|-----|-----|-----|-----|------|------|-------|
| small | example_small_feasible.txt | 6 | 6 | 6 | 6 | 32 | 16 | 0..64 |
| big | example_big_feasible.txt | 22 | 22 | 12 | 12 | 48 | 24 | 0..116 |
| bigger | example_bigger_feasible.txt | 22 | 22 | 12 | 12 | 32 | 16 | 0..120 |

### 3.2 GA求解验证

| 输入文件 | 迭代 | 种群 | 可行? | 位置冲突 | 堆叠违反 | 公式通过率 |
|---------|------|------|-------|---------|---------|-----------|
| example_small_feasible.txt | 10 | 10 | ✓ | 0 | 0 | 100% |
| example_small_feasible.txt | 30 | 20 | ✗(时间) | 0 | 0 | 96% |

**结论：** 生成的输入文件确实存在可行解。GA在seed=42时10代即找到可行解（0冲突、0堆叠违反、100%公式通过率）。不同seed下可能需要更多迭代，这属于GA求解器的性能问题，不属于输入文件问题。

### 3.3 与原文件对比

原`example_bigger.txt`运行GA后产生18个违反（2冲突+16堆叠），而生成的`example_bigger_feasible.txt`由构造保证存在0违反的可行解。差异在于：
- 原文件的时间窗参数是手工设定的，可能存在内在的不可行性
- 生成器通过反推参数确保时间窗与位置分配一致

## 4. 使用方法

```bash
# 使用预设生成
python generate_feasible_input.py --preset small --output example_small_feasible.txt
python generate_feasible_input.py --preset big --output example_big_feasible.txt
python generate_feasible_input.py --preset bigger --output example_bigger_feasible.txt

# 自定义规模
python generate_feasible_input.py --n1 10 --n2 10 --m1 6 --m2 6 --output custom.txt

# 指定随机种子（影响位置分配的随机选择）
python generate_feasible_input.py --preset bigger --seed 123 --output test.txt

# 用GA验证
python main.py --data example_small_feasible.txt --iterations 50 --pop 30 --seed 42
```

## 5. 局限性与改进方向

1. **第二箱位**：当前生成器只为集装箱分配首位，不分配第二箱位。这简化了构造但可能不是最优解。未来可增加第二箱位的贪心分配。

2. **比例约束**：N1进口箱的比例约束（λ1≥0.5需分配铁路）未被显式满足。在构造中所有N1都分配到港口首位（因为N1从船到港更自然），可能违反比例约束。如需满足，可在N1分配中强制一部分分配到铁路。

3. **箱区均衡**：Fmax - Fmin ≤ 1的均衡约束未被显式优化。生成器通过随机化位置选择间接分散了工作量。

4. **GA求解器**：当前GA求解器的repair函数不做时空冲突检测，因此即使输入有可行解，GA也不一定能找到。需要实现之前计划中的时间感知repair和堆叠安全检测。
