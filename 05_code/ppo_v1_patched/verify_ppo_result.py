import re
import sys
import os

class DataLoader:
    def __init__(self, dat_file):
        self.dat_file = dat_file
        self.sets = {}
        self.params = {}
        self.load_data()

    def load_data(self):
        with open(self.dat_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # Parse Sets
        self.sets['N1'] = self._parse_set(content, 'N1')
        self.sets['N2'] = self._parse_set(content, 'N2')
        self.sets['M1'] = self._parse_set(content, 'M1')
        self.sets['M2'] = self._parse_set(content, 'M2')
        
        # Parse Params
        self.params['Aimp'] = self._parse_param_map(content, 'Aimp')
        self.params['Limp_n'] = self._parse_param_map(content, 'Limp_n')
        self.params['Aexp'] = self._parse_param_map(content, 'Aexp')
        self.params['Lexp_n'] = self._parse_param_map(content, 'Lexp_n')
        self.params['Limp_m'] = self._parse_param_map(content, 'Limp_m')
        self.params['Lexp_m'] = self._parse_param_map(content, 'Lexp_m')
        
        # Parse Initial Positions
        self.params['w1_liein_p'] = self._parse_pos_param(content, 'w1_liein_p')
        self.params['w1_liein_r'] = self._parse_pos_param(content, 'w1_liein_r')
        self.params['z1_liein_p'] = self._parse_pos_param(content, 'z1_liein_p')
        self.params['z1_liein_r'] = self._parse_pos_param(content, 'z1_liein_r')

        # Parse Distances
        self.params['Dship_to_p'] = self._parse_dist_2d(content, 'Dship_to_p')
        self.params['Dship_to_r'] = self._parse_dist_2d(content, 'Dship_to_r')
        self.params['Dtrain_to_p'] = self._parse_dist_2d(content, 'Dtrain_to_p')
        self.params['Dtrain_to_r'] = self._parse_dist_2d(content, 'Dtrain_to_r')
        
        self.params['Dp_to_ship'] = self._parse_dist_2d(content, 'Dp_to_ship')
        self.params['Dp_to_train'] = self._parse_dist_2d(content, 'Dp_to_train')
        self.params['Dr_to_ship'] = self._parse_dist_2d(content, 'Dr_to_ship')
        self.params['Dr_to_train'] = self._parse_dist_2d(content, 'Dr_to_train')
        
        self.params['Dp_to_r'] = self._parse_dist_4d(content, 'Dp_to_r')
        self.params['Dr_to_p'] = self._parse_dist_4d(content, 'Dr_to_p')

        self.C = 2
        self.v = 6

    def _parse_set(self, content, name):
        pattern = f"set {name} := (.*?);"
        match = re.search(pattern, content, re.DOTALL)
        if match:
            return [int(x) for x in match.group(1).split()]
        return []

    def _parse_param_map(self, content, name):
        pattern = f"param {name} :=\s*(.*?);"
        match = re.search(pattern, content, re.DOTALL)
        data = {}
        if match:
            lines = match.group(1).strip().split('\n')
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 2:
                    data[int(parts[0])] = float(parts[1])
        return data

    def _parse_pos_param(self, content, name):
        # Format: 0 id i j k 1
        pattern = f"param {name} :=\s*(.*?);"
        match = re.search(pattern, content, re.DOTALL)
        data = {}
        if match:
            lines = match.group(1).strip().split('\n')
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 6:
                    # key: id, value: (i, j, k)
                    data[int(parts[1])] = (int(parts[2]), int(parts[3]), int(parts[4]))
        return data

    def _parse_dist_2d(self, content, name):
        # Format: i j dist
        pattern = f"{name} :=\s*(.*?);"
        match = re.search(pattern, content, re.DOTALL)
        data = {}
        if match:
            lines = match.group(1).strip().split('\n')
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 3:
                    data[(int(parts[0]), int(parts[1]))] = float(parts[2])
        return data

    def _parse_dist_4d(self, content, name):
        # Format: i1 j1 i2 j2 dist
        pattern = f"{name} :=\s*(.*?);"
        match = re.search(pattern, content, re.DOTALL)
        data = {}
        if match:
            lines = match.group(1).strip().split('\n')
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 5:
                    data[(int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]))] = float(parts[4])
        return data

class ResultLoader:
    def __init__(self, result_file):
        self.result_file = result_file
        self.solutions = {} # key: type+id (e.g., 'N1_1'), value: dict
        self.load_result()

    def load_result(self):
        with open(self.result_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        current_container = None
        
        # Regex patterns
        # 待分配进口集装箱1：初始箱位 铁路堆场(1, 2, 1) | 到达时刻 16.0 | 离开时刻 44.0
        # 待分配进口集装箱5：初始箱位 港口堆场(2, 1, 1) | 到达时刻 19.0 | 离开时刻 23.0
        #            第二箱位 铁路堆场(4, 1, 2) | 到达时刻 34.0 | 离开时刻 39.0
        
        # Mapping Chinese types to codes
        type_map = {
            '待分配进口集装箱': 'N1',
            '待分配出口集装箱': 'N2',
            '已堆存进口集装箱': 'M1',
            '已堆存出口集装箱': 'M2'
        }

        for line in lines:
            line = line.strip()
            if not line: continue

            # Match container header
            # Flexible regex for spacing and coordinates
            pattern = r'(待分配进口集装箱|待分配出口集装箱|已堆存进口集装箱|已堆存出口集装箱)(\d+)：初始箱位 (港口堆场|铁路堆场)\((\d+),\s*(\d+),\s*(\d+)\)(?:\s*\|\s*到达时刻 ([\d\.]+)\s*\|\s*离开时刻 ([\d\.]+))?'
            match = re.match(pattern, line)
            if match:
                ctype_cn, cid, yard_type, i, j, k, t_arr, t_dep = match.groups()
                ctype = type_map[ctype_cn]
                key = f"{ctype}_{cid}"
                
                self.solutions[key] = {
                    'type': ctype,
                    'id': int(cid),
                    'pos1': {
                        'yard': 'P' if yard_type == '港口堆场' else 'R',
                        'loc': (int(i), int(j), int(k)),
                        't_arr': float(t_arr) if t_arr else 0.0,
                        't_dep': float(t_dep) if t_dep else 0.0
                    },
                    'pos2': None
                }
                current_container = key
                # 兼容 M 类同行格式: 第二箱位可能写在同一行末尾
                self._try_parse_pos2(line, key)
                continue

            # Match second position (独立行)
            if current_container:
                self._try_parse_pos2(line, current_container)

    def _try_parse_pos2(self, line, key):
        if self.solutions[key]['pos2'] is not None:
            return
        pattern_sec = r'第二箱位 (港口堆场|铁路堆场)\((\d+),\s*(\d+),\s*(\d+)\)\s*\|\s*到达时刻 ([\d\.]+)\s*\|\s*离开时刻 ([\d\.]+)'
        match_sec = re.search(pattern_sec, line)
        if match_sec:
            yard_type, i, j, k, t_arr, t_dep = match_sec.groups()
            self.solutions[key]['pos2'] = {
                'yard': 'P' if yard_type == '港口堆场' else 'R',
                'loc': (int(i), int(j), int(k)),
                't_arr': float(t_arr),
                't_dep': float(t_dep)
            }

class Verifier:
    def __init__(self, data, results):
        self.data = data
        self.results = results
        self.violations = []
        self.passed_checks = 0
        self.total_checks = 0
        # 六项硬指标 (用户验收口径)
        self.six = {"C21": 0, "C23": 0, "C24": 0,
                    "unassigned": 0, "formula_fail": 0, "init_mismatch": 0}

    def check(self):
        print("Starting Verification...")
        self.check_completeness()
        self.check_initial_positions()
        self.check_time_constraints()
        self.check_flow_constraints()
        self.check_stacking_constraints()
        self.check_balance_constraints()
        
        print(f"\nVerification Complete.")
        print(f"Total Checks: {self.total_checks}")
        print(f"Passed: {self.passed_checks}")
        print(f"Violations: {len(self.violations)}")
        
        # 六项硬指标汇总 (硬可行性仅由这六项判定, F6/λ 为软约束仅参考)
        print("\n===== 六项硬指标 =====")
        print(f"C21 同箱位时间冲突数: {self.six['C21']}")
        print(f"C23 同栈上下层时序违反数: {self.six['C23']}")
        print(f"C24 上层非空下层空违反数: {self.six['C24']}")
        print(f"箱未分配数: {self.six['unassigned']}")
        print(f"公式不通过数: {self.six['formula_fail']}")
        print(f"初始箱位与dat输入不符数: {self.six['init_mismatch']}")
        hard_ok = all(v == 0 for v in self.six.values())
        print(f"硬可行性: {'可行' if hard_ok else '不可行'}")
        
        if self.violations:
            print("\n=== Violations Found ===")
            for v in self.violations:
                print(f"[FAIL] {v}")
        else:
            print("\n[SUCCESS] All checks passed!")

    def log_check(self, passed, message, cat=None):
        self.total_checks += 1
        if passed:
            self.passed_checks += 1
        else:
            self.violations.append(message)
            if cat in self.six:
                self.six[cat] += 1

    def check_completeness(self):
        # Check if all containers are present
        for ctype in ['N1', 'N2', 'M1', 'M2']:
            for cid in self.data.sets[ctype]:
                key = f"{ctype}_{cid}"
                cat = 'unassigned' if ctype in ('N1', 'N2') else 'init_mismatch'
                self.log_check(key in self.results.solutions, f"Container {key} missing in solution", cat=cat)

    def check_initial_positions(self):
        # M 类首箱位必须与 dat 输入 (w1_liein_*/z1_liein_*) 一致
        for ctype, p_key, r_key in (("M1", "w1_liein_p", "w1_liein_r"),
                                    ("M2", "z1_liein_p", "z1_liein_r")):
            for cid in self.data.sets[ctype]:
                key = f"{ctype}_{cid}"
                sol = self.results.solutions.get(key)
                if sol is None:
                    continue  # 已在 completeness 中计入 init_mismatch
                exp_yard = exp_loc = None
                if cid in self.data.params.get(p_key, {}):
                    exp_yard = 'P'; exp_loc = self.data.params[p_key][cid]
                elif cid in self.data.params.get(r_key, {}):
                    exp_yard = 'R'; exp_loc = self.data.params[r_key][cid]
                if exp_loc is None:
                    self.log_check(False, f"{key}: no initial position in dat", cat='init_mismatch')
                    continue
                got = sol['pos1']
                ok = (got['yard'] == exp_yard and tuple(got['loc']) == tuple(exp_loc))
                self.log_check(ok, f"{key}: initial pos {got['yard']}{got['loc']} != dat {exp_yard}{exp_loc}", cat='init_mismatch')

    def check_flow_constraints(self):
        # (3)-(6) Second position rules
        for key, sol in self.results.solutions.items():
            ctype = sol['type']
            pos1 = sol['pos1']
            pos2 = sol['pos2']
            
            if ctype in ['N1', 'M1']: # Import
                if pos1['yard'] == 'R':
                    self.log_check(pos2 is None, f"{key}: Import container at Rail cannot have 2nd pos")
                elif pos1['yard'] == 'P':
                    if pos2:
                        self.log_check(pos2['yard'] == 'R', f"{key}: Import container at Port must have 2nd pos at Rail (if any)")
            
            elif ctype in ['N2', 'M2']: # Export
                if pos1['yard'] == 'P':
                    self.log_check(pos2 is None, f"{key}: Export container at Port cannot have 2nd pos")
                elif pos1['yard'] == 'R':
                    if pos2:
                        self.log_check(pos2['yard'] == 'P', f"{key}: Export container at Rail must have 2nd pos at Port (if any)")

    def check_time_constraints(self):
        # 简化模型(issue0810#3): 距离不再用于时间公式
        # 首位到达 = A+1 (N类), 0 (M类); 首位离开(无二次位) = L-2
        # 二次到达 = t1_dep + 1; 二次离开 = L-2; 最短停留 = 1

        for key, sol in self.results.solutions.items():
            ctype = sol['type']
            cid = sol['id']
            pos1 = sol['pos1']
            pos2 = sol['pos2']

            # issue0814#2/#3: 整数网格硬约束(整数 A/L + 简化时间模型恒出整数)。
            # 任何非整数时刻(如 31.999 / 32.998999999999995)都是污染, 计为 formula_fail,
            # 即便 ppo.py 的 enforce 漏过也能在此被发现。
            for _tag, _p in (("pos1", pos1), ("pos2", pos2)):
                if _p is None:
                    continue
                for _fld in ("t_arr", "t_dep"):
                    _v = _p[_fld]
                    if abs(_v - round(_v)) > 1e-6:
                        self.log_check(False, f"{key}: {_tag}.{_fld}={_v} 非整数(违反整数网格硬约束)", cat='formula_fail')

            # 1. Check Arrival at Pos1
            if ctype == 'N1':
                aimp = self.data.params['Aimp'][cid]
                expected_t1_arr = aimp + 1
                self.log_check(abs(pos1['t_arr'] - expected_t1_arr) < 1e-5, f"{key}: t1_arr mismatch. Expected {expected_t1_arr}, Got {pos1['t_arr']}", cat='formula_fail')
                self.log_check(pos1['t_arr'] > aimp, f"{key}: t1_arr {pos1['t_arr']} <= Aimp {aimp}")
            elif ctype == 'N2':
                aexp = self.data.params['Aexp'][cid]
                expected_t1_arr = aexp + 1
                self.log_check(abs(pos1['t_arr'] - expected_t1_arr) < 1e-5, f"{key}: t1_arr mismatch. Expected {expected_t1_arr}, Got {pos1['t_arr']}", cat='formula_fail')
                self.log_check(pos1['t_arr'] > aexp, f"{key}: t1_arr {pos1['t_arr']} <= Aexp {aexp}")
            elif ctype in ['M1', 'M2']:
                self.log_check(pos1['t_arr'] == 0, f"{key}: M type must arrive at 0", cat='formula_fail')

            # 2. Check Departure from Pos1
            limit_time = 0
            if ctype == 'N1': limit_time = self.data.params['Limp_n'][cid]
            elif ctype == 'N2': limit_time = self.data.params['Lexp_n'][cid]
            elif ctype == 'M1': limit_time = self.data.params['Limp_m'][cid]
            elif ctype == 'M2': limit_time = self.data.params['Lexp_m'][cid]

            # 简化模型: 无二次位时首位离开 = L - 2
            if pos2 is None:
                expected_t1_dep = limit_time - 2
                self.log_check(abs(pos1['t_dep'] - expected_t1_dep) < 1e-5, f"{key}: t1_dep mismatch (no pos2). Expected {expected_t1_dep}, Got {pos1['t_dep']}", cat='formula_fail')
            else:
                # 有二次位: t1_dep 为决策变量(窗口内), 不参与等式核验; 仅检查上界
                self.log_check(pos1['t_dep'] < limit_time, f"{key}: t1_dep {pos1['t_dep']} >= Limit {limit_time}")

            # 最短停留 = 1 (简化模型; M 类首位已在位, 不适用)
            if ctype in ('N1', 'N2'):
                self.log_check(pos1['t_dep'] >= pos1['t_arr'] + 1 - 1e-6, f"{key}: t1_dep {pos1['t_dep']} < t1_arr {pos1['t_arr']} + 1")

            # 3. Check Pos2 (if exists)
            if pos2:
                # 简化模型: 二到达 = t1_dep + 1; 二离开 = L - 2
                expected_t2_arr = pos1['t_dep'] + 1
                self.log_check(abs(pos2['t_arr'] - expected_t2_arr) < 1e-5, f"{key}: t2_arr mismatch. Expected {expected_t2_arr}, Got {pos2['t_arr']}", cat='formula_fail')

                expected_t2_dep = limit_time - 2
                self.log_check(abs(pos2['t_dep'] - expected_t2_dep) < 1e-5, f"{key}: t2_dep mismatch. Expected {expected_t2_dep}, Got {pos2['t_dep']}", cat='formula_fail')

                self.log_check(pos2['t_dep'] >= pos2['t_arr'] + 1 - 1e-6, f"{key}: t2_dep {pos2['t_dep']} < t2_arr {pos2['t_arr']} + 1")

    def check_stacking_constraints(self):
        # 构建每个箱位的占用时间线: slot_key -> [(start, end, container_key)]
        eps = 1e-6
        slots = {}
        
        for key, sol in self.results.solutions.items():
            inst = sol['pos1']
            s1_key = (inst['yard'], inst['loc'][0], inst['loc'][1], inst['loc'][2])
            slots.setdefault(s1_key, []).append((inst['t_arr'], inst['t_dep'], key))
            if sol['pos2']:
                cal = sol['pos2']
                s2_key = (cal['yard'], cal['loc'][0], cal['loc'][1], cal['loc'][2])
                slots.setdefault(s2_key, []).append((cal['t_arr'], cal['t_dep'], key))

        # C21: 同箱位时间区间重叠
        for s_key, intervals in slots.items():
            ints = sorted(intervals, key=lambda x: x[0])
            for i in range(len(ints)-1):
                if ints[i+1][0] < ints[i][1] - eps:
                    self.log_check(False, f"C21 Slot Overlap at {s_key}: {ints[i]} overlaps with {ints[i+1]}", cat='C21')

        # C23/C24: 泛化到任意层数, 逐层 k>1 对照 k-1
        def merge(ivs):
            ivs = sorted([(a, l) for a, l, _ in ivs])
            out = []
            for a, l in ivs:
                if out and a <= out[-1][1] + eps:
                    out[-1] = (out[-1][0], max(out[-1][1], l))
                else:
                    out.append((a, l))
            return out

        max_k = max((k for (_, _, _, k) in slots.keys()), default=1)
        for s_key, intervals in slots.items():
            yard, i, j, k = s_key
            if k <= 1:
                continue
            lower_raw = slots.get((yard, i, j, k-1), [])
            lower_merged = merge(lower_raw)
            for ua, ul, c_key in intervals:
                # C24: 上层在场全程下层必须有箱
                covered = any(la <= ua + eps and ll >= ul - eps for la, ll in lower_merged)
                self.log_check(covered, f"C24 Floating Container {c_key} at {s_key} [{ua},{ul}] (lower not covering)", cat='C24')
                # C23: 上层必须严格先于覆盖它的下层箱离开
                # 整数轴形式(issue0814#2): "严格早于" = 下层离开 >= 上层离开 + 1,
                # 杜绝用亚整数偏移(31.999 vs 32)绕过同刻互斥。
                ok23 = any(la <= ua + eps and ll >= ul + 1 - 1e-6 for la, ll, _ in lower_raw)
                self.log_check(ok23, f"C23 Stacking Violation {c_key} at {s_key}: upper leaves {ul} not strictly before lower (need ll >= ul+1)", cat='C23')

    def check_balance_constraints(self):
        # C29 箱区均衡为软约束: 仅输出参考信息, 不计入硬违反
        counts = {b: 0 for b in range(1, 7)}
        
        for key, sol in self.results.solutions.items():
            if sol['type'] not in ['N1', 'N2']: continue
            
            inst = sol['pos1']
            yard = inst['yard']
            i = inst['loc'][0]
            j = inst['loc'][1]
            
            b = 0
            if yard == 'P':
                if i in [1,2] and j in [1,2]: b = 1
                elif i in [3,4] and j in [1,2]: b = 2
                elif i in [1,2] and j in [3,4]: b = 3
                elif i in [3,4] and j in [3,4]: b = 4
            else:
                b = 5 if i in [1, 2] else 6
            
            if b > 0:
                counts[b] += 1
        
        vals = list(counts.values())
        diff = max(vals) - min(vals)
        print(f"[参考] Zone Counts: {counts} | F6(极差)={diff} (C29 软约束, 不计入硬违反)")


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    # 参数化: python verify_ppo_result.py [result_file] [dat_file]
    dat_file = os.path.join(base_dir, '..', 'example_bigger2.dat')
    res_file = None
    if len(sys.argv) >= 2:
        res_file = sys.argv[1]
    if len(sys.argv) >= 3:
        dat_file = sys.argv[2]
    dat_file = os.path.abspath(dat_file)
    if res_file is None:
        # 默认取 results/ppo 下最新一次运行的 ppo_result.txt
        res_root = os.path.join(base_dir, 'results', 'ppo')
        if os.path.isdir(res_root):
            runs = sorted(os.listdir(res_root), reverse=True)
            for run in runs:
                cand = os.path.join(res_root, run, 'ppo_result.txt')
                if os.path.exists(cand):
                    res_file = cand
                    break
    if res_file is None:
        print("Error: result file not found. Usage: python verify_ppo_result.py <result_file> [dat_file]")
        return
    res_file = os.path.abspath(res_file)
    print(f"dat_file: {dat_file}")
    print(f"res_file: {res_file}")
    
    if not os.path.exists(dat_file):
        print(f"Error: {dat_file} not found")
        return
    if not os.path.exists(res_file):
        print(f"Error: {res_file} not found")
        return

    loader = DataLoader(dat_file)
    res_loader = ResultLoader(res_file)
    
    verifier = Verifier(loader, res_loader)
    verifier.check()

if __name__ == "__main__":
    main()
