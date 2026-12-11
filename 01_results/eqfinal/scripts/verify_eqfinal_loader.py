# -*- coding: utf-8 -*-
"""EQFINAL loader 修复核验（只读，不覆盖任何历史证据）。

对 10 个测试实例：
1. 直接按 dat 第 6 字段 val>0 语义独立解析 M1/M2 初始位置（地面真相）；
2. 分别用归档的修复前 ppo_data.py 与当前修复后 ppo_data.py 解析，逐箱对比；
3. 用修复后的 DataLoader 跑一次 rollout + local_search，记录六项硬指标、D、F。

输出：06_reports/eqfinal_loader_verification.<UTC stamp>.json / .md
"""
import importlib.util
import json
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
EVIDENCE = CODE.parent
PPO_DIR = CODE / "ppo_v1_patched"
sys.path.insert(0, str(PPO_DIR))

from ppo_data import DataLoader as FixedLoader  # noqa: E402
from _objective_check import rollout, total_distance  # noqa: E402
from _local_search import local_search, SIX_KEYS  # noqa: E402

ARCHIVE_DIR = EVIDENCE / "archives" / "eqfinal_code_originals_20261209T053605Z"
INST_DIR = EVIDENCE / "02_instances" / "test"


def load_archived_loader():
    """按文件路径加载修复前的 ppo_data.py，避免改动 sys.modules 中的当前模块。"""
    path = ARCHIVE_DIR / "ppo_data.py"
    spec = importlib.util.spec_from_file_location("ppo_data_buggy", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.DataLoader


def extract_block(txt, key):
    i = txt.find(key)
    if i < 0:
        return ""
    j = txt.find(";", i)
    return txt[i + len(key):j]


def expected_map(txt, p_key, r_key):
    """按 val>0 语义独立构造初始位置映射，先验 p 段、后验 r 段覆盖。"""
    out = {}
    for key, yard in ((p_key, "P"), (r_key, "R")):
        for line in extract_block(txt, key).strip().splitlines():
            p = line.split()
            if len(p) < 6:
                continue
            if float(p[5]) <= 0:
                continue
            out[int(p[1])] = (yard, int(p[2]), int(p[3]), int(p[4]))
    return out


def container_positions(data, ctype):
    return {c["m_id"]: c.get("initial_pos")
            for c in data["containers"] if c["type"] == ctype}


def main():
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    BuggyLoader = load_archived_loader()
    insts = sorted(p.stem for p in INST_DIR.glob("TEST-*.dat"))
    results = []
    for inst in insts:
        path = INST_DIR / f"{inst}.dat"
        txt = path.read_text(encoding="utf-8")
        exp_m1 = expected_map(txt, "param w1_liein_p :=", "param w1_liein_r :=")
        exp_m2 = expected_map(txt, "param z1_liein_p :=", "param z1_liein_r :=")

        buggy = BuggyLoader().load_example6C(str(path))
        fixed = FixedLoader().load_example6C(str(path))
        buggy_m1 = container_positions(buggy, "M1")
        fixed_m1 = container_positions(fixed, "M1")
        buggy_m2 = container_positions(buggy, "M2")
        fixed_m2 = container_positions(fixed, "M2")

        diffs_buggy = {k: {"expected": exp_m1[k], "got": buggy_m1.get(k)}
                       for k in exp_m1 if exp_m1[k] != buggy_m1.get(k)}
        diffs_fixed = {k: {"expected": exp_m1[k], "got": fixed_m1.get(k)}
                       for k in exp_m1 if exp_m1[k] != fixed_m1.get(k)}
        diffs_buggy_m2 = {k: {"expected": exp_m2[k], "got": buggy_m2.get(k)}
                          for k in exp_m2 if exp_m2[k] != buggy_m2.get(k)}
        diffs_fixed_m2 = {k: {"expected": exp_m2[k], "got": fixed_m2.get(k)}
                          for k in exp_m2 if exp_m2[k] != fixed_m2.get(k)}

        t0 = time.monotonic()
        env = rollout(fixed, 1)
        env = local_search(env, max_pass=57, log=lambda *a, **kw: None)
        six = env.six_metrics()
        rec = {
            "instance": inst,
            "m1_expected": exp_m1,
            "m1_mismatch_before": diffs_buggy,
            "m1_mismatch_after": diffs_fixed,
            "m2_mismatch_before": diffs_buggy_m2,
            "m2_mismatch_after": diffs_fixed_m2,
            "six_metrics_after_fix": {k: int(six.get(k, 0)) for k in SIX_KEYS},
            "D_after_fix": round(total_distance(env), 3),
            "F_after_fix": int(env._compute_F6()),
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
        results.append(rec)
        print(f"{inst}: m1_diff_before={len(diffs_buggy)} after={len(diffs_fixed)} "
              f"six={rec['six_metrics_after_fix']} D={rec['D_after_fix']} "
              f"F={rec['F_after_fix']}", flush=True)

    payload = {
        "stamp": stamp,
        "scope": "EQFINAL loader fix verification; read-only against frozen EQ evidence",
        "archive": str(ARCHIVE_DIR.relative_to(EVIDENCE)),
        "results": results,
    }
    out_json = EVIDENCE / "06_reports" / f"eqfinal_loader_verification.{stamp}.json"
    out_md = EVIDENCE / "06_reports" / f"eqfinal_loader_verification.{stamp}.md"
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# EQFINAL loader 修复核验",
        "",
        f"- 核验时间：{stamp}",
        f"- 修复前文件归档：`{ARCHIVE_DIR.relative_to(EVIDENCE)}`",
        "- 地面真相：dat 中 `w1_liein_*` / `z1_liein_*` 第 6 字段 `val > 0` 的占用记录。",
        "",
        "| 实例 | M1 初始位置错配（修复前/后） | 六项硬指标（修复后） | D | F |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in results:
        six_str = ",".join(f"{k}={v}" for k, v in r["six_metrics_after_fix"].items())
        lines.append(f"| {r['instance']} | {len(r['m1_mismatch_before'])} / "
                     f"{len(r['m1_mismatch_after'])} | {six_str} | "
                     f"{r['D_after_fix']} | {r['F_after_fix']} |")
    lines += [
        "",
        "说明：六项硬指标为单种子（seed=1）加一次 max_pass=57 局部搜索的结果，"
        "仅用于确认加载口径修复方向正确，不替代 EQFINAL 全量等时运行。",
    ]
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WROTE {out_json.name} {out_md.name}", flush=True)


if __name__ == "__main__":
    main()
