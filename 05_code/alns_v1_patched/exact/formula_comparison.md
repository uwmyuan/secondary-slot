# Gurobi model.py vs verify_formulas 公式对比验证

## 验证来源
- Gurobi 模型: `C:\Users\admin\WorkBuddy\container\alns1118\exact\model.py`
- 数据文件: `C:\Users\admin\WorkBuddy\container\alns1118\example_bigger.dat`
- 我们的验证: `main.py` verify_formulas

## M1 容器（已堆存进口）时间公式对比

### Gurobi 关键约束

| 约束 | 含义 | 公式 |
|------|------|------|
| Con70 | 第二到达 | `sarr = dep + C + D_p_to_r(port→rail_second)/v` |
| Con80 | 第二离开 | `sdep = L - (C+1) - D_r_to_train(rail_second)/v` |
| Con81 | 时间可行性 | `sdep >= sarr + C` |
| Con55/56 | 首离开上/下界 | Big-M: 有 second_position 时 t1m_imp_le 不受公式约束（仅 Con60/61: C+q ≤ dep ≤ L） |

### 验证结果

| M1容器 | D_p_to_r | D_r_to_train | Con70计算 | 实际sarr | Con80计算 | 实际sdep |
|--------|----------|-------------|-----------|----------|-----------|----------|
| M1[2] | 60.0 | 0.0 | 8+2+60/6=20.0 | 20.0 ✓ | 28-3-0=25.0 | 25.0 ✓ |
| M1[9] | 48.0 | 0.0 | 10+2+48/6=20.0 | 20.0 ✓ | 48-3-0=45.0 | 45.0 ✓ |
| M1[10]| 60.0 | 0.0 | 31+2+60/6=43.0 | 43.0 ✓ | 49-3-0=46.0 | 46.0 ✓ |

**结论：Gurobi M1 公式 100% 通过！且 Gurobi 不对首离开时间 dep 施加公式等式约束！**

### verify_formulas 对比

| 检查项 | verify_formulas 旧版 | Gurobi model.py | 正确？ |
|--------|---------------------|-----------------|--------|
| Item 1 (首离开) | `dep == L-C-1-D(first,train)/v` | 无此约束（Big-M豁免） | verify_formulas **多了一条不存在的约束** |
| Item 2 (二到达) | `sarr == dep + C + d_mid/v` | `sarr = dep + C + D_p_to_r/v` | verify_formulas 与 Gurobi **一致** |
| Item 3 (二离开) | `sdep == L-C-1-D(second,train)/v` | `sdep = L - (C+1) - D_r_to_train/v` | **一致**（D_r_to_train 全为0） |
| Item 4 (可行性) | `sdep >= sarr+C+1` | `sdep >= sarr + C` | verify_formulas 多+1 |

## 根本差异总结

### 1. 首离开时间约束（最关键）
- **Gurobi**: 有 second_position 的 M 型容器，通过 Con55/56 Big-M 豁免首离开公式约束
  - `dep` 可以在 `[C, L]` 范围内自由取值
  - `dep=3`（接近时刻0离开）是完全合法的
- **verify_formulas 旧版**: 错误地要求 `dep == L-C-1-D(first,dst)/v`
  - 这实际上要求容器"停留到最后一刻再离开"
  - 对有二箱位的容器，数学上不可能满足（因为要中转）

### 2. 时间可行性（Item 4）
- Gurobi: `sdep >= sarr + C`（只要求 C 个单位）
- verify_formulas: `sdep >= sarr + C + 1`（额外多要求1个单位）

### 3. 证明 verify_formulas 旧版 Item 1 不可能满足
由 Gurobi Con70 + Con80 + Con81 联立：
```
sarr = dep + C + D_p_to_r/v
sdep = L - (C+1) - D_r_to_train/v = L - 3 （因为 Dr_to_train=0）
sdep >= sarr + C
→ L - 3 >= dep + C + D_p_to_r/v + C
→ dep <= L - 3 - 2C - D_p_to_r/v
→ dep <= L - 7 - D_p_to_r/v  （对于 C=2）
```

而 verify_formulas 旧版要求：`dep == L - C - 1 - D(first,train)/v`

两者相差 `(C+2 + D_p_to_r/v - D(first,train)/v)`，不可调和。

**结论：verify_formulas 旧版 Item 1 是一个错误的公式检查，Gurobi 模型中根本不存在此约束。**