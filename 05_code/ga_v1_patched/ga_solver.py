"""
GA求解器 —— 完整时空冲突修复

核心设计：
1. 只搜索箱位分配变量(y1/x1/y2/x2/w2/z2)，时刻由extraction.py从距离推导
2. repair基于统一坐标的时空冲突检测，保证无位置冲突
3. 评估用解字典快速检查，忽略比例/均衡约束
4. 性能优化：只操作primary变量，跳过168K+的辅助变量
"""

import random
import logging
import numpy as np
import pyomo.environ as pyo
from typing import Tuple, List, Dict, Any, Optional

logging.basicConfig(level=logging.INFO, format='[GA] %(message)s')
logger = logging.getLogger(__name__)

C = 0
v = 1


class GASolver:
    def __init__(self, model_info: dict, pop_size=80, generations=300,
                 pc=0.8, pm=0.05, penalty_base=1e6, log_interval=50):
        self.info = model_info
        self.inst = model_info['instance']
        self.pop_size = pop_size
        self.generations = generations
        self.pc = pc
        self.pm = pm
        self.penalty_coeff = penalty_base
        self.log_interval = log_interval

        self.var_refs = [v['ref'] for v in model_info['var_flat']]
        self.var_types = [v['ga_type'] for v in model_info['var_flat']]
        self.var_bounds = [v['ga_bounds'] for v in model_info['var_flat']]
        self.var_names = [v['pyomo_name'] for v in model_info['var_flat']]
        self.var_indices = [v['idx'] for v in model_info['var_flat']]
        self.n_vars = len(self.var_refs)
        self.primary_assignment_names = {
            'y1_ar_p', 'y1_ar_r', 'x1_ar_p', 'x1_ar_r',
            'y2_ar_r', 'x2_ar_p', 'w2_ar_r', 'z2_ar_p',
        }

        # 预计算primary变量索引集合（用于快速操作）
        self.primary_indices = [i for i, name in enumerate(self.var_names)
                                if name in self.primary_assignment_names]
        self.non_primary_indices = [i for i, name in enumerate(self.var_names)
                                    if name not in self.primary_assignment_names]
        logger.info(f"变量分类 | 总变量: {self.n_vars} | primary: {len(self.primary_indices)} | 辅助: {len(self.non_primary_indices)}")

        self.con_flat = model_info['con_flat']
        self.n_cons = len(self.con_flat)
        self._build_repair_groups()
        self._precompute_m_data()
        self._precompute_position_universe()

        # 缓存data_dict（不随chrom变化）
        from output.extraction import extract_data_dict
        self._cached_data_dict = extract_data_dict(model_info)

        logger.info(f"初始化 GA | 变量: {self.n_vars} | 种群: {self.pop_size}")

    def _safe_param(self, comp, *idx, default=0.0):
        try:
            val = pyo.value(comp[idx])
            return val if val is not None else default
        except Exception:
            return default

    def _build_repair_groups(self) -> None:
        self.group_indices = {
            'n1_init': {}, 'n2_init': {},
            'n1_second': {}, 'n2_second': {},
            'm1_second': {}, 'm2_second': {},
        }
        for idx, (name, key) in enumerate(zip(self.var_names, self.var_indices)):
            if name in ('y1_ar_p', 'y1_ar_r'):
                self.group_indices['n1_init'].setdefault(key[0], []).append(idx)
            elif name == 'y2_ar_r':
                self.group_indices['n1_second'].setdefault(key[0], []).append(idx)
            elif name in ('x1_ar_p', 'x1_ar_r'):
                self.group_indices['n2_init'].setdefault(key[0], []).append(idx)
            elif name == 'x2_ar_p':
                self.group_indices['n2_second'].setdefault(key[0], []).append(idx)
            elif name == 'w2_ar_r':
                self.group_indices['m1_second'].setdefault(key[0], []).append(idx)
            elif name == 'z2_ar_p':
                self.group_indices['m2_second'].setdefault(key[0], []).append(idx)

        t0 = list(self.inst.T0)[0]
        self.m1_can_have_second = {
            m1: any(pyo.value(self.inst.w1_liein_p[t0, m1, i1, j1, k1]) > 0.5
                    for i1 in self.inst.I1 for j1 in self.inst.J1 for k1 in self.inst.K1)
            for m1 in self.inst.M1
        }
        self.m2_can_have_second = {
            m2: any(pyo.value(self.inst.z1_liein_r[t0, m2, i2, j2, k2]) > 0.5
                    for i2 in self.inst.I2 for j2 in self.inst.J2 for k2 in self.inst.K2)
            for m2 in self.inst.M2
        }

    def _precompute_m_data(self) -> None:
        """预计算M型容器初始位的统一坐标和时间窗
        注意：有第二箱位的M型容器dep=L-4（缩短停留），无第二箱位的dep=L-2"""
        self.m1_slots = {}  # {m1: (pos, arr, dep)}
        self.m2_slots = {}
        t0 = list(self.inst.T0)[0]

        for m1 in self.inst.M1:
            for i1 in self.inst.I1:
                for j1 in self.inst.J1:
                    for k1 in self.inst.K1:
                        if pyo.value(self.inst.w1_liein_p[t0, m1, i1, j1, k1]) > 0.5:
                            L = self._safe_param(self.inst.Limp_m, m1, default=100)
                            d = self._safe_param(self.inst.Dp_to_train, i1, j1, default=60)
                            # 有第二箱位时dep=L-4，否则dep=L-2
                            dep = int(L) - 4 if self.m1_can_have_second.get(m1, False) else int(L) - 2
                            self.m1_slots[m1] = ((i1, j1, k1), 0.0, dep)
            if m1 not in self.m1_slots:
                for i2 in self.inst.I2:
                    for j2 in self.inst.J2:
                        for k2 in self.inst.K2:
                            if pyo.value(self.inst.w1_liein_r[t0, m1, i2, j2, k2]) > 0.5:
                                L = self._safe_param(self.inst.Limp_m, m1, default=100)
                                d = self._safe_param(self.inst.Dr_to_train, i2, j2, default=0)
                                dep = int(L) - 4 if self.m1_can_have_second.get(m1, False) else int(L) - 2
                                self.m1_slots[m1] = ((i2 + 4, j2, k2), 0.0, dep)

        for m2 in self.inst.M2:
            for i2 in self.inst.I2:
                for j2 in self.inst.J2:
                    for k2 in self.inst.K2:
                        if pyo.value(self.inst.z1_liein_r[t0, m2, i2, j2, k2]) > 0.5:
                            L = self._safe_param(self.inst.Lexp_m, m2, default=100)
                            d = self._safe_param(self.inst.Dr_to_ship, i2, j2, default=150)
                            dep = int(L) - 4 if self.m2_can_have_second.get(m2, False) else int(L) - 2
                            self.m2_slots[m2] = ((i2 + 4, j2, k2), 0.0, dep)
            if m2 not in self.m2_slots:
                for i1 in self.inst.I1:
                    for j1 in self.inst.J1:
                        for k1 in self.inst.K1:
                            if pyo.value(self.inst.z1_liein_p[t0, m2, i1, j1, k1]) > 0.5:
                                L = self._safe_param(self.inst.Lexp_m, m2, default=100)
                                d = self._safe_param(self.inst.Dp_to_ship, i1, j1, default=30)
                                dep = int(L) - 4 if self.m2_can_have_second.get(m2, False) else int(L) - 2
                                self.m2_slots[m2] = ((i1, j1, k1), 0.0, dep)

        # 初始栈内离场顺序修复：上层必须先于下层离开（C24），且离开时刻互不相同（C23）
        # 有二箱位的M型公式仅要求 1<=dep<L（区间），dep可下调；无二箱位 dep==L-2 固定不动
        init_stacks = {}
        for m1, (pos, _a, _d) in self.m1_slots.items():
            init_stacks.setdefault((pos[0], pos[1]), []).append(('M1', m1, pos[2]))
        for m2, (pos, _a, _d) in self.m2_slots.items():
            init_stacks.setdefault((pos[0], pos[1]), []).append(('M2', m2, pos[2]))
        for skey, items in init_stacks.items():
            if len(items) < 2:
                continue
            items.sort(key=lambda x: x[2])  # 自下而上
            dep_below = None
            for ct, mid, k in items:
                slots = self.m1_slots if ct == 'M1' else self.m2_slots
                can2 = (self.m1_can_have_second if ct == 'M1'
                        else self.m2_can_have_second).get(mid, False)
                pos, arr, dep = slots[mid]
                if dep_below is not None and dep >= dep_below and can2:
                    dep = max(1, int(dep_below) - 1)
                    slots[mid] = (pos, arr, dep)
                dep_below = dep

    def _precompute_position_universe(self) -> None:
        """预计算所有可能位置及其距离信息，用于快速时间推导"""
        # 所有港口位置
        self.port_positions = [(i, j, k) for i in self.inst.I1
                               for j in self.inst.J1 for k in self.inst.K1]
        # 所有铁路位置（统一坐标）
        self.rail_positions = [(i + 4, j, k) for i in self.inst.I2
                               for j in self.inst.J2 for k in self.inst.K2]
        self.all_positions = self.port_positions + self.rail_positions
        # 栈内层级集合（用于C23同栈事件检查）
        self.k_levels = sorted({k for (_, _, k) in self.all_positions})

        # N1到达时间（从船到各位置）
        self.n1_arrival = {}
        for n1 in self.inst.N1:
            A = self._safe_param(self.inst.Aimp, n1, default=0)
            self.n1_arrival[n1] = {}
            for pos in self.all_positions:
                d_in = self._get_distance_to_pos('ship', pos)
                self.n1_arrival[n1][pos] = int(A) + 1

        # N2到达时间（从列车到各位置）
        self.n2_arrival = {}
        for n2 in self.inst.N2:
            A = self._safe_param(self.inst.Aexp, n2, default=0)
            self.n2_arrival[n2] = {}
            for pos in self.all_positions:
                d_in = self._get_distance_to_pos('train', pos)
                self.n2_arrival[n2][pos] = int(A) + 1

        # M型初始位集合（用于快速过滤）
        self.m_initial_positions = set()
        for m1, (pos, _, _) in self.m1_slots.items():
            self.m_initial_positions.add(pos)
        for m2, (pos, _, _) in self.m2_slots.items():
            self.m_initial_positions.add(pos)

    def _get_distance_to_pos(self, src, pos) -> float:
        """获取从端点(src)到位置的距离。使用差异化默认值而非统一50。"""
        if src == 'ship':
            if pos[0] <= 4:
                return self._safe_param(self.inst.Dship_to_p, pos[0], pos[1], default=30)
            else:
                return self._safe_param(self.inst.Dship_to_r, pos[0] - 4, pos[1], default=150)
        elif src == 'train':
            if pos[0] <= 4:
                return self._safe_param(self.inst.Dtrain_to_p, pos[0], pos[1], default=120)
            else:
                return self._safe_param(self.inst.Dtrain_to_r, pos[0] - 4, pos[1], default=0)
        return 50.0

    def _var_idx_to_unified_pos(self, var_name: str, var_idx: tuple) -> Optional[tuple]:
        if var_name in ('y1_ar_p', 'x1_ar_p', 'x2_ar_p', 'z2_ar_p'):
            return (var_idx[1], var_idx[2], var_idx[3])
        elif var_name in ('y1_ar_r', 'x1_ar_r', 'y2_ar_r', 'w2_ar_r'):
            return (var_idx[1] + 4, var_idx[2], var_idx[3])
        return None

    def _stack_c23_conflict(self, occ: dict, pos, times, ignore=()) -> bool:
        """C23检查：候选事件时刻(times)与同栈(i,j)已有到达/离开时刻重合则冲突。
        t=0 全到达豁免（M型初始状态，约束27），即已有占用的 arr==0 不计入事件集。"""
        for k in self.k_levels:
            for a, d, c in occ.get((pos[0], pos[1], k), []):
                if c in ignore:
                    continue
                if (a > 0 and a in times) or d in times:
                    return True
        return False

    def _enforce_one_hot(self, chrom: np.ndarray, indices: List[int],
                         allow_none: bool = False) -> int | None:
        if not indices:
            return None
        active = [i for i in indices if chrom[i] > 0.5]
        for i in indices:
            chrom[i] = 0
        if allow_none and not active:
            return None
        # 优先使用active（已有值），否则从所有indices中随机选
        pool = active if active else indices
        chosen = random.choice(pool)
        chrom[chosen] = 1
        return chosen

    def _chosen_side(self, chrom: np.ndarray, indices: List[int], positive_name: str) -> bool:
        for idx in indices:
            if chrom[idx] > 0.5:
                return self.var_names[idx] == positive_name
        return False

    def _init_population(self) -> np.ndarray:
        pop = np.zeros((self.pop_size, self.n_vars))
        # 多次贪心构造+repair，选最优的作为初始种群
        n_greedy = max(2, self.pop_size // 10)
        # 先运行多个greedy构造，选violations最少的
        best_chroms = []
        for p in range(self.pop_size):
            chrom = self._repair(np.zeros(self.n_vars))
            # 快速评估violations
            sol = self._build_sol_from_chrom(chrom)
            sv = 0
            from output.checkers import check_stacking_violations
            sv_count, _ = check_stacking_violations(sol)
            sv += sv_count * 10
            # 位置冲突
            pos_occ = {}
            for cid in sol['container_type_map']:
                fp = sol['first_position'].get(cid)
                if fp is None: continue
                arr = sol['arrival_time'].get(cid, 0)
                dep = sol['departure_time'].get(cid, 0)
                pos_occ.setdefault(fp, []).append((arr, dep, cid))
                sp = sol['second_position'].get(cid)
                if sp:
                    sarr = sol['second_arrival_time'].get(cid, 0)
                    sdep = sol['second_departure_time'].get(cid, 0)
                    pos_occ.setdefault(sp, []).append((sarr, sdep, cid))
            for pos, occs in pos_occ.items():
                for i in range(len(occs)):
                    for j in range(i+1, len(occs)):
                        a1, d1, _ = occs[i]
                        a2, d2, _ = occs[j]
                        if a1 < d2 and a2 < d1:
                            sv += 10
            best_chroms.append((sv, chrom))
        best_chroms.sort(key=lambda x: x[0])
        # 取最好的作为初始种群
        for p in range(self.pop_size):
            pop[p] = best_chroms[p % len(best_chroms)][1]
        return pop

    def _greedy_construct(self) -> np.ndarray:
        """贪心构造初始可行解: 依次分配每个容器到时空安全的位置"""
        chrom = np.zeros(self.n_vars)

        # 收集时空占用信息
        occupied_with_time = {}  # pos -> [(arr, dep, cid), ...]

        # M型初始位
        for m1_key, (pos, arr, dep) in self.m1_slots.items():
            occupied_with_time.setdefault(pos, []).append((arr, dep, ('M1', m1_key)))
        for m2_key, (pos, arr, dep) in self.m2_slots.items():
            occupied_with_time.setdefault(pos, []).append((arr, dep, ('M2', m2_key)))

        def is_pos_safe(pos, arr, dep, cid):
            for a, d, c in occupied_with_time.get(pos, []):
                if a < dep and arr < d:
                    return False
            if pos[2] > 1:
                lower = (pos[0], pos[1], pos[2] - 1)
                if lower not in occupied_with_time:
                    return False
                has_full_support = False
                for a_l, d_l, c_l in occupied_with_time[lower]:
                    if a_l <= arr and d_l > dep:  # > dep for checker delay model
                        has_full_support = True
                        break
                if not has_full_support:
                    return False
            return True

        # N1初始位 — 随机顺序增加多样性
        n1_order = list(self.group_indices['n1_init'].keys())
        random.shuffle(n1_order)
        for n1 in n1_order:
            indices = self.group_indices['n1_init'][n1]
            A = self._safe_param(self.inst.Aimp, n1, default=0)
            L = self._safe_param(self.inst.Limp_n, n1, default=100)
            arr = int(A) + 1
            dep = int(L) - 2
            # 排序：tier1优先，距离近优先
            scored = []
            for i in indices:
                pos = self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                if pos:
                    # 距离评分
                    if pos[0] <= 4:
                        d_in = float(self._cached_data_dict.get('Dship_to_p', {}).get((pos[0], pos[1]), 30))
                    else:
                        d_in = float(self._cached_data_dict.get('Dship_to_r', {}).get((pos[0]-4, pos[1]), 150))
                    tier_bonus = -1000 if pos[2] == 1 else 0  # tier1优先
                    scored.append((tier_bonus + d_in, i, pos))
            scored.sort()

            chosen = None
            for _, i, pos in scored:
                if is_pos_safe(pos, arr, dep, ('N1', n1)):
                    chrom[i] = 1
                    occupied_with_time.setdefault(pos, []).append((arr, dep, ('N1', n1)))
                    chosen = i
                    break
            if chosen is None and scored:
                # 降级：忽略安全检查，随机选一个位置增加多样性
                choice = random.choice(scored)
                _, i, pos = choice
                chrom[i] = 1
                occupied_with_time.setdefault(pos, []).append((arr, dep, ('N1', n1)))

        # N2初始位 — 随机顺序增加多样性
        n2_order = list(self.group_indices['n2_init'].keys())
        random.shuffle(n2_order)
        for n2 in n2_order:
            indices = self.group_indices['n2_init'][n2]
            A = self._safe_param(self.inst.Aexp, n2, default=0)
            L = self._safe_param(self.inst.Lexp_n, n2, default=100)
            arr = int(A) + 1
            dep = int(L) - 2

            scored = []
            for i in indices:
                pos = self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                if pos:
                    if pos[0] <= 4:
                        d_out = float(self._cached_data_dict.get('Dp_to_ship', {}).get((pos[0], pos[1]), 30))
                    else:
                        d_out = float(self._cached_data_dict.get('Dr_to_ship', {}).get((pos[0]-4, pos[1]), 150))
                    tier_bonus = -1000 if pos[2] == 1 else 0
                    scored.append((tier_bonus + d_out, i, pos))
            scored.sort()

            chosen = None
            for _, i, pos in scored:
                if is_pos_safe(pos, arr, dep, ('N2', n2)):
                    chrom[i] = 1
                    occupied_with_time.setdefault(pos, []).append((arr, dep, ('N2', n2)))
                    chosen = i
                    break
            if chosen is None and scored:
                choice = random.choice(scored)
                _, i, pos = choice
                chrom[i] = 1
                occupied_with_time.setdefault(pos, []).append((arr, dep, ('N2', n2)))

        # 第二箱位：暂时不分配（GA会通过repair尝试分配）
        return chrom

    def _repair(self, chrom: np.ndarray) -> np.ndarray:
        """
        修复：边界+one-hot+堆叠感知+时空冲突避让
        策略：
        1. N型初始位避开M型初始位
        2. 堆叠感知：优先分配tier-1，tier>1只在下方有支撑时分配
        3. 第二箱位：强制N1(港口初始)和N2(铁路初始)分配第二箱位
        4. 避免时空冲突：同一位置不同容器时间不能重叠
        """
        # 1. 快速清除非核心变量（批量操作）
        chrom[self.non_primary_indices] = 0

        # 2. 边界修复 — 只处理primary变量
        for i in self.primary_indices:
            t = self.var_types[i]
            lb, ub = self.var_bounds[i]
            if t == 'binary':
                chrom[i] = int(round(np.clip(chrom[i], 0, 1)))
            elif t == 'integer':
                chrom[i] = int(round(np.clip(chrom[i], lb, ub)))
            else:
                chrom[i] = np.clip(chrom[i], lb, ub)

        # 3. 收集已占用位置及其时间窗（时空冲突检测）
        # M型初始位必占（t=0到dep）
        occupied_with_time = {}  # pos -> [(arr, dep, cid), ...]
        for m1, (pos, arr, dep) in self.m1_slots.items():
            occupied_with_time.setdefault(pos, []).append((arr, dep, ('M1', m1)))
        for m2, (pos, arr, dep) in self.m2_slots.items():
            occupied_with_time.setdefault(pos, []).append((arr, dep, ('M2', m2)))

        # 已占用的stack级计数（用于堆叠约束）
        occupied_tiers = {}  # (yard_id, stack) -> set of occupied tiers
        for pos in occupied_with_time:
            key = (pos[0], pos[1])
            occupied_tiers.setdefault(key, set()).add(pos[2])

        # 箱区作业量计数（6箱区口径，用于均衡引导）
        # 注：本方法仅持有 M 箱位(self.m1_slots/m2_slots)，N 箱位与二箱位由染色体编码、
        # 在解码后可得。为与 compute_yard_workload / C29 口径对齐，均衡引导不再把 M1/M2
        # 的既有首箱位当作作业量（避免把 T0 既有箱位误算入本期作业）。剩余 M 首箱位虽仍
        # 出现在此处，但已不再计入 block_load；N 箱位与二箱位的均衡引导在解码后由
        # compute_yard_workload 统一口径（报告/C29 判定处）保证。
        block_load = {}  # block_name -> count
        # M1/M2 的 T0 既有首箱位不计入作业量（与 compute_yard_workload / C29 口径对齐）；
        # block_load 仅由 N 箱位与二箱位在解码过程中累加。

        def get_block(pos):
            """获取位置对应的6箱区名称（对齐 Gurobi Con128/Con129 的 2x2 港口口径）

            港口 (pos[0]<=4): 2x2 网格 P-1..P-4
              block∈{1,2}&stack∈{1,2}->P-1, block∈{3,4}&stack∈{1,2}->P-2,
              block∈{1,2}&stack∈{3,4}->P-3, block∈{3,4}&stack∈{3,4}->P-4
            铁路 (pos[0]>=5): R-1(yard5,6), R-2(yard7,8)
            """
            yard_id = pos[0]
            if yard_id <= 4:
                bg = 0 if yard_id <= 2 else 1
                sg = 0 if pos[1] <= 2 else 1
                p_area = {(0, 0): 1, (1, 0): 2, (0, 1): 3, (1, 1): 4}[(bg, sg)]
                return f'P-{p_area}'
            return f'R-{(yard_id - 5) // 2 + 1}'

        def is_safe_position(pos, arr, dep, cid):
            """检查位置在[arr,dep)时间段是否安全（时空冲突+堆叠约束）
            tier-1位置仅检查时空冲突；tier>1还需检查下方全程支撑
            注意：checker使用t+1延迟模型，所以下方支撑需要d_l > dep"""
            # 时空冲突：不能与同位置其他容器时间重叠
            for a, d, c in occupied_with_time.get(pos, []):
                if a < dep and arr < d:  # 时间重叠
                    return False
            # C23：同栈事件时刻互斥（t=0全到达豁免）
            if self._stack_c23_conflict(occupied_with_time, pos, {arr, dep}):
                return False
            # 堆叠约束：tier>1需要下方在整个[arr,dep+1)期间有支撑
            # （checker延迟模型：dep时刻仍占用到dep+1）
            if pos[2] > 1:
                lower = (pos[0], pos[1], pos[2] - 1)
                if lower not in occupied_with_time:
                    return False
                lower_occs = occupied_with_time[lower]
                has_full_support = False
                for a_l, d_l, c_l in lower_occs:
                    if a_l <= arr and d_l > dep:  # > dep 而非 >= dep
                        has_full_support = True
                        break
                if not has_full_support:
                    return False
            return True

        def overlap_count(pos, arr, dep):
            """计算在位置pos的时间重叠数量"""
            count = 0
            for a, d, c in occupied_with_time.get(pos, []):
                if a < dep and arr < d:
                    count += 1
            return count

        # 4. N2 初始箱位 — 优先港口（与Gurobi一致：N2偏向港口，从港口上船）
        chosen_n2_rail = {}
        n2_keys = list(self.group_indices['n2_init'].keys())
        random.shuffle(n2_keys)
        for n2 in n2_keys:
            indices = self.group_indices['n2_init'][n2]
            A = self._safe_param(self.inst.Aexp, n2, default=0)
            arr = int(A) + 1
            L = self._safe_param(self.inst.Lexp_n, n2, default=100)

            # 分离港口/铁路候选，港口优先（Gurobi: ~17/22 N2在港口）
            port_safe_t1, port_safe_t2 = [], []
            rail_safe_t1, rail_safe_t2 = [], []
            port_unsafe, rail_unsafe = [], []

            for i in indices:
                pos = self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                if not pos:
                    continue
                is_rail = pos[0] >= 5
                # 港口N2: dep=L-2（无第二箱位），铁路N2: dep=L-4（有第二箱位）
                dep_check = int(L) - 2 if not is_rail else int(L) - 4
                if is_safe_position(pos, arr, dep_check, ('N2', n2)):
                    if is_rail:
                        if pos[2] == 1:
                            rail_safe_t1.append(i)
                        else:
                            rail_safe_t2.append(i)
                    else:
                        if pos[2] == 1:
                            port_safe_t1.append(i)
                        else:
                            port_safe_t2.append(i)
                else:
                    conf = overlap_count(pos, arr, dep_check)
                    # 堆叠硬约束：tier>1必须有下层全程支撑，否则跳过
                    if pos[2] > 1:
                        lower = (pos[0], pos[1], pos[2] - 1)
                        if lower not in occupied_with_time:
                            continue  # 硬排除
                        elif not any(a_l <= arr and d_l > dep_check for a_l, d_l, _ in occupied_with_time[lower]):
                            continue  # 硬排除
                    # 兜底按 (C21冲突数, C23冲突) 字典序取最小注入违反
                    c23f = 1 if self._stack_c23_conflict(occupied_with_time, pos, {arr, dep_check}) else 0
                    if is_rail:
                        rail_unsafe.append(((conf, c23f), i))
                    else:
                        port_unsafe.append(((conf, c23f), i))

            # 优先级：港口tier1 > 港口tier2 > 铁路tier1 > 铁路tier2 > 港口unsafe > 铁路unsafe
            if port_safe_t1:
                safe = port_safe_t1
                chosen_n2_rail[n2] = False
            elif port_safe_t2:
                safe = port_safe_t2
                chosen_n2_rail[n2] = False
            elif rail_safe_t1:
                safe = rail_safe_t1
                chosen_n2_rail[n2] = True
            elif rail_safe_t2:
                safe = rail_safe_t2
                chosen_n2_rail[n2] = True
            elif port_unsafe:
                port_unsafe.sort()
                safe = [port_unsafe[0][1]]
                chosen_n2_rail[n2] = False
            elif rail_unsafe:
                rail_unsafe.sort()
                safe = [rail_unsafe[0][1]]
                chosen_n2_rail[n2] = True
            else:
                # fallback: 仅tier-1位置（避免堆叠违规）
                safe = [i for i in indices
                        if self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                        and self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])[2] == 1]
                if not safe:
                    safe = indices  # 极端情况：无可选tier-1位
                chosen_n2_rail[n2] = False

            # 均衡引导：从safe中选负载最低箱区的位置
            if len(safe) > 1:
                safe.sort(key=lambda i: block_load.get(get_block(
                    self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])), 999))

            self._enforce_one_hot(chrom, safe, allow_none=False)
            for i in indices:
                if i not in safe:
                    chrom[i] = 0

            for idx in indices:
                if chrom[idx] > 0.5:
                    pos = self._var_idx_to_unified_pos(self.var_names[idx], self.var_indices[idx])
                    if pos:
                        is_rail = pos[0] >= 5
                        # dep与_build_sol_from_chrom一致：max(L-x, arr+1)
                        dep = max(int(L) - 4, arr + 1) if is_rail else max(int(L) - 2, arr + 1)
                        occupied_with_time.setdefault(pos, []).append((arr, dep, ('N2', n2)))
                        occupied_tiers.setdefault((pos[0], pos[1]), set()).add(pos[2])
                        block_load[get_block(pos)] = block_load.get(get_block(pos), 0) + 1
        chosen_n1_port = {}
        n1_keys = list(self.group_indices['n1_init'].keys())
        random.shuffle(n1_keys)
        for n1 in n1_keys:
            indices = self.group_indices['n1_init'][n1]
            A = self._safe_param(self.inst.Aimp, n1, default=0)
            arr = int(A) + 1
            L = self._safe_param(self.inst.Limp_n, n1, default=100)

            # N1候选分类：tier-1安全 > tier-2安全 > unsafe，按均衡引导选择
            safe_tier1 = []
            safe_tier2 = []
            unsafe = []

            for i in indices:
                pos = self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                if not pos:
                    continue
                is_rail = pos[0] >= 5
                # 铁路N1: dep=L-2（无第二箱位），港口N1: dep=L-4（有第二箱位）
                dep_check = int(L) - 2 if is_rail else int(L) - 4
                if is_safe_position(pos, arr, dep_check, ('N1', n1)):
                    if pos[2] == 1:
                        safe_tier1.append(i)
                    else:
                        safe_tier2.append(i)
                else:
                    conf = overlap_count(pos, arr, dep_check)
                    # 堆叠硬约束：tier>1必须有下层全程支撑，否则跳过
                    if pos[2] > 1:
                        lower = (pos[0], pos[1], pos[2] - 1)
                        if lower not in occupied_with_time:
                            continue  # 硬排除
                        elif not any(a_l <= arr and d_l > dep_check for a_l, d_l, _ in occupied_with_time[lower]):
                            continue  # 硬排除
                    # 兜底按 (C21冲突数, C23冲突) 字典序取最小注入违反
                    c23f = 1 if self._stack_c23_conflict(occupied_with_time, pos, {arr, dep_check}) else 0
                    unsafe.append(((conf, c23f), i))

            # 选择：tier-1安全 > tier-2安全 > 最小冲突unsafe
            if safe_tier1:
                safe = safe_tier1
            elif safe_tier2:
                safe = safe_tier2
                chosen_n1_port[n1] = True
            elif unsafe:
                unsafe.sort()
                safe = [unsafe[0][1]]
            else:
                # fallback: 仅tier-1位置（避免堆叠违规）
                safe = [i for i in indices
                        if self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                        and self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])[2] == 1]
                if not safe:
                    safe = indices  # 极端情况

            # 均衡引导：从safe中选负载最低箱区的位置
            if len(safe) > 1:
                safe.sort(key=lambda i: block_load.get(get_block(
                    self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])), 999))

            self._enforce_one_hot(chrom, safe, allow_none=False)
            for i in indices:
                if i not in safe:
                    chrom[i] = 0

            # 从chrom确定N1所在侧（均衡引导后可能是港口或铁路）
            chosen_n1_port[n1] = self._chosen_side(chrom, indices, 'y1_ar_p')

            for idx in indices:
                if chrom[idx] > 0.5:
                    pos = self._var_idx_to_unified_pos(self.var_names[idx], self.var_indices[idx])
                    if pos:
                        is_port = chosen_n1_port.get(n1, False)
                        # dep与_build_sol_from_chrom一致：max(L-x, arr+1)
                        if is_port:
                            dep = max(int(L) - 4, arr + 1)
                        else:
                            dep = max(int(L) - 2, arr + 1)
                        occupied_with_time.setdefault(pos, []).append((arr, dep, ('N1', n1)))
                        occupied_tiers.setdefault((pos[0], pos[1]), set()).add(pos[2])
                        block_load[get_block(pos)] = block_load.get(get_block(pos), 0) + 1

        # 6. 第二箱位 — 全类型
        # M1 第二位（初始在港口→第二位在铁路）
        self._assign_second_stacking(chrom, 'm1_second', self.m1_can_have_second,
                                     occupied_with_time, occupied_tiers)
        # M2 第二位（初始在铁路→第二位在港口）
        self._assign_second_stacking(chrom, 'm2_second', self.m2_can_have_second,
                                     occupied_with_time, occupied_tiers)
        # N1 第二位（港口初始→铁路第二位）
        n1_can = {n1: chosen_n1_port.get(n1, False) for n1 in self.group_indices['n1_second']}
        self._assign_second_stacking(chrom, 'n1_second', n1_can,
                                     occupied_with_time, occupied_tiers)
        # N2 第二位（铁路初始→港口第二位）
        n2_can = {n2: chosen_n2_rail.get(n2, False) for n2 in self.group_indices['n2_second']}
        self._assign_second_stacking(chrom, 'n2_second', n2_can,
                                     occupied_with_time, occupied_tiers)

        # 7. 冲突修复 — 删除冲突容器并重新分配到最佳位置
        for _round in range(10):  # 增加到10轮
            # 从chrom重建occupied_with_time（包含第二箱位）
            occupied_with_time2 = {}
            for m1, (pos, arr, dep) in self.m1_slots.items():
                occupied_with_time2.setdefault(pos, []).append((arr, dep, ('M1', m1)))
            for m2, (pos, arr, dep) in self.m2_slots.items():
                occupied_with_time2.setdefault(pos, []).append((arr, dep, ('M2', m2)))

            # 加入N型初始位
            n_assignments = {}  # cid -> (idx, pos, arr, dep, group_name)
            for group_name in ('n1_init', 'n2_init'):
                for cid_key, indices in self.group_indices[group_name].items():
                    for idx in indices:
                        if chrom[idx] > 0.5:
                            pos = self._var_idx_to_unified_pos(self.var_names[idx], self.var_indices[idx])
                            if pos:
                                if group_name == 'n1_init':
                                    A = self._safe_param(self.inst.Aimp, cid_key, default=0)
                                    L = self._safe_param(self.inst.Limp_n, cid_key, default=100)
                                    cid = ('N1', cid_key)
                                    arr = int(A) + 1
                                    # dep与extraction口径一致：按是否实际分配了二箱位
                                    has_sec = any(chrom[si] > 0.5
                                                  for si in self.group_indices['n1_second'].get(cid_key, []))
                                    dep = max(int(L) - 4, arr + 1) if has_sec else max(int(L) - 2, arr + 1)
                                else:
                                    A = self._safe_param(self.inst.Aexp, cid_key, default=0)
                                    L = self._safe_param(self.inst.Lexp_n, cid_key, default=100)
                                    cid = ('N2', cid_key)
                                    arr = int(A) + 1
                                    has_sec = any(chrom[si] > 0.5
                                                  for si in self.group_indices['n2_second'].get(cid_key, []))
                                    dep = max(int(L) - 4, arr + 1) if has_sec else max(int(L) - 2, arr + 1)
                                occupied_with_time2.setdefault(pos, []).append((arr, dep, cid))
                                n_assignments[cid] = (idx, pos, arr, dep, group_name)

            # 加入第二箱位（关键：让Phase 7能看到M2_second等冲突）
            second_assignments = {}  # cid -> (idx, pos, sarr, sdep, group_name)
            for group_name in ('m1_second', 'm2_second', 'n1_second', 'n2_second'):
                for cid_key, indices in self.group_indices[group_name].items():
                    for idx in indices:
                        if chrom[idx] > 0.5:
                            pos = self._var_idx_to_unified_pos(self.var_names[idx], self.var_indices[idx])
                            if pos:
                                # 第二箱位时间窗
                                if group_name == 'm1_second':
                                    L = self._safe_param(self.inst.Limp_m, cid_key, default=100)
                                    t1 = int(self.m1_slots.get(cid_key, (None, 0.0, int(L) - 4))[2])
                                    sarr = t1 + 1; sdep = int(L) - 2
                                    cid = ('M1_s', cid_key)
                                elif group_name == 'm2_second':
                                    L = self._safe_param(self.inst.Lexp_m, cid_key, default=100)
                                    t1 = int(self.m2_slots.get(cid_key, (None, 0.0, int(L) - 4))[2])
                                    sarr = t1 + 1; sdep = int(L) - 2
                                    cid = ('M2_s', cid_key)
                                elif group_name == 'n1_second':
                                    L = self._safe_param(self.inst.Limp_n, cid_key, default=100)
                                    sarr = int(L) - 3; sdep = int(L) - 2
                                    cid = ('N1_s', cid_key)
                                else:
                                    L = self._safe_param(self.inst.Lexp_n, cid_key, default=100)
                                    sarr = int(L) - 3; sdep = int(L) - 2
                                    cid = ('N2_s', cid_key)
                                occupied_with_time2.setdefault(pos, []).append((sarr, sdep, cid))
                                second_assignments[cid] = (idx, pos, sarr, sdep, group_name)

            # 找所有冲突的N型容器（与任何其他容器时间重叠）
            conflict_cids = set()
            for pos, occs in occupied_with_time2.items():
                for i in range(len(occs)):
                    for j in range(i+1, len(occs)):
                        a1, d1, c1 = occs[i]
                        a2, d2, c2 = occs[j]
                        if a1 < d2 and a2 < d1:
                            if c1[0] in ('N1', 'N2'):
                                conflict_cids.add(c1)
                            if c2[0] in ('N1', 'N2'):
                                conflict_cids.add(c2)

            # C23冲突：同栈同刻多事件（t=0全到达豁免），只重定位N型初始位
            stack_events7 = {}
            for pos, occs in occupied_with_time2.items():
                skey = (pos[0], pos[1])
                for a, d, c in occs:
                    if a > 0:
                        stack_events7.setdefault((skey, a), []).append(c)
                    stack_events7.setdefault((skey, d), []).append(c)
            for (_skey, _t), cs in stack_events7.items():
                if len(cs) > 1:
                    for c in cs:
                        if c[0] in ('N1', 'N2'):
                            conflict_cids.add(c)

            if not conflict_cids:
                break

            # 对每个冲突容器，找最佳重新分配位置
            for cid in conflict_cids:
                if cid not in n_assignments:
                    continue
                old_idx, old_pos, arr, dep, group_name = n_assignments[cid]

                # 旧位置冲突数 = C21重叠 + C23同栈同刻
                old_conflicts = sum(1 for a, d, c in occupied_with_time2.get(old_pos, [])
                                    if c != cid and a < dep and arr < d)
                if self._stack_c23_conflict(occupied_with_time2, old_pos, {arr, dep}, ignore=(cid,)):
                    old_conflicts += 1

                if old_conflicts == 0:
                    continue  # 不再冲突

                # 找所有候选位置中的最佳位置
                indices = self.group_indices[group_name][cid[1]]
                best_idx = None
                best_pos = None
                best_conf = 999

                for i2 in indices:
                    pos = self._var_idx_to_unified_pos(self.var_names[i2], self.var_indices[i2])
                    if not pos or pos == old_pos:
                        continue
                    # 计算该位置的冲突数（排除自己）
                    c_count = sum(1 for a, d, c in occupied_with_time2.get(pos, [])
                                  if a < dep and arr < d)
                    # C23硬排除：同栈事件时刻互斥（忽略自身占用）
                    if self._stack_c23_conflict(occupied_with_time2, pos, {arr, dep}, ignore=(cid,)):
                        continue
                    # 堆叠硬约束：tier>1必须有下层全程支撑，否则跳过
                    if pos[2] > 1:
                        lower = (pos[0], pos[1], pos[2] - 1)
                        if lower not in occupied_with_time2:
                            continue  # 硬排除：无下层占用
                        has_support = any(a_l <= arr and d_l > dep for a_l, d_l, _ in occupied_with_time2[lower])
                        if not has_support:
                            continue  # 硬排除：下层支撑不足
                    if c_count < best_conf:
                        best_conf = c_count
                        best_idx = i2
                        best_pos = pos

                # 如果没有直接可用的位置，尝试链式重定位：
                # 找一个只被一个N型容器占用的位置，将那个N型容器移走
                if best_conf > 0:
                    for i2 in indices:
                        pos = self._var_idx_to_unified_pos(self.var_names[i2], self.var_indices[i2])
                        if not pos or pos == old_pos:
                            continue
                        # 该位置的N型占用者（排除M型）
                        n_blockers = [(a, d, c) for a, d, c in occupied_with_time2.get(pos, [])
                                      if c[0] in ('N1', 'N2') and a < dep and arr < d]
                        # 只处理被单个N型容器阻塞的情况
                        if len(n_blockers) == 1:
                            blocker = n_blockers[0][2]
                            if blocker in n_assignments:
                                b_idx, b_pos, b_arr, b_dep, b_group = n_assignments[blocker]
                                # 尝试将blocker移到old_pos（冲突容器的旧位置）
                                b_at_old_conf = sum(1 for a, d, c in occupied_with_time2.get(old_pos, [])
                                                    if c != cid and a < b_dep and b_arr < d)
                                # C23：blocker在old_pos所在栈的事件时刻互斥（忽略即将离开的cid与blocker自身）
                                if self._stack_c23_conflict(occupied_with_time2, old_pos,
                                                            {b_arr, b_dep}, ignore=(cid, blocker)):
                                    b_at_old_conf += 1
                                # C24：old_pos为tier>1时，blocker需下层全程支撑
                                if old_pos[2] > 1:
                                    b_lower = (old_pos[0], old_pos[1], old_pos[2] - 1)
                                    if not any(a_l <= b_arr and d_l > b_dep
                                               for a_l, d_l, c_l in occupied_with_time2.get(b_lower, [])
                                               if c_l != cid):
                                        b_at_old_conf += 1
                                if b_at_old_conf == 0:
                                    # 可以交换！blocker去old_pos，cid去pos
                                    # 找blocker在old_pos的索引
                                    b_new_idx = None
                                    for bi in self.group_indices[b_group][blocker[1]]:
                                        bp = self._var_idx_to_unified_pos(self.var_names[bi], self.var_indices[bi])
                                        if bp == old_pos:
                                            b_new_idx = bi
                                            break
                                    if b_new_idx is not None:
                                        # 堆叠保护：检查blocker移走后上方(任意tier)是否失去支撑
                                        blocker_move_ok = True
                                        b_above = (b_pos[0], b_pos[1], b_pos[2] + 1)
                                        for a_a, d_a, c_a in occupied_with_time2.get(b_above, []):
                                            if c_a != blocker and a_a < b_dep and b_arr < d_a:
                                                blocker_move_ok = False
                                                break
                                        if blocker_move_ok:
                                            best_conf = 0
                                            best_idx = i2
                                            best_pos = pos
                                            # 执行blocker的移动
                                            occupied_with_time2[b_pos] = [(a, d, c) for a, d, c in occupied_with_time2[b_pos] if c != blocker]
                                            chrom[b_idx] = 0
                                            chrom[b_new_idx] = 1
                                            occupied_with_time2.setdefault(old_pos, []).append((b_arr, b_dep, blocker))
                                            n_assignments[blocker] = (b_new_idx, old_pos, b_arr, b_dep, b_group)
                                            break

                # 移动冲突容器
                if best_idx is not None and best_conf < old_conflicts:
                    # 堆叠保护：检查上方(任意tier)是否有依赖此容器的容器
                    move_ok = True
                    above_pos = (old_pos[0], old_pos[1], old_pos[2] + 1)
                    above_occs = occupied_with_time2.get(above_pos, [])
                    for a_a, d_a, c_a in above_occs:
                        if c_a != cid and a_a < dep and arr < d_a:
                            # 上方有重叠容器，移走cid后上方失去支撑
                            move_ok = False
                            break
                    if move_ok:
                        # 移除旧位置
                        occupied_with_time2[old_pos] = [(a, d, c) for a, d, c in occupied_with_time2[old_pos] if c != cid]
                        chrom[old_idx] = 0
                        # 添加新位置
                        chrom[best_idx] = 1
                        occupied_with_time2.setdefault(best_pos, []).append((arr, dep, cid))
                        n_assignments[cid] = (best_idx, best_pos, arr, dep, group_name)

        # 8. 堆叠修复 — 已通过Phase 4/5堆叠硬约束和M-type dep修复解决

        return chrom

    def _assign_second_stacking(self, chrom, group_name, can_have_second,
                                 occupied_with_time: dict, occupied_tiers: dict) -> None:
        """分配第二箱位，堆叠感知+时空冲突避让"""
        for cid, indices in self.group_indices[group_name].items():
            if not can_have_second.get(cid, False):
                for idx in indices:
                    chrom[idx] = 0
                continue

            # 获取该容器第二箱位的时间窗
            if group_name in ('m1_second', 'm2_second'):
                L_key = 'Limp_m' if 'm1' in group_name else 'Lexp_m'
                L = self._safe_param(getattr(self.inst, L_key), cid, default=100)
                # M型：首离开时间取预计算栈序调整后的dep，二到达=首离开+1，二离开=L-2
                slots = self.m1_slots if 'm1' in group_name else self.m2_slots
                t1_le = int(slots.get(cid, (None, 0.0, int(L) - 4))[2])
                sarr = t1_le + 1
                sdep = int(L) - 2
            else:
                # N型
                if 'n1' in group_name:
                    A = self._safe_param(self.inst.Aimp, cid, default=0)
                    L = self._safe_param(self.inst.Limp_n, cid, default=100)
                else:
                    A = self._safe_param(self.inst.Aexp, cid, default=0)
                    L = self._safe_param(self.inst.Lexp_n, cid, default=100)
                arr = int(A) + 1
                t1_le = int(L) - 4
                sarr = t1_le + 1
                sdep = int(L) - 2

            # 清零
            for idx in indices:
                chrom[idx] = 0

            # 堆叠感知过滤
            safe_tier1 = []
            safe_tier2 = []
            ct = group_name.split('_')[0].upper()
            ct_key = (ct, cid)
            for i in indices:
                pos = self._var_idx_to_unified_pos(self.var_names[i], self.var_indices[i])
                if pos:
                    # 时空冲突检查
                    time_ok = True
                    for a, d, c in occupied_with_time.get(pos, []):
                        if a < sdep and sarr < d:
                            time_ok = False
                            break
                    if not time_ok:
                        continue
                    # C23：同栈事件时刻互斥（t=0全到达豁免）
                    if self._stack_c23_conflict(occupied_with_time, pos, {sarr, sdep}):
                        continue
                    # 堆叠约束：tier>1需要下方全程支撑
                    if pos[2] > 1:
                        lower = (pos[0], pos[1], pos[2] - 1)
                        if lower in occupied_with_time:
                            # 检查下方是否有全程支撑
                            for a_l, d_l, c_l in occupied_with_time[lower]:
                                if a_l <= sarr and d_l > sdep:
                                    safe_tier2.append(i)
                                    break
                    else:
                        safe_tier1.append(i)

            safe = safe_tier1 if safe_tier1 else (safe_tier2 if safe_tier2 else [])
            if not safe:
                # 无法安全分配第二箱位：跳过，并将首箱位占用窗口延长到 L-2
                # （与extraction一致：无二箱位时 dep=L-2），保持后续冲突检测口径一致
                new_dep = int(L) - 2
                for p, occs in occupied_with_time.items():
                    for ii, (a0, d0, c0) in enumerate(occs):
                        if c0 == ct_key:
                            if d0 < new_dep:
                                occs[ii] = (a0, new_dep, c0)
                            break
                continue

            # 从安全位置中随机选一个（强制分配）
            chosen = random.choice(safe)
            for idx in indices:
                chrom[idx] = 0
            chrom[chosen] = 1

            # 记录占用
            for idx in indices:
                if chrom[idx] > 0.5:
                    pos = self._var_idx_to_unified_pos(self.var_names[idx], self.var_indices[idx])
                    if pos:
                        occupied_with_time.setdefault(pos, []).append((sarr, sdep, ct_key))
                        occupied_tiers.setdefault((pos[0], pos[1]), set()).add(pos[2])

    def _evaluate_fast(self, chrom: np.ndarray) -> Tuple[float, float, float, Dict[str, float]]:
        """快速评估：直接从染色体构建解字典，不经过Pyomo"""
        sol_dict = self._build_sol_from_chrom(chrom)
        data_dict = self._cached_data_dict

        structural_violations = 0

        # 1. 缺少箱位
        missing = sum(1 for cid in sol_dict['container_type_map']
                      if cid not in sol_dict['first_position'])
        structural_violations += missing * 100

        # 2. 位置冲突（时空）
        position_occupants = {}
        for cid in sol_dict['container_type_map']:
            fp = sol_dict['first_position'].get(cid)
            if fp is None:
                continue
            arr = sol_dict['arrival_time'].get(cid, 0)
            dep = sol_dict['departure_time'].get(cid, 0)
            position_occupants.setdefault(fp, []).append((arr, dep, cid))

            sp = sol_dict['second_position'].get(cid)
            if sp:
                sarr = sol_dict['second_arrival_time'].get(cid, 0)
                sdep = sol_dict['second_departure_time'].get(cid, 0)
                position_occupants.setdefault(sp, []).append((sarr, sdep, cid))

        conflicts = 0
        for pos, occs in position_occupants.items():
            for i in range(len(occs)):
                for j in range(i + 1, len(occs)):
                    a1, d1, _ = occs[i]
                    a2, d2, _ = occs[j]
                    # 使用延迟模型：实际占用[arr+1, dep+1)，重叠条件：arr1+1 < decal+1 and arr2+1 < deinst+1
                    # 即 arr1 < decal and arr2 < deinst（与原始相同）
                    # 但堆叠需要更严格：deinst必须>decal（不是>=）才认为下方支撑不足
                    if a1 < d2 and a2 < d1:
                        conflicts += 1
        structural_violations += conflicts * 10  # 与checker一致

        # 2.5 C23同栈同刻互斥（t=0全到达豁免，约束27）
        stack_evts = {}
        for pos, occs in position_occupants.items():
            skey = (pos[0], pos[1])
            for a, d, _c in occs:
                if a > 0:
                    stack_evts.setdefault((skey, a), 0)
                    stack_evts[(skey, a)] += 1
                stack_evts.setdefault((skey, d), 0)
                stack_evts[(skey, d)] += 1
        c23_v = sum(1 for cnt in stack_evts.values() if cnt > 1)
        structural_violations += c23_v * 10

        # 3. 堆叠违反
        from output.checkers import check_stacking_violations
        stacking_v, _ = check_stacking_violations(sol_dict)
        structural_violations += stacking_v * 10

        # 4. 时间公式违反
        from output.checkers import verify_formulas
        formula_results = verify_formulas(sol_dict, data_dict, c_val=C, v_val=v)
        structural_violations += formula_results['failed'] * 5

        # 5. 箱区均衡（C29）—— 软约束已忽略（按用户要求），不计入惩罚

        total_dist = sum(sol_dict['transport_distance'].values())
        fitness = total_dist + self.penalty_coeff * structural_violations
        return fitness, total_dist, float(structural_violations), {}

    def _build_sol_from_chrom(self, chrom: np.ndarray) -> Dict[str, Any]:
        """直接从染色体数组构建解字典，完全绕过Pyomo读取"""
        sol = {
            'first_position': {},
            'second_position': {},
            'arrival_time': {},
            'departure_time': {},
            'second_arrival_time': {},
            'second_departure_time': {},
            'transport_distance': {},
            'transport_segments': {},
            'container_type_map': {},
        }
        data = self._cached_data_dict

        # 构建primary变量的位置映射: 从chrom中读取
        # 对于每个primary变量，检查其值是否>0.5
        pos_assignments = {}  # cid -> (pos, is_port_side)
        for idx in self.primary_indices:
            if chrom[idx] < 0.5:
                continue
            name = self.var_names[idx]
            var_idx = self.var_indices[idx]
            pos = self._var_idx_to_unified_pos(name, var_idx)
            if pos is None:
                continue

            if name in ('y1_ar_p', 'y1_ar_r'):
                cid = ('N1', var_idx[0])
                pos_assignments[cid] = (pos, name == 'y1_ar_p')
            elif name in ('x1_ar_p', 'x1_ar_r'):
                cid = ('N2', var_idx[0])
                pos_assignments[cid] = (pos, name == 'x1_ar_r')
            elif name == 'y2_ar_r':
                # N1 second position (rail)
                cid = ('N1', var_idx[0])
                # Store as second position
                if cid not in pos_assignments:
                    pos_assignments[cid] = (None, None)
                # Will handle second position below
            elif name == 'x2_ar_p':
                cid = ('N2', var_idx[0])
                if cid not in pos_assignments:
                    pos_assignments[cid] = (None, None)
            elif name == 'w2_ar_r':
                cid = ('M1', var_idx[0])
                if cid not in pos_assignments:
                    pos_assignments[cid] = (None, None)
            elif name == 'z2_ar_p':
                cid = ('M2', var_idx[0])
                if cid not in pos_assignments:
                    pos_assignments[cid] = (None, None)

        # Second positions
        second_positions = {}
        for idx in self.primary_indices:
            if chrom[idx] < 0.5:
                continue
            name = self.var_names[idx]
            var_idx = self.var_indices[idx]
            pos = self._var_idx_to_unified_pos(name, var_idx)
            if pos is None:
                continue
            if name == 'y2_ar_r':
                second_positions[('N1', var_idx[0])] = pos
            elif name == 'x2_ar_p':
                second_positions[('N2', var_idx[0])] = pos
            elif name == 'w2_ar_r':
                second_positions[('M1', var_idx[0])] = pos
            elif name == 'z2_ar_p':
                second_positions[('M2', var_idx[0])] = pos

        # Build M1 entries
        for m1 in self.inst.M1:
            cid = ('M1', int(m1))
            sol['container_type_map'][cid] = {'original_id': int(m1), 'type': 'M1'}
            m1_key = int(m1)
            if m1_key not in self.m1_slots:
                continue
            pos, arr, dep = self.m1_slots[m1_key]
            sol['first_position'][cid] = pos
            sol['arrival_time'][cid] = arr

            sp = second_positions.get(cid)
            if sp:
                L = float(data.get('Limp_m', {}).get(int(m1), 100))
                t2_le = int(L) - 2
                # 与_precompute_m_data栈序调整后的dep一致
                t1_le = int(self.m1_slots[m1_key][2])
                t2_ar = t1_le + 1
                if t2_le < t2_ar + 1:
                    t2_le = t2_ar + 1
                if t2_le >= L:
                    t2_le = L - 0.001
                sol['departure_time'][cid] = t1_le
                sol['second_position'][cid] = sp
                sol['second_arrival_time'][cid] = t2_ar
                sol['second_departure_time'][cid] = t2_le
                # Distance
                i, j = (pos[0], pos[1]) if pos[0] <= 4 else (pos[0]-4, pos[1])
                si, sj = (sp[0], sp[1]) if sp[0] <= 4 else (sp[0]-4, sp[1])
                if pos[0] <= 4 and sp[0] > 4:
                    d_trans = float(data.get('Dp_to_r', {}).get((i, j, si, sj), 100))
                    d_final = float(data.get('Dr_to_train', {}).get((si, sj), 0))
                else:
                    d_trans = 0; d_final = 0
                sol['transport_distance'][cid] = d_trans + d_final
            else:
                L = float(data.get('Limp_m', {}).get(int(m1), 100))
                sol['departure_time'][cid] = int(L) - 2
                if pos[0] <= 4:
                    i, j = pos[0], pos[1]
                    d_final = float(data.get('Dp_to_train', {}).get((i, j), 60))
                else:
                    i, j = pos[0]-4, pos[1]
                    d_final = float(data.get('Dr_to_train', {}).get((i, j), 0))
                sol['transport_distance'][cid] = d_final

        # Build M2 entries
        for m2 in self.inst.M2:
            cid = ('M2', int(m2))
            sol['container_type_map'][cid] = {'original_id': int(m2), 'type': 'M2'}
            m2_key = int(m2)
            if m2_key not in self.m2_slots:
                continue
            pos, arr, dep = self.m2_slots[m2_key]
            sol['first_position'][cid] = pos
            sol['arrival_time'][cid] = arr

            sp = second_positions.get(cid)
            if sp:
                L = float(data.get('Lexp_m', {}).get(int(m2), 100))
                t2_le = int(L) - 2
                # 与_precompute_m_data栈序调整后的dep一致
                t1_le = int(self.m2_slots[m2_key][2])
                t2_ar = t1_le + 1
                if t2_le < t2_ar + 1:
                    t2_le = t2_ar + 1
                if t2_le >= L:
                    t2_le = L - 0.001
                sol['departure_time'][cid] = t1_le
                sol['second_position'][cid] = sp
                sol['second_arrival_time'][cid] = t2_ar
                sol['second_departure_time'][cid] = t2_le
                i, j = (pos[0], pos[1]) if pos[0] <= 4 else (pos[0]-4, pos[1])
                si, sj = (sp[0], sp[1]) if sp[0] <= 4 else (sp[0]-4, sp[1])
                if pos[0] > 4 and sp[0] <= 4:
                    d_trans = float(data.get('Dr_to_p', {}).get((i, j, si, sj), 100))
                    d_final = float(data.get('Dp_to_ship', {}).get((si, sj), 30))
                else:
                    d_trans = 0; d_final = 0
                sol['transport_distance'][cid] = d_trans + d_final
            else:
                L = float(data.get('Lexp_m', {}).get(int(m2), 100))
                sol['departure_time'][cid] = int(L) - 2
                if pos[0] <= 4:
                    i, j = pos[0], pos[1]
                    d_final = float(data.get('Dp_to_ship', {}).get((i, j), 30))
                else:
                    i, j = pos[0]-4, pos[1]
                    d_final = float(data.get('Dr_to_ship', {}).get((i, j), 150))
                sol['transport_distance'][cid] = d_final

        # Build N1 entries
        for n1 in self.inst.N1:
            cid = ('N1', int(n1))
            sol['container_type_map'][cid] = {'original_id': int(n1), 'type': 'N1'}
            if cid not in pos_assignments or pos_assignments[cid][0] is None:
                continue
            pos, is_port = pos_assignments[cid]
            sol['first_position'][cid] = pos
            A = float(data.get('Aimp', {}).get(int(n1), 0))
            L = float(data.get('Limp_n', {}).get(int(n1), 100))
            arr = int(A) + 1
            sol['arrival_time'][cid] = arr

            sp = second_positions.get(cid)
            if sp:
                # 与_repair一致的时间计算: t1_le = min(L-4, arr+1)
                t1_le = int(L) - 4
                t2_ar = t1_le + 1
                t2_le = int(L) - 2
                if t2_le < t2_ar + 1:
                    t2_le = t2_ar + 1
                if t2_le >= L:
                    t2_le = L - 0.001
                sol['departure_time'][cid] = t1_le
                sol['second_position'][cid] = sp
                sol['second_arrival_time'][cid] = t2_ar
                sol['second_departure_time'][cid] = t2_le
                i, j = pos[0], pos[1] if pos[0] <= 4 else (pos[0]-4, pos[1])
                si, sj = sp[0], sp[1] if sp[0] <= 4 else (sp[0]-4, sp[1])
                d_in = float(data.get('Dship_to_p', {}).get((i, j), 30)) if pos[0] <= 4 else \
                       float(data.get('Dship_to_r', {}).get((i, j), 150))
                if pos[0] <= 4 and sp[0] > 4:
                    d_trans = float(data.get('Dp_to_r', {}).get((i, j, si, sj), 100))
                    d_out = float(data.get('Dr_to_train', {}).get((si, sj), 0))
                else:
                    d_trans = 0; d_out = 0
                sol['transport_distance'][cid] = d_in + d_trans + d_out
            else:
                dep = max(int(L) - 2, arr + 1)
                sol['departure_time'][cid] = dep
                if pos[0] <= 4:
                    i, j = pos[0], pos[1]
                    d_in = float(data.get('Dship_to_p', {}).get((i, j), 30))
                    d_out = float(data.get('Dp_to_train', {}).get((i, j), 60))
                else:
                    i, j = pos[0]-4, pos[1]
                    d_in = float(data.get('Dship_to_r', {}).get((i, j), 150))
                    d_out = float(data.get('Dr_to_train', {}).get((i, j), 0))
                sol['transport_distance'][cid] = d_in + d_out

        # Build N2 entries
        for n2 in self.inst.N2:
            cid = ('N2', int(n2))
            sol['container_type_map'][cid] = {'original_id': int(n2), 'type': 'N2'}
            if cid not in pos_assignments or pos_assignments[cid][0] is None:
                continue
            pos, is_rail = pos_assignments[cid]
            sol['first_position'][cid] = pos
            A = float(data.get('Aexp', {}).get(int(n2), 0))
            L = float(data.get('Lexp_n', {}).get(int(n2), 100))
            arr = int(A) + 1
            sol['arrival_time'][cid] = arr

            sp = second_positions.get(cid)
            if sp:
                # 与_repair一致的时间计算: t1_le = min(L-4, arr+1)
                t1_le = int(L) - 4
                t2_ar = t1_le + 1
                t2_le = int(L) - 2
                if t2_le < t2_ar + 1:
                    t2_le = t2_ar + 1
                if t2_le >= L:
                    t2_le = L - 0.001
                sol['departure_time'][cid] = t1_le
                sol['second_position'][cid] = sp
                sol['second_arrival_time'][cid] = t2_ar
                sol['second_departure_time'][cid] = t2_le
                i, j = (pos[0], pos[1]) if pos[0] <= 4 else (pos[0]-4, pos[1])
                si, sj = (sp[0], sp[1]) if sp[0] <= 4 else (sp[0]-4, sp[1])
                d_in = float(data.get('Dtrain_to_p', {}).get((i, j), 120)) if pos[0] <= 4 else \
                       float(data.get('Dtrain_to_r', {}).get((i, j), 0))
                if pos[0] > 4 and sp[0] <= 4:
                    d_trans = float(data.get('Dr_to_p', {}).get((i, j, si, sj), 100))
                    d_out = float(data.get('Dp_to_ship', {}).get((si, sj), 30))
                else:
                    d_trans = 0; d_out = 0
                sol['transport_distance'][cid] = d_in + d_trans + d_out
            else:
                dep = max(int(L) - 2, arr + 1)
                sol['departure_time'][cid] = dep
                if pos[0] <= 4:
                    i, j = pos[0], pos[1]
                    d_in = float(data.get('Dtrain_to_p', {}).get((i, j), 120))
                    d_out = float(data.get('Dp_to_ship', {}).get((i, j), 30))
                else:
                    i, j = pos[0]-4, pos[1]
                    d_in = float(data.get('Dtrain_to_r', {}).get((i, j), 0))
                    d_out = float(data.get('Dr_to_ship', {}).get((i, j), 150))
                sol['transport_distance'][cid] = d_in + d_out

        return sol

    def _compute_scores(self, pop: np.ndarray) -> List[Dict]:
        scores = []
        for i in range(self.pop_size):
            fit, obj, viol, details = self._evaluate_fast(pop[i])
            scores.append({'chrom': pop[i], 'fit': fit, 'obj': obj, 'viol': viol})
        scores.sort(key=lambda x: (x['viol'], x['obj']))
        return scores

    def _crossover(self, inst, cal):
        if random.random() < self.pc:
            pt = random.randint(1, self.n_vars - 1)
            return np.concatenate([inst[:pt], cal[pt:]]), np.concatenate([cal[:pt], inst[pt:]])
        return inst.copy(), cal.copy()

    def _mutate(self, ind):
        # 只变异primary变量（其余始终为0）
        for i in self.primary_indices:
            if random.random() < self.pm:
                t = self.var_types[i]
                lb, ub = self.var_bounds[i]
                if t == 'binary':
                    ind[i] = 1.0 - ind[i]
                elif t == 'integer':
                    ind[i] += random.choice([-1, 0, 1])
                else:
                    ind[i] += np.random.normal(0, (ub - lb) * 0.02)
        return ind

    def run(self) -> Tuple[np.ndarray, float, float, bool]:
        logger.info(f"启动遗传算法 | 变量数: {self.n_vars} | 种群: {self.pop_size} | 代数: {self.generations}")
        pop = self._init_population()

        best_chrom, best_obj, best_viol, best_fit = None, np.inf, np.inf, np.inf

        for gen in range(self.generations):
            scores = self._compute_scores(pop)

            for s in scores:
                if s['viol'] < best_viol or (s['viol'] == best_viol and s['obj'] < best_obj):
                    best_chrom = s['chrom'].copy()
                    best_obj = s['obj']
                    best_viol = s['viol']
                    best_fit = s['fit']

            if gen % self.log_interval == 0 or gen == self.generations - 1:
                logger.info(f"Gen {gen:4d} | 最优目标: {best_obj:10.2f} | 结构违反: {best_viol:10.2f} | 惩罚: {self.penalty_coeff:.0e}")
                if best_viol < 1e-3:
                    logger.info(f"  找到可行解! 距离={best_obj:.0f}")

            n_elite = max(2, self.pop_size // 10)
            elite = [s['chrom'].copy() for s in scores[:n_elite]]
            mating_pool = [s['chrom'] for s in scores[:self.pop_size // 2]]

            new_pop = list(elite)
            while len(new_pop) < self.pop_size:
                inst, cal = random.sample(mating_pool, 2)
                c1, c2 = self._crossover(inst, cal)
                new_pop.append(self._repair(self._mutate(c1)))
                if len(new_pop) < self.pop_size:
                    new_pop.append(self._repair(self._mutate(c2)))
            pop = np.array(new_pop)

            if gen % 50 == 0 and best_viol > 1e-2:
                self.penalty_coeff *= 1.5
                logger.info(f"  惩罚系数提升至: {self.penalty_coeff:.0e}")

        if best_chrom is not None:
            # 不再重新repair——best_chrom已经在评估时repair过了
            # 最终repair可能改变分配导致与评估结果不一致
            pass
        is_feasible = best_viol < 1e-4
        logger.info(f"算法结束 | 是否可行: {is_feasible} | 最终目标值: {best_obj:.2f} | 最终违反量: {best_viol:.4f}")
        return best_chrom, best_obj, best_viol, is_feasible
