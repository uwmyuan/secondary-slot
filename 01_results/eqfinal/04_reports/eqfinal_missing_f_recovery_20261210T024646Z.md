# EQFINAL missing-F recovery (20261210T024646Z)

Source summary: `per_run_summary_eqfinal.csv` (SHA256 `915b6b27fda287f9a70b1a6d9281a5d7795789a90f87bda1c37d1f8bf9a3529a`).
Identity check `verify.json.F == report 极差(F_6)` passed on 898 rows with 0 mismatches.
No original run report, verify.json, or summary CSV was modified.

| run_id | algo | instance | seed | original F | recovered F | Fmax_6 | Fmin_6 | report SHA256 |
|---|---|---|---|---:|---:|---:|---:|---|
| `EQFINAL__dqn__TEST-S01__s016__20261209T054942Z__v1` | dqn | TEST-S01 | 16 |  | 2 | 6 | 4 | `740786a5114c258c…` |
| `EQFINAL__dqn__TEST-S01__s026__20261209T055345Z__v1` | dqn | TEST-S01 | 26 |  | 2 | 6 | 4 | `3c59377f451da2fb…` |

## Canonical objective

Manuscript tables use `J = D + 20 F`. The DQN baseline's own report prints an internal penalty `10(F−2)` instead; J is recomputed from the reported D and F so all methods share one scale. This is a derived metric and is labelled as such.

Derived summary: `per_run_summary_eqfinal_derived_20261210T024646Z.csv`.
