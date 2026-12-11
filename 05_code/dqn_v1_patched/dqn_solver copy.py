import torch
import torch.nn as nn
import numpy as np
import random
from collections import deque

# ================= 配置 =================
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
PORT_SHAPE = (4, 4, 2)
RAIL_SHAPE = (4, 2, 2)
PORT_SLOTS = 4 * 4 * 2
RAIL_SLOTS = 4 * 2 * 2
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
        
        self.containers = self._init_containers()
        self.n_containers = len(self.containers)
        
        self.yard_port = np.zeros(PORT_SHAPE, dtype=int)
        self.yard_rail = np.zeros(RAIL_SHAPE, dtype=int)
        self.workload_b1 = np.zeros(4)
        self.workload_b2 = np.zeros(2)
        self.decision_log = []
        self.current_idx = 0
        
        self.action_dim = TOTAL_SLOTS * (TOTAL_SLOTS + 1)
        self.state_dim = PORT_SLOTS + RAIL_SLOTS + 6
        
        print("\n[环境初始化] 集装箱初始位置：")
        for c in self.containers:
            if c['type'] in ['M1', 'M2']:
                print(f"  {c['type']}{c['id']}: 初始位置={c['init_yard']}{c['init_slot']}")

    def _init_containers(self):
        containers = []
        for type_code, set_name, group in [('N1', 'N1', 'Import'), ('N2', 'N2', 'Export'), 
                                           ('M1', 'M1', 'Import'), ('M2', 'M2', 'Export')]:
            for idx in self.sets.get(set_name, []):
                c = {
                    'id': idx, 'type': type_code, 'group': group,
                    'init_slot': None, 'init_yard': None,
                    'second_slot': None, 'second_yard': None,
                    't_arr': 0, 't_dep': 0, 't_arr2': 0, 't_decal': 0,
                    'd1': 0, 'd2': 0, 'd3': 0, 'total_dist': 0,
                    'has_second': False
                }
                if type_code in ['M1', 'M2']:
                    storage = self.params['initial_storage'].get(type_code, {})
                    if idx in storage:
                        yard, i, j, k = storage[idx]
                        c['init_slot'] = (i, j, k)
                        c['init_yard'] = yard
                    else:
                        c['init_yard'] = 'P'
                        c['init_slot'] = (1, 1, 1)
                containers.append(c)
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
            self.yard_port[i-1, j-1, k-1] = c['id']
            # b1_idx = self._get_block_b1(i, j)
            # if b1_idx is not None:
            #     self.workload_b1[b1_idx] += 1
        else:
            self.yard_rail[i-1, j-1, k-1] = c['id']
            # b2_idx = self._get_block_b2(i, j)
            # if b2_idx is not None:
            #     self.workload_b2[b2_idx] += 1
                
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
        【关键修复】第二箱位分配逻辑（严格遵循 Con14, Con22, Con54, Con62）
        以及时间窗约束检查、时空冲突检查、物理支撑检查
        """
        mask = np.zeros(self.action_dim, dtype=bool)
        if self.current_idx >= self.n_containers:
            return mask
        
        c = self.containers[self.current_idx]
        is_import = c['group'] == 'Import'
        is_export = c['group'] == 'Export'
        
        # 构建占用表（只构建一次）
        occupancy_map = self._build_occupancy_map()
        
        # 【关键修复 1】确定可选初始位
        if c['type'] in ['M1', 'M2']:
            init_yard = c['init_yard']
            init_slot = c['init_slot']
            valid_inits = [self._slot_to_idx(init_yard, init_slot)]
        else:
            valid_inits = self._get_valid_slots() # 这里的 valid 只是物理存在，还需要检查时空
            
            # 【新增】基于比例参数 g 的硬性掩码过滤
            if c['type'] in ['N1', 'N2']:
                total_n1 = sum(1 for cont in self.containers if cont['type'] == 'N1')
                total_n2 = sum(1 for cont in self.containers if cont['type'] == 'N2')
                n1_rail, n1_port = 0, 0
                n2_near, n2_other = 0, 0
                assigned_n1, assigned_n2 = 0, 0
                
                for dec_c in self.decision_log:
                    if dec_c['type'] == 'N1':
                        assigned_n1 += 1
                        if dec_c['init_yard'] == 'R': n1_rail += 1
                        else: n1_port += 1
                    elif dec_c['type'] == 'N2':
                        assigned_n2 += 1
                        if dec_c['init_yard'] == 'R': n2_other += 1
                        else:
                            if dec_c['init_slot'][1] in [1, 2]: n2_near += 1
                            else: n2_other += 1
                            
                rem_n1 = total_n1 - assigned_n1
                rem_n2 = total_n2 - assigned_n2
                
                import math
                filtered_inits = []
                for i_idx in valid_inits:
                    i_yard, i_slot = self._idx_to_slot(i_idx)
                    is_valid = True
                    
                    if c['type'] == 'N1':
                        # 为了避免后期铁路堆场无空位导致死胡同，我们提前强制满足比例
                        req_rail = math.ceil(total_n1 * self.g / (1 + self.g))
                        if n1_rail < req_rail and i_yard == 'P':
                            is_valid = False
                                
                    elif c['type'] == 'N2':
                        # 同理，提前强制出口箱满足近海港口比例
                        req_near = math.ceil(total_n2 * self.g / (1 + self.g))
                        is_other = (i_yard == 'R' or (i_yard == 'P' and i_slot[1] in [3, 4]))
                        if n2_near < req_near and is_other:
                            is_valid = False
                                
                    if is_valid:
                        filtered_inits.append(i_idx)
                
                # 我们保留一个备份，以便在严格过滤导致死胡同（mask全为False）时回退
                original_valid_inits = valid_inits.copy()
                if len(filtered_inits) > 0:
                    valid_inits = filtered_inits
            else:
                original_valid_inits = valid_inits.copy()

        # 定义一个内部函数来生成 mask
        def _build_mask_for_inits(inits_to_check):
            temp_mask = np.zeros(self.action_dim, dtype=bool)
            for i_idx in inits_to_check:
                if c['type'] in ['M1', 'M2']:
                    init_yard_val = c['init_yard']
                    init_slot_val = c['init_slot']
                else:
                    init_yard_val, init_slot_val = self._idx_to_slot(i_idx)
                
                valid_seconds = []
                if is_import:
                    if init_yard_val == 'R':
                        valid_seconds = [TOTAL_SLOTS]
                    else:
                        valid_seconds = self._get_valid_rail_slots() + [TOTAL_SLOTS]
                else:  # is_export
                    if init_yard_val == 'P':
                        valid_seconds = [TOTAL_SLOTS]
                    else:
                        valid_seconds = self._get_valid_port_slots() + [TOTAL_SLOTS]
                
                for s_idx in valid_seconds:
                    has_second = (s_idx < TOTAL_SLOTS)
                    sec_yard = None
                    sec_slot_val = None
                    if has_second:
                        sec_yard, sec_slot_val = self._idx_to_slot(s_idx)

                    t_arr, t_dep, t_arr2, t_decal = self._predict_times(c, init_yard_val, init_slot_val, has_second, sec_yard, sec_slot_val, occupancy_map)

                    if not self._check_time_validity(c, init_yard_val, init_slot_val, has_second, sec_yard, sec_slot_val, t_dep, t_decal):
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

                    action = i_idx * (TOTAL_SLOTS + 1) + s_idx
                    temp_mask[action] = True
            return temp_mask
        
        # 1. 尝试使用过滤后的（满足比例约束的）inits
        mask = _build_mask_for_inits(valid_inits)
        
        # 2. 如果没有任何合法动作（死胡同），则回退到不过滤的版本
        if not np.any(mask) and c['type'] in ['N1', 'N2']:
            mask = _build_mask_for_inits(original_valid_inits)
            
        return mask

    def _build_occupancy_map(self):
        """
        构建全局占用表：Key = (Yard, i, j, k), Value = list of (t_start, t_end, type, id)
        包含：
        1. self.decision_log 中的已决策集装箱
        2. self.containers 中尚未决策的 M1/M2 集装箱 (视为静态障碍，时间 0 -> Limit)
        """
        occupancy = {}
        
        # 1. 已决策
        for c in self.decision_log:
            # Init Slot
            key1 = (c['init_yard'], *c['init_slot'])
            if key1 not in occupancy: occupancy[key1] = []
            occupancy[key1].append((c['t_arr'], c['t_dep'], c['type'], c['id']))
            
            # Second Slot
            if c['has_second']:
                key2 = (c['second_yard'], *c['second_slot'])
                if key2 not in occupancy: occupancy[key2] = []
                occupancy[key2].append((c['t_arr2'], c['t_decal'], c['type'], c['id']))
                
        # 2. 未决策的 M1/M2
        for idx in range(self.current_idx + 1, self.n_containers):
            c = self.containers[idx]
            if c['type'] in ['M1', 'M2']:
                key = (c['init_yard'], *c['init_slot'])
                if key not in occupancy: occupancy[key] = []
                
                # 更保守的预估：M类箱子最早可能离开的时间
                # 但是为了防止上层箱子把它压到超时，我们需要给出它能承受的**绝对最晚离开时间**
                # 这样如果上层箱子的离开时间比这个绝对最晚时间还晚，_is_supported 就会报错
                limit = 0
                if c['type'] == 'M1': 
                    limit = self.params['Limp_m'][c['id']]
                    d2 = self.params['Dp_to_train'].get((c['init_slot'][0], c['init_slot'][1]), 0) if c['init_yard'] == 'P' else 0
                    limit = limit - self.C - 1 - d2 / self.v
                else: 
                    limit = self.params['Lexp_m'][c['id']]
                    d2 = self.params['Dp_to_ship'].get((c['init_slot'][0], c['init_slot'][1]), 0) if c['init_yard'] == 'P' else self.params['Dr_to_ship'].get((c['init_slot'][0], c['init_slot'][1]), 0)
                    limit = limit - self.C - 1 - d2 / self.v
                
                # M1/M2 初始就在，t_arr=0.
                occupancy[key].append((0, limit, c['type'], c['id']))
                
        return occupancy

    def _is_collision_free(self, occupancy_map, yard, slot, t_start, t_end):
        key = (yard, *slot)
        if key not in occupancy_map:
            return True
        for (start, end, _, _) in occupancy_map[key]:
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
        
        # 我们需要 [t_start, t_end] 这段时间内，下方一直有箱子
        # 也就是下方箱子的时间区间并集，必须包含 [t_start, t_end]
        
        relevant_intervals = []
        for (start, end, c_type, c_id) in occupancy_map[bottom_key]:
            # 【修复】：下层箱子的离开时间必须 > 上层箱子的离开时间 (t_end)
            # 所以只有当 end > t_end 时，这个支撑才算有效（或者至少能提供到 end 的支撑）
            # 但是，如果 end <= t_end，说明它提前走了，或者同时走，这是不允许的
            
            # 【修复】：如果下层是未决策的 M 类箱子，它的 end 是保守估计的 limit
            # 如果上层的 t_end >= limit，说明上层需要它待到 limit 或更久
            # 但这会迫使下层箱子在未来的决策中违背自己的 Lexp/Limp，导致无法找到合法动作
            # 所以，如果 t_end >= limit，我们认为下层无法提供足够长的支撑
            
            # 【关键修改】：上层的离开时间必须严格早于下层的极限离开时间
            # 即 t_end < end
            if t_end >= end:
                # 无法提供足够的支撑，直接忽略这个区间
                continue
                
            # 【关键修改】：到达时间也不能同时
            # 即 t_start > start (除非 start==0)
            if start != 0 and t_start <= start:
                continue

            # 找出与 [t_start, t_end] 有交集的部分
            inter_start = max(t_start, start)
            inter_end = min(t_end, end)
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
            
        # 检查合并后的区间是否覆盖 [t_start, t_end]
        if len(merged) == 1 and merged[0][0] == t_start and merged[0][1] == t_end:
            return True
            
        return False

    def _is_safe_to_leave(self, occupancy_map, yard, slot, t_leave):
        """
        检查在 t_leave 时刻离开 slot 是否安全（即上方没有箱子依赖）
        """
        i, j, k = slot
        # 检查上方 k+1 层
        top_key = (yard, i, j, k+1)
        if top_key not in occupancy_map:
            return True # 上方无箱子，安全
            
        for (start, end, _, _) in occupancy_map[top_key]:
            # 上方箱子存在区间 [start, end]
            
            # 如果我们离开的时间 t_leave < start，说明我们在它来之前就走了
            # 这是安全的，因为我们没有承载它。
            # 【修复】：不能等于 start，因为不能同时到达/离开
            if t_leave < start:
                continue
                
            # 如果我们在它来了之后才走（t_leave >= start）
            # 我们必须等到它走之后才能走（t_leave > end）
            # 也就是说，我们的离开时间不能早于它的离开时间，也不能同时离开
            if t_leave <= end:
                return False
                
        return True

    def _predict_times(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot, occupancy_map=None):
        # 简单的逻辑复用，直接计算
        # 注意：这里需要一份 params 的引用，以及 C, v 等常量
        # 为了避免代码重复，可以调用辅助模块，或者直接写在这里
        # 由于 self 已经有了所有参数，直接计算即可
        
        i1, j1 = init_slot[0], init_slot[1]
        
        t_arr, t_dep, t_arr2, t_decal = 0, 0, 0, 0
        d1, d2, d3 = 0, 0, 0
        
        # 为了支持上方的箱子，我们需要知道我们至少要待到什么时候
        # 【修复】：现在我们规定上层箱子走后，下层才能走，所以我们必须待到 end 之后，即 end + 1
        min_dep_required = 0
        if occupancy_map:
            top_key = (init_yard, init_slot[0], init_slot[1], init_slot[2]+1)
            if top_key in occupancy_map:
                for (_, end, _, _) in occupancy_map[top_key]:
                    if end + 1 > min_dep_required:
                        min_dep_required = end + 1
        
        if c['type'] == 'N1':
            if init_yard == 'P': d1 = self.params['Dship_to_p'].get((i1, j1), 0)
            else: d1 = self.params['Dship_to_r'].get((i1, j1), 0)
            
            if has_second:
                d3 = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = 0
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_train'].get((i1, j1), 0)
                else: d2 = 0
                d3 = 0
            
            t_arr = int(self.params['Aimp'][c['id']] + d1 / self.v + 2 * self.C)
            limp = self.params['Limp_n'][c['id']]
            
            if has_second:
                t_decal = int(limp - self.C - 1)
                t_arr2 = int(t_decal - self.C - d3 / self.v)
                t_dep = int(t_arr2 - self.C - d3 / self.v)
                t_dep = max(t_dep, int(t_arr + self.C + 1), min_dep_required)
                t_arr2 = max(t_arr2, int(t_dep + self.C + d3 / self.v))
                t_decal = max(t_decal, int(t_arr2 + self.C + 1))
            else:
                t_dep = int(limp - self.C - 1 - d2 / self.v)
                t_dep = max(t_dep, int(t_arr + self.C + 1), min_dep_required)
                
        elif c['type'] == 'N2':
            if init_yard == 'R': d1 = 0
            else: d1 = self.params['Dtrain_to_p'].get((i1, j1), 0)
            
            if has_second:
                d3 = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_ship'].get((i1, j1), 0)
                d3 = 0
            
            t_arr = int(self.params['Aexp'][c['id']] + d1 / self.v + 2 * self.C)
            lexp = self.params['Lexp_n'][c['id']]
            
            if has_second:
                t_decal = int(lexp - self.C - 1 - d2 / self.v)
                t_arr2 = int(t_decal - self.C - d3 / self.v)
                t_dep = int(t_arr2 - self.C - d3 / self.v)
                t_dep = max(t_dep, int(t_arr + self.C + 1), min_dep_required)
                t_arr2 = max(t_arr2, int(t_dep + self.C + d3 / self.v))
                t_decal = max(t_decal, int(t_arr2 + self.C + 1))
            else:
                t_dep = int(lexp - self.C - 1 - d2 / self.v)
                t_dep = max(t_dep, int(t_arr + self.C + 1), min_dep_required)
                
        elif c['type'] == 'M1':
            t_arr = 0
            limp = self.params['Limp_m'][c['id']]
            
            if has_second:
                d3 = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = 0
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_train'].get((i1, j1), 0)
                else: d2 = 0
                d3 = 0
                
            if has_second:
                t_decal = int(limp - self.C - 1)
                t_arr2 = int(t_decal - self.C - d3 / self.v)
                t_dep = int(t_arr2 - self.C - d3 / self.v)
                # 为了不被 mask 掉，如果上方有箱子，我们需要尽量延后 t_dep
                # 所以我们不仅要取 max(C+1)，还要考虑到上方箱子的要求
                t_dep = max(t_dep, int(self.C + 1), min_dep_required)
                t_arr2 = max(t_arr2, int(t_dep + self.C + d3 / self.v))
                t_decal = max(t_decal, int(t_arr2 + self.C + 1))
            else:
                t_dep = int(limp - self.C - 1 - d2 / self.v)
                t_dep = max(t_dep, int(self.C + 1), min_dep_required)
                
        else: # M2
            t_arr = 0
            lexp = self.params['Lexp_m'][c['id']]
            
            if has_second:
                d3 = self.params['Dr_to_p'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                d2 = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_ship'].get((i1, j1), 0)
                else: d2 = self.params['Dr_to_ship'].get((i1, j1), 0)
                d3 = 0
                
            if has_second:
                t_decal = int(lexp - self.C - 1 - d2 / self.v)
                t_arr2 = int(t_decal - self.C - d3 / self.v)
                t_dep = int(t_arr2 - self.C - d3 / self.v)
                t_dep = max(t_dep, int(self.C + 1), min_dep_required)
                t_arr2 = max(t_arr2, int(t_dep + self.C + d3 / self.v))
                t_decal = max(t_decal, int(t_arr2 + self.C + 1))
            else:
                t_dep = int(lexp - self.C - 1 - d2 / self.v)
                t_dep = max(t_dep, int(self.C + 1), min_dep_required)
                
        return t_arr, t_dep, t_arr2, t_decal

    def _check_time_validity(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot, t_dep, t_decal):
        # 简单检查最晚离开时间是否超过 Limit
        # 如果推迟后的时间超过了 Limp/Lexp，说明无法满足
        
        limit = 0
        if c['type'] == 'N1': limit = self.params['Limp_n'][c['id']]
        elif c['type'] == 'N2': limit = self.params['Lexp_n'][c['id']]
        elif c['type'] == 'M1': limit = self.params['Limp_m'][c['id']]
        elif c['type'] == 'M2': limit = self.params['Lexp_m'][c['id']]
        
        # 重新获取理论最大值
        d2 = 0
        if c['type'] in ['N1', 'M1']:
            if not has_second:
                if init_yard == 'P': d2 = self.params['Dp_to_train'].get((init_slot[0], init_slot[1]), 0)
        else: # N2, M2
            if has_second:
                d2 = self.params['Dp_to_ship'].get((sec_slot[0], sec_slot[1]), 0)
            else:
                if init_yard == 'P': d2 = self.params['Dp_to_ship'].get((init_slot[0], init_slot[1]), 0)
                else: d2 = self.params['Dr_to_ship'].get((init_slot[0], init_slot[1]), 0)
                
        # 检查是否超过最后期限
        last_dep = t_decal if has_second else t_dep
        if last_dep > limit - self.C - 1 - d2 / self.v:
            return False
            
        return True



    def _get_valid_port_slots(self):
        valid = []
        for i in range(1, 5):
            for j in range(1, 5):
                for k in range(1, 3):
                    if self.yard_port[i-1, j-1, k-1] == 0:
                        if k == 2 and self.yard_port[i-1, j-1, 0] == 0:
                            continue
                        valid.append(self._slot_to_idx('P', (i,j,k)))
        return valid

    def _get_valid_rail_slots(self):
        valid = []
        for i in range(1, 5):
            for j in range(1, 3):
                for k in range(1, 3):
                    if self.yard_rail[i-1, j-1, k-1] == 0:
                        if k == 2 and self.yard_rail[i-1, j-1, 0] == 0:
                            continue
                        valid.append(self._slot_to_idx('R', (i,j,k)))
        return valid

    def _get_valid_slots(self):
        return self._get_valid_port_slots() + self._get_valid_rail_slots()

    def _slot_to_idx(self, yard, slot):
        i, j, k = slot
        if yard == 'P':
            return (i-1)*4*2 + (j-1)*2 + (k-1)
        else:
            return PORT_SLOTS + (i-1)*2*2 + (j-1)*2 + (k-1)

    def _idx_to_slot(self, idx):
        if idx >= PORT_SLOTS:
            idx -= PORT_SLOTS
            i = idx // (2*2) + 1
            j = (idx % (2*2)) // 2 + 1
            k = (idx % 2) + 1
            return 'R', (i, j, k)
        else:
            i = idx // (4*2) + 1
            j = (idx % (4*2)) // 2 + 1
            k = (idx % 2) + 1
            return 'P', (i, j, k)

    def step(self, action):
        c = self.containers[self.current_idx]
        
        second_idx = action % (TOTAL_SLOTS + 1)
        init_idx = action // (TOTAL_SLOTS + 1)
        
        # 确定初始位
        if c['type'] in ['M1', 'M2']:
            init_yard, init_slot = c['init_yard'], c['init_slot']
        else:
            init_yard, init_slot = self._idx_to_slot(init_idx)
            c['init_yard'] = init_yard
            c['init_slot'] = init_slot
        
        # 确定第二位
        has_second = (second_idx < TOTAL_SLOTS)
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
        
        # 为了让各箱区作业量达到均衡，强化极差的惩罚权重
        all_wl = np.concatenate([self.workload_b1, self.workload_b2])
        wl_range = np.max(all_wl) - np.min(all_wl)
             
        wl_penalty = -50 * wl_range  # 增加惩罚系数，迫使 agent 寻找极差为0的解
        
        # 【新增：集装箱比例约束 (g 参数) 惩罚】
        # 注：此处保留作为额外引导，但实际上通过 _get_mask 已经硬性限制
        ratio_penalty = 0
        terminated = (self.current_idx >= self.n_containers)
        
        if terminated:
            n1_rail, n1_port = 0, 0
            n2_port_near, n2_other = 0, 0
            
            for dec_c in self.decision_log:
                if dec_c['type'] == 'N1':
                    if dec_c['init_yard'] == 'R': n1_rail += 1
                    else: n1_port += 1
                elif dec_c['type'] == 'N2':
                    if dec_c['init_yard'] == 'R': n2_other += 1
                    else:
                        if dec_c['init_slot'][1] in [1, 2]: n2_port_near += 1
                        else: n2_other += 1
                            
            if n1_rail < self.g * n1_port:
                ratio_penalty -= 5000 * (self.g * n1_port - n1_rail)
                
            if n2_port_near < self.g * n2_other:
                ratio_penalty -= 5000 * (self.g * n2_other - n2_port_near)

        reward = dist_penalty + wl_penalty + ratio_penalty
        
        return self._get_state(), reward, terminated, False, {'mask': self._get_mask()}

    def _calculate_metrics(self, c, init_yard, init_slot, has_second, sec_yard, sec_slot):
        """
        【关键修复】严格按照 Pyomo 模型约束计算时间和距离
        并在必要时（为了支撑上方箱子）自动延后 t_dep
        """
        # 利用刚刚写的 _predict_times，但需要传入决策时的 occupancy_map
        # 由于这里是在 step 里，我们可以直接利用 _predict_times
        occupancy_map = self._build_occupancy_map()
        t_arr, t_dep, t_arr2, t_decal = self._predict_times(c, init_yard, init_slot, has_second, sec_yard, sec_slot, occupancy_map)
        
        c['t_arr'] = t_arr
        c['t_dep'] = t_dep
        c['t_arr2'] = t_arr2
        c['t_decal'] = t_decal
        
        i1, j1 = init_slot[0], init_slot[1]
        
        # ================= 距离计算 =================
        if c['type'] == 'N1':
            if init_yard == 'P': c['d1'] = self.params['Dship_to_p'].get((i1, j1), 0)
            else: c['d1'] = self.params['Dship_to_r'].get((i1, j1), 0)
            if has_second:
                c['d3'] = self.params['Dp_to_r'].get((init_slot[0], init_slot[1], sec_slot[0], sec_slot[1]), 0)
                c['d2'] = 0
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_train'].get((i1, j1), 0)
                else: c['d2'] = 0
                c['d3'] = 0
        elif c['type'] == 'N2':
            if init_yard == 'R': c['d1'] = 0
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
                c['d2'] = 0
            else:
                if init_yard == 'P': c['d2'] = self.params['Dp_to_train'].get((i1, j1), 0)
                else: c['d2'] = 0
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