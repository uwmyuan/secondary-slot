"""
集装箱码头调度强化学习环境模块
实现了一个基于PPO算法的集装箱码头调度环境，用于训练智能体进行集装箱堆场分配决策
"""

import numpy as np
import random

# 尝试从alns1118目录导入ALNS启发式选择算法模块（候选路径依次尝试；全部失败则用中性降级评分）
import sys as _sys, os as _os
first_position_balanced_score = None
first_position_preference_score = None
for _cand in ('..', _os.path.join('..', '..')):
    _alns_path = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), _cand, 'alns1118'))
    if not _os.path.isdir(_alns_path):
        continue
    try:
        if _alns_path not in _sys.path:
            _sys.path.insert(0, _alns_path)
        from container_scheduling.alns.selection_heuristics import first_position_balanced_score, first_position_preference_score
        break
    except Exception:
        continue
if first_position_balanced_score is None:
    # 降级：中性评分（返回0），保证不因外部目录缺失而崩溃
    def first_position_balanced_score(*args, **kwargs):
        return 0.0
    def first_position_preference_score(*args, **kwargs):
        return 0.0

class YardEnvPPO:
    """
    集装箱堆场调度PPO环境类
    实现了强化学习环境的核心接口，包括状态构建、动作执行、奖励计算等
    """
    
    def __init__(self):
        """
        初始化环境参数
        """
        self.C = 2                           # 集装箱处理时间常量
        self.v = 6                           # 运输速度常量
        self.state = None                    # 当前状态
        self.data = None                     # 数据字典
        self.containers = []                 # 集装箱列表
        self.idx = 0                         # 当前处理的集装箱索引
        self.phase = 1                       # 当前阶段（1表示第一箱位分配，2表示第二箱位分配）
        self.current_first = None            # 当前集装箱的第一箱位信息
        self.assignments = {}                # 分配结果字典
        self.occupancy = {}                  # 占用情况字典
        self.workload6 = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}  # 各堆场工作量统计
        self.D_total = 0.0                   # 总运输距离
        self.D_first_total = 0.0             # 第一箱位运输距离
        self.tolerance = 1                   # 工作量平衡容忍度
        self.alpha = 50.0                    # 平衡惩罚系数（降低：1000→50）
        self.beta = 100.0                    # 终止平衡惩罚系数（降低：1000→100）
        self.curriculum_first_only = False   # 是否仅进行课程学习第一阶段
        self.curriculum_dist_scale = 0.0     # 课程学习距离缩放因子
        self.grid_shape = None               # 网格形状
        self._assign_list = []               # 分配历史列表
        self._alns_cache = {}                # ALNS缓存
        self.inst = 5.0                        # 第一阶段进度奖励（增加：1→5）
        self.cal = 2.0                        # 第二阶段进度奖励（增加：0.5→2）
        self.lambda_bi = 20.0                # 平衡改善奖励系数（增加：10→20）
        self.mu_dist = 0.05                  # 距离惩罚系数（降低：0.3→0.05）
        self.b_time = 2.0                    # 时间可行性奖励（增加：0.5→2）
        self.b_state = 2.0                   # 状态有效性奖励（增加：0.5→2）
        self.b_stack = 2.0                   # 堆叠有效性奖励（增加：0.5→2）
        self.b_skip = 1.0                    # 跳过操作奖励（增加：0.5→1）
        # λ1约束：N1铁路数量/N1港口数量 >= lambda1
        self.lambda1 = 1.0                   # λ1约束阈值（默认1.0，表示铁路>=港口）
        self.n1_railway_count = 0            # N1初始位置在铁路的数量
        self.n1_port_count = 0               # N1初始位置在港口的数量

    def reset(self, data_dict):
        """
        重置环境状态
        
        参数:
            data_dict (dict): 包含集装箱和堆场信息的数据字典
            
        返回:
            dict: 初始状态，包含向量特征和网格占用信息
        """
        self.data = data_dict
        self.containers = data_dict.get("containers", [])
        self.idx = 0
        self.phase = 1
        self.current_first = None
        self.assignments = {}
        self.occupancy = {}
        self.workload6 = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}
        self.D_total = 0.0
        self.D_first_total = 0.0
        self._assign_list = []
        self.n1_railway_count = 0  # 重置N1铁路计数
        self.n1_port_count = 0     # 重置N1港口计数
        self._init_stored_occupancy()       # 初始化已存储集装箱的占用情况
        self._init_grid_shape()             # 初始化网格形状
        self._alns_cache = {}
        self.state = self._build_state()    # 构建初始状态
        return self.state

    def step(self, action):
        """
        执行一个动作并返回新状态、奖励和是否结束的信息
        
        参数:
            action (int): 动作索引，表示选择的位置或跳过操作
            
        返回:
            tuple: (新状态, 奖励, 是否结束, 额外信息)
        """
        # 检查是否所有集装箱都已处理完
        if self.idx >= len(self.containers):
            return self.state, 0.0, True, {}
        
        c = self.containers[self.idx]
        # 计算动作掩码，确定哪些动作是合法的
        mask = self.compute_action_mask(self.state)
        
        # 检查动作是否有效
        if action < 0 or action >= mask.size or not mask[action]:
            return self.state, -10.0, False, {"invalid":True}
        
        # 判断是否为跳过操作
        skip_second = (action == len(self._all_positions()))
        # 解码动作对应的位置
        pos = None if skip_second else self._decode_action(action)
        
        # 根据当前阶段执行相应操作
        if self.phase == 1:
            if skip_second:
                return self._phase1_skip()   # 第一阶段跳过操作
            return self._phase1_assign(pos)  # 第一阶段分配操作
        else:
            if skip_second:
                return self._phase2_skip()   # 第二阶段跳过操作
            return self._phase2_assign(pos)  # 第二阶段分配操作

    def _phase1_skip(self):
        """
        第一阶段跳过操作的处理
        
        返回:
            tuple: (新状态, 奖励, 是否结束, 额外信息)
        """
        # 基础奖励
        r = -0.5
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        
        # 如果所有集装箱都处理完毕，计算最终奖励
        if done:
            # 计算距离惩罚
            pen_dist = (self.D_total if not self.curriculum_first_only else float(self.curriculum_dist_scale) * self.D_first_total)
            r += -pen_dist
            
            # 如果不是仅进行课程学习第一阶段，计算工作量平衡惩罚
            if not self.curriculum_first_only:
                pen_beta = self.beta
                r += -pen_beta * self._compute_F6()  # F6为目标函数中的工作量极差项
        
        # 更新状态
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":0.0,"time":0.0,"state":0.0,"stack":0.0,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":0.0}}

    def _phase1_assign(self, pos):
        """
        第一阶段分配操作的处理
        
        参数:
            pos (tuple): 分配的位置信息
            
        返回:
            tuple: (新状态, 奖励, 是否结束, 额外信息)
        """
        c = self.containers[self.idx]
        # 计算到达和离开时间
        t_ar, t_le = self._compute_times(c, pos)
        # 检查时间可行性
        valid_time = self._time_feasible(c, t_ar, t_le)
        # 检查状态有效性
        valid_state = self._state_valid(pos, t_ar, t_le)
        
        r = 0.0
        # 计算第一段运输距离
        d1 = self._segment_distance_first(c, pos)
        
        # 时间可行性奖励/惩罚
        r_time = (self.b_time if valid_time else -10.0)
        # 状态有效性奖励/惩罚
        r_state = (self.b_state if valid_state else -10.0)
        # 堆叠有效性奖励/惩罚
        r_stack = (self.b_stack if self._stack_valid(pos, t_ar, t_le) else -10.0)
        
        # 距离惩罚
        r += -(self.mu_dist * (1.0 if not self.curriculum_first_only else float(self.curriculum_dist_scale))) * d1
        self.D_first_total += d1
        
        # 累加各项奖励/惩罚
        r += r_time
        r += r_state
        r += r_stack
        r += self.inst  # 进度奖励
        
        # 策略1：增加铁路堆场初始分配奖励，抵消距离劣势，促进均衡
        if pos[0] == "R":
            r += 5.0
        
        # 计算工作量平衡改善奖励
        f6_before = self._compute_F6()
        self._apply_occupancy(pos, t_ar, t_le)     # 应用占用
        self._update_workload6(pos)                # 更新工作量统计
        f6_after = self._compute_F6()
        bal_improve = self.lambda_bi * max(0.0, (f6_before - f6_after))  # 平衡改善奖励
        bal_pen = -self.alpha * max(0, f6_after - self.tolerance)        # 平衡违反惩罚
        
        r += bal_pen
        r += bal_improve
        
        # 记录分配结果
        self.assignments[(self.idx,1)] = (pos,t_ar,t_le)
        self.current_first = (pos,t_ar,t_le)
        self._assign_list.append((self.idx,1,pos,t_ar,t_le))
        
        # 检查是否允许第二箱位分配
        allow2 = c.get("allow_second", False)
        
        # 如果只进行课程学习第一阶段且允许第二箱位分配
        if allow2 and self.curriculum_first_only:
            # 寻找可行的第二箱位候选
            feas = self._phase2_candidates(c, self._all_positions())
            if feas:
                # 选择最优的第二箱位
                best_i = None
                best_cost = float('inf')
                for i in feas:
                    cal = self._all_positions()[i]
                    t2a, t2l = self._compute_times_second(c, cal)
                    # 检查时间和状态有效性
                    if not (self._time_feasible_second(c, t2a, t2l) and self._state_valid(cal, t2a, t2l)):
                        continue
                    # 计算第二段运输距离
                    d2 = self._segment_distance_second(c, cal)
                    if d2 < best_cost:
                        best_cost = d2
                        best_i = i
                
                # 如果找到了合适的第二箱位
                if best_i is not None:
                    pos2 = self._all_positions()[best_i]
                    t2a, t2l = self._compute_times_second(c, pos2)
                    # 各项奖励/惩罚
                    r2_time = self.b_time
                    r2_state = self.b_state
                    r2_stack = (self.b_stack if self._stack_valid(pos2, t2a, t2l) else -10.0)
                    d2 = self._segment_distance_second(c, pos2)
                    
                    # 距离惩罚
                    r += -(self.mu_dist * float(self.curriculum_dist_scale)) * d2
                    r += r2_time
                    r += r2_state
                    r += r2_stack
                    r += self.cal  # 第二阶段进度奖励
                    
                    # 应用第二箱位占用
                    self._apply_occupancy(pos2, t2a, t2l)
                    self.assignments[(self.idx,2)] = (pos2,t2a,t2l)
                    self._assign_list.append((self.idx,2,pos2,t2a,t2l))
            
            # 完成当前集装箱处理
            self.phase = 1
            self.idx += 1
            
        # 如果允许第二箱位分配且不只进行课程学习第一阶段
        elif allow2 and not self.curriculum_first_only:
            self.phase = 2  # 进入第二阶段
        else:
            # 完成当前集装箱处理
            self.phase = 1
            self.idx += 1
        
        # 更新状态
        self.state = self._build_state()
        done = self.idx >= len(self.containers)
        
        # 如果所有集装箱处理完毕，计算最终奖励
        if done:
            pen_dist = self.D_total
            r += -pen_dist
            if not self.curriculum_first_only:
                pen_beta = self.beta
                r += -pen_beta * self._compute_F6()
        
        return self.state, r, done, {"comp":{"distance_first":d1,"distance_mid_final":0.0,"time":r_time,"state":r_state,"stack":r_stack,"balance":bal_pen,"balance_improve":bal_improve,"progress_first":self.inst,"progress_second":0.0}}

    def _phase1_candidates(self, c, positions):
        """
        第一阶段候选位置生成
        修复: 为每个位置单独计算到达/离开时间，而非使用统一时间
        """
        candidates = []
        for idx, p in enumerate(positions):
            # 检查位置类型可行性
            if not self._position_feasible(c, p):
                continue
            # 为每个位置单独计算时间（修复BUG）
            t_ar, t_le = self._compute_times(c, p)
            # 检查时间可行性
            if not self._time_feasible(c, t_ar, t_le):
                continue
            # 检查状态有效性
            if not self._state_valid(p, t_ar, t_le):
                continue
            candidates.append(idx)
        if candidates:
            bests = self._filter_balance(candidates, positions)
            return bests
        return []

    def _phase2_candidates(self, c, positions):
        """
        第二阶段候选位置生成
        修复: 为每个位置单独计算到达/离开时间，而非使用统一时间
        """
        candidates = []
        for idx, p in enumerate(positions):
            # 检查第二箱位类型匹配
            if not self._type_matches_second(c, p):
                continue
            # 检查位置可行性
            if not self._position_feasible(c, p):
                continue
            # 为每个位置单独计算第二阶段时间（修复BUG）
            t_ar, t_le = self._compute_times_second(c, p)
            # 检查时间可行性
            if not self._time_feasible_second(c, t_ar, t_le):
                continue
            # 检查状态有效性
            if not self._state_valid(p, t_ar, t_le):
                continue
            candidates.append(idx)
        if candidates:
            bests = self._filter_balance(candidates, positions)
            return bests
        return []

    def _phase2_skip(self):
        f6_before = self._compute_F6()
        r = self.b_skip if f6_before > self.tolerance else 0.0
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += -self.D_total
            if not self.curriculum_first_only:
                pen_beta = self.beta
                r += -pen_beta * self._compute_F6()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":0.0,"time":0.0,"state":0.0,"stack":0.0,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":self.b_skip if self._compute_F6()>self.tolerance else 0.0}}

    def _phase2_assign(self, pos):
        c = self.containers[self.idx]
        t_ar, t_le = self._compute_times_second(c, pos)
        valid_time = self._time_feasible_second(c, t_ar, t_le)
        valid_state = self._state_valid(pos, t_ar, t_le)
        r = 0.0
        d2 = self._segment_distance_second(c, pos)
        r_time = (self.b_time if valid_time else -10.0)
        r_state = (self.b_state if valid_state else -10.0)
        r_stack = (self.b_stack if self._stack_valid(pos, t_ar, t_le) else -10.0)
        r += -(self.mu_dist * (1.0 if not self.curriculum_first_only else float(self.curriculum_dist_scale))) * d2
        r += r_time
        r += r_state
        r += r_stack
        r += self.cal
        
        # 策略2：激励N2 (出口箱) 的第二阶段能力 (R->P)
        if c.get("type") == "N2" and pos[0] == "P":
            r += 5.0
            
        self._apply_occupancy(pos, t_ar, t_le)
        self._update_workload6(pos)  # 更新工作量统计
        self.assignments[(self.idx,2)] = (pos,t_ar,t_le)
        self._assign_list.append((self.idx,2,pos,t_ar,t_le))
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            pen_dist = self.D_total
            r += -pen_dist
            pen_beta = self.beta if not self.curriculum_first_only else self.beta * 0.2
            r += -pen_beta * self._compute_F6()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":d2,"time":r_time,"state":r_state,"stack":r_stack,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":self.cal}}

    def compute_action_mask(self, state):
        positions = self._all_positions()
        mask = np.zeros(len(positions)+1, dtype=bool)
        if self.idx >= len(self.containers):
            return mask
        c = self.containers[self.idx]
        if self.phase == 1:
            candidates = self._phase1_candidates(c, positions)
            if candidates:
                for idx in candidates:
                    mask[idx] = True
            else:
                mask[-1] = True
        else:
            # 第二阶段：检查是否需要强制使用第二箱位
            candidates = self._phase2_candidates(c, positions)
            f6_current = self._compute_F6()
            
            if candidates:
                for idx in candidates:
                    mask[idx] = True
                
                # 强制第二箱位策略：当F6超过容忍度时，不允许跳过
                # 这促进通过第二箱位进行负载均衡
                if f6_current > self.tolerance:
                    mask[-1] = False  # 禁止跳过，强制使用第二箱位
                else:
                    mask[-1] = True   # 允许跳过
            else:
                # 如果没有可行的第二箱位候选，允许跳过
                mask[-1] = True
        return mask

    def render(self):
        return {"assignments":self.assignments, "F6":self._compute_F6(), "D_total":self.D_total}

    def _build_state(self):
        if self.idx >= len(self.containers):
            return {"vec":np.zeros(32, dtype=np.float32), "grid":self._build_occupancy_grid()}
        c = self.containers[self.idx]
        t_feat = [1,0] if c.get("type") == "N1" else [0,1]
        e1 = c.get("A",0)/100.0
        l1 = c.get("L",0)/100.0
        allow2 = 1.0 if c.get("allow_second",False) else 0.0
        f6 = self._compute_F6()/10.0
        occ = np.array([len(v) for v in self.occupancy.values()], dtype=np.float32)
        if occ.size == 0:
            occ_stats = [0,0,0]
        else:
            occ_stats = [occ.mean()/10.0, occ.max()/10.0, occ.min()/10.0]
        vec = np.array(t_feat + [e1,l1,allow2,f6] + occ_stats + [self.idx/ max(1,len(self.containers))], dtype=np.float32)
        return {"vec":vec, "grid":self._build_occupancy_grid()}

    def _all_positions(self):
        I1 = self.data.get("I1", [])
        I2 = self.data.get("I2", [])
        J1c = self.data.get("J1coast", [])
        J1n = self.data.get("J1notcoast", [])
        J2 = self.data.get("J2", [])
        positions = []
        for i in I1:
            for j in J1c+J1n:
                positions.append(("P", i, j, 1))
        for i2 in I2:
            for j in J2:
                positions.append(("R", i2, j, 1))
        return positions

    def _decode_action(self, a):
        return self._all_positions()[a]

    def _key(self, p):
        return (p[0], p[1], p[2], p[3])

    def _compute_times(self, c, pos):
        # 对于N2类型集装箱（待分配出口集装箱），需要根据运输时间公式计算到达和离开时刻
        if c.get("type") == "N2" and isinstance(pos, tuple) and pos[0] == "P":
            # 获取基础到达时间
            base_arrival = c.get("A", 0)
            # 计算从列车到港口堆场的距离
            d_train_to_p = self._lookup_distance(self.data.get("Dtrain_to_p"), pos)
            # 计算到达时刻：Aexp + C + Dtrain_to_p/v + C
            t_ar = base_arrival + self.C + d_train_to_p / self.v + self.C
            
            # 获取基础离开时间
            base_departure = c.get("L", 0)
            # 计算从港口堆场到船的距离
            d_p_to_ship = self._lookup_distance(self.data.get("Dp_to_ship"), pos)
            # 计算离开时刻：Lexp_n - C - 1 - Dp_to_ship/v
            t_le = base_departure - self.C - 1 - d_p_to_ship / self.v
            
            return t_ar, t_le
        # 对于N1类型集装箱到铁路堆场
        elif c.get("type") == "N1" and isinstance(pos, tuple) and pos[0] == "R":
            # 获取基础到达时间
            base_arrival = c.get("A", 0)
            # 计算从船到铁路堆场的距离
            d_ship_to_r = self._lookup_distance(self.data.get("Dship_to_r"), pos)
            # 计算到达时刻：Aimp + C + Dship_to_r/v + C
            t_ar = base_arrival + self.C + d_ship_to_r / self.v + self.C
            
            # 获取基础离开时间
            base_departure = c.get("L", 0)
            # 计算从铁路堆场到列车的距离
            d_r_to_train = self._lookup_distance(self.data.get("Dr_to_train"), pos)
            # 计算离开时刻：Limp_n - C - 1 - Dr_to_train/v
            t_le = base_departure - self.C - 1 - d_r_to_train / self.v
            
            return t_ar, t_le
        # 对于N1类型集装箱到港口堆场（初始箱位，需计算运输延迟）
        elif c.get("type") == "N1" and isinstance(pos, tuple) and pos[0] == "P":
            # 获取基础到达时间
            base_arrival = c.get("A", 0)
            # 计算从船到港口堆场的距离
            d_ship_to_p = self._lookup_distance(self.data.get("Dship_to_p"), pos)
            # 计算到达时刻：Aimp + C + Dship_to_p/v + C（添加运输延迟）
            t_ar = base_arrival + self.C + d_ship_to_p / self.v + self.C
            
            # 获取基础离开时间
            base_departure = c.get("L", 0)
            # 离开时刻需要考虑后续转移到铁路的时间或直接到列车的时间
            # 必须减去从港口到列车的运输时间，否则无法按时到达列车
            d_p_to_train = self._lookup_distance(self.data.get("Dp_to_train"), pos)
            t_le = base_departure - self.C - 1 - d_p_to_train / self.v
            
            return t_ar, t_le
        else:
            # 其他类型集装箱保持原有逻辑
            t_ar = c.get("A", 0)
            t_le = c.get("L", 0)
            return t_ar, t_le

    def _compute_times_second(self, c, pos):
        if self.current_first is None:
            # 如果没有初始箱位，则使用集装箱的基础到达时间作为起点
            base_arrival = c.get("A", 0)
            if c.get("type") == "N1" and isinstance(pos, tuple) and pos[0] == "R":
                # N1类型集装箱（待分配进口集装箱）第二箱位在铁路堆场
                # 到达时刻：Aimp + C + Dship_to_r/v + C （这里简化处理，实际应该从初始位置计算）
                d_ship_to_r = self._lookup_distance(self.data.get("Dship_to_r"), pos)
                t_ar = base_arrival + self.C + d_ship_to_r / self.v + self.C
                # 离开时刻：Limp_n - C - 1 - Dr_to_train/v
                base_departure = c.get("L", 0)
                d_r_to_train = self._lookup_distance(self.data.get("Dr_to_train"), pos)
                t_le = base_departure - self.C - 1 - d_r_to_train / self.v
            elif c.get("type") == "N2" and isinstance(pos, tuple) and pos[0] == "P":
                # N2类型集装箱（待分配出口集装箱）第二箱位在港口堆场
                # 到达时刻：Aexp + C + Dtrain_to_p/v + C （这里简化处理，实际应该从初始位置计算）
                d_train_to_p = self._lookup_distance(self.data.get("Dtrain_to_p"), pos)
                t_ar = base_arrival + self.C + d_train_to_p / self.v + self.C
                # 离开时刻：Lexp_n - C - 1 - Dp_to_ship/v
                base_departure = c.get("L", 0)
                d_p_to_ship = self._lookup_distance(self.data.get("Dp_to_ship"), pos)
                t_le = base_departure - self.C - 1 - d_p_to_ship / self.v
            else:
                t_ar = base_arrival + self.C
                t_le = t_ar + self.C
        else:
            # 如果有初始箱位，则基于初始箱位的离开时间计算
            first_pos, _, first_leave_time = self.current_first
            if c.get("type") == "N1" and isinstance(first_pos, tuple) and first_pos[0] == "P" and isinstance(pos, tuple) and pos[0] == "R":
                # N1类型集装箱从港口堆场到铁路堆场
                # 到达时刻：离开初始箱位的时刻 + Dp_to_r/v + C
                d_p_to_r = self._lookup_distance(self.data.get("Dp_to_r"), pos)
                t_ar = first_leave_time + d_p_to_r / self.v + self.C
                # 离开时刻：Limp_n - C - 1 - Dr_to_train/v
                base_departure = c.get("L", 0)
                d_r_to_train = self._lookup_distance(self.data.get("Dr_to_train"), pos)
                t_le = base_departure - self.C - 1 - d_r_to_train / self.v
            elif c.get("type") == "N2" and isinstance(first_pos, tuple) and first_pos[0] == "R" and isinstance(pos, tuple) and pos[0] == "P":
                # N2类型集装箱从铁路堆场到港口堆场
                # 到达时刻：离开初始箱位的时刻 + Dr_to_p/v + C
                d_r_to_p = self._lookup_distance(self.data.get("Dr_to_p"), pos)
                t_ar = first_leave_time + d_r_to_p / self.v + self.C
                # 离开时刻：Lexp_n - C - 1 - Dp_to_ship/v
                base_departure = c.get("L", 0)
                d_p_to_ship = self._lookup_distance(self.data.get("Dp_to_ship"), pos)
                t_le = base_departure - self.C - 1 - d_p_to_ship / self.v
            else:
                # 默认情况：到达时刻为初始箱位离开时刻 + C，离开时刻为到达时刻 + C
                t_ar = first_leave_time + self.C
                t_le = t_ar + self.C
        return t_ar, t_le

    def _time_feasible(self, c, t_ar, t_le):
        return t_le >= t_ar + self.C

    def _time_feasible_second(self, c, t_ar, t_le):
        return t_le >= t_ar + self.C

    def _state_valid(self, pos, t_ar, t_le):
        cal = self.occupancy.get(self._key(pos), [])
        for a,l in cal:
            if not (t_le <= a or t_ar >= l):
                return False
        return True

    def _stack_valid(self, pos, t_ar, t_le):
        return True

    def _apply_occupancy(self, pos, t_ar, t_le):
        k = self._key(pos)
        cal = self.occupancy.get(k, [])
        cal.append((t_ar, t_le))
        self.occupancy[k] = cal

    def _update_workload6(self, pos):
        if pos[0] == "P":
            self.workload6[f"P-{pos[1]}"] += 1
        else:
            idx = 1 if pos[1] <= 1 else 2
            self.workload6[f"R-{idx}"] += 1

    def _compute_F6(self):
        vals = [self.workload6["P-1"],self.workload6["P-2"],self.workload6["P-3"],self.workload6["P-4"],self.workload6["R-1"],self.workload6["R-2"]]
        return max(vals) - min(vals)

    def _type_matches_second(self, c, p):
        if c.get("type") == "N1":
            # N1类型集装箱只有当初始箱位在港口堆场时才允许分配铁路堆场的第二箱位
            if self.current_first is not None:
                first_pos = self.current_first[0]
                # 检查初始位置是否在港口堆场（"P"表示港口）
                is_first_port = isinstance(first_pos, tuple) and len(first_pos) >= 1 and first_pos[0] == "P"
                if is_first_port:
                    return p[0] == "R"
                else:
                    return False  # 初始位置不在港口堆场，不允许分配第二箱位
            else:
                return False  # 没有初始位置信息，不允许分配第二箱位
        if c.get("type") == "N2":
            # N2类型集装箱只有当初始箱位在铁路堆场时才允许分配港口堆场的第二箱位
            if self.current_first is not None:
                first_pos = self.current_first[0]
                # 检查初始位置是否在铁路堆场（"R"表示铁路）
                is_first_railway = isinstance(first_pos, tuple) and len(first_pos) >= 1 and first_pos[0] == "R"
                if is_first_railway:
                    return p[0] == "P"
                else:
                    return False  # 初始位置不在铁路堆场，不允许分配第二箱位
            else:
                return False  # 没有初始位置信息，不允许分配第二箱位
        return True

    def _filter_balance(self, idxs, positions):
        """
        均衡驱动的候选选择函数
        
        策略:
        1. 优先选择可以直接满足均衡约束的候选
        2. 如果第一阶段，考虑后续第二箱位的调整空间，优先选择:
           - 对于N1(进口): 优先铁路堆场（最终目的地），其次港口堆场但需有铁路转移空间
           - 对于N2(出口): 优先港口堆场（最终目的地），其次铁路堆场但需有港口转移空间
        3. 优先选择轻载区域，使工作量分布更均匀
        
        Args:
            idxs: 候选位置索引列表
            positions: 所有位置列表
            
        Returns:
            list: 过滤后的候选位置索引列表
        """
        cur = [self.workload6["P-1"], self.workload6["P-2"], self.workload6["P-3"], 
               self.workload6["P-4"], self.workload6["R-1"], self.workload6["R-2"]]
        tol = self.tolerance
        
        # 计算当前负载情况
        avg_load = sum(cur) / 6.0
        
        # 存储每个候选位置的评分 (越高越好)
        candidate_scores = []  # List of (idx, score, f6)
        
        for i in idxs:
            p = positions[i]
            nxt = cur.copy()
            
            # 计算选择该位置后的工作量分布
            if p[0] == "P":
                zone_idx = p[1] - 1  # P-1到P-4对应0-3
                nxt[zone_idx] += 1
            else:
                # 铁路堆场: i2=1,2 -> R-1; i2=3,4 -> R-2
                zone_idx = 4 + (0 if p[1] <= 2 else 1)
                nxt[zone_idx] += 1
            
            f6 = max(nxt) - min(nxt)
            
            # 计算评分
            score = 0.0
            
            # 基础分：F6越小越好
            score -= f6 * 100
            
            # 均衡分：选择轻载区域加分
            current_zone_load = nxt[zone_idx]
            score -= (current_zone_load - avg_load) * 10  # 避免过载区域
            
            # 第一阶段特殊策略：考虑第二箱位调整空间
            if self.phase == 1:
                c = self.containers[self.idx] if self.idx < len(self.containers) else None
                if c:
                    ctype = c.get("type")
                    
                    # 对于N1(进口)：优先铁路堆场
                    if ctype == "N1":
                        if p[0] == "R":
                            score += 20  # 铁路堆场直接加分（降低优先级，原为50）
                        else:
                            # 港口堆场：检查铁路是否有空间可转移
                            r1_load = cur[4]
                            r2_load = cur[5]
                            if r1_load < avg_load or r2_load < avg_load:
                                score += 40  # 港口有空间且铁路可转移，加分（提高优先级，原为30）
                    
                    # 对于N2(出口)：优先港口堆场
                    elif ctype == "N2":
                        if p[0] == "P":
                            score += 50  # 港口堆场直接加分（最终目的地）
                        else:
                            # 铁路堆场：检查港口是否有空间可转移
                            p_loads = cur[:4]
                            if min(p_loads) < avg_load:
                                score += 30  # 港口有空间，可以后续转移
            
            candidate_scores.append((i, score, f6))
        
        # 按评分排序（高分优先）
        candidate_scores.sort(key=lambda x: x[1], reverse=True)
        
        # 首先检查是否有满足容忍度的候选
        ok = [i for i, score, f6 in candidate_scores if f6 <= tol]
        if ok:
            # 返回满足容忍度且评分最高的候选
            best_score = max(score for i, score, f6 in candidate_scores if f6 <= tol)
            return [i for i, score, f6 in candidate_scores if f6 <= tol and score >= best_score - 10]
        
        # 否则，返回评分最高的候选（使F6尽量小且均衡性好）
        if candidate_scores:
            best_score = candidate_scores[0][1]
            # 返回评分接近最高的所有候选（允许10分误差）
            return [i for i, score, f6 in candidate_scores if score >= best_score - 10]
        
        return idxs

    def _position_feasible(self, c, p):
        if self.phase == 1:
            if c.get("type") == "N1":
                # N1优先考虑铁路堆场，但在无合适位置时可回退到港口堆场
                return True
            if c.get("type") == "N2":
                # N2可以选择港口堆场(直接)或铁路堆场(需要第二箱位到港口)
                return True
            if c.get("type") in ("M1","M2"):
                return True
            return False
        else:
            return self._type_matches_second(c, p)


    def _segment_distance_first(self, c, pos):
        # N1进口集装箱：从船出发
        if c.get("type") == "N1":
            if pos[0] == "R":  # 初始箱位在铁路堆场
                d = self.data.get("Dship_to_r", None)
                return self._lookup_distance(d, pos)
            elif pos[0] == "P":  # 初始箱位在港口堆场
                d = self.data.get("Dship_to_p", None)
                return self._lookup_distance(d, pos)
        # N2出口集装箱：从列车出发
        if c.get("type") == "N2":
            if pos[0] == "P":  # 初始箱位在港口堆场
                d = self.data.get("Dtrain_to_p", None)
                return self._lookup_distance(d, pos)
            elif pos[0] == "R":  # 初始箱位在铁路堆场
                d = self.data.get("Dtrain_to_r", None)
                return self._lookup_distance(d, pos)
        return 0.0

    def _segment_distance_second(self, c, pos):
        d_mid = 0.0
        if self.current_first is not None:
            first_pos = self.current_first[0]
            # 中间距离：使用四元组键查询 Dp_to_r 或 Dr_to_p
            if first_pos[0] == "P" and pos[0] == "R":
                key = (first_pos[1], first_pos[2], pos[1], pos[2])
                d_mid = float(self.data.get("Dp_to_r", {}).get(key, 0.0))
            if first_pos[0] == "R" and pos[0] == "P":
                key = (first_pos[1], first_pos[2], pos[1], pos[2])
                d_mid = float(self.data.get("Dr_to_p", {}).get(key, 0.0))
        # 最终距离：N1去列车，N2去船
        d_return = 0.0
        if c.get("type") == "N1":
            # N1进口集装箱最终去列车
            if pos[0] == "R":
                d_return = self._lookup_distance(self.data.get("Dr_to_train", None), pos)
            else:  # pos[0] == "P"
                d_return = self._lookup_distance(self.data.get("Dp_to_train", None), pos)
        if c.get("type") == "N2":
            # N2出口集装箱最终去船
            if pos[0] == "P":
                d_return = self._lookup_distance(self.data.get("Dp_to_ship", None), pos)
            else:  # pos[0] == "R"
                d_return = self._lookup_distance(self.data.get("Dr_to_ship", None), pos)
        self.D_total += d_mid + d_return
        return d_mid + d_return

    def _lookup_distance(self, table, pos):
        if table is None:
            return 0.0
        if pos is None:
            return 0.0
        if isinstance(table, dict):
            key = (pos[1], pos[2])
            return float(table.get(key, 0.0))
        if isinstance(table, np.ndarray):
            i = min(pos[1]-1, table.shape[0]-1)
            j = min(pos[2]-1, table.shape[1]-1)
            return float(table[i, j])
        return 0.0

    def _init_stored_occupancy(self):
        m1 = self.data.get("Limp_m", [])
        m2 = self.data.get("Lexp_m", [])
        # w1_liein_p/r 和 z1_liein_p/r 现在包含 (index, i, j, k)
        for (idx, i, j, k) in self.data.get("w1_liein_p", []):
            if idx-1 < len(m1):
                self._apply_occupancy(("P", i, j, k), 0, m1[idx-1])
        for (idx, i, j, k) in self.data.get("w1_liein_r", []):
            if idx-1 < len(m1):
                self._apply_occupancy(("R", i, j, k), 0, m1[idx-1])
        for (idx, i, j, k) in self.data.get("z1_liein_p", []):
            if idx-1 < len(m2):
                self._apply_occupancy(("P", i, j, k), 0, m2[idx-1])
        for (idx, i, j, k) in self.data.get("z1_liein_r", []):
            if idx-1 < len(m2):
                self._apply_occupancy(("R", i, j, k), 0, m2[idx-1])

    def _init_grid_shape(self):
        h = max(len(self.data.get("J1coast", [])) + len(self.data.get("J1notcoast", [])), len(self.data.get("J2", [])))
        w = max(len(self.data.get("I1", [])), len(self.data.get("I2", [])))
        self.grid_shape = (2, h, w)

    def _build_occupancy_grid(self):
        if self.grid_shape is None:
            self._init_grid_shape()
        c,h,w = self.grid_shape
        g = np.zeros((c,h,w), dtype=np.float32)
        j1 = self.data.get("J1coast", []) + self.data.get("J1notcoast", [])
        j2 = self.data.get("J2", [])
        for k,cal in self.occupancy.items():
            yard,i,j,_ = k
            if yard == "P":
                ii = i-1
                jj = j1.index(j) if j in j1 else 0
                g[0, jj, ii] += len(cal)
            else:
                ii = i-1
                jj = j2.index(j) if j in j2 else 0
                g[1, jj, ii] += len(cal)
        return g

    def alns_candidates(self):
        """
        使用ALNS启发式算法生成候选动作
        
        返回:
            list: 推荐动作的索引列表
        """
        key = (self.idx, self.phase)
        if key in self._alns_cache:
            return self._alns_cache[key]
        pos = self._all_positions()
        if self.idx >= len(self.containers):
            return []
        c = self.containers[self.idx]
        best_idx = None
        best_score = float('inf')
        yl = self._yard_workload8()
        prefer_port = c.get("type") in ("N2","M2")
        w = float(self.alpha) if hasattr(self, "alpha") else 1.0
        if self.phase == 1:
            t_ar, t_le = self._compute_times(c, pos[0])
            for i,p in enumerate(pos):
                if not self._position_feasible(c, p):
                    continue
                if not self._time_feasible(c, t_ar, t_le):
                    continue
                if not self._state_valid(p, t_ar, t_le):
                    continue
                try:
                    score = first_position_balanced_score(p, prefer_port, yl, w)
                except Exception:
                    score = first_position_preference_score(c.get("type"), p)
                if c.get("type") == "N2" and isinstance(p, tuple) and p[0] == "P":
                    coast_set = set(int(x) for x in (self.data.get("J1coast") or []))
                    coast = 0
                    noncoast = 0
                    for (idx2,phase2),(cal,ta2,tl2) in self.assignments.items():
                        if phase2 != 1:
                            continue
                        if self.containers[idx2].get("type") != "N2":
                            continue
                        if cal[0] != "P":
                            continue
                        if int(cal[2]) in coast_set:
                            coast += 1
                        else:
                            noncoast += 1
                    if coast < noncoast and (int(p[2]) not in coast_set):
                        score += w * 200.0
                if score < best_score:
                    best_score = score
                    best_idx = i
        else:
            t_ar, t_le = self._compute_times_second(c, pos[0])
            feas = []
            for i,p in enumerate(pos):
                if not self._type_matches_second(c, p):
                    continue
                if not self._position_feasible(c, p):
                    continue
                if not self._time_feasible_second(c, t_ar, t_le):
                    continue
                if not self._state_valid(p, t_ar, t_le):
                    continue
                feas.append(i)
            skip_idx = len(pos)
            f6 = self._compute_F6()
            over = max(0, f6 - self.tolerance)
            skip_prob = 0.0 if self.curriculum_first_only else min(0.9, 0.2 + 0.3 * over)
            if feas:
                if random.random() < skip_prob:
                    best_idx = skip_idx
                else:
                    best_idx = random.choice(feas)
            else:
                best_idx = skip_idx
        toinst = [best_idx] if best_idx is not None else []
        self._alns_cache[key] = toinst
        return toinst

    def _yard_workload8(self):
        """
        计算堆场工作量统计（8个堆场）
        
        返回:
            dict: 各堆场的工作量统计
        """
        wl = {f"P-{i}":0 for i in range(1,5)}
        wl.update({f"R-{i}":0 for i in range(1,5)})
        for (idx,phase),(p,ta,tl) in self.assignments.items():
            if phase != 1:
                continue
            if p[0] == "P":
                wl[f"P-{p[1]}"] = wl.get(f"P-{p[1]}",0) + 1
            else:
                wl[f"R-{p[1]}"] = wl.get(f"R-{p[1]}",0) + 1
        return wl

    def evaluate_constraints(self):
        """
        评估约束满足情况
        
        返回:
            dict: 包含各种约束评估指标的字典
        """
        time_total = 0
        time_pass = 0
        state_total = 0
        state_pass = 0
        for (_,_,pos,t_ar,t_le) in self._assign_list:
            time_total += 1
            if t_le >= t_ar + self.C:
                time_pass += 1
            state_total += 1
            k = self._key(pos)
            others = []
            found_self = False
            for interval in self.occupancy.get(k, []):
                if interval == (t_ar, t_le) and not found_self:
                    found_self = True
                else:
                    others.append(interval)

            is_valid = True
            for a, l in others:
                if not (t_le <= a or t_ar >= l):
                    is_valid = False
                    break
            if is_valid:
                state_pass += 1
        conflicts = 0
        for cal in self.occupancy.values():
            cal_sorted = sorted(cal, key=lambda x: x[0])
            for i in range(1, len(cal_sorted)):
                a1,l1 = cal_sorted[i-1]
                a2,l2 = cal_sorted[i]
                if not (l1 <= a2 or l2 <= a1):
                    conflicts += 1
        f6 = self._compute_F6()
        balance_violation = 1 if f6 > self.tolerance else 0
        up_total, up_invalid, up_rate = self._compute_vertical_stack_stats()
        
        # 检查coverage约束 - 只统计N类集装箱
        n_type_indices = [idx for idx, c in enumerate(self.containers) if c.get("type") in ("N1", "N2")]
        assigned_n_first = len([1 for (idx, phase) in self.assignments.keys() if phase == 1 and idx in n_type_indices])
        pending_total = len(n_type_indices)
        coverage_ok = (assigned_n_first == pending_total)
        
        satisfied = 0
        total_groups = 6  # 更新为6个约束组
        satisfied += 1 if time_pass == time_total else 0
        satisfied += 1 if state_pass == state_total else 0
        satisfied += 1 if conflicts == 0 else 0
        satisfied += 1 if balance_violation == 0 else 0
        satisfied += 1 if up_invalid == 0 else 0
        satisfied += 1 if coverage_ok else 0  # 添加coverage约束检查
        rate = 100.0 * satisfied / total_groups
        return {
            "time_total":time_total,
            "time_pass":time_pass,
            "state_total":state_total,
            "state_pass":state_pass,
            "conflicts":conflicts,
            "balance_violation":balance_violation,
            "vertical_upper_total":up_total,
            "vertical_invalid":up_invalid,
            "vertical_rate":up_rate,
            "satisfied_groups":satisfied,
            "total_groups":total_groups,
            "rate":rate,
            "coverage_ok":coverage_ok,  # 添加coverage_ok到返回值
        }


    def _merge_intervals(self, intervals):
        """
        合并时间区间
        
        参数:
            intervals (list): 时间区间列表
            
        返回:
            list: 合并后的时间区间列表
        """
        if not intervals:
            return []
        ints = sorted(intervals, key=lambda x: x[0])
        merged = [ints[0]]
        for a,l in ints[1:]:
            ma, ml = merged[-1]
            if a <= ml:
                merged[-1] = (ma, max(ml, l))
            else:
                merged.append((a,l))
        return merged

    def _compute_vertical_stack_stats(self):
        """
        计算垂直堆叠统计信息
        
        返回:
            tuple: (上层总时间, 上层无效时间, 上层有效率)
        """
        from collections import defaultdict
        by_cell = defaultdict(lambda: {1:[],2:[]})
        for (yard,i,j,k), cal in self.occupancy.items():
            by_cell[(yard,i,j)][k] = by_cell[(yard,i,j)].get(k, []) + cal
        upper_total = 0
        upper_invalid = 0
        for cell, layers in by_cell.items():
            lower = self._merge_intervals(layers.get(1, []))
            upper = self._merge_intervals(layers.get(2, []))
            for a,l in upper:
                upper_total += max(0, l - a)
            for ua, ul in upper:
                remaining = [(ua, ul)]
                for la, ll in lower:
                    new_remaining = []
                    for ra, rl in remaining:
                        if rl <= la or ll <= ra:
                            new_remaining.append((ra, rl))
                        else:
                            if ra < la:
                                new_remaining.append((ra, la))
                            if rl > ll:
                                new_remaining.append((ll, rl))
                    remaining = new_remaining
                for ra, rl in remaining:
                    upper_invalid += max(0, rl - ra)
        rate = 100.0 if upper_total == 0 else max(0.0, 100.0 * (1.0 - (upper_invalid / upper_total)))
        return upper_total, upper_invalid, rate