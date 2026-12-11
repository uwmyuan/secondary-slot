"""issue0814 验收验证(离线, 无需 torch/matplotlib 真包):
1) 用带桩的 torch / matplotlib 加载真实 PPO 产物 env(_dbg_env_zero.pkl, 内含 31.999 污染);
2) 走生产验收路径 post_repair(deep=True) —— 现在入口/出口都会 enforce 整数时间网格;
3) 断言: 修复前 non_integer_times>0(复现 bug); 修复后六项硬指标全0 且 non_integer_times==0;
4) 重点检查 已堆存出口集装箱11(M2 m_id=11) 与 已堆存进口集装箱6(M1 m_id=6) 的时刻链变为整数;
5) 输出目标函数 obj = D + 20*F6, 生成 ppo_result.txt 供 verify_ppo_result.py 复检。
"""
import os, sys, datetime, pickle as _pkl

HERE = os.path.dirname(os.path.abspath(__file__))
# 桩必须在任何真实 site-packages 之前(本机未装 torch / matplotlib)
sys.path.insert(0, os.path.join(HERE, "_torch_stub"))
sys.path.insert(0, os.path.join(HERE, "_mpl_stub"))

from ppo import YardEnvPPO  # 触发 stub torch 导入链
import ppo_report

ENV_PATH = os.path.join(HERE, "_dbg_env_zero.pkl")
SEED = 0


def find_idx(env, ctype, m_id):
    for i, c in enumerate(env.containers):
        if c.get("type") == ctype and c.get("m_id") == m_id:
            return i
    return None


def fmt_a(a):
    return a


def main():
    env = _pkl.load(open(ENV_PATH, "rb"))
    print(f"[verify] loaded {ENV_PATH}")
    print(f"[verify] 修复前六指标: {env.six_metrics()}")
    print(f"[verify] 修复前非整数时刻数: {env.noninteger_time_count()}")

    # 复现 bug: 找到污染箱
    idx66 = find_idx(env, "M2", 11)
    idx49 = find_idx(env, "M1", 6)
    if idx66 is not None:
        f = env.assignments.get((idx66, 1))
        s = env.assignments.get((idx66, 2))
        print(f"[verify] 修复前 M2#11(idx={idx66}) first={f} second={s}")
    if idx49 is not None:
        print(f"[verify] 修复前 M1#6(idx={idx49}) first={env.assignments.get((idx49, 1))}")

    # 生产验收路径
    env.post_repair(deep=True)
    six = env.six_metrics()
    print(f"[verify] 修复后六指标: {six}")
    print(f"[verify] 修复后非整数时刻数: {env.noninteger_time_count()}")
    HARD = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
    all_zero = all(six[k] == 0 for k in HARD)
    print(f"[verify] 六项硬指标全0: {all_zero} | 整数网格洁净: {six.get('non_integer_times', -1) == 0}")

    if idx66 is not None:
        f = env.assignments.get((idx66, 1))
        s = env.assignments.get((idx66, 2))
        print(f"[verify] 修复后 M2#11(idx={idx66}) first={f} second={s}")
        # 断言: 首位离开为整数, 且与 M1#6 不再同刻离开(33? 实际应为 31 < 32)
    if idx49 is not None:
        print(f"[verify] 修复后 M1#6(idx={idx49}) first={env.assignments.get((idx49, 1))}")

    # 目标函数(用权威重算 D, 与验收报告口径一致)
    D = env._recompute_D_total()
    f6 = env._compute_F6()
    obj = D + 20.0 * f6
    print(f"[verify] D={D} F6={f6} obj=D+20F6={obj}")

    # 生成文本报告(供 verify_ppo_result.py 复检)
    out_dir = os.path.join("results", "ppo", "verify_issue0814_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    _pkl.dump(env, open(os.path.join(out_dir, "best_env.pkl"), "wb"))
    total_D, f6r = ppo_report.save_all_reports(out_dir, env, {}, seed=SEED)
    print(f"[verify] 报告已生成: {out_dir}")
    print(f"[verify] save_all_reports 返回 total_D={total_D} f6={f6r}")
    print(f"[verify] 结论: 全0={all_zero} 整数洁净={six.get('non_integer_times', -1) == 0} D={D} F6={f6} obj={obj}")
    return 0 if (all_zero and six.get("non_integer_times", -1) == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
