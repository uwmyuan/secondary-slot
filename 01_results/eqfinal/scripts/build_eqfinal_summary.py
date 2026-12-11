# -*- coding: utf-8 -*-
"""生成 EQFINAL 摘要报告，对照原 EQ 如实披露结果，不覆盖历史文件。"""
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as C

REPORTS = C.REPORTS
OUT = REPORTS / "p4_summary_eqfinal.md"


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def feasibility(rows):
    c = Counter()
    for r in rows:
        if r.get("verify_status") != "DONE":
            continue
        c[r["algo"]] += 1
        if str(r.get("feasible", "")).lower() == "true":
            c[r["algo"] + "_feasible"] += 1
    return c


def stats_rows(path):
    if not Path(path).is_file():
        return []
    return read_csv(path)


def main():
    if OUT.exists():
        raise SystemExit(f"REFUSED_EXISTING: {OUT}")

    cur = read_csv(REPORTS / "per_run_summary_eqfinal.csv")
    old = read_csv(REPORTS / "per_run_summary_eq.csv")
    c_cur, c_old = feasibility(cur), feasibility(old)
    s_cur = stats_rows(REPORTS / "stats_results_eqfinal.csv")
    s_old = stats_rows(REPORTS / "stats_results.csv")
    f_cur = stats_rows(REPORTS / "stats_feasibility_eqfinal.csv")
    f_old = stats_rows(REPORTS / "stats_feasibility.csv")

    lines = [
        "# EQFINAL 等时实验结果摘要（PPO 加载口径修复后）",
        "",
        "## 1. 修复性质",
        "",
        "EQFINAL 只修复数据加载器对 dat 第 6 字段 `val` 的忽略，使 M1/M2 初始位置与 ALNS "
        "侧口径一致。算法结构、目标函数、权重、实例、种子、60 秒预算与预注册统计方案均未改。"
        "原 EQ 证据全部保留，本节不撤回其负面结论。",
        "",
        "## 2. 完成情况与可行性",
        "",
        f"- EQFINAL 有效单元：{len([r for r in cur if r.get('verify_status') == 'DONE'])} / {len(cur)}",
        f"- EQ 有效单元：{len([r for r in old if r.get('verify_status') == 'DONE'])} / {len(old)}",
        "",
        "| 算法 | EQ 可行/总数 | EQFINAL 可行/总数 |",
        "| --- | --- | --- |",
    ]
    for algo in ("alns", "ga", "dqn", "ppo_ms"):
        lines.append(f"| {algo} | {c_old[algo + '_feasible']}/{c_old[algo]} "
                     f"| {c_cur[algo + '_feasible']}/{c_cur[algo]} |")

    lines += ["", "## 3. 距离配对检验", ""]
    if s_cur:
        lines += ["| 指标 | 基线 | 配对数 | 检验 | p_holm | 方向 |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for r in s_cur:
            lines.append(f"| {r['metric']} | {r['baseline']} | {r['n_pairs']} | {r['test']} "
                         f"| {r['p_holm']} | {r['direction']} |")
        n_testable = sum(1 for r in s_cur if r["test"] != "NOT_TESTABLE")
        if n_testable == 0:
            lines += ["", "六组距离检验仍全部为 `NOT_TESTABLE`。按预注册规则只有双方可行的配对"
                      "才进入距离检验，未使用不可行单元的距离值，也未放宽门禁。"]
    else:
        lines.append("统计结果尚未生成。")

    lines += ["", "## 4. 可行性检验", ""]
    if f_cur:
        lines += ["| 基线 | 双方可行 | 仅PPO可行 | 仅基线可行 | 均不可行 | p_holm |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for r in f_cur:
            lines.append(f"| {r['baseline']} | {r['both_feasible']} | {r['ppo_only']} "
                         f"| {r['baseline_only']} | {r['neither']} | {r['p_holm']} |")
    else:
        lines.append("可行性统计尚未生成。")

    lines += [
        "",
        "## 5. 可宣称与不可宣称",
        "",
        "EQFINAL 用于修正比较口径，不用于事后挑选有利结果。EQ 与 EQFINAL 的相对差异须按上表如实呈现。"
        "只有在距离检验实际显著且方向支持时，才可写「PPO 距离更优」；否则无论 PPO 可行性如何改善，"
        "均不得声称距离显著优势。加载口径修复不等于算法结构改变，论文中须同时披露两轮结果。",
        "",
        f"原 EQ 距离检验不可检验的组数："
        f"{sum(1 for r in s_old if r['test'] == 'NOT_TESTABLE')}/6。",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WROTE {OUT}")


if __name__ == "__main__":
    main()
