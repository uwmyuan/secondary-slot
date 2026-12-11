import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppo import YardEnvPPO

env = pickle.load(open("_dbg_env_zero.pkl", "rb"))
print("C (min dwell) =", env.C)
cons = env.evaluate_constraints()
print("time_pass=%d time_total=%d" % (cons["time_pass"], cons["time_total"]))
print("state_pass=%d state_total=%d" % (cons["state_pass"], cons["state_total"]))
print("conflicts=%d" % cons["conflicts"])

# 列出所有 t_le < t_ar + C 的分配(11-18 时间约束违反)
print("\n=== 违反 t_le >= t_ar + C 的分配 ===")
bad = []
for (ci, ph, pos, t_ar, t_le) in env._assign_list:
    if ph == 1 and env.containers[ci].get("type") in ("M1", "M2"):
        continue  # 该路径在 evaluate 里直接 pass
    if not (t_le >= t_ar + env.C - 1e-9):
        bad.append((ci, ph, pos, t_ar, t_le, env.containers[ci].get("type")))
        print(f"  box idx={ci} ph={ph} pos={pos} t_ar={t_ar} t_le={t_le} dur={t_le-t_ar} type={env.containers[ci].get('type')}")
print("violating count =", len(bad))

# 也检查公式核验口径: 报告里 194/194 通过, 与 time 检查不同
six = env.six_metrics()
print("\nsix_metrics:", six)
