# EQFINAL loader 修复核验

- 核验时间：20261209T053625Z
- 修复前文件归档：`archives\eqfinal_code_originals_20261209T053605Z`
- 地面真相：dat 中 `w1_liein_*` / `z1_liein_*` 第 6 字段 `val > 0` 的占用记录。

| 实例 | M1 初始位置错配（修复前/后） | 六项硬指标（修复后） | D | F |
| --- | --- | --- | --- | --- |
| TEST-L01 | 1 / 0 | C21=1,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 4422.0 | 4 |
| TEST-L02 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 4386.0 | 2 |
| TEST-L03 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 4374.0 | 2 |
| TEST-M01 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 2592.0 | 1 |
| TEST-M02 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 2520.0 | 0 |
| TEST-M03 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 2568.0 | 0 |
| TEST-M04 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 2748.0 | 0 |
| TEST-S01 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 1524.0 | 2 |
| TEST-S02 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 1476.0 | 2 |
| TEST-S03 | 1 / 0 | C21=0,C23=0,C24=0,unassigned=0,formula_fail=0,init_mismatch=0 | 1458.0 | 1 |

说明：六项硬指标为单种子（seed=1）加一次 max_pass=57 局部搜索的结果，仅用于确认加载口径修复方向正确，不替代 EQFINAL 全量等时运行。
