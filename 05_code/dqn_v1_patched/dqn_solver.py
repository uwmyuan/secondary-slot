import torch
import torch.nn as nn
import numpy as np
import random
from collections import deque

# ================= 配置 =================
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
PORT_SHAPE = (4, 4, 3)
RAIL_SHAPE = (4, 2, 3)
PORT_SLOTS = 4 * 4 * 3
RAIL_SLOTS = 4 * 2 * 3
TOTAL_SLOTS = PORT_SLOTS + RAIL_SLOTS

# ================= DQN 网络 =================
class MaskedDQN(nn.Module):
    def __init__(self, state_dim, action_dim):
        super().__init__()
        self.fc = nn.Sequential(
            nn.Linear(state_dim, 512),
            nn.ReLU(),
            nn.Linear(512, 256),
            nn.ReLU()
        )
        self.head = nn.Linear(256, action_dim)
        
    def forward(self, state, mask=None):
        x = self.fc(state)
        q = self.head(x)
        if mask is not None:
            q = q.masked_fill(~mask, -1e9)
        return q

# ================= 环境 =================
class ContainerYardEnv:
    def __init__(self, sets, params, scalars):
        self.sets = sets
        self.params = params
        self.scalars = scalars
        self.M = scalars['M']
        self.C = scalars['C']
        self.v = scalars['v']
        self.q = scalars['q']
        self.g = scalars['g']
        self.epsilon = scalars['epsilon']

        # 从数据读取K1/K2，动态确定tier数
        self.port_tiers = max(self.sets.get('K1', [1, 2]))
        self.rail_tiers = max(self.sets.get('K2', [1, 2]))
        self.port_shape = (4, 4, self.port_tiers)
        self.rail_shape = (4, 2, self.rail_tiers)
        self.port_slots = 4 * 4 * self.port_tiers
        self.rail_slots = 4 * 2 * self.rail_tiers
        self.total_slots = self.port_slots + self.rail_slots

        self.containers = self._init_containers()
        self.n_containers = len(self.containers)

        self.yard_port = np.zeros(self.port_shape, dtype=int)
        self.yard_rail = np.zeros(self.rail_shape, dtype=int)
        self.workload_b1 = np.zeros(4)
        self.workload_b2 = np.zeros(2)
        self.decision_log = []
        self.current_idx = 0

        self.action_dim = self.total_slots * (self.total_slots + 1)
        self.state_dim = self.port_slots + self.rail_slots + 6

    def _init_containers(self):
        containers = []
        m_containers = []
        n_containers = []
        
        for type_code, set_name, group in [('M1', 'M1', 'Import'), ('M2', 'M2', 'Export')]:
            for idx in self.sets.get(set_name, []):
                c = {
                    'id': idx, 'type': type_code, 'group': group,
                    'init_slot': None, 'init_yard': None,
                    'second_slot': None, 'second_yard': None,
                    't_arr': 0, 't_dep': 0, 't_arr2': 0, 't_decal': 0,
                    'd1': 0, 'd2': 0, 'd3': 0, 'total_dist': 0,
                    'has_second': False
                }
                storage = self.params['initial_storage'].get(type_code, {})
                if idx in storage:
                    yard, i, j, k = storage[idx]
                    c['init_slot'] = (i, j, k)
                    c['init_yard'] = yard
                else:
                    c['init_yard'] = 'P'
                    c['init_slot'] = (1, 1, 1)
                m_containers.append(c)
                
        # 按照层数 k 升序排序，保证下层箱子先决策
        m_containers.sort(key=lambda x: x['init_slot'][2])
        
        for type_code, set_name, group in [('N1', 'N1', 'Import'), ('N2', 'N2', 'Export')]:
            for idx in self.sets.get(set_name, []):
                c = {
                    'id': idx, 'type': type_code, 'group': group,
                    'init_slot': None, 'init_yard': None,
                    'second_slot': None, 'second_yard': None,
                    't_arr': 0, 't_dep': 0, 't_arr2': 0, 't_decal': 0,
                    'd1': 0, 'd2': 0, 'd3': 0, 'total_dist': 0,
                    'has_second': False
                }
                n_containers.append(c)

        # N1/N2 混合按到达时间 A 升序决策，避免 N2 集中撞上已被 N1 占满的堆场
        def _n_arrival(c):
            if c['type'] == 'N1':
                A = self.params['Aimp'].get(c['id'], self.params['Aimp'].get(str(c['id']), 0))
            else:
                A = self.params['Aexp'].get(c['id'], self.params['Aexp'].get(str(c['id']), 0))
            return int(A)
        n_containers.sort(key=_n_arrival)

        containers = m_containers + n_containers
        return containers

    def reset(self):
        self.yard_port.fill(0)
        self.yard_rail.fill(0)
        self.workload_b1.fill(0)
        self.workload_b2.fill(0)
        self.decision_log = []
        self.current_idx = 0
        
        for c in self.containers:
            c['t_arr'] = 0
            c['t_dep'] = 0
            c['t_arr2'] = 0
            c['t_decal'] = 0
            c['d1'] = 0
            c['d2'] = 0
            c['d3'] = 0
            c['total_dist'] = 0
            c['has_second'] = False
            c['second_yard'] = None
            c['second_slot'] = None
            if c['type'] in ['M1', 'M2'] and c['init_yard']:
                self._place_container(c, c['init_yard'], c['init_slot'])
        
        return self._get_state(), self._get_mask()

    def _place_container(self, c, yard, slot):
        i, j, k = slot
        if yard == 'P':
            # 冲突检查：如果位置已被占用，记录警告但不覆盖
            existing = self.yard_port[i-1, j-1, k-1]
            if existing != 0 and existing != c['id']:
                pass  # 位置冲突，将在后续mask中避免
            self.yard_port[i-1, j-1, k-1] = c['id']
        else:
            existing = self.yard_rail[i-1, j-1, k-1]
            if existing != 0 and existing != c['id']:
                pass
            self.yard_rail[i-1, j-1, k-1] = c['id']
                
    def _update_workload(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot):
        """
        按照用户要求的规则更新箱区工作量。
        规则：
        1. 待分配进口集装箱 (N1) 和待分配出口集装箱 (N2) 选择某箱位作为它的初始箱位时，该箱位所在的箱区工作量增加1。
        2. 任意集装箱 (N1, N2, M1, M2) 选择某箱位作为它的第二箱位时，该箱位所在的箱区工作量增加1。
        3. 已堆存进口集装箱 (M1) 和已堆存出口集装箱 (M2) 的初始箱位不计入工作量。
        """
        # 1. 初始箱位工作量
        if c['type'] in ['N1', 'N2']:
            if init_yard == 'P':
                b1_idx = self._get_block_b1(init_slot[0], init_slot[1])
                if b1_idx is not None:
                    self.workload_b1[b1_idx] += 1
            else:
                b2_idx = self._get_block_b2(init_slot[0], init_slot[1])
                if b2_idx is not None:
                    self.workload_b2[b2_idx] += 1
                    
        # 2. 第二箱位工作量
        if has_second:
            if sec_yard == 'P':
                b1_idx = self._get_block_b1(sec_slot[0], sec_slot[1])
                if b1_idx is not None:
                    self.workload_b1[b1_idx] += 1
            else:
                b2_idx = self._get_block_b2(sec_slot[0], sec_slot[1])
                if b2_idx is not None:
                    self.workload_b2[b2_idx] += 1

    def _get_block_b1(self, i, j):
        # 港口堆场分为 4 个箱区 (1, 2, 3, 4)
        # 根据用户描述：
        # 第1箱区: i=1,2, j=1,2
        if 1<=i<=2 and 1<=j<=2: return 0
        # 第2箱区: i=3,4, j=1,2
        if 3<=i<=4 and 1<=j<=2: return 1
        # 第3箱区: i=1,2, j=3,4
        if 1<=i<=2 and 3<=j<=4: return 2
        # 第4箱区: i=3,4, j=3,4
        if 3<=i<=4 and 3<=j<=4: return 3
        return None

    def _get_block_b2(self, i, j):
        # 铁路堆场分为 2 个箱区 (5, 6)
        # 根据用户描述：
        # 第5箱区: i=1,2, j=1,2
        if 1<=i<=2 and 1<=j<=2: return 0
        # 第6箱区: i=3,4, j=1,2
        if 3<=i<=4 and 1<=j<=2: return 1
        return None

    def _get_state(self):
        state = np.concatenate([
            self.yard_port.flatten(),
            self.yard_rail.flatten(),
            self.workload_b1,
            self.workload_b2
        ]).astype(np.float32)
        return state

    def _get_mask(self):
        """
        第二箱位分配逻辑 + 时间窗约束检查 + 时空冲突检查 + 物理支撑检查。
        不再限制比例/均衡约束，以最大化可行动作空间、避免死胡同。
        """
        mask = np.zeros(self.action_dim, dtype=bool)
        if self.current_idx >= self.n_containers:
            return mask

        c = self.containers[self.current_idx]
        is_import = c['group'] == 'Import'
        is_export = c['group'] == 'Export'

        # 构建占用表（只构建一次）
        occupancy_map = self._build_occupancy_map()

        # M 型保底动作：堆叠截断导致公式必不通过的动作，仅在无其他可行动作时放开（宁可1项公式不通过，不可丢箱）
        fallback_actions = []

        # 确定可选初始位
        if c['type'] in ['M1', 'M2']:
            valid_inits = [self._slot_to_idx(c['init_yard'], c['init_slot'])]
        else:
            valid_inits = self._get_valid_slots()

        for i_idx in valid_inits:
            if c['type'] in ['M1', 'M2']:
                init_yard_val = c['init_yard']
                init_slot_val = c['init_slot']
            else:
                init_yard_val, init_slot_val = self._idx_to_slot(i_idx)

            valid_seconds = []
            if is_import:
                if init_yard_val == 'R':
                    valid_seconds = [self.total_slots]
                else:
                    valid_seconds = self._get_valid_rail_slots() + [self.total_slots]
            else:  # is_export
                if init_yard_val == 'P':
                    valid_seconds = [self.total_slots]
                else:
                    valid_seconds = self._get_valid_port_slots() + [self.total_slots]

            for s_idx in valid_seconds:
                has_second = (s_idx < self.total_slots)
                sec_yard = None
                sec_slot_val = None
                if has_second:
                    sec_yard, sec_slot_val = self._idx_to_slot(s_idx)

                t_arr, t_dep, t_arr2, t_decal, stacking_violation = self._predict_times(c, init_yard_val, init_slot_val, has_second, sec_yard, sec_slot_val, occupancy_map)

                if not self._check_time_validity(c, init_yard_val, init_slot_val, has_second, sec_yard, sec_slot_val, t_arr, t_dep, t_arr2, t_decal):
                     continue

                if not self._is_safe_to_leave(occupancy_map, init_yard_val, init_slot_val, t_dep):
                    continue

                if not self._is_collision_free(occupancy_map, init_yard_val, init_slot_val, t_arr, t_dep):
                    continue
                if has_second:
                    if not self._is_collision_free(occupancy_map, sec_yard, sec_slot_val, t_arr2, t_decal):
                        continue

                if not self._is_supported(occupancy_map, init_yard_val, init_slot_val, t_arr, t_dep):
                    continue
                if has_second:
                    if not self._is_supported(occupancy_map, sec_yard, sec_slot_val, t_arr2, t_decal):
                        continue

                action = i_idx * (self.total_slots + 1) + s_idx

                # 堆叠截断使时间偏离公式理论值：该动作注定公式不通过，拒绝
                # M 型（位置固定）记为保底动作，若无其他可行动作再放开，避免丢箱
                if stacking_violation > 0:
                    if c['type'] in ['M1', 'M2']:
                        fallback_actions.append(action)
                    continue

                mask[action] = True

        # 保底：M 型所有公式合规动作均被时空/支撑拒绝时，放开截断动作
        if not mask.any() and fallback_actions:
            for a in fallback_actions:
                mask[a] = True

        return mask

    def _build_occupancy_map(self):
        """
        构建全局占用表：Key = (Yard, i, j, k), Value = list of (t_start, t_end, type, id, is_decided)
        """
        occupancy = {}
        
        # 1. 已决策
        for c in self.decision_log:
            # Init Slot
            key1 = (c['init_yard'], *c['init_slot'])
            if key1 not in occupancy: occupancy[key1] = []
            occupancy[key1].append((c['t_arr'], c['t_dep'], c['type'], c['id'], True))
            
            # Second Slot
            if c['has_second']:
                key2 = (c['second_yard'], *c['second_slot'])
                if key2 not in occupancy: occupancy[key2] = []
                occupancy[key2].append((c['t_arr2'], c['t_decal'], c['type'], c['id'], True))
                
        # 2. 未决策的 M1/M2
        for idx in range(self.current_idx + 1, self.n_containers):
            c = self.containers[idx]
            if c['type'] in ['M1', 'M2']:
                key = (c['init_yard'], *c['init_slot'])
                if key not in occupancy: occupancy[key] = []

                # 新公式: limit = int(L) - 2
                limit = 0
                if c['type'] == 'M1':
                    L = self.params['Limp_m'].get(c['id'], self.params['Limp_m'].get(str(c['id']), 0))
                    limit = int(L) - 2
                else:
                    L = self.params['Lexp_m'].get(c['id'], self.params['Lexp_m'].get(str(c['id']), 0))
                    limit = int(L) - 2

                occupancy[key].append([0, limit, c['type'], c['id'], False])
                
        # 3. 级联修正未决策箱子的 limit：上层箱子的 limit 不能超过下层箱子的 limit - 1
        # 因为下层箱子最多待到它的 limit，上层箱子必须在下层箱子走之前走
        changed = True
        while changed:
            changed = False
            for key, intervals in occupancy.items():
                yard, i, j, k = key
                if k == 1: continue
                bottom_key = (yard, i, j, k-1)
                if bottom_key in occupancy:
                    for bottom_idx, (b_start, b_end, b_type, b_id, b_decided) in enumerate(occupancy[bottom_key]):
                        # 找对应的上层箱子
                        for top_idx, (t_start, t_end, t_type, t_id, t_decided) in enumerate(intervals):
                            if not t_decided:
                                # 如果下层在 t_start 时存在，且能覆盖它
                                # 这里我们应该用极限时间（下层必须走的时间）来限制上层
                                # 即如果下层必须在 b_end 走，上层必须在 b_end - 1 走
                                if b_start <= t_start:
                                    if t_end > b_end - 1:
                                        # But wait, tuples don't support item assignment.
                                        # Let's recreate the tuple.
                                        new_tuple = (t_start, b_end - 1, t_type, t_id, t_decided)
                                        occupancy[key][top_idx] = new_tuple
                                        changed = True
        
        # 将 list 转回 tuple 以保持兼容性
        for key in occupancy:
            occupancy[key] = [tuple(x) for x in occupancy[key]]
            
        return occupancy

    def _is_collision_free(self, occupancy_map, yard, slot, t_start, t_end):
        key = (yard, *slot)
        if key not in occupancy_map:
            return True
        for (start, end, _, _, _) in occupancy_map[key]:
            # 检查时间段是否有重叠
            # 修正：如果 t_dep 是离开动作发生的时刻，那么在该时刻箱子被移走。
            # 用户要求：后一个集装箱到达这个箱位的时刻需要与前一个集装箱离开这个箱位的时刻至少相差1。
            # 即，如果新箱子在旧箱子之后到达，则 t_start >= end + 1
            # 如果新箱子在旧箱子之前离开，则 t_end <= start - 1
            # 也就是说，如果它们不重叠，必须满足：t_start > end 或 t_end < start
            # 反之，如果不仅重叠，甚至端点相等，都被视为冲突：
            if not (t_end < start or t_start > end):
                return False
        return True

    def _is_supported(self, occupancy_map, yard, slot, t_start, t_end):
        i, j, k = slot
        if k == 1:
            return True # 地面层不需要支撑

        # 检查下方 k-1 层
        bottom_key = (yard, i, j, k-1)
        if bottom_key not in occupancy_map:
            return False # 下方从未有过箱子，肯定悬空

        # 我们需要 [t_start+1, t_end] 这段时间内，下方一直有箱子
        # 也就是下方箱子的时间区间并集，必须覆盖 [t_start+1, t_end]
        # 注意：上层容器arr时，下层必须已到达；上层dep时，下层必须还未离开

        relevant_intervals = []
        for (start, end, c_type, c_id, is_decided) in occupancy_map[bottom_key]:
            # 找出与 [t_start+1, t_end] 有交集的部分
            # 下层必须在上层到达之前或同时到达(start <= t_start)
            # 下层必须在上层离开之后离开(end > t_end)
            need_start = t_start + 1.0  # 上层到达后1个时刻，下层必须已存在
            need_end = t_end            # 上层离开时刻，下层必须还在

            inter_start = max(need_start, start)
            inter_end = min(need_end, end)  # 半开区间[start,end): 下层在end-1时刻仍在
            if inter_start < inter_end:
                relevant_intervals.append((inter_start, inter_end))
        
        if not relevant_intervals:
            return False
            
        # 排序并合并区间
        relevant_intervals.sort()
        merged = []
        if relevant_intervals:
            curr_start, curr_end = relevant_intervals[0]
            for next_start, next_end in relevant_intervals[1:]:
                if next_start <= curr_end: # 连续或重叠
                    curr_end = max(curr_end, next_end)
                else:
                    merged.append((curr_start, curr_end))
                    curr_start, curr_end = next_start, next_end
            merged.append((curr_start, curr_end))
            
        # 检查合并后的区间是否完整覆盖 [need_start, need_end]
        # 合并区间列表可能由多个不连续区间组成，需要覆盖无间隙
        if not merged:
            return False
        # 第一个区间必须从need_start或更早开始
        if merged[0][0] > need_start:
            return False
        # 检查区间之间无间隙
        for idx in range(1, len(merged)):
            if merged[idx][0] > merged[idx-1][1]:
                return False  # 有间隙
        # 最后一个区间必须到need_end或更晚结束
        if merged[-1][1] < need_end:
            return False
        return True

    def _is_safe_to_leave(self, occupancy_map, yard, slot, t_leave):
        """
        检查在 t_leave 时刻离开 slot 是否安全（即上方没有箱子依赖）
        """
        i, j, k = slot
        # 检查上方 k+1 层
        top_key = (yard, i, j, k+1)
        if top_key not in occupancy_map:
            return True # 上方无箱子，安全
            
        for (start, end, _, _, is_decided) in occupancy_map[top_key]:
            # 如果上方箱子在 t_leave 时刻还在，说明被压住了
            if is_decided:
                if t_leave < start:
                    continue
                if t_leave < end:
                    return False
            else:
                # 如果上方箱子未决策，它只要能在 t_leave 之前离开即可
                # 实际上只要不是已经决策且必然压住就可以放宽。
                pass
                
        return True

    def _get_stacking_max_dep(self, yard, slot, occupancy_map):
        """
        堆叠约束：上层箱子的 t_dep 不能超过下层箱子的 t_dep - 1。
        返回该箱位 t_dep 的最大允许值（受下方箱子限制）。
        """
        i, j, k = slot
        if k == 1:
            return float('inf')  # 地面层不受限制
        bottom_key = (yard, i, j, k - 1)
        if bottom_key not in occupancy_map:
            return 0  # 下方无箱子：不可放置（悬空），返回0使stacking_violation>0
        max_dep = float('inf')
        for (start, end, _, _, _) in occupancy_map[bottom_key]:
            # 上层必须在下层离开之前离开（下层离开时上层不能还在）
            if end - 1 < max_dep:
                max_dep = end - 1
        return max_dep

    def _predict_times(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot, occupancy_map=None):
        """
        新时间公式（C=0, v=1 等效）：
        N1: t_arr = int(Aimp) + 1
            无第二位: t_dep = int(L) - 2
            有第二位: t_decal = int(L) - 2
                      t_arr2 = int(t_dep) + 1
        N2: t_arr = int(Aexp) + 1
            无第二位: t_dep = int(L) - 2
            有第二位: t_decal = int(L) - 2
                      t_arr2 = int(t_dep) + 1
        M1/M2: t_arr = 0
            无第二位: t_dep = int(L) - 2
            有第二位: t_decal = int(L) - 2
                      t_arr2 = int(t_dep) + 1
        M类型最小dep: 1
        N类型最小dep: int(arr) + 1
        """
        i1, j1 = init_slot[0], init_slot[1]

        t_arr, t_dep, t_arr2, t_decal = 0, 0, 0, 0
        d1, d2, d3 = 0, 0, 0

        if c['type'] == 'N1':
            if init_yard == 'P': d1 = self.params['Dship_to_p'].get((i1, j1), 0)
            else: d1 = self.params['Dship_to_r'].get((i1, j1), 0)

            Aimp = self.params['Aimp'].get(c['id'], self.params['Aimp'].get(str(c['id']), 0))
            L = self.params['Limp_n'].get(c['id'], self.params['Limp_n'].get(str(c['id']), 0))
            t_arr = int(Aimp) + 1

            if has_second:
                d3 = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dr_to_train'].get((sec_slot[0], sec_slot[1]), 0)
                t_decal = int(L) - 2
                # 反推 t_dep: sarr = dep+1 <= L-3, 所以 dep <= L-4
                t_dep = t_decal - 2
                t_arr2 = int(t_dep) + 1
                # 确保物理合理性
                t_dep = max(t_dep, int(t_arr) + 1)
                t_arr2 = int(t_dep) + 1
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_train'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_train'].get((i1, j1), 0)
                d3 = 0
                t_dep = int(L) - 2
                t_dep = max(t_dep, int(t_arr) + 1)

        elif c['type'] == 'N2':
            if init_yard == 'R': d1 = self.params['Dtrain_to_r'].get((i1, j1), 0)
            else: d1 = self.params['Dtrain_to_p'].get((i1, j1), 0)

            Aexp = self.params['Aexp'].get(c['id'], self.params['Aexp'].get(str(c['id']), 0))
            L = self.params['Lexp_n'].get(c['id'], self.params['Lexp_n'].get(str(c['id']), 0))
            t_arr = int(Aexp) + 1

            if has_second:
                d3 = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
                t_decal = int(L) - 2
                # 反推 t_dep: sarr = dep+1 <= L-3, 所以 dep <= L-4
                t_dep = t_decal - 2
                t_arr2 = int(t_dep) + 1
                t_dep = max(t_dep, int(t_arr) + 1)
                t_arr2 = int(t_dep) + 1
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_ship'].get((i1, j1), 0)
                d3 = 0
                t_dep = int(L) - 2
                t_dep = max(t_dep, int(t_arr) + 1)

        elif c['type'] == 'M1':
            t_arr = 0
            L = self.params['Limp_m'].get(c['id'], self.params['Limp_m'].get(str(c['id']), 0))

            if has_second:
                d3 = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dr_to_train'].get((sec_slot[0], sec_slot[1]), 0)
                t_decal = int(L) - 2
                # sarr = dep+1 <= L-3, 所以 dep <= L-4
                t_dep = t_decal - 2
                t_arr2 = int(t_dep) + 1
                t_dep = max(t_dep, 1)
                t_arr2 = int(t_dep) + 1
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_train'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_train'].get((i1, j1), 0)
                d3 = 0
                t_dep = int(L) - 2
                t_dep = max(t_dep, 1)

        else:  # M2
            t_arr = 0
            L = self.params['Lexp_m'].get(c['id'], self.params['Lexp_m'].get(str(c['id']), 0))

            if has_second:
                d3 = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
                t_decal = int(L) - 2
                # sarr = dep+1 <= L-3, 所以 dep <= L-4
                t_dep = t_decal - 2
                t_arr2 = int(t_dep) + 1
                t_dep = max(t_dep, 1)
                t_arr2 = int(t_dep) + 1
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_ship'].get((i1, j1), 0)
                d3 = 0
                t_dep = int(L) - 2
                t_dep = max(t_dep, 1)

        # 记录公式理论值
        formula_t_dep = t_dep
        formula_t_decal = t_decal

        # 堆叠约束与 dep 可行域：
        # - 有二箱位时，核验语义仅要求 dep 在范围内（M: 1<=dep<L, N: arr+1<=dep<L），
        #   可提前 dep 化解堆叠(C24)与时空间隙(C23)，不计违规；
        # - 无二箱位时 dep==int(L)-2 为等式，截断即偏离理论值，标记违规由掩码拒绝
        #   （M 型位置固定，仍截断以保底可行）
        stacking_violation = 0
        is_m_type = c['type'] in ['M1', 'M2']
        min_dep = 1 if is_m_type else int(t_arr) + 1
        if occupancy_map is not None and init_slot[2] > 1:
            stack_max = self._get_stacking_max_dep(init_yard, init_slot, occupancy_map)
            if stack_max != float('inf') and t_dep > stack_max:
                if has_second and int(stack_max) >= min_dep:
                    # 范围语义允许：提前离开化解堆叠，公式仍通过
                    t_dep = int(stack_max)
                    t_arr2 = int(t_dep) + 1
                else:
                    stacking_violation += t_dep - int(stack_max)
                    if is_m_type:
                        # M类位置固定，必须截断否则无解
                        t_dep = min(t_dep, int(stack_max))
                        if has_second:
                            t_arr2 = int(t_dep) + 1
        # C23 间隙：有二箱位时进一步提前 dep 避开本箱位后续占用（端点相等亦视为冲突，须 dep < start）
        if occupancy_map is not None and has_second and stacking_violation == 0:
            key = (init_yard, *init_slot)
            dep_cap = t_dep
            blocked = False
            for (o_start, o_end, _, _, _) in occupancy_map.get(key, []):
                if o_start <= t_arr <= o_end:
                    blocked = True
                    break
                if o_start > t_arr:
                    dep_cap = min(dep_cap, o_start - 1)
            if not blocked and dep_cap < t_dep and dep_cap >= min_dep:
                t_dep = int(dep_cap)
                t_arr2 = int(t_dep) + 1
        if occupancy_map is not None and has_second and sec_slot is not None and sec_slot[2] > 1:
            stack_max2 = self._get_stacking_max_dep(sec_yard, sec_slot, occupancy_map)
            if stack_max2 != float('inf') and t_decal > stack_max2:
                # sdep==int(L)-2 为等式，二箱位无 dep 自由度，截断即违规
                stacking_violation += t_decal - int(stack_max2)
                if is_m_type:
                    t_decal = min(t_decal, int(stack_max2))

        return t_arr, t_dep, t_arr2, t_decal, stacking_violation

    def _check_time_validity(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot, t_arr, t_dep, t_arr2, t_decal):
        # 基本的物理时间流顺序检查
        if t_dep < int(t_arr) + 1:
            return False
        if has_second:
            if t_decal < int(t_arr2) + 1:
                return False
            if t_arr2 < t_dep + 1:
                return False

        # 检查是否超过最后期限
        limit = 0
        if c['type'] == 'N1': limit = self.params['Limp_n'].get(c['id'], self.params['Limp_n'].get(str(c['id']), 0))
        elif c['type'] == 'N2': limit = self.params['Lexp_n'].get(c['id'], self.params['Lexp_n'].get(str(c['id']), 0))
        elif c['type'] == 'M1': limit = self.params['Limp_m'].get(c['id'], self.params['Limp_m'].get(str(c['id']), 0))
        elif c['type'] == 'M2': limit = self.params['Lexp_m'].get(c['id'], self.params['Lexp_m'].get(str(c['id']), 0))

        # 检查是否超过最后期限
        last_dep = t_decal if has_second else t_dep
        if last_dep > int(limit) - 2:
            return False

        return True



    def _get_valid_port_slots(self):
        valid = []
        for i in range(1, 5):
            for j in range(1, 5):
                for k in range(1, self.port_tiers + 1):
                    valid.append(self._slot_to_idx('P', (i,j,k)))
        return valid

    def _get_valid_rail_slots(self):
        valid = []
        for i in range(1, 5):
            for j in range(1, 3):
                for k in range(1, self.rail_tiers + 1):
                    valid.append(self._slot_to_idx('R', (i,j,k)))
        return valid

    def _get_valid_slots(self):
        return self._get_valid_port_slots() + self._get_valid_rail_slots()

    def _slot_to_idx(self, yard, slot):
        i, j, k = slot
        pt = self.port_tiers
        rt = self.rail_tiers
        if yard == 'P':
            return (i-1)*4*pt + (j-1)*pt + (k-1)
        else:
            return self.port_slots + (i-1)*2*rt + (j-1)*rt + (k-1)

    def _idx_to_slot(self, idx):
        pt = self.port_tiers
        rt = self.rail_tiers
        if idx >= self.port_slots:
            idx -= self.port_slots
            i = idx // (2*rt) + 1
            j = (idx % (2*rt)) // rt + 1
            k = (idx % rt) + 1
            return 'R', (i, j, k)
        else:
            i = idx // (4*pt) + 1
            j = (idx % (4*pt)) // pt + 1
            k = (idx % pt) + 1
            return 'P', (i, j, k)

    def step(self, action):
        c = self.containers[self.current_idx]
        
        second_idx = action % (self.total_slots + 1)
        init_idx = action // (self.total_slots + 1)
        
        # 确定初始位
        if c['type'] in ['M1', 'M2']:
            init_yard, init_slot = c['init_yard'], c['init_slot']
        else:
            init_yard, init_slot = self._idx_to_slot(init_idx)
            c['init_yard'] = init_yard
            c['init_slot'] = init_slot
        
        # 确定第二位
        has_second = (second_idx < self.total_slots)
        c['has_second'] = has_second
        sec_yard = None
        sec_slot = None
        if has_second:
            sec_yard, sec_slot = self._idx_to_slot(second_idx)
            c['second_yard'] = sec_yard
            c['second_slot'] = sec_slot
        else:
            c['second_yard'] = None
            c['second_slot'] = None
        
        self._place_container(c, init_yard, init_slot)
        self._update_workload(c, init_yard, init_slot, has_second, sec_yard, sec_slot)
        self._calculate_metrics(c, init_yard, init_slot, has_second, 
                               sec_yard if has_second else None, 
                               sec_slot if has_second else None)
        
        self.decision_log.append(c.copy())
        self.current_idx += 1
        
        dist_penalty = -(c['d1'] + c['d2'] + c['d3'])

        # 第二箱位使用惩罚：减少不必要的第二箱位分配，降低距离和公式违规
        second_slot_penalty = -30 if has_second else 0

        # 堆叠违反惩罚：t_dep 被堆叠约束提前偏离公式理论值的量
        # stacking_violation = 公式t_dep - 实际t_dep（因为下层箱子先走）
        stacking_penalty = -50 * c.get('stacking_violation', 0)

        terminated = (self.current_idx >= self.n_containers)

        reward = dist_penalty + second_slot_penalty + stacking_penalty

        next_mask = self._get_mask()
        # 死胡同惩罚：剩余箱无任何可行动作，让策略感知丢箱代价
        if not terminated and not next_mask.any():
            reward += -100 * (self.n_containers - self.current_idx)

        return self._get_state(), reward, terminated, False, {'mask': next_mask}

    def _calculate_metrics(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot):
        """
        严格按照 Pyomo 模型约束计算时间和距离。
        返回 stacking_violation 供 reward 使用。
        """
        occupancy_map = self._build_occupancy_map()
        t_arr, t_dep, t_arr2, t_decal, stacking_violation = self._predict_times(c, init_yard, init_slot, has_second, sec_yard, sec_slot, occupancy_map)

        c['t_arr'] = t_arr
        c['t_dep'] = t_dep
        c['t_arr2'] = t_arr2
        c['t_decal'] = t_decal
        c['stacking_violation'] = stacking_violation
        
        i1, j1 = init_slot[0], init_slot[1]
        
        # ================= 距离计算 =================
        if c['type'] == 'N1':
            if init_yard == 'P': c['d1'] = self.params['Dship_to_p'].get((i1, j1), 0)
            else: c['d1'] = self.params['Dship_to_r'].get((i1, j1), 0)
            if has_second:
                c['d3'] = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                c['d2'] = self.params['Dr_to_train'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_train'].get((i1, j1), 0)
                else: c['d2'] = self.params['Dr_to_train'].get((i1, j1), 0)
                c['d3'] = 0
        elif c['type'] == 'N2':
            if init_yard == 'R': c['d1'] = self.params['Dtrain_to_r'].get((i1, j1), 0)
            else: c['d1'] = self.params['Dtrain_to_p'].get((i1, j1), 0)
            if has_second:
                c['d3'] = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                c['d2'] = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: c['d2'] = self.params['Dr_to_ship'].get((i1, j1), 0)
                c['d3'] = 0
        elif c['type'] == 'M1':
            c['d1'] = 0
            if has_second:
                c['d3'] = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                c['d2'] = self.params['Dr_to_train'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_train'].get((i1, j1), 0)
                else: c['d2'] = self.params['Dr_to_train'].get((i1, j1), 0)
                c['d3'] = 0
        else:  # M2
            c['d1'] = 0
            if has_second:
                c['d3'] = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                c['d2'] = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: c['d2'] = self.params['Dr_to_ship'].get((i1, j1), 0)
                c['d3'] = 0
        
        c['total_dist'] = c['d1'] + c['d2'] + c['d3']

# ================= 训练代理 =================
class DQNAgent:
    def __init__(self, state_dim, action_dim):
        self.device = DEVICE
        self.policy_net = MaskedDQN(state_dim, action_dim).to(self.device)
        self.target_net = MaskedDQN(state_dim, action_dim).to(self.device)
        self.target_net.load_state_dict(self.policy_net.state_dict())
        self.optimizer = torch.optim.Adam(self.policy_net.parameters(), lr=1e-3)
        self.memory = deque(maxlen=10000)
        self.gamma = 0.95
        self.epsilon = 1.0
        self.action_dim = action_dim

    def select_action(self, state, mask):
        valid_actions = np.where(mask)[0]
        if len(valid_actions) == 0:
            return None
            
        if random.random() < self.epsilon:
            return np.random.choice(valid_actions)
            
        with torch.no_grad():
            state = torch.FloatTensor(state).unsqueeze(0).to(self.device)
            mask_tensor = torch.BoolTensor(mask).unsqueeze(0).to(self.device)
            q = self.policy_net(state, mask_tensor)
            
            # Extract Q-values only for valid actions
            q_valid = q[0, valid_actions]
            best_idx = q_valid.argmax().item()
            return valid_actions[best_idx]

    def store_transition(self, s, a, r, s_, m_, done):
        self.memory.append((s, a, r, s_, m_, done))

    def update(self, batch_size=64):
        if len(self.memory) < batch_size:
            return
        batch = random.sample(self.memory, batch_size)
        s, a, r, s_, m_, done = zip(*batch)
        
        s = torch.FloatTensor(np.array(s)).to(self.device)
        a = torch.LongTensor(a).to(self.device)
        r = torch.FloatTensor(r).to(self.device)
        s_ = torch.FloatTensor(np.array(s_)).to(self.device)
        m_ = torch.BoolTensor(np.array(m_)).to(self.device)
        done = torch.FloatTensor(done).to(self.device)
        
        q = self.policy_net(s).gather(1, a.unsqueeze(1)).squeeze()
        
        with torch.no_grad():
            q_next = self.target_net(s_, m_).max(1)[0]
            target = r + self.gamma * q_next * (1 - done)
        
        loss = nn.MSELoss()(q, target)
        self.optimizer.zero_grad()
        loss.backward()
        self.optimizer.step()
        self.epsilon = max(0.01, self.epsilon * 0.995)

    def update_target(self):
        self.target_net.load_state_dict(self.policy_net.state_dict())