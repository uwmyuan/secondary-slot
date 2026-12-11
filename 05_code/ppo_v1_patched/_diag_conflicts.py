import sys, types, io, re
torch = types.ModuleType("torch")
class _M: pass
torch.nn = types.ModuleType("torch.nn"); torch.nn.Module = _M
torch.nn.functional = types.ModuleType("torch.nn.functional")
torch.distributions = types.ModuleType("torch.distributions"); torch.distributions.Categorical = object
torch.optim = types.ModuleType("torch.optim")
sys.modules.update({"torch": torch, "torch.nn": torch.nn,
                   "torch.nn.functional": torch.nn.functional,
                   "torch.distributions": torch.distributions, "torch.optim": torch.optim})
import _local_search as L

entries = L.parse_result("results/ppo/20260727_215917_ls/ppo_result.txt")
env = L.build_env("../example_bigger2.dat", entries)
L.rebuild(env)
six = env.six_metrics()
print("six =", six)

# 详细列出 C21 冲突
print("\n=== C21 同箱位冲突 ===")
for key, cal in env.occupancy.items():
    cs = sorted(cal, key=lambda x: x[0])
    for i in range(1, len(cs)):
        a1, l1 = cs[i-1]; a2, l2 = cs[i]
        eps = 1e-6
        if not (l1 < a2 - eps or l2 < a1 - eps):
            # 找出涉及哪些箱
            print(f"slot {key}: [{a1},{l1}] 与 [{a2},{l2}] 冲突")

print("\n=== C23 同栈时序违反 ===")
from collections import defaultdict
by_cell = defaultdict(dict)
for (yard, i, j, k), cal in env.occupancy.items():
    by_cell[(yard, i, j)].setdefault(k, []).extend(cal)
for cell, layers in by_cell.items():
    for k in sorted(layers):
        if k == 1: continue
        lower = layers.get(k-1, [])
        for ua, ul in layers[k]:
            if not any(la <= ua + 1e-6 and ll > ul + 1e-6 for la, ll in lower):
                print(f"cell {cell} tier{k} upper [{ua},{ul}] 时序冲突 (lower={lower})")
