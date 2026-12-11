# -*- coding: utf-8 -*-
"""诊断当前 _ls 结果中剩余的 4 个 C21 冲突, 对每个冲突箱寻找"同yard空位"候选,
判断单箱迁移是否可行(局部搜索卡住的根因)."""
import sys, types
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

def main():
    entries = L.parse_result("results/ppo/20260727_215917_ls/ppo_result.txt")
    env = L.build_env("../example_bigger2.dat", entries)
    L.rebuild(env)
    six = env.six_metrics()
    print("six =", six)

    # 列出所有 C21 冲突
    eps = 1e-6
    conflicts = []
    for key, cal in env.occupancy.items():
        cs = sorted(cal, key=lambda x: x[0])
        for i in range(1, len(cs)):
            a1, l1 = cs[i-1]; a2, l2 = cs[i]
            if not (l1 < a2 - eps or l2 < a1 - eps):
                conflicts.append((key, cs[i-1], cs[i]))
    print(f"\n=== {len(conflicts)} 个 C21 冲突 ===")
    for key, (a1,l1), (a2,l2) in conflicts:
        print(f"slot {key}: [{a1},{l1}] 与 [{a2},{l2}] 冲突")

    # 对每个冲突箱, 找同yard空位
    print("\n=== 单箱迁移候选分析 ===")
    for key, (a1,l1), (a2,l2) in conflicts:
        yard = key[0]
        for (ar, le) in ((a1,l1), (a2,l2)):
            # 找到拥有该区间的 (idx, phase)
            owner = None
            for (idx, ph), (p, ta, tl) in env.assignments.items():
                if tuple(p)==tuple(key) and abs(ta-ar)<1e-6 and abs(tl-le)<1e-6:
                    owner = (idx, ph); break
            if owner is None:
                continue
            idx, ph = owner
            c = env.containers[idx]; t = c.get("type")
            req_yard = "P" if t in ("N1","M1") else "R"
            if req_yard != yard:
                print(f"  slot {key} [{ar},{le}] 属于 {t}[{idx}] 需要yard={req_yard}≠冲突yard={yard} (异常)")
                continue
            # 搜索所有同yard slot, 该箱窗口 [ar,le] 不与其他占用重叠
            free = []
            for p in env._all_positions():
                if p[0] != yard:
                    continue
                ok = True
                for (pa, la, lz) in env.occupancy.get(p, []):
                    if not (lz < ar - eps or la > le + eps):
                        ok = False; break
                if ok:
                    free.append(p)
            print(f"  {t}[{idx}] 窗口[{ar},{le}] 同yard({yard})空位数={len(free)}")
            if free:
                print(f"    样例: {free[:5]}")
            else:
                print(f"    >> 无同yard空位! 需要跨箱协调(交换/二次位调整)")

if __name__ == "__main__":
    main()
