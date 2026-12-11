import numpy as np
import random
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical
# 尝试从alns1118目录导入ALNS启发式选择算法模块（候选路径依次尝试；全部失败则用中性降级评分）
import sys as _sys, os as _os, math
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
import time
# Removed circular import of ppo_train - now ppo_train imports from ppo

# ===================== 目标函数权重(唯一真源) =====================
# 评价目标: obj = D + F_WEIGHT * F6
#   D  = 总运输距离 (exact/model.py 的 model.D)
#   F6 = 箱区作业箱量极差 Fmax - Fmin (聚合 6 键: P-1..P-4, R-1, R-2)
# issue0814#1: 原实现在 4 个文件里各自硬编码 1000.0, 权重改动必然漏改;
# 现统一收口到本常量, 其余模块一律 `from ppo import F_WEIGHT` 引用。
F_WEIGHT = 20.0

# ===================== 整数时间网格(唯一真源) =====================
# exact/model.py 中全部时刻变量 (t1n_*_ar/le, t2n_*_ar/le, t1m_*_le, t2m_*_ar/le)
# 均声明为 within=NonNegativeIntegers; 且简化时间模型在整数 A/L 上恒产出整数:
#   首位到达 = A + 1 (M 类 = 0) / 无二次位离开 = L - 2
#   二次位到达 = t_le1' + 1     / 二次位离开   = L - 2
# 因此任何非整数时刻都是数值污染, 而非合法解。TIME_EPS 为整数网格下判定
# "同一时刻" 的聚类容差: 取 0.5 使得任意亚整数偏移(如 31.999 与 32)必然落入
# 同一时刻簇 —— 杜绝用 1e-3 级偏移绕过 C23 同刻互斥检测(issue0814#2)。
TIME_EPS = 0.5


class PPOPolicy(nn.Module):
    def __init__(self, state_dim, action_dim, grid_shape=None):
        super().__init__()
        self.use_grid = grid_shape is not None
        if self.use_grid:
            c,h,w = grid_shape
            self.conv1 = nn.Conv2d(c, 8, 3, padding=1)
            self.conv2 = nn.Conv2d(8, 16, 3, padding=1)
            self.pool = nn.AdaptiveAvgPool2d((1,1))
            conv_out = 16
            self.fc1 = nn.Linear(state_dim + conv_out, 256)
        else:
            self.fc1 = nn.Linear(state_dim, 256)
        self.fc2 = nn.Linear(256, 128)
        self.actor = nn.Linear(128, action_dim)
        self.critic = nn.Linear(128, 1)
        nn.init.orthogonal_(self.fc1.weight, gain=np.sqrt(2))
        nn.init.orthogonal_(self.fc2.weight, gain=np.sqrt(2))
        nn.init.orthogonal_(self.actor.weight, gain=0.01)
        nn.init.orthogonal_(self.critic.weight, gain=1.0)

    def forward(self, x, grid=None):
        if self.use_grid and grid is not None:
            g = F.relu(self.conv1(grid))
            g = F.relu(self.conv2(g))
            g = self.pool(g)
            g = torch.flatten(g, 1)
            x = torch.cat([x, g], dim=1)
        x = F.relu(self.fc1(x))
        x = F.relu(self.fc2(x))
        logits = self.actor(x)
        value = self.critic(x)
        return logits, value

class PPOAgent:
    def __init__(self, state_dim, action_dim, lr=3e-4, gamma=0.99, lam=0.95, clip_eps=0.2, entropy_coef=0.01, value_coef=0.5, max_grad_norm=0.5, kl_target=0.02, grid_shape=None):
        self.policy = PPOPolicy(state_dim, action_dim, grid_shape=grid_shape)
        self.opt = torch.optim.Adam(self.policy.parameters(), lr=lr, eps=1e-5)
        self.gamma = gamma
        self.lam = lam
        self.clip_eps = clip_eps
        self.entropy_coef = entropy_coef
        self.value_coef = value_coef
        self.max_grad_norm = max_grad_norm
        self.kl_target = kl_target
        self.states = []
        self.actions = []
        self.rewards = []
        self.dones = []
        self.logps = []
        self.values = []

    def act(self, state, mask=None, preferred=None):
        with torch.no_grad():
            if isinstance(state, dict):
                s = torch.as_tensor(state["vec"], dtype=torch.float32).unsqueeze(0)
                g = None
                if state.get("grid") is not None:
                    arr = state["grid"]
                    g = torch.as_tensor(arr, dtype=torch.float32).unsqueeze(0)
                logits, value = self.policy(s, grid=g)
            else:
                s = torch.as_tensor(state, dtype=torch.float32).unsqueeze(0)
                logits, value = self.policy(s)
        if mask is not None:
            masked_logits = logits.clone()
            illegal = torch.as_tensor(~mask, dtype=torch.bool).unsqueeze(0)
            masked_logits[illegal] = -1e9
            if preferred is not None and len(preferred) > 0:
                boost = torch.zeros_like(masked_logits)
                for i in preferred:
                    if i < masked_logits.shape[1]:
                        boost[0, i] = 1.0
                masked_logits = masked_logits + boost
            dist = Categorical(logits=masked_logits)
        else:
            dist = Categorical(logits=logits)
        a = dist.sample()
        lp = dist.log_prob(a)
        return a.item(), lp.item(), value.item()

    def store(self, state, action, reward, done, logp, value):
        self.states.append(state)
        self.actions.append(action)
        self.rewards.append(reward)
        self.dones.append(done)
        self.logps.append(logp)
        self.values.append(value)

    def update(self, epochs=4, batch_size=None, clip_v=0.2, episode_reward=None, makespan=None, batch_debug=False):
        if not self.states:
            return 0.0
        if isinstance(self.states[0], dict):
            vecs = np.array([s["vec"] for s in self.states], dtype=np.float32)
            grids = [s.get("grid") for s in self.states]
            states = torch.as_tensor(vecs, dtype=torch.float32)
            grid_tensor = None
            if grids[0] is not None:
                grid_tensor = torch.as_tensor(np.stack(grids, axis=0), dtype=torch.float32)
        else:
            states = torch.as_tensor(np.array(self.states), dtype=torch.float32)
            grid_tensor = None
        actions = torch.as_tensor(self.actions, dtype=torch.long)
        old_logps = torch.as_tensor(self.logps, dtype=torch.float32)
        values = torch.as_tensor(self.values, dtype=torch.float32)
        rewards = torch.as_tensor(self.rewards, dtype=torch.float32)
        dones = torch.as_tensor(self.dones, dtype=torch.float32)
        adv, ret = self._compute_gae(rewards, values, dones)
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        old_values = values.clone()
        total_loss = 0.0
        total_critic = 0.0
        N = states.size(0)
        bs = batch_size or N
        total_batches = (N + bs - 1) // bs
        for ep in range(epochs):
            perm = torch.randperm(N)
            stop_ep = False
            for bi in range(total_batches):
                start = bi*bs
                end = min((bi+1)*bs, N)
                idxs = perm[start:end]
                s_batch = states[idxs]
                a_batch = actions[idxs]
                olp_batch = old_logps[idxs]
                adv_batch = adv[idxs]
                ret_batch = ret[idxs]
                if grid_tensor is not None:
                    g_batch = grid_tensor[idxs] if grid_tensor is not None else None
                    logits, v = self.policy(s_batch, grid=g_batch)
                else:
                    logits, v = self.policy(s_batch)
                dist = Categorical(logits=logits)
                new_logps = dist.log_prob(a_batch)
                ratio = torch.exp(new_logps - olp_batch)
                surr1 = ratio * adv_batch
                surr2 = torch.clamp(ratio, 1 - self.clip_eps, 1 + self.clip_eps) * adv_batch
                actor_loss = -torch.min(surr1, surr2).mean()
                if clip_v is not None:
                    v_clipped = old_values[idxs] + torch.clamp(v.squeeze() - old_values[idxs], -clip_v, clip_v)
                    vf1 = (v.squeeze() - ret_batch).pow(2)
                    vf2 = (v_clipped - ret_batch).pow(2)
                    critic_loss = 0.5 * torch.max(vf1, vf2).mean()
                else:
                    critic_loss = 0.5 * (v.squeeze() - ret_batch).pow(2).mean()
                entropy = dist.entropy().mean()
                loss = actor_loss + self.value_coef * critic_loss - self.entropy_coef * entropy
                t0 = time.time()
                self.opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
                self.opt.step()
                took = time.time() - t0
                if batch_debug:
                    rprt = episode_reward if episode_reward is not None else float(rewards.sum().item())
                    mk = makespan if makespan is not None else 0.0
                    print(f"DEBUG: 正在处理批次 {bi+1}/{total_batches}")
                    print(f"  Epoch {ep+1}, Batch {bi+1}/{total_batches}, reward: {rprt:.3f}, makespan: {mk:.3f}, loss: {loss.item():.4f},critic_loss:{critic_loss.item():.4f},took: {took:.4f}s")
                with torch.no_grad():
                    kl = (olp_batch - new_logps).mean().abs().item()
                total_loss += loss.item()
                total_critic += critic_loss.item()
                if kl > self.kl_target:
                    stop_ep = True
                    break
            if stop_ep:
                break
        self.states = []
        self.actions = []
        self.rewards = []
        self.dones = []
        self.logps = []
        self.values = []
        return total_loss, total_critic

    def _compute_gae(self, rewards, values, dones):
        adv = torch.zeros_like(rewards)
        lastgaelam = 0.0
        values_ext = torch.cat([values, torch.zeros(1)])
        for t in reversed(range(rewards.size(0))):
            nonterminal = 1.0 - dones[t]
            delta = rewards[t] + self.gamma * values_ext[t + 1] * nonterminal - values[t]
            lastgaelam = delta + self.gamma * self.lam * nonterminal * lastgaelam
            adv[t] = lastgaelam
        ret = adv + values
        return adv, ret

    def update_shuffled(self, epochs=4, batch_size=None, clip_v=0.2, episode_reward=None, makespan=None, batch_debug=False):
        return self.update(epochs=epochs, batch_size=batch_size, clip_v=clip_v, episode_reward=episode_reward, makespan=makespan, batch_debug=batch_debug)

class YardEnvPPO:
    def __init__(self):
        self.C = 2
        self.v = 6
        self.state = None
        self.data = None
        self.containers = []
        self.idx = 0
        self.phase = 1
        self.current_first = None
        self.assignments = {}
        self.occupancy = {}
        self.workload6 = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}
        self.D_total = 0.0
        self.D_first_total = 0.0
        self.tolerance = 0                    # 均衡容忍度(仅用于软引导, 不影响可行域)
        self.alpha = 10.0                    # 平衡惩罚系数(软化: 500→10, C29为软约束)
        # 终局 F6 惩罚系数: _terminal_reward 声明"与目标函数同构", 故必须等于评价目标
        # 的 F6 权重, 否则智能体优化的目标与择优/报告用的目标不一致(issue0814#1)。
        self.beta = F_WEIGHT                 # 50.0 -> F_WEIGHT(=20.0), 与 obj=D+20F6 对齐
        self.curriculum_first_only = False
        self.curriculum_dist_scale = 0.5
        self.terminal_scale = 0.1            # 终局奖励缩放: 把 D+β·F6 压到与单步奖励同量级, 降低 critic 拟合难度
        self.grid_shape = None
        self._assign_list = []
        self._alns_cache = {}
        self.inst = 5.0                        # 第一阶段进度奖励（增加：1→5）
        self.cal = 2.0                        # 第二阶段进度奖励（增加：0.5→2）
        self.lambda_bi = 50.0                # 平衡改善奖励系数（增加：20→50）
        self.mu_dist = 0.02                  # 距离惩罚系数（降低：0.05→0.02）
        self.transfer_gain = 0.5             # 转运收益系数: 按相对直发节省的距离计价(目标对齐, 替代固定+50)
        self.b_time = 2.0                    # 时间可行性奖励（增加：0.5→2）
        self.b_state = 2.0                   # 状态有效性奖励（增加：0.5→2）
        self.b_stack = 2.0                   # 堆叠有效性奖励（增加：0.5→2）
        self.b_skip = 1.0                    # 跳过操作奖励（增加：0.5→1）
        # λ1约束：N1铁路数量/N1港口数量 >= lambda1
        self.lambda1 = 1.0                   # λ1约束阈值（默认1.0，表示铁路>=港口）
        self.lambda2 = 1.0                   # λ2约束阈值（默认1.0，表示靠海>=非靠海）
        self.n1_railway_count = 0            # N1初始位置在铁路的数量
        self.n1_port_count = 0               # N1初始位置在港口的数量
        # λ2约束：N2港口/铁路比例
        self.n2_port_count = 0               # N2初始位置在港口的数量
        self.n2_rail_count = 0               # N2初始位置在铁路的数量
        # M类初始占用统计（用于动态配额计算）
        self.m_occupancy = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}


    def reset(self, data_dict):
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
        self.n2_port_count = 0     # 重置N2港口计数
        self.n2_rail_count = 0     # 重置N2铁路计数
        self.m_occupancy = {"P-1":0,"P-2":0,"P-3":0,"P-4":0,"R-1":0,"R-2":0}  # 重置M类占用
        # self._init_stored_occupancy() # Removed: handled in _init_m_class_assignments
        self._init_grid_shape()
        self._alns_cache = {}
        
        # 自动分配M1/M2的初始位置（已知参数）
        self._init_m_class_assignments()
        # 扫描 dat 输入自带的同栈冲突, 标记必须二次转运的上层箱 (C23/C24 联合修复)
        self._mark_stack_conflicts()
        
        self.state = self._build_state()
        return self.state
    
    def _get_zone_key(self, pos):
        """获取位置对应的Zone键名"""
        if pos[0] == "P":
            # Zone 1: i=1,2, j=1,2
            # Zone 2: i=3,4, j=1,2
            # Zone 3: i=1,2, j=3,4
            # Zone 4: i=3,4, j=3,4
            i, j = pos[1], pos[2]
            if j <= 2:
                return "P-1" if i <= 2 else "P-2"
            else:
                return "P-3" if i <= 2 else "P-4"
        else:
            # Zone 5: R, i=1,2
            # Zone 6: R, i=3,4
            idx = 1 if pos[1] <= 2 else 2
            return f"R-{idx}"
    
    def _init_m_class_assignments(self):
        """
        为M1/M2集装箱自动分配初始位置（第一阶段）
        M1/M2的初始位置是已知输入参数，不需要决策
        只需要决策是否进行第二阶段（二次分配）
        """
        for idx, c in enumerate(self.containers):
            ctype = c.get("type")
            if ctype not in ("M1", "M2"):
                continue
            
            init_pos = c.get("initial_pos")
            if init_pos is None:
                continue
            
            # 初始位置已知: (yard_type, i, j, k)
            pos = init_pos  # 已经是 ("P"/"R", i, j, k) 格式
            t_ar = 0  # 已在位

            # 简化模型(issue0810#3): 首位离开 = L - 2; 距离不再用于时间
            base_departure = c.get("L", 0)
            t_le = base_departure - 2
            
            # 记录第一阶段分配（已知初始位置）
            self.assignments[(idx, 1)] = (pos, t_ar, t_le)
            self._assign_list.append((idx, 1, pos, t_ar, t_le))
            
            # 统计M类初始占用（用于动态配额计算，不计入F6均衡统计）
            zone_key = self._get_zone_key(pos)
            self.m_occupancy[zone_key] += 1
            
            # 关键修复: M类占用应使用计算出的t_le，而不是L
            # 这解决了evaluate_constraints中的状态冲突误报
            self._apply_occupancy(pos, t_ar, t_le)
            # 注意: M 类首箱位不计入 workload6(口径 B); 仅 N1/N2 首位+二次位 与 M1/M2 二次位计入

    def _mark_stack_conflicts(self):
        """扫描已存箱同栈冲突(上层自然离开 >= 下层离开, dat 输入自带):
        上层箱若不提前离栈将同时违反 C23(未先于下层离开)与 C24(下层离开后悬空)。
        用模型已有的二次转运自由度修复: 标记 require_second, 离栈窗口由
        _leave_window_first 自动受下层离开时刻上界约束。"""
        eps = 1e-6
        for idx, c in enumerate(self.containers):
            if c.get("type") not in ("M1", "M2"):
                continue
            first = self.assignments.get((idx, 1))
            if first is None:
                continue
            fpos, f_ar, f_le = first
            yard, i, j, k = fpos
            if k <= 1:
                continue
            for la, ll in self.occupancy.get((yard, i, j, k - 1), []):
                # 覆盖本箱在场起点的下层箱
                if la <= f_ar + eps:
                    if f_le >= ll - eps:
                        # 上层未严格先于下层离开 -> 必须转运提前离栈
                        c["require_second"] = True
                    break


    def step(self, action):
        if self.idx >= len(self.containers):
            return self.state, 0.0, True, {}
        c = self.containers[self.idx]
        mask = self.compute_action_mask(self.state)
        if action < 0 or action >= mask.size or not mask[action]:
            return self.state, -10.0, False, {"invalid":True}
        skip_second = (action == len(self._all_positions()))
        pos = None if skip_second else self._decode_action(action)
        
        # M1/M2容器：第一阶段已在reset中自动分配，直接进入第二阶段决策
        ctype = c.get("type")
        if ctype in ("M1", "M2"):
            # M-class: 设置current_first为已知初始位置，然后决策第二阶段
            first_assignment = self.assignments.get((self.idx, 1))
            if first_assignment:
                self.current_first = first_assignment
            if skip_second:
                return self._phase2_skip_m(c)
            return self._phase2_assign_m(c, pos)
        
        # N1/N2容器：正常的两阶段决策
        if self.phase == 1:
            if skip_second:
                return self._phase1_skip()
            return self._phase1_assign(pos)
        else:
            if skip_second:
                return self._phase2_skip()
            return self._phase2_assign(pos)

    def _terminal_reward(self):
        """统一的终局奖励: 与目标函数同构, 所有终局分支共用同一口径.
        课程阶段仅惩罚首段距离; 训练阶段惩罚 D_total + β·F6, 缩放到单步量级."""
        if self.curriculum_first_only:
            return -self.curriculum_dist_scale * self.D_first_total * self.terminal_scale
        return -(self.D_total + self.beta * self._compute_F6()) * self.terminal_scale

    def _phase1_skip(self):
        r = -0.5
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":0.0,"time":0.0,"state":0.0,"stack":0.0,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":0.0}}

    def _phase1_assign(self, pos):
        c = self.containers[self.idx]
        t_ar, t_le = self._compute_times(c, pos)
        valid_time = self._time_feasible(c, t_ar, t_le)
        valid_state = self._state_valid(pos, t_ar, t_le)
        r = 0.0
        d1 = self._segment_distance_first(c, pos)
        r_time = (self.b_time if valid_time else -10.0)
        r_state = (self.b_state if valid_state else -10.0)
        r_stack = (self.b_stack if self._stack_valid(pos, t_ar, t_le) else -10.0)
        r += -self.mu_dist * d1
        self.D_first_total += d1
        r += r_time
        r += r_state
        r += r_stack
        r += self.inst
        
        # 计数器（仅统计，不作为约束惩罚）
        # 计数器（仅统计，不作为约束惩罚）
        # Exact风格：首箱位分布由F6均衡驱动，不强制λ1/λ2约束
        ctype = c.get("type")
        if ctype == "N1":
            if pos[0] == "R":
                self.n1_railway_count += 1
            else:
                self.n1_port_count += 1
                # λ1 为软约束: 仅轻微惩罚引导, 不强制二次转运(不改可行域)
                r -= 2.0
                
        elif ctype == "N2":
            if pos[0] == "P":
                self.n2_port_count += 1
            else:
                self.n2_rail_count += 1
                # λ2 为软约束: 仅轻微惩罚引导, 不强制二次转运(不改可行域)
                r -= 2.0
            
        f6_before = self._compute_F6()
        self._apply_occupancy(pos, t_ar, t_le)
        self._update_workload6(pos)
        f6_after = self._compute_F6()
        bal_improve = self.lambda_bi * max(0.0, (f6_before - f6_after))
        bal_pen = -self.alpha * max(0, f6_after - self.tolerance)
        r += bal_pen
        r += bal_improve
        self.assignments[(self.idx,1)] = (pos,t_ar,t_le)
        self.current_first = (pos,t_ar,t_le)
        self._assign_list.append((self.idx,1,pos,t_ar,t_le))
        allow2 = c.get("allow_second", False) and not self.curriculum_first_only
        if allow2:
            self.phase = 2
        else:
            self.phase = 1
            self.idx += 1
        self.state = self._build_state()
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        return self.state, r, done, {"comp":{"distance_first":d1,"distance_mid_final":0.0,"time":r_time,"state":r_state,"stack":r_stack,"balance":bal_pen,"balance_improve":bal_improve,"progress_first":self.inst,"progress_second":0.0}}


    def _phase2_skip(self):
        f6_before = self._compute_F6()
        r = self.b_skip if f6_before > self.tolerance else 0.0
        
        # 如果标记为require_second但跳过，给予重惩罚
        c = self.containers[self.idx]
        if c.get("require_second", False):
            r -= 100.0  # 重惩罚跳过必须转移的容器
            
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":0.0,"time":0.0,"state":0.0,"stack":0.0,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":self.b_skip if self._compute_F6()>self.tolerance else 0.0}}

    def _phase2_assign(self, pos):
        c = self.containers[self.idx]
        # 规划转运时刻链(含 t_le1' 可行窗口); 掩码已保证候选可行, 此处为防御性兜底
        plan = self._plan_second(self.idx, c, pos)
        if plan is None:
            return self._phase2_skip()
        t_le1p, t_ar, t_le = plan
        valid_time = self._time_feasible_second(c, t_ar, t_le)
        valid_state = self._state_valid(pos, t_ar, t_le)
        r = 0.0
        d2 = self._segment_distance_second(c, pos)
        r_time = (self.b_time if valid_time else -10.0)
        r_state = (self.b_state if valid_state else -10.0)
        r_stack = (self.b_stack if self._stack_valid(pos, t_ar, t_le) else -10.0)
        r += -self.mu_dist * d2
        r += r_time
        r += r_state
        r += r_stack
        r += self.cal
        
        r += self.cal
        
        # 目标对齐的转运收益: 与"留在首箱位直发"相比节省的距离(正=省, 负=多绕)
        d_stay = self._final_leg_distance(c, self.current_first[0] if self.current_first else None)
        r += self.transfer_gain * (d_stay - d2)
        # 转运方向计数(λ1/λ2 软约束仅报告参考)
        ctype = c.get("type")
        if ctype == "N2" and self.current_first[0][0] == "R" and pos[0] == "P":
            self.n2_rail_count -= 1
            self.n2_port_count += 1
            
        if ctype == "N1" and self.current_first[0][0] == "P" and pos[0] == "R":
            self.n1_port_count -= 1
            self.n1_railway_count += 1
            
        f6_before = self._compute_F6()
        # 回写第一箱位: 占用截断到实际离开时刻 t_le1'
        self._truncate_first(self.idx, t_le1p)
        self.current_first = self.assignments.get((self.idx, 1))
        self._apply_occupancy(pos, t_ar, t_le)
        
        # 口径 B: 箱区工作量含 N1/N2 首位+二次位 与 M1/M2 二次位(除 M 类首箱位外均计入)
        # N1/N2 二次位也计入 workload6 (首位已在 _phase1_assign 中计入, 不重复扣减)
        self._update_workload6(pos)

        f6_after = self._compute_F6()
        
        # 增加二阶段均衡改善奖励
        bal_improve = self.lambda_bi * max(0.0, (f6_before - f6_after))
        r += bal_improve
        
        self.assignments[(self.idx,2)] = (pos,t_ar,t_le)
        self._assign_list.append((self.idx,2,pos,t_ar,t_le))
        self.phase = 1
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":d2,"time":r_time,"state":r_state,"stack":r_stack,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":self.cal}}
    
    def _phase2_skip_m(self, c):
        """
        M1/M2容器跳过第二阶段（不进行二次分配）
        保持在初始位置，计算从初始位置到目的地的距离成本
        """
        f6_before = self._compute_F6()
        r = 0.0
        
        # 计算距离成本 (Issue 1223 Fix)
        # M1: 初始P -> 列车 OR 初始R -> 列车
        # M2: 初始P -> 船 OR 初始R -> 船
        d_final = 0.0
        ctype = c.get("type")
        
        # 获取初始位置
        first_assignment = self.assignments.get((self.idx, 1))
        if first_assignment:
            pos = first_assignment[0]
            if ctype == "M1":
                if pos[0] == "P":
                    d_final = self._lookup_distance(self.data.get("Dp_to_train"), pos)
                else:
                    d_final = self._lookup_distance(self.data.get("Dr_to_train"), pos)
            elif ctype == "M2":
                if pos[0] == "P":
                    d_final = self._lookup_distance(self.data.get("Dp_to_ship"), pos)
                else:
                    d_final = self._lookup_distance(self.data.get("Dr_to_ship"), pos)
        
        self.D_total += d_final
        r += -self.mu_dist * d_final
        
        # 注: M类转运不影响F6(F6仅统计初始位置), 不再施加与目标无关的跳过惩罚;
        # 是否转运由 _phase2_assign_m 的距离对齐收益驱动
        
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":d_final,"time":0.0,"state":0.0,"stack":0.0,"balance":0.0,"balance_improve":0.0,"progress_first":0.0,"progress_second":0.0}}
    
    def _phase2_assign_m(self, c, pos):
        """
        M1/M2容器执行第二阶段分配（二次转移）
        M1: P -> R (港口堆场 -> 铁路堆场, 为了去列车)
        M2: R -> P (铁路堆场 -> 港口堆场, 为了去船)
        """
        ctype = c.get("type")
        
        # 规划转运时刻链(含 t_le1' 可行窗口); 掩码已保证候选可行, 此处为防御性兜底
        plan = self._plan_second(self.idx, c, pos)
        if plan is None:
            return self._phase2_skip_m(c)
        t_le1p, t_ar, t_le = plan
        valid_time = self._time_feasible_second(c, t_ar, t_le)
        valid_state = self._state_valid(pos, t_ar, t_le)
        
        r = 0.0
        
        # 计算距离成本
        d2 = self._segment_distance_m_second(c, pos)
        
        r_time = (self.b_time if valid_time else -10.0)
        r_state = (self.b_state if valid_state else -10.0)
        r_stack = (self.b_stack if self._stack_valid(pos, t_ar, t_le) else -10.0)
        
        r += -self.mu_dist * d2
        r += r_time
        r += r_state
        r += r_stack
        r += self.cal
        
        # 均衡改善奖励（注意：M类不影响workload6/F6，此处跳过workload更新）
        f6_before = self._compute_F6()
        # 回写第一箱位: 占用截断到实际离开时刻 t_le1'
        self._truncate_first(self.idx, t_le1p)
        self._apply_occupancy(pos, t_ar, t_le)
        
        # 更新M类占用统计（仅用于配额计算，不影响F6）
        init_pos = c.get("initial_pos")
        if init_pos:
            old_zone = self._get_zone_key(init_pos)
            self.m_occupancy[old_zone] = max(0, self.m_occupancy[old_zone] - 1)
            # M 类首箱位不计入 workload6(口径 B), 故此处不扣减
            
        new_zone = self._get_zone_key(pos)
        self.m_occupancy[new_zone] += 1
        # 口径 B: M 类二次位计入 workload6 (M 类首箱位不计)
        self._update_workload6(pos)
        f6_after = self._compute_F6()
        
        # 强化均衡奖励：虽然M类不直接影响F6，但通过腾出空间或调整占用分布间接影响
        # 这里我们假设M类转移本身就是为了优化整体布局，给予固定奖励
        # 或者如果需要M类参与F6计算（之前移除了），这里逻辑需要调整
        # 目标对齐的转运收益: 与留在初始位直发相比节省的距离(正=省, 替代固定+50)
        first_assignment = self.assignments.get((self.idx, 1))
        d_stay = self._final_leg_distance(c, first_assignment[0] if first_assignment else None)
        r += self.transfer_gain * (d_stay - d2)
        
        bal_improve = self.lambda_bi * max(0.0, (f6_before - f6_after))
        r += bal_improve
        
        # M类转移额外奖励（鼓励进行均衡调配）
        if f6_before > self.tolerance and f6_after < f6_before:
            r += 50.0  # 有效改善均衡时给予重奖 (10->50)
        
        self.assignments[(self.idx, 2)] = (pos, t_ar, t_le)
        self._assign_list.append((self.idx, 2, pos, t_ar, t_le))
        self.D_total += d2
        
        self.idx += 1
        done = self.idx >= len(self.containers)
        if done:
            r += self._terminal_reward()
        self.state = self._build_state()
        return self.state, r, done, {"comp":{"distance_first":0.0,"distance_mid_final":d2,"time":r_time,"state":r_state,"stack":r_stack,"balance":0.0,"balance_improve":bal_improve,"progress_first":0.0,"progress_second":self.cal}}

    def compute_action_mask(self, state):
        positions = self._all_positions()
        mask = np.zeros(len(positions)+1, dtype=bool)
        if self.idx >= len(self.containers):
            return mask
        c = self.containers[self.idx]
        ctype = c.get("type")
        
        # M1/M2容器：直接使用第二阶段候选（第一阶段已自动分配）
        if ctype in ("M1", "M2"):
            # 设置current_first以供候选生成使用
            first_assignment = self.assignments.get((self.idx, 1))
            if first_assignment:
                self.current_first = first_assignment
            candidates = self._phase2_candidates_m(c, positions)
            if candidates:
                for idx in candidates:
                    mask[idx] = True
            # 冲突栈上层箱(require_second)在有候选时禁止跳过 (C23/C24 联合修复)
            if c.get("require_second", False) and candidates:
                mask[-1] = False
            else:
                mask[-1] = True  # 其余 M 类可选择跳过(不转移)
            return mask
        
        # N1/N2容器：正常的两阶段处理
        if self.phase == 1:
            candidates = self._phase1_candidates(c, positions)
            if candidates:
                for idx in candidates:
                    mask[idx] = True
            else:
                mask[-1] = True
        else:
            candidates = self._phase2_candidates(c, positions)
            if candidates:
                for idx in candidates:
                    mask[idx] = True
            
            # 如果标记为require_second，则禁止跳过（除非无候选）
            if c.get("require_second", False) and candidates:
                mask[-1] = False
            else:
                mask[-1] = True
        return mask

    def _phase1_candidates(self, c, positions):
        """
        第一阶段候选位置生成
        策略：优先平衡各Zone的作业量（F6=0），同时满足λ1/λ2约束
        """
        candidates = []
        ctype = c.get("type")
        
        for idx, p in enumerate(positions):
            # 检查位置类型可行性
            if not self._position_feasible(c, p):
                continue
            # 为每个位置单独计算时间
            t_ar, t_le = self._compute_times(c, p)
            # 检查时间可行性
            if not self._time_feasible(c, t_ar, t_le):
                continue
            # 检查状态有效性
            if not self._state_valid(p, t_ar, t_le):
                continue
            candidates.append(idx)
            
        if not candidates:
            return []
        
        # C29(箱区均衡)/λ1/λ2 均为软约束: 候选集保留全部硬可行位置,
        # 均衡只通过奖励/偏好引导(alns_candidates), 不裁剪可行域。
        return candidates
    
    def _select_min_workload_zone(self, idxs, positions, cur, get_zone_idx):
        """从候选中选择当前Zone负载最小的位置
        
        策略: 严格限制每个Zone最多2个容器，优先选择负载最小的Zone
        """
        if not idxs:
            return []
        
        TARGET = 2  # 每个Zone的目标容量
        
        # 计算每个候选对应的Zone当前负载
        scored = []
        for i in idxs:
            p = positions[i]
            zone_idx = get_zone_idx(p)
            load = cur[zone_idx]
            scored.append((i, load, zone_idx))
        
        # 优先选择未满的Zone (load < TARGET)
        unfilled = [(i, load, z) for i, load, z in scored if load < TARGET]
        
        if unfilled:
            # 在未满的Zone中选择负载最小的
            unfilled.sort(key=lambda x: x[1])
            min_load = unfilled[0][1]
            return [i for i, load, _ in unfilled if load == min_load]
        else:
            # 所有Zone都已满，回退到原始行为
            scored.sort(key=lambda x: x[1])
            min_load = scored[0][1]
            return [i for i, load, _ in scored if load == min_load]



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
            # 为每个位置规划转运时刻链 (t_ar2 = t_le1' + D/v + C, 含同栈 C23/C24 窗口)
            plan = self._plan_second(self.idx, c, p)
            if plan is None:
                continue
            _, t_ar, t_le = plan
            # 检查时间可行性
            if not self._time_feasible_second(c, t_ar, t_le):
                continue
            # 检查状态有效性
            if not self._state_valid(p, t_ar, t_le):
                continue
            candidates.append(idx)
        # C29 为软约束: 保留全部硬可行候选, 不做均衡裁剪
        return candidates
    
    def _phase2_candidates_m(self, c, positions):
        """
        M1/M2容器第二阶段候选位置生成
        M1: 只能选择 R 位置 (从P到R)
        M2: 只能选择 P 位置 (从R到P)
        """
        candidates = []
        ctype = c.get("type")
        
        # 获取初始位置
        first_assignment = self.assignments.get((self.idx, 1))
        if first_assignment is None:
            return []
        
        first_pos = first_assignment[0]
        
        for idx, p in enumerate(positions):
            # M1: 初始在P，只能转移到R
            if ctype == "M1":
                if first_pos[0] != "P" or p[0] != "R":
                    continue
            # M2: 初始在R，只能转移到P
            elif ctype == "M2":
                if first_pos[0] != "R" or p[0] != "P":
                    continue
            else:
                continue
            
            # 规划二次转运时刻链: t_ar2 = t_le1' + D中转/v + C (含同栈 C23/C24 窗口)
            plan = self._plan_second(self.idx, c, p)
            if plan is None:
                continue
            _, t_ar, t_le = plan
            
            # 检查时间可行性
            if not self._time_feasible_second(c, t_ar, t_le):
                continue
            
            # 检查状态有效性（位置未被占用）
            if not self._state_valid(p, t_ar, t_le):
                continue
            
            candidates.append(idx)
        
        # C29 为软约束: 保留全部硬可行候选, 不做均衡裁剪
        return candidates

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
        K1 = self.data.get("K1", [1, 2]) # Default to 2 tiers if not in data
        K2 = self.data.get("K2", [1, 2])
        
        positions = []
        for i in I1:
            for j in J1c+J1n:
                for k in K1:
                    positions.append(("P", i, j, k))
        for i2 in I2:
            for j in J2:
                for k in K2:
                    positions.append(("R", i2, j, k))
        return positions

    def _decode_action(self, a):
        return self._all_positions()[a]

    def _key(self, p):
        return (p[0], p[1], p[2], p[3])

    def _compute_times(self, c, pos):
        # 简化模型(issue0810#3): N1/N2 首位到达 = A + 1, 离开 = L - 2
        # 距离不再用于时间公式 (仅 _segment_distance_* 用于 D_total 目标)
        if c.get("type") in ("N1", "N2") and isinstance(pos, tuple) and pos[0] in ("P", "R"):
            base_arrival = c.get("A", 0)
            base_departure = c.get("L", 0)
            t_ar = base_arrival + 1
            t_le = base_departure - 2
            return t_ar, t_le
        else:
            # 其他类型集装箱保持原有逻辑
            t_ar = c.get("A", 0)
            t_le = c.get("L", 0)
            return t_ar, t_le

    def _compute_times_second(self, c, pos):
        # 简化模型(issue0810#3): 二次到达 = 首位离开 + 1; 二次离开 = L - 2
        # 距离不再用于时间公式 (仅 _segment_distance_second 用于 D_total)
        base_departure = c.get("L", 0)
        t_le = base_departure - 2
        if self.current_first is not None:
            first_pos, _, first_leave_time = self.current_first
            t_ar = first_leave_time + 1
        else:
            # current_first 缺失时 (实际不可达): 用 A+1 兜底, 与 _compute_times 一致
            base_arrival = c.get("A", 0)
            t_ar = base_arrival + 1
        return t_ar, t_le
    
    def _compute_times_m_second(self, c, pos):
        """
        M1/M2容器第二阶段时间计算 (简化模型 issue0810#3):
        - t_ar2 = 首位离开时刻 + 1
        - t_le2 = L - 2
        距离不再用于时间公式 (仅 _segment_distance_m_second 用于 D_total)
        """
        base_departure = c.get("L", 0)
        t_le = base_departure - 2

        if self.current_first is not None:
            _, _, first_leave_time = self.current_first
            t_ar = first_leave_time + 1
        else:
            # current_first 缺失时 (实际不可达): 兜底为 C (与原 early_leave 一致量级)
            t_ar = self.C
        return t_ar, t_le
    
    def _effective_departure(self, yard, i, j, k, la, ll):
        """C23 链传播的有效离开时刻上界: 任一箱必须严格早于其下方箱离开,
        故其实际离开时刻受逐层下方箱离开时刻递归限制(取 min)。返回该上界。"""
        eps = 1e-6
        eff = ll
        cur_a = la
        for kk in range(k - 1, 0, -1):
            cover = None
            for la2, ll2 in self.occupancy.get((yard, i, j, kk), []):
                if la2 <= cur_a + eps and ll2 >= cur_a - eps:
                    cover = (la2, ll2)
                    break
            if cover is None:
                break
            eff = min(eff, cover[1])
            cur_a = cover[0]
        return eff

    def _leave_window_first(self, idx):
        """第一箱位离开时刻 t_le1' 的可行窗口 [lo, hi]（由同栈 C23/C24 与自然离开时刻决定）
        - lo: 最短停留 t_ar+1 (简化模型 issue0810#3), 且不得早于上方各层箱离开(C23/C24)
        - hi: 不晚于自然离开时刻, 且必须严格早于覆盖本箱的下层箱离开(C23)
        """
        first = self.assignments.get((idx, 1))
        if first is None:
            return None
        fpos, f_ar, f_le_full = first
        yard, i, j, k = fpos
        eps = 1e-6
        # 整数网格截断(修复 C23 误报): 时间模型全程为整数(A/L 来自 dat 均为整数,
        # 首位到达 = A+1, 无二次位离开 = L-2, 二次位到达 = t_le1'+1 / 离开 = L-2),
        # 唯独 t_le1' 曾被写成 eff_ll - 1e-3 (如 43 - 0.001 = 42.999), 而 C23 校验把同栈
        # 事件按 1e-3 容差聚类, 42.999 与下层箱离开 43 落入同一簇 -> 误判 C23 违反。
        # 由于"有二次位的首位离开"在公式里只是自由变量(t_le >= t_ar+1), 不存在必须贴着
        # eff_ll 的理由; 在整数轴上"严格早于"即"至多 eff_ll - 1", 与 1e-3 容差天然拉开 1000 倍。
        # 故 lo/hi 一律 snapping 到整数, 杜绝一切亚整数时刻污染 C23 聚类。
        lo = f_ar + 1
        K_set = self.data.get("K1" if yard == "P" else "K2") or [1, 2]
        for uk in range(k + 1, max(K_set) + 1):
            for ua, ul in self.occupancy.get((yard, i, j, uk), []):
                if ua <= f_le_full + eps and ul >= f_ar - eps:
                    lo = max(lo, math.ceil(ul - 1e-9) + 1)
        hi = f_le_full
        if k > 1:
            for la, ll in self.occupancy.get((yard, i, j, k - 1), []):
                if la <= f_ar + eps and ll >= f_ar - eps:
                    # C23 链: 下层箱自身也可能被更下层限制提前离开
                    eff_ll = self._effective_departure(yard, i, j, k - 1, la, ll)
                    hi = min(hi, math.floor(eff_ll + 1e-9) - 1)
        return lo, hi

    def trunc_cap(self, pos, t_ar, t_le, c):
        """截断窗候选上限: 若该 N 箱在 pos(k>1)落位**后必须拿二次位**(按 C4/C5 方向, 即
        _n_requires_second 为真), 其首位占用会被 _truncate_first 压到 _leave_window_first
        的上界 hi (整数网格), 且"有二次位"使首位离开只需 >= t_ar+1 (公式合法). 返回缩短后的
        [t_ar, hi]; 否则返回 None.

        关键约束(修 2 个 formula_fail): 只在"截断后会写二次位"的落点生成截断候选.
        若落点本身无需二次位(如 N2 首位落 P 场, C4/C5 不要求二次位), 则其首位离开必须取满窗
        L-2, 截断窗 [t_ar, hi<L-2] 在公式里违规 —— 故 _n_can_second 仅判断方向可行性不够,
        必须要求该落点构成"需要二次位"的方向(N2@R / N1@P). 对这类落点不产出截断候选,
        改由满窗候选(合法)兜底.

        用途(见 _repair_unassigned_joint.cands): 满窗 [t_ar, t_le] 可能因越过下层箱离开
        而被 _support_ok 判为死枝; 但截断后窗口嵌进下层箱, 合法. 这是 unassigned 长期卡 1
        的根因 —— 零宿主宽窗箱(如 idx28)只能叠在 M 箱上, 而满窗校验永远挡死这条唯一活路."""
        yard, i, j, k = pos
        if c.get("type") not in ("N1", "N2"):
            return None
        if k <= 1:
            return None
        # 仅当该落点方向"需要二次位"才允许截断(否则截断窗在公式里违规)
        if not ((c.get("type") == "N2" and yard == "R") or
                (c.get("type") == "N1" and yard == "P")):
            return None
        # 二次位自洽要求 t_le1' <= L - 4; _leave_window_first 的 hi 已含此约束(经 _plan_second)
        win = self._leave_window_first_for(pos, t_ar, t_le)
        if win is None:
            return None
        lo, hi = win
        if hi < t_ar + 1 - 1e-9:
            return None
        if hi >= t_le - 1e-9:            # 截断没更紧, 没必要生成重复候选
            return None
        # C23 守门(同栈同刻互斥): 二次位到达 = t_le1' + 1 发生在**首箱位所在栈**,
        # 若该时刻与同栈其它箱的到达/离开事件重合(1e-3 容差聚类), 即构成 C23 违反.
        # 这种冲突满窗候选不会触发(因为二次位到达时刻由满窗决定, 自然错开), 但截断窗
        # 把 t_le1' 压短后, t_le1'+1 可能正好撞上同栈事件 —— 故在此提前剔除, 让位给其它候选.
        t_ar2 = hi + 1
        for (yard2, i2, j2, k2), cal in self.occupancy.items():
            if (yard2, i2, j2) != (yard, i, j):
                continue
            for (ea, el) in cal:
                if abs(ea - t_ar2) < TIME_EPS or abs(el - t_ar2) < TIME_EPS:
                    return None
        return (t_ar, hi)

    def _leave_window_first_for(self, pos, t_ar, t_le_full):
        """_leave_window_first 的无副作用版本(给定 pos + 满窗, 不依赖 assignments 落位状态),
        供 trunc_cap 在候选枚举阶段试探截断上界。逻辑与 _leave_window_first 一致。"""
        yard, i, j, k = pos
        eps = 1e-6
        lo = t_ar + 1
        K_set = self.data.get("K1" if yard == "P" else "K2") or [1, 2]
        for uk in range(k + 1, max(K_set) + 1):
            for ua, ul in self.occupancy.get((yard, i, j, uk), []):
                if ua <= t_le_full + eps and ul >= t_ar - eps:
                    lo = max(lo, math.ceil(ul - 1e-9) + 1)
        hi = t_le_full
        if k > 1:
            for la, ll in self.occupancy.get((yard, i, j, k - 1), []):
                if la <= t_ar + eps and ll >= t_ar - eps:
                    eff_ll = self._effective_departure(yard, i, j, k - 1, la, ll)
                    hi = min(hi, math.floor(eff_ll + 1e-9) - 1)
        return lo, hi

    def _plan_second(self, idx, c, pos):
        """规划二次转运(N/M 类通用): 返回 (t_le1', t_ar2, t_le2)；不可行返回 None。
        简化模型(issue0810#3): t_ar2 = t_le1' + 1；t_le2 = L - 2。
        自洽约束 t_le2 >= t_ar2 + 1 => t_le1' <= L - 4。
        距离不再用于时间公式 (仅 _segment_distance_second/_m_second 用于 D_total)。
        t_le1' 在可行窗口内取最晚值(少占新位、多留原位, 纯由公式推出)。"""
        first = self.assignments.get((idx, 1))
        if first is None:
            return None
        fpos = first[0]
        ctype = c.get("type")
        if ctype in ("N1", "M1"):
            # P -> R, 终点列车
            if fpos[0] != "P" or pos[0] != "R":
                return None
        elif ctype in ("N2", "M2"):
            # R -> P, 终点船
            if fpos[0] != "R" or pos[0] != "P":
                return None
        else:
            return None
        t_le2 = c.get("L", 0) - 2
        win = self._leave_window_first(idx)
        if win is None:
            return None
        lo, hi = win
        # 自身时间可行: t_ar2 + 1 <= t_le2 => t_le1' + 2 <= L - 2 => t_le1' <= L - 4
        hi = min(hi, t_le2 - 2)
        if hi < lo - 1e-9:
            return None
        t_le1p = self._snap_t(hi)
        t_ar2 = t_le1p + 1
        return t_le1p, t_ar2, self._snap_t(t_le2)

    # ================= 整数时间网格强制归一 (issue0814#2/#3) =================
    @staticmethod
    def _snap_t(t):
        """把时刻吸附到整数网格。

        依据(可追溯, 非自造约束): exact/model.py 中全部时刻变量
        (t1n_imp_ar/t1n_exp_ar/t1n_*_le/t1m_*_le/t2n_*_ar/t2m_*_ar/t2*_le)
        均声明为 `within=NonNegativeIntegers`; 且 dat 中 A/L 均为整数, 简化时间模型
        (A+1 / L-2 / t_le1'+1) 在整数输入上恒产出整数。故任何非整数时刻都是浮点
        污染, 不是合法解。"""
        return int(round(float(t)))

    def _is_int_t(self, t):
        return abs(float(t) - round(float(t))) < 1e-9

    def _rebuild_occupancy_from_assignments(self):
        """以 assignments 为唯一真源重建 occupancy。

        occupancy 与 assignments 是同一份事实的两个索引, 但增删走的是"按浮点值
        近似匹配后 remove"的路径(_truncate_first/_remove_assignment), 一旦时刻被
        污染成 31.999 这类值, 匹配就可能落空而留下孤儿区间。整数归一时必须整体
        重建, 否则会把污染区间永久留在 occupancy 里(C21/C23/C24 全部据此判定)。"""
        occ = {}
        for (idx, ph), (pos, a, l) in self.assignments.items():
            occ.setdefault(self._key(pos), []).append((a, l))
        self.occupancy = occ
        # _assign_list 与 assignments 同步(报告/evaluate_constraints 依赖它)
        self._assign_list = [(idx, ph, pos, a, l)
                             for (idx, ph), (pos, a, l) in sorted(self.assignments.items())]

    def noninteger_time_count(self):
        """assignments 中非整数时刻的个数(0 = 干净的整数网格)。"""
        n = 0
        for (_pos, a, l) in self.assignments.values():
            if not self._is_int_t(a):
                n += 1
            if not self._is_int_t(l):
                n += 1
        return n

    def enforce_integer_time_grid(self):
        """把解强制拉回整数时间网格, 并修正"有二次位"箱的时刻链。返回 (snapped, rechained)。

        为什么需要这一步(issue0814#2/#3):
          历史版本把"有二次位的首位离开"写成 `t_le1' = eff_ll - 1e-3`(如 32-0.001=31.999),
          用一个亚整数偏移去规避 C23 同刻互斥检测 —— 因为检测按 1e-3 容差聚类事件,
          而 |31.999-32| == 0.001 恰好不满足 `< 1e-3`, 于是"上下层同刻离开"被判为合规。
          该值一旦写入 env/pkl 就会一路带到报告(离开时刻 31.999、二次位到达
          32.998999999999995 = 31.999+1 的浮点表示), 而公式核验只检查
          `t_le1' >= t_ar+1`, 整数性完全不校验, 故 194/194 全通过。

        修正口径(整数轴上的 C23 语义, 与 _leave_window_first 一致):
          "上层必须严格早于覆盖它的下层箱离开" 在整数轴上就是 `t_le_上 <= t_le_下 - 1`,
          即 hi = floor(eff_ll) - 1 —— 而不是减一个 1e-3 的假偏移。

        步骤:
          1) 全部时刻吸附到整数, 以 assignments 为真源重建 occupancy;
          2) 对每个有二次位的箱, 用 _leave_window_first/_plan_second 在整数网格上
             重算 (t_le1', t_ar2, t_le2); 若当前链已合规则保持不动(幂等);
          3) 重算后若二次位落点冲突(C21), 撤掉该二次位, 交给 post_repair 的
             require_second 段重新择位, 绝不留下污染时刻。
        """
        snapped = 0
        for key in list(self.assignments.keys()):
            pos, a, l = self.assignments[key]
            ia, il = self._snap_t(a), self._snap_t(l)
            if not (self._is_int_t(a) and self._is_int_t(l)):
                snapped += 1
            self.assignments[key] = (pos, ia, il)
        self._rebuild_occupancy_from_assignments()

        rechained = 0
        for idx, c in enumerate(self.containers):
            second = self.assignments.get((idx, 2))
            first = self.assignments.get((idx, 1))
            if second is None or first is None:
                continue
            fpos, f_ar, f_le = first
            pos2, t_ar2, t_le2 = second
            L = c.get("L", 0)
            win = self._leave_window_first(idx)
            if win is None:
                continue
            lo, hi = self._snap_t(win[0]), self._snap_t(win[1])
            hi = min(hi, self._snap_t(L) - 4)          # 二次位自洽: t_le1' <= L-4
            # 当前链是否已满足整数网格下的全部要求
            ok = (f_le <= hi + 1e-9 and f_le >= lo - 1e-9
                  and t_ar2 == f_le + 1 and t_le2 == self._snap_t(L) - 2)
            if ok:
                continue
            if hi < lo:
                continue                                # 窗口空, 留给 post_repair 处理
            new_le1 = hi
            new_ar2 = new_le1 + 1
            new_le2 = self._snap_t(L) - 2
            # 先摘掉旧二次位, 再判断新窗口在该落点是否可行(避免自身占用干扰)
            self._remove_assignment(idx, 2)
            self._truncate_first(idx, new_le1)
            if self._state_valid(pos2, new_ar2, new_le2):
                self._apply_occupancy(pos2, new_ar2, new_le2)
                self.assignments[(idx, 2)] = (pos2, new_ar2, new_le2)
                self._assign_list.append((idx, 2, pos2, new_ar2, new_le2))
                self._update_workload6(pos2)
            else:
                # 原落点在整数网格上放不下: 就地换位(同 _reinsert_second_n 口径)
                self._reinsert_second_n(idx, c)
            rechained += 1
        self._rebuild_occupancy_from_assignments()
        return snapped, rechained

    # ================= 箱区均衡优化 (改进 PPO 目标 + 满足 C29) =================
    def _second_distance(self, idx, spos):
        """计算某箱二次位 (mid + final) 的转运距离, 用于增量式目标评估。

        依据: 与 ppo_report.save_all_reports 的 _dist_mid/_dist_final 完全同口径,
        故本函数重算的 D 与验收报告的总距离成本一致(非自造公式)。"""
        c = self.containers[idx]
        first = self.assignments.get((idx, 1))
        if first is None:
            return 0.0
        fpos = first[0]
        ctype = c.get("type")
        data = self.data
        d_mid = 0.0
        if fpos[0] == "P" and spos[0] == "R":
            d_mid = float(data.get("Dp_to_r", {}).get((fpos[1], fpos[2], spos[1], spos[2]), 0.0))
        elif fpos[0] == "R" and spos[0] == "P":
            d_mid = float(data.get("Dr_to_p", {}).get((fpos[1], fpos[2], spos[1], spos[2]), 0.0))
        if ctype == "N1":
            d_final = self._lookup_distance(data.get("Dr_to_train"), spos) if spos[0] == "R" else self._lookup_distance(data.get("Dp_to_train"), spos)
        elif ctype == "N2":
            d_final = self._lookup_distance(data.get("Dp_to_ship"), spos) if spos[0] == "P" else self._lookup_distance(data.get("Dr_to_ship"), spos)
        elif ctype == "M1":
            d_final = self._lookup_distance(data.get("Dr_to_train"), spos)
        elif ctype == "M2":
            d_final = self._lookup_distance(data.get("Dp_to_ship"), spos)
        else:
            d_final = 0.0
        return d_mid + d_final

    def _recompute_D_total(self):
        """以 assignments 为唯一真源重算总运输距离 D(权威值, 与验收报告一致)。"""
        data = self.data
        total = 0.0
        for idx, c in enumerate(self.containers):
            first = self.assignments.get((idx, 1))
            if first is None:
                continue
            fpos = first[0]
            ctype = c.get("type")
            if ctype == "N1":
                d_first = self._lookup_distance(data.get("Dship_to_r"), fpos) if fpos[0] == "R" else self._lookup_distance(data.get("Dship_to_p"), fpos)
            elif ctype == "N2":
                d_first = self._lookup_distance(data.get("Dtrain_to_p"), fpos) if fpos[0] == "P" else self._lookup_distance(data.get("Dtrain_to_r"), fpos)
            else:
                d_first = 0.0  # M 类首箱位为静态已知, 距离不计入
            second = self.assignments.get((idx, 2))
            if second is not None:
                spos = second[0]
                d_mid = 0.0
                if fpos[0] == "P" and spos[0] == "R":
                    d_mid = float(data.get("Dp_to_r", {}).get((fpos[1], fpos[2], spos[1], spos[2]), 0.0))
                elif fpos[0] == "R" and spos[0] == "P":
                    d_mid = float(data.get("Dr_to_p", {}).get((fpos[1], fpos[2], spos[1], spos[2]), 0.0))
                if ctype == "N1":
                    d_final = self._lookup_distance(data.get("Dr_to_train"), spos) if spos[0] == "R" else self._lookup_distance(data.get("Dp_to_train"), spos)
                elif ctype == "N2":
                    d_final = self._lookup_distance(data.get("Dp_to_ship"), spos) if spos[0] == "P" else self._lookup_distance(data.get("Dr_to_ship"), spos)
                elif ctype == "M1":
                    d_final = self._lookup_distance(data.get("Dr_to_train"), spos)
                elif ctype == "M2":
                    d_final = self._lookup_distance(data.get("Dp_to_ship"), spos)
                else:
                    d_final = 0.0
                total += d_first + d_mid + d_final
            else:
                if ctype == "N1":
                    d_final = self._lookup_distance(data.get("Dr_to_train"), fpos) if fpos[0] == "R" else self._lookup_distance(data.get("Dp_to_train"), fpos)
                elif ctype == "N2":
                    d_final = self._lookup_distance(data.get("Dp_to_ship"), fpos) if fpos[0] == "P" else self._lookup_distance(data.get("Dr_to_ship"), fpos)
                elif ctype == "M1":
                    # M1 无二次位: 首箱位直达列车(港口堆场->列车计 Dp_to_train; 铁路堆场->列车=0)
                    d_final = self._lookup_distance(data.get("Dp_to_train"), fpos) if fpos[0] == "P" else self._lookup_distance(data.get("Dr_to_train"), fpos)
                elif ctype == "M2":
                    # M2 无二次位: 首箱位直达船(港口堆场->船计 Dp_to_ship; 铁路堆场->船=0)
                    d_final = self._lookup_distance(data.get("Dp_to_ship"), fpos) if fpos[0] == "P" else self._lookup_distance(data.get("Dr_to_ship"), fpos)
                else:
                    d_final = 0.0
                total += d_first + d_final
        self.D_total = total
        return total

    def _objective(self):
        return self._recompute_D_total() + F_WEIGHT * self._compute_F6()

    def optimize_balance(self, balance_target=2, obj_ceiling=None, max_passes=60, time_budget=45.0):
        """箱区均衡优化(贪心局部搜索, 重选址二次位)。

        目标: 在不破坏六硬指标、且目标函数 obj = D + 20*F6 不超过 obj_ceiling 的前提下,
        把 F6(箱区作业箱量极差) 尽量压低 —— 优先降 F6, F6 平局时降 D。
        balance_target 取 C29 的运行口径阈值(默认 2; 精确模型 epsilon=0 要求完美均衡,
        但 6 箱区整数计件通常不可达, 故以 GA/ALNS 验收常用的 ≤2 为"不违反均衡"目标)。

        为什么只动二次位: 口径 B 下 N1/N2 首位+二次位 与 M1/M2 二次位计入 workload6,
        二次位正是调节各箱区作业量的直接扳手; 重选址二次位即可把 R-1/R-2 与 P-1..P-4
        的负载拉平, 且每次改动有界(仅一个箱的一次转运), 易于守住 C21/C23/C24。

        返回 (moves, f6_before, f6_after, obj_before, obj_after)。"""
        import time as _t
        zk = ["P-1", "P-2", "P-3", "P-4", "R-1", "R-2"]
        f6_before = self._compute_F6()
        if obj_ceiling is None:
            obj_ceiling = self._recompute_D_total() + F_WEIGHT * f6_before
        if f6_before <= balance_target:
            return 0, f6_before, f6_before, obj_ceiling, obj_ceiling
        second_items = [(idx, c) for idx, c in enumerate(self.containers)
                        if (idx, 2) in self.assignments]
        hard_zero = {k: 0 for k in self._HARD_KEYS}
        moves = 0
        start = _t.time()
        while _t.time() - start < time_budget and self._compute_F6() > balance_target and moves < max_passes * 4:
            cur_F6 = self._compute_F6()
            cur_obj = self._recompute_D_total() + F_WEIGHT * cur_F6
            cands = []
            for idx, c in second_items:
                old_pos = self.assignments[(idx, 2)][0]
                old_zone = self._get_zone_key(old_pos)
                old_d = self._second_distance(idx, old_pos)
                for p in self._all_positions():
                    if not self._n_can_second(c, p):
                        continue
                    nz = self._get_zone_key(p)
                    if nz == old_zone:
                        continue
                    plan = self._plan_second(idx, c, p)
                    if plan is None:
                        continue
                    _, t_ar2, t_le2 = plan
                    if not self._state_valid(p, t_ar2, t_le2):
                        continue
                    # 增量评估(不改动状态): F6 仅受 old_zone/nz 两个箱区计件影响
                    oi, ni = zk.index(old_zone), zk.index(nz)
                    wl = [self.workload6[k] for k in zk]
                    wl[oi] -= 1
                    wl[ni] += 1
                    new_F6 = max(wl) - min(wl)
                    new_D = cur_obj - F_WEIGHT * cur_F6 + (self._second_distance(idx, p) - old_d)
                    new_obj = new_D + F_WEIGHT * new_F6
                    # 接受规则: (a) 降 F6 且 new_obj<=原始天花板; (b) F6 平且 new_obj<当前 obj
                    if new_F6 < cur_F6 and new_obj <= obj_ceiling + 1e-9:
                        cands.append((new_F6, new_obj, idx, p, plan))
                    elif new_F6 == cur_F6 and new_obj < cur_obj - 1e-9:
                        cands.append((new_F6, new_obj, idx, p, plan))
            if not cands:
                break
            cands.sort(key=lambda x: (x[0], x[1]))
            applied = False
            for new_F6, new_obj, idx, p, plan in cands:
                c = self.containers[idx]
                snap = self._state_snapshot()
                self._remove_assignment(idx, 2)
                self._write_second(idx, c, p, plan)
                self._recompute_D_total()
                m = self.six_metrics()
                if self._metrics_worse(hard_zero, m):
                    self._state_restore(snap)
                    continue
                moves += 1
                applied = True
                break
            if not applied:
                break
        f6_after = self._compute_F6()
        obj_after = self._recompute_D_total() + F_WEIGHT * f6_after
        return moves, f6_before, f6_after, obj_ceiling, obj_after

    def _truncate_first(self, idx, new_le):
        """二次转运确认后回写第一箱位: 占用区间截断到实际离开时刻并更新分配记录"""
        first = self.assignments.get((idx, 1))
        if first is None:
            return
        fpos, f_ar, f_le_full = first
        key = self._key(fpos)
        cal = self.occupancy.get(key, [])
        for it in list(cal):
            if abs(it[0] - f_ar) < 1e-9 and abs(it[1] - f_le_full) < 1e-9:
                cal.remove(it)
                break
        cal.append((f_ar, new_le))
        self.occupancy[key] = cal
        self.assignments[(idx, 1)] = (fpos, f_ar, new_le)
        for n, rec in enumerate(self._assign_list):
            if rec[0] == idx and rec[1] == 1:
                self._assign_list[n] = (idx, 1, fpos, f_ar, new_le)
                break

    # ================= INST-4: 解码后兜底修复 (不进训练梯度) =================
    def _remove_assignment(self, idx, phase):
        """移除一条分配及其占用/工作量记录, 返回被移除的记录"""
        rec = self.assignments.pop((idx, phase), None)
        if rec is None:
            return None
        pos, a, l = rec
        key = self._key(pos)
        cal = self.occupancy.get(key, [])
        for it in list(cal):
            if abs(it[0] - a) < 1e-9 and abs(it[1] - l) < 1e-9:
                cal.remove(it)
                break
        self.occupancy[key] = cal
        self._assign_list = [r for r in self._assign_list if not (r[0] == idx and r[1] == phase)]
        # 口径 B: 首位(N1/N2)与二次位(N1/N2/M1/M2)均计入 workload6, 移除时对应扣减
        if phase == 1 and self.containers[idx].get("type") in ("N1", "N2"):
            self._decrement_workload6(pos)
        elif phase == 2:
            self._decrement_workload6(pos)
        return rec

    def _write_second(self, idx, c, pos, plan):
        """修复阶段写入二次转运(与 _phase2_assign_m 同一时刻链/回写路径)"""
        t_le1p, t_ar2, t_le2 = plan
        self._truncate_first(idx, t_le1p)
        self._apply_occupancy(pos, t_ar2, t_le2)
        self.assignments[(idx, 2)] = (pos, t_ar2, t_le2)
        self._assign_list.append((idx, 2, pos, t_ar2, t_le2))
        # 口径 B: 二次位(含 N1/N2/M1/M2)计入 workload6
        self._update_workload6(pos)

    def _reinsert_first(self, idx, c):
        """为被摧毁的 N 箱重新分配首箱位(自然公式, 无二次转运)"""
        for p in self._all_positions():
            t_ar, t_le = self._compute_times(c, p)
            if not self._time_feasible(c, t_ar, t_le):
                continue
            if not self._state_valid(p, t_ar, t_le):
                continue
            self.assignments[(idx, 1)] = (p, t_ar, t_le)
            self._apply_occupancy(p, t_ar, t_le)
            self._update_workload6(p)
            self._assign_list.append((idx, 1, p, t_ar, t_le))
            return True
        return False

    def _n_requires_second(self, idx):
        """按 C4/C5: 出口箱(N2)首位于铁路堆场(R)必须到港(P)二次位;
        进口箱(N1)首位于港口堆场(P)必须到铁路堆场(R)二次位。"""
        first = self.assignments.get((idx, 1))
        if first is None:
            return False
        c = self.containers[idx]
        t = c.get("type")
        pos = first[0]
        if t == "N2" and pos[0] == "R":
            return True
        if t == "N1" and pos[0] == "P":
            return True
        return False

    def _n_can_second(self, c, pos):
        """候选枚举阶段的方向可行性(C4/C5): 不依赖 assignments 落位状态,
        仅看 (箱类型, 候选二次位 yard) 是否构成合法转运方向。
        N1/M1 首位于 P 必到 R 二次位; N2/M2 首位于 R 必到 P 二次位。"""
        if pos[0] == "P":
            return c.get("type") in ("N2", "M2")    # P 场只能接 N2/M2 的二次位(R->P)
        if pos[0] == "R":
            return c.get("type") in ("N1", "M1")    # R 场只能接 N1/M1 的二次位(P->R)
        return False

    def _reinsert_second_n(self, idx, c):
        """为 N 箱最佳努力补插二次位(满足 C4/C5), 成功返回 True。"""
        for p in self._all_positions():
            plan = self._plan_second(idx, c, p)
            if plan is None:
                continue
            _, t_ar2, t_le2 = plan
            if self._state_valid(p, t_ar2, t_le2):
                self._write_second(idx, c, p, plan)
                return True
        return False

    def _state_snapshot(self):
        """整解状态深拷贝(分配/占用/分配序/作业量), 用于事务式修复的精确回滚。"""
        return ({k: (v[0], v[1], v[2]) for k, v in self.assignments.items()},
                {k: [tuple(x) for x in v] for k, v in self.occupancy.items()},
                list(self._assign_list),
                dict(self.workload6))

    def _state_restore(self, snap):
        a, o, al, wl = snap
        self.assignments = {k: (v[0], v[1], v[2]) for k, v in a.items()}
        self.occupancy = {k: [tuple(x) for x in v] for k, v in o.items()}
        self._assign_list = list(al)
        self.workload6 = dict(wl)

    _HARD_KEYS = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")

    def _metrics_worse(self, before, after):
        """任一硬指标变差即判定本次修复得不偿失(修复绝不允许把解改坏)。"""
        return any(after.get(k, 0) > before.get(k, 0) for k in self._HARD_KEYS)

    def _restore_assignment(self, bidx, ph, rec):
        """恢复一条被 _remove_assignment 移除的分配(占用/工作量/列表), 用于回滚。"""
        if rec is None:
            return
        pos, a, l = rec
        self.assignments[(bidx, ph)] = (pos, a, l)
        self._apply_occupancy(pos, a, l)
        self._update_workload6(pos)
        self._assign_list.append((bidx, ph, pos, a, l))

    def _reinsert_first_evict(self, idx, c, depth=0, max_depth=4):
        """为未分配 N 箱恢复首位: 先 best-effort 直插(_reinsert_first);
        若当前占用下无可行槽, 则逐个尝试"阻碍全是可动 N(非 M)"的候选位: 驱逐阻碍箱(含其
        二次位与上层闭包)腾位 -> 校验腾位后确实可行 -> 写入本箱首位 -> 递归重插被驱逐箱。
        某个候选若重插失败则整体回滚并尝试下一个候选; 仅当所有候选都失败才返回 False。
        与 M 的 require_second 摧毁-重插(1208-1233)同款思路; depth 限制递归深度防死循环。"""
        if self._reinsert_first(idx, c):
            return True
        if depth >= max_depth:
            return False
        for p in self._all_positions():
            t_ar, t_le = self._compute_times(c, p)
            if not self._time_feasible(c, t_ar, t_le):
                continue
            blockers = self._blockers_at(p, t_ar, t_le)
            if blockers is None or not blockers:
                continue
            # 仅驱逐"阻碍全是可动 N(非 M 首位/二次位)"的候选位; 触及 M 则跳过
            if any(self.containers[bidx].get("type") in ("M1", "M2")
                   for bidx, _ in blockers):
                continue
            # 驱逐阻碍箱(记录两相位完整记录以便回滚)
            evicted = {}  # bidx -> (rec1, rec2)
            for bidx, _ in sorted(blockers, key=lambda x: -x[1]):
                rec2 = self._remove_assignment(bidx, 2)
                rec1 = self._remove_assignment(bidx, 1)
                evicted[bidx] = (rec1, rec2)
            if not self._state_valid(p, t_ar, t_le):
                for bidx, (rec1, rec2) in evicted.items():
                    self._restore_assignment(bidx, 1, rec1)
                    self._restore_assignment(bidx, 2, rec2)
                continue
            # 写入本箱首位
            self.assignments[(idx, 1)] = (p, t_ar, t_le)
            self._apply_occupancy(p, t_ar, t_le)
            self._update_workload6(p)
            self._assign_list.append((idx, 1, p, t_ar, t_le))
            # 递归重插被驱逐的可动 N(首位 + 二次位); 任一失败则整体回滚并尝试下一候选
            rollback = False
            for bidx in sorted(evicted):
                bc = self.containers[bidx]
                if not self._reinsert_first_evict(bidx, bc, depth + 1, max_depth):
                    rollback = True
                    break
                rec1, rec2 = evicted[bidx]
                if rec2 is not None and (bidx, 2) not in self.assignments:
                    self._reinsert_second_n(bidx, bc)
            if rollback:
                self._remove_assignment(idx, 1)
                for bidx, (rec1, rec2) in evicted.items():
                    self._restore_assignment(bidx, 1, rec1)
                    self._restore_assignment(bidx, 2, rec2)
                continue
            return True
        return False

    def _repair_unassigned_joint(self, max_depth=12, max_evict_per_step=4,
                                 call_budget=40000, time_budget=60.0,
                                 max_remaining=10, protected=None):
        """联合修复未分配 N(相位感知回溯搜索)。

        待放置项是 (箱号, 相位) 二元组:
          - (idx, 1): N1/N2 首箱位, 时刻由 _compute_times 公式给出;
          - (idx, 2): N/M 二次位, 时刻由 _plan_second 公式给出(C4/C5 方向已内含)。

        可驱逐范围(关键): M 类"首箱位"由 dat 固定不可动(_blockers_at 触及即返回 None),
        但 M 类"二次位"是求解器自选的, 与 N 的二次位同权, 因此允许驱逐并重新安置。
        这一放宽是本函数相对逐箱驱逐的核心增量: 打开了原先被 M 二次位占死的候选槽。

        驱逐语义: 阻碍是 N -> 连根拔起(两相位, 重放首位, 首位落定后按 C4/C5 再补二次位);
                  阻碍是 M -> 只拔二次位(首位不动), 重新安置其二次位。
        每个搜索节点做全状态快照(assignments/occupancy/_assign_list/workload6),
        任何失败分支精确回滚, 绝不污染原解; 深度/驱逐数/调用数/墙钟四重上限防爆炸。
        目的: 在 C21/C23/C24 守门下让全部 N 拿到首位, 即 unassigned=0。

        protected: 受保护箱集合(箱号)。这些箱一旦已落位, 搜索里的驱逐(无论直接阻碍
        还是级联)都绝不触碰它们的任何相位 —— 用于"先强制播种最受限箱(idx28 等零宿主箱),
        再让回溯只重排别的箱来给它让路"的范式, 避免级联把刚放好的关键箱又掀掉。"""
        U = {(i, 1) for i, c in enumerate(self.containers)
             if c.get("type") in ("N1", "N2") and (i, 1) not in self.assignments}
        if not U:
            return
        protected = set(protected or set())
        import time as _time
        budget = [call_budget]
        deadline = [_time.time() + time_budget]
        all_pos = self._all_positions()

        snapshot = self._state_snapshot
        restore = self._state_restore

        def evict_cost(p, t_ar, t_le, blk):
            """驱逐代价启发式。关键洞察: 若被驱逐箱的自然窗口被本箱窗口"真包含"
            (t_ar <= b.a 且 t_le > b.l), 它可以就地叠到本箱正上方一层, 几乎零代价;
            否则要另找栈, 代价高。M 二次位需重新安置, 代价最高。
            没有这个排序, DFS 会先钻进"1个阻碍但无法回填"的深坑耗尽预算。"""
            cost = 0.0
            for (b, bp) in blk:
                bc = self.containers[b]
                if bc.get("type") in ("M1", "M2"):
                    cost += 3.0
                elif bp == 2:
                    cost += 1.0
                else:
                    ba, bl = self._compute_times(bc, p)
                    if t_ar <= ba + 1e-6 and t_le > bl + 1e-6:
                        cost += 0.1      # 可原地上叠
                    else:
                        cost += 1.5
            return cost

        def cands(task, pidx=None):
            """返回 [(pos, t_ar, t_le, blockers)], 按"可回填性"代价升序。

            截断窗嵌套: 对 k>1 相位1候选, 若 trunc_cap 给出更紧的合法上限(该箱拿二次位后
            首位占用会被压到下层箱离开-1, 整数网格), 则额外生成一条"用截断窗校验"的候选——
            它绕过了满窗被 _support_ok 判死的死局, 是零宿主宽窗箱(N2 如 idx28)落到 M 箱
            正上方的唯一活路。截断候选代价更低, 排序时优先尝试。"""
            u, ph = task
            c = self.containers[u]
            if pidx is None:
                pidx = self._build_pos_index()
            out = []
            seen = set()
            for p in all_pos:
                if ph == 1:
                    t_ar, t_le = self._compute_times(c, p)
                    if not self._time_feasible(c, t_ar, t_le):
                        continue
                    windows = [(t_ar, t_le, 0.0)]   # (到达, 离开, 代价偏移)
                    wc = self.trunc_cap(p, t_ar, t_le, c)
                    if wc is not None:
                        ta, tl = wc
                        windows.insert(0, (ta, tl, -1.0))   # 截断候选优先
                else:
                    plan = self._plan_second(u, c, p)
                    if plan is None:
                        continue
                    windows = [((plan[1], plan[2], 0.0))]
                for (ta, tl, coff) in windows:
                    key = (p, ta, tl)
                    if key in seen:
                        continue
                    seen.add(key)
                    blk = self._blockers_at(p, ta, tl, pidx)
                    if blk is None:          # 触及 M 首箱位 -> 该槽不可用
                        continue
                    blk = [(b, bp) for (b, bp) in blk if b != u]
                    if len(blk) > max_evict_per_step:
                        continue
                    # 受保护箱不可动: 任何需驱逐受保护箱的候选位直接跳过
                    if any(b in protected for (b, bp) in blk):
                        continue
                    # 剪枝一(可证死枝): k>1 但下层此刻无合格支撑。阻碍只可能在第 k 层及以上,
                    # 驱逐永远补不出下层支撑, 故该候选必然失败 —— 提前剪掉, 不损完备性。
                    if not self._support_ok(p, ta, tl):
                        continue
                    # 剪枝二: 无阻碍却过不了整体校验的空槽(上层冲突等)
                    if not blk and not self._state_valid(p, ta, tl):
                        continue
                    out.append((p, ta, tl, blk, evict_cost(p, ta, tl, blk) + coff))
            out.sort(key=lambda x: (x[4], len(x[3]), x[0]))
            return [(p, a, l, b) for (p, a, l, b, _) in out]

        def do_evict(blk, add_set):
            """驱逐阻碍项并登记为待放置任务"""
            # 受保护箱: 级联中若某分支试图驱逐它, 立即拒绝(不应发生, cands 已过滤)
            if any(b in protected for (b, bp) in blk):
                return False
            for b, bph in sorted(blk, key=lambda x: -x[1]):
                if self.containers[b].get("type") in ("M1", "M2"):
                    self._remove_assignment(b, 2)   # M 只动二次位
                    add_set.add((b, 2))
                else:
                    self._remove_assignment(b, 2)
                    self._remove_assignment(b, 1)
                    add_set.add((b, 1))
            return True      # 必须显式返回 True: 调用方按布尔判定是否继续该分支

        def solve(remaining, depth):
            if not remaining:
                return True
            if depth > max_depth or budget[0] <= 0 or _time.time() > deadline[0]:
                return False
            # 待放置集合会因驱逐而增长; 不设硬上限会让每节点的候选枚举与快照
            # 呈指数膨胀, 直接把进程撑爆(实测原生崩溃)。级联过深即判失败回溯。
            if len(remaining) > max_remaining:
                return False
            budget[0] -= 1
            # 最受限优先(可行候选最少), 并缓存候选表避免重复扫描
            pidx = self._build_pos_index()          # 本节点状态固定, 索引复用
            cache = {t: cands(t, pidx) for t in remaining}
            task = min(remaining, key=lambda t: len(cache[t]))
            u, ph = task
            c = self.containers[u]
            cand_list = cache[task]
            cache = None      # 及时释放, 避免每层都驻留全量候选表
            for (p, t_ar, t_le, blk) in cand_list:
                snap = snapshot()
                nxt = set(remaining)
                nxt.discard(task)
                if not do_evict(blk, nxt):
                    restore(snap)
                    continue
                if ph == 1:
                    if not self._state_valid(p, t_ar, t_le):
                        restore(snap)
                        continue
                    self.assignments[(u, 1)] = (p, t_ar, t_le)
                    self._apply_occupancy(p, t_ar, t_le)
                    self._update_workload6(p)
                    self._assign_list.append((u, 1, p, t_ar, t_le))
                    if self._n_requires_second(u):
                        nxt.add((u, 2))
                else:
                    # 驱逐会改变同栈占用 -> 二次位时刻链需重算后再校验
                    plan = self._plan_second(u, c, p)
                    if plan is None:
                        restore(snap)
                        continue
                    _, a2, l2 = plan
                    if not self._state_valid(p, a2, l2):
                        restore(snap)
                        continue
                    self._write_second(u, c, p, plan)
                if solve(nxt, depth + 1):
                    return True
                restore(snap)
            return False

        # 阶段 A: 整体联合求解(全部未分配箱一次性放下)
        budget[0] = call_budget
        deadline[0] = _time.time() + time_budget
        if solve(set(U), 0):
            return
        # 阶段 B: 联合解不存在时不能"全有或全无"地放弃 —— 逐箱最大化安置。
        # 每箱独立预算; 成功即提交(其驱逐的箱都已在同一次搜索内回填), 失败才回滚该箱。
        # 保证单调改进: 即使无法全部清零, 也把能放的都放下。
        for task in sorted(U):
            if (task[0], 1) in self.assignments:
                continue
            budget[0] = max(2000, call_budget // max(1, len(U)))
            deadline[0] = _time.time() + max(10.0, time_budget / max(1, len(U)))
            snap = snapshot()
            if not solve({task}, 0):
                restore(snap)

        # 终态收尾: 联合搜索中可能因级联驱逐, 把某个 N 箱的"二次位"拔掉而首位还在
        # (N2 首位落 R 后按 C4/C5 必须补 P 二次位, 否则公式不通过). 该缺失在
        # post_repair 里只有当"存在完全未分配 N 箱"时才会被补 —— 这里主动对全部 N 箱
        # 补齐二次位, 不留尾巴. _reinsert_second_n 内部有 _state_valid 守门, 已合法/不缺的箱
        # 不会被改写(幂等).
        for idx, c in enumerate(self.containers):
            if (c.get("type") in ("N1", "N2") and (idx, 1) in self.assignments
                    and (idx, 2) not in self.assignments and self._n_requires_second(idx)):
                self._reinsert_second_n(idx, c)

    def _support_ok(self, pos, t_ar, t_le):
        """仅校验 k>1 时"下层是否全程有合格支撑"(即 _state_valid 的垂直支撑分支)。

        关键不变式: _blockers_at 只收集第 k 层及以上的箱(同层 + 上方闭包),
        它永远不会返回第 k-1 层的箱 —— 因此"下层支撑"在任何驱逐前后恒定不变。
        推论(本函数的用途): 某个 k>1 候选位若此刻没有下层支撑, 再驱逐多少箱也补不出
        支撑, 是可证死枝, 可以在候选枚举阶段直接剪掉且不损失完备性。
        对 idx28 这类"宽窗口且无宿主"的箱尤其关键: 它 24 个候选位里 14 个是 tier>=2,
        全部必然失败, 却因为驱逐代价更低而被启发式排在前面, 白白吃光搜索预算。"""
        yard, i, j, k = pos
        if k <= 1:
            return True
        eps = 1e-6
        lower_cal = self.occupancy.get(self._key((yard, i, j, k - 1)), [])
        for la, ll in lower_cal:
            eff_ll = self._effective_departure(yard, i, j, k - 1, la, ll)
            if la <= t_ar + eps and eff_ll > t_le + eps:
                return True
        return False

    def _build_pos_index(self):
        """位置 -> [(箱号, 相位, 到达, 离开)] 倒排索引。
        _blockers_at 原本对每个候选位都线性扫描全部 assignments(O(位置数 x 分配数)),
        在联合回溯里是主要热点; 建一次索引后按槽位直接查表。"""
        idx = {}
        for (bidx, bph), (bpos, ba, bl) in self.assignments.items():
            idx.setdefault(tuple(bpos), []).append((bidx, bph, ba, bl))
        return idx

    def _blockers_at(self, pos, t_ar, t_le, index=None):
        """找出与 (pos, [t_ar,t_le]) 占用冲突的分配项, 含上层闭包(防悬空);
        若闭包触及 M 类首箱位(dat 固定不可动)返回 None。
        index: 可选的 _build_pos_index() 结果, 传入可显著加速(语义完全一致)。"""
        eps = 1e-6
        yard, i, j, k = pos
        K_set = self.data.get("K1" if yard == "P" else "K2") or [1, 2]
        max_k = max(K_set)
        pidx = index if index is not None else self._build_pos_index()
        blockers = []
        # 直接冲突: 同位置同层; 以及本箱在场期间更高层的占用(不能在已有箱下插箱)
        pend = [(k, t_ar, t_le, True)]  # (layer, a, l, include_same_layer)
        seen = set()
        while pend:
            lay, a0, l0, inc_same = pend.pop()
            layers = [lay] if inc_same else []
            layers += list(range(lay + 1, max_k + 1))
            for lk in layers:
                for (bidx, bph, ba, bl) in pidx.get((yard, i, j, lk), ()):
                    if bl <= a0 + eps or ba >= l0 - eps:
                        continue  # 无时间重叠
                    if (bidx, bph) in seen:
                        continue
                    c_b = self.containers[bidx]
                    if bph == 1 and c_b.get("type") in ("M1", "M2"):
                        return None  # M 类首箱位不可移动
                    seen.add((bidx, bph))
                    blockers.append((bidx, bph))
                    # 移除该箱后其上方闭包也需检查(防悬空)
                    pend.append((lk, ba, bl, False))
        return blockers

    def post_repair(self, max_rounds=3, deep=False):
        """解码后确定性修复, 两段:
        (1) M 类强制转运(require_second)缺二次位 -> 小规模摧毁-重插;
        (2) N 类缺首箱位(unassigned) -> 相位感知联合回溯(事务式, 硬指标守门)。
        返回 M 段仍未修复的箱数。

        deep: False(默认)= 快档, 供训练循环逐 episode 调用, 秒级返回;
              True = 深档, 供最终解打磨/验收, 允许长时间回溯搜索。
              post_repair 在训练里每个 episode 都会跑一次, 若用深档预算会把
              80 episode 的训练拖成小时级 —— 故默认必须是快档。

        注意(修复 bug): 早期版本在 M 段无待办时直接 `return 0`, 导致第 (2) 段
        永远不执行 —— unassigned 修复形同虚设。此处改为 break, 必须走完 N 段。"""
        unresolved = 0
        # issue0814#2/#3: 进入修复前先把解拉回整数时间网格, 避免任何亚整数时刻
        # (历史遗留 31.999 / 32.998999999999995 等) 污染 C23/C24 判定与二次位回插窗口。
        self.enforce_integer_time_grid()
        for _ in range(max_rounds):
            pending = [idx for idx, c in enumerate(self.containers)
                       if c.get("require_second", False)
                       and c.get("type") in ("M1", "M2")
                       and (idx, 2) not in self.assignments]
            if not pending:
                break
            progressed = False
            for idx in pending:
                c = self.containers[idx]
                # 1) 直接尝试: 当前占用下已可行的转运位
                done_direct = False
                for p in self._all_positions():
                    plan = self._plan_second(idx, c, p)
                    if plan is None:
                        continue
                    _, t_ar2, t_le2 = plan
                    if self._state_valid(p, t_ar2, t_le2):
                        self._write_second(idx, c, p, plan)
                        done_direct = True
                        progressed = True
                        break
                if done_direct:
                    continue
                # 2) 摧毁-重插: 选阻塞箱最少的候选位
                best = None
                for p in self._all_positions():
                    plan = self._plan_second(idx, c, p)
                    if plan is None:
                        continue
                    _, t_ar2, t_le2 = plan
                    blockers = self._blockers_at(p, t_ar2, t_le2)
                    if blockers is None or not blockers:
                        continue
                    if best is None or len(blockers) < len(best[2]):
                        best = (p, plan, blockers)
                if best is None:
                    unresolved += 1
                    continue
                p, plan, blockers = best
                removed = []
                for bidx, bph in sorted(blockers, key=lambda x: -x[1]):
                    # 先移二段后移首段; 被摧毁箱两阶段全部重建
                    self._remove_assignment(bidx, 2)
                    self._remove_assignment(bidx, 1)
                    removed.append(bidx)
                self._write_second(idx, c, p, plan)
                progressed = True
                for bidx in sorted(set(removed)):
                    self._reinsert_first(bidx, self.containers[bidx])
            if not progressed:
                break
        pending = [idx for idx, c in enumerate(self.containers)
                   if c.get("require_second", False)
                   and c.get("type") in ("M1", "M2")
                   and (idx, 2) not in self.assignments]
        # ---- 未分配 N 箱修复(事务式) ----
        # 只用相位感知联合回溯: 它每次写入都过 _state_valid, 且分支失败精确回滚。
        # 不再调用 _reinsert_first_evict —— 实测它会引入 C21/C23 违规(其递归重插路径
        # 缺少写入后的整体校验), 属于"越修越坏", 已从流水线剔除。
        # 整段用快照 + 硬指标守门包住: 修完若任一硬指标变差, 一律回滚到修复前。
        if any(c.get("type") in ("N1", "N2") and (i, 1) not in self.assignments
               for i, c in enumerate(self.containers)):
            before = self.six_metrics()
            snap = self._state_snapshot()
            if deep:
                self._repair_unassigned_joint(max_depth=20, max_remaining=16,
                                              max_evict_per_step=6,
                                              call_budget=300000, time_budget=60.0)
            else:
                self._repair_unassigned_joint(max_depth=8, max_remaining=8,
                                              max_evict_per_step=3,
                                              call_budget=4000, time_budget=2.0)
            # 为补插到位的 N 箱补齐二次位(满足 C4/C5 首位->二次位 规则)
            for idx, c in enumerate(self.containers):
                if (c.get("type") in ("N1", "N2") and (idx, 1) in self.assignments
                        and (idx, 2) not in self.assignments
                        and self._n_requires_second(idx)):
                    self._reinsert_second_n(idx, c)
            if self._metrics_worse(before, self.six_metrics()):
                self._state_restore(snap)
        # 改进 PPO: 深档末端做箱区均衡优化(重选址二次位压低 F6), 满足 C29 且不抬高目标函数。
        # 仅 deep(最终打磨/验收) 触发, 训练快档(deep=False) 不跑, 避免 80 episode 被拖慢。
        if deep:
            try:
                mv, f6b, f6a, ob, oa = self.optimize_balance(balance_target=2)
                if mv:
                    print(f"[optimize_balance] moves={mv} F6 {f6b}->{f6a} obj {ob:.1f}->{oa:.1f}")
            except Exception as _e:
                print(f"[optimize_balance] skipped: {_e}")
        # issue0814#2/#3: 出口前最终再归一一次, 保证返回给验收/训练/报告的解必然整数洁净
        # (幂等: 若已是整数网格则只做重建校验, 不改变任何合法解)。
        self.enforce_integer_time_grid()
        return len(pending)
    
    def _segment_distance_m_second(self, c, pos):
        """
        M1/M2容器第二阶段距离计算
        包括: 中间转移距离 + 最终到达目的地的距离
        """
        ctype = c.get("type")
        d_mid = 0.0
        d_final = 0.0
        
        if self.current_first is None:
            return 0.0
        
        first_pos = self.current_first[0]
        
        if ctype == "M1":
            # M1: P -> R -> 列车
            if first_pos[0] == "P" and pos[0] == "R":
                d_mid = self._lookup_distance_4tuple(
                    self.data.get("Dp_to_r"),
                    first_pos, pos
                )
                d_final = self._lookup_distance(self.data.get("Dr_to_train"), pos)
        
        elif ctype == "M2":
            # M2: R -> P -> 船
            if first_pos[0] == "R" and pos[0] == "P":
                d_mid = self._lookup_distance_4tuple(
                    self.data.get("Dr_to_p"),
                    first_pos, pos
                )
                d_final = self._lookup_distance(self.data.get("Dp_to_ship"), pos)
        
        return d_mid + d_final
    
    def _lookup_distance_4tuple(self, table, from_pos, to_pos):
        """
        查找4元组距离表 (Dp_to_r 或 Dr_to_p)
        表格式: {(i1, j1, i2, j2): distance}
        """
        if table is None or from_pos is None or to_pos is None:
            return 0.0
        
        # from_pos = (yard_type, i, j, k), to_pos = (yard_type, i, j, k)
        key = (from_pos[1], from_pos[2], to_pos[1], to_pos[2])
        return float(table.get(key, 0.0))

    def _time_feasible(self, c, t_ar, t_le):
        # 简化模型(issue0810#3): 最短停留 = 1, 不再含 C
        return t_le >= t_ar + 1

    def _time_feasible_second(self, c, t_ar, t_le):
        return t_le >= t_ar + 1

    def _state_valid(self, pos, t_ar, t_le):
        # 1. Check current slot occupancy
        # 严格分离(issue0810#1): 同箱位禁止 t_le == a (前箱离开时刻 = 后箱到达时刻)
        cal = self.occupancy.get(self._key(pos), [])
        eps = 1e-6
        for a,l in cal:
            if not (t_le < a - eps or t_ar > l + eps):
                return False
        
        # 2. Check Vertical Constraints (泛化到任意层数, K 集合来自 dat 的 K1/K2)
        yard, i, j, k = pos
        
        # 放 k 层(k>1): 下层 k-1 必须全程有箱, 且下层箱严格晚于本箱离开 (C23+C24 联合掩码)
        if k > 1:
            lower_pos = (yard, i, j, k - 1)
            lower_cal = self.occupancy.get(self._key(lower_pos), [])
            covered = False
            for la, ll in lower_cal:
                # Lower container must arrive before (or at) t_ar AND leave STRICTLY after t_le
                # Issue 1223: Upper departure must be earlier than Lower departure
                # C23 链传播: 下层箱的实际离开受其自身下方箱限制(有效上界),
                # 否则会在冲突栈上方放箱导致强制转运窗口被压空
                eff_ll = self._effective_departure(yard, i, j, k - 1, la, ll)
                if la <= t_ar + eps and eff_ll > t_le + eps:
                    covered = True
                    break
            if not covered:
                return False

        # 放 k 层: 所有更高层在本箱在场期间必须无占用冲突(不能在已有箱下方插箱)
        K_set = self.data.get("K1" if yard == "P" else "K2") or [1, 2]
        max_k = max(K_set)
        for uk in range(k + 1, max_k + 1):
            upper_pos = (yard, i, j, uk)
            upper_cal = self.occupancy.get(self._key(upper_pos), [])
            for ua, ul in upper_cal:
                # Upper must NOT overlap with our stay
                if not (t_le <= ua + eps or t_ar >= ul - eps):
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
        zone_key = self._get_zone_key(pos)
        if zone_key in self.workload6:
            self.workload6[zone_key] += 1

    def _decrement_workload6(self, pos):
        """
        减少指定位置对应箱区的工作量统计
        """
        zone_key = self._get_zone_key(pos)
        if zone_key in self.workload6:
            self.workload6[zone_key] = max(0, self.workload6[zone_key] - 1)

    def _compute_F6(self):
        vals = [self.workload6["P-1"],self.workload6["P-2"],self.workload6["P-3"],self.workload6["P-4"],self.workload6["R-1"],self.workload6["R-2"]]
        return max(vals) - min(vals)

    def _type_matches_second(self, c, p):
        if c.get("type") == "N1":
            # N1类型集装箱只有当初始箱位在港口堆场时才允许分配铁路堆场的第二箱位
            if self.current_first is not None:
                first_pos = self.current_first[0]
                is_first_port = isinstance(first_pos, tuple) and len(first_pos) >= 1 and first_pos[0] == "P"
                if is_first_port:
                    return p[0] == "R"
                else:
                    return False  # 初始位置不在港口堆场，不允许分配第二箱位
            else:
                return False
        if c.get("type") == "N2":
            # N2类型集装箱只有当初始箱位在铁路堆场时才允许分配港口堆场的第二箱位
            if self.current_first is not None:
                first_pos = self.current_first[0]
                is_first_railway = isinstance(first_pos, tuple) and len(first_pos) >= 1 and first_pos[0] == "R"
                if is_first_railway:
                    return p[0] == "P"
                else:
                    return False  # 初始位置不在铁路堆场，不允许分配第二箱位
            else:
                return False
        return True


    def _filter_balance(self, idxs, positions):
        """
        硬约束驱动的候选选择函数
        
        策略:
        1. 【λ1/λ2比例约束】优先满足N1铁路≥港口、N2港口≥0.5
        2. 【硬配额约束】排除会导致Zone超过配额的候选
        3. 【最小负载优先】优先选择当前负载最小的Zone
        4. 【回退机制】仅在无可选候选时放开约束
        """
        cur = [self.workload6["P-1"], self.workload6["P-2"], self.workload6["P-3"], 
               self.workload6["P-4"], self.workload6["R-1"], self.workload6["R-2"]]
        zone_keys = ["P-1", "P-2", "P-3", "P-4", "R-1", "R-2"]
        m_occ = [self.m_occupancy[k] for k in zone_keys]
        
        # 辅助函数：获取位置对应的zone索引
        def get_zone_idx(p):
            if p[0] == "P":
                return p[1] - 1
            else:
                return 4 if p[1] <= 2 else 5
        
        # 获取当前容器信息
        c = self.containers[self.idx] if self.idx < len(self.containers) else None
        ctype = c.get("type") if c else None
        
        # ========== λ1/λ2约束：采用Exact风格 ==========
        # Exact算法策略：首箱位分布由F6均衡驱动
        # N1可通过第二箱位去铁路满足运输需求
        # N2可通过第二箱位去港口满足运输需求
        # 这样首箱位可以更均匀分布在各Zone，实现F6=0
        
        # ========== F6均衡过滤：基于总工作量 ==========
        # 修复: 仅统计N1/N2容器 (共12个)，因为workload6只统计这些
        n_n_type = len([c for c in self.containers if c.get("type") in ("N1", "N2")])
        ideal_total_per_zone = (n_n_type + 5) // 6
        
        # 硬配额过滤：优先选择能使总工作量更均衡的Zone
        quota_ok_candidates = []
        for i in idxs:
            p = positions[i]
            zone_idx = get_zone_idx(p)
            new_total_load = cur[zone_idx] + 1
            # 允许略微超过理想值，但优先选择负载小的
            if new_total_load <= ideal_total_per_zone:
                quota_ok_candidates.append((i, zone_idx, new_total_load))
        
        if quota_ok_candidates:
            # 进一步筛选：只保留当前负载最小的Zone对应的候选
            min_cur_load = min([cur[z_idx] for _, z_idx, _ in quota_ok_candidates])
            best_candidates = [i for i, z_idx, _ in quota_ok_candidates if cur[z_idx] == min_cur_load]
            return best_candidates
        
        # 回退：选择F6最小的
        return self._select_best_f6(idxs, positions, cur)
    
    def _select_best_f6(self, idxs, positions, cur):
        """在候选中选择使F6最小的"""
        def get_zone_idx(p):
            if p[0] == "P":
                return p[1] - 1
            else:
                return 4 if p[1] <= 2 else 5
        
        scores = []
        for i in idxs:
            p = positions[i]
            zone_idx = get_zone_idx(p)
            nxt = cur.copy()
            nxt[zone_idx] += 1
            f6 = max(nxt) - min(nxt)
            scores.append((i, f6))
        
        scores.sort(key=lambda x: x[1])
        if scores:
            best_f6 = scores[0][1]
            return [i for i, f6 in scores if f6 == best_f6]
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
        if c.get("type") == "N1":
            if pos[0] == "R":
                d = self.data.get("Dship_to_r", None)
                return self._lookup_distance(d, pos)
            elif pos[0] == "P":
                d = self.data.get("Dship_to_p", None)
                return self._lookup_distance(d, pos)
        if c.get("type") == "N2":
            if pos[0] == "P":
                d = self.data.get("Dtrain_to_p", None)
                return self._lookup_distance(d, pos)
            elif pos[0] == "R":
                d = self.data.get("Dtrain_to_r", None)
                return self._lookup_distance(d, pos)
        return 0.0

    def _segment_distance_second(self, c, pos):
        d_mid = 0.0
        if self.current_first is not None:
            first_pos = self.current_first[0]
            if first_pos[0] == "P" and pos[0] == "R":
                d_mid = self._lookup_distance(self.data.get("Dp_to_r", None), pos)
            if first_pos[0] == "R" and pos[0] == "P":
                d_mid = self._lookup_distance(self.data.get("Dr_to_p", None), pos)
        d_return = 0.0
        if c.get("type") == "N1":
            # N1进口集装箱最终去列车
            if pos[0] == "R":
                d_return = self._lookup_distance(self.data.get("Dr_to_train", None), pos)
            else:
                d_return = self._lookup_distance(self.data.get("Dp_to_train", None), pos)
        if c.get("type") == "N2":
            # N2出口集装箱最终去船
            if pos[0] == "P":
                d_return = self._lookup_distance(self.data.get("Dp_to_ship", None), pos)
            else:
                d_return = self._lookup_distance(self.data.get("Dr_to_ship", None), pos)
        self.D_total += d_mid + d_return
        return d_mid + d_return

    def _final_leg_distance(self, c, pos):
        """从 pos 直接去目的地(N1/M1→列车, N2/M2→船)的末段距离, 用于转运收益计价"""
        if pos is None:
            return 0.0
        if c.get("type") in ("N1", "M1"):
            table = self.data.get("Dp_to_train") if pos[0] == "P" else self.data.get("Dr_to_train")
        else:
            table = self.data.get("Dp_to_ship") if pos[0] == "P" else self.data.get("Dr_to_ship")
        return self._lookup_distance(table, pos)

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
        # w1_liein_p/r 格式: (m_id, i, j, k)
        for idx, pos in enumerate(self.data.get("w1_liein_p", [])):
            if len(pos) >= 4:
                m_id, i, j, k = pos[0], pos[1], pos[2], pos[3]
                if m_id - 1 < len(m1):
                    self._apply_occupancy(("P", i, j, k), 0, m1[m_id - 1])
        for idx, pos in enumerate(self.data.get("w1_liein_r", [])):
            if len(pos) >= 4:
                m_id, i, j, k = pos[0], pos[1], pos[2], pos[3]
                if m_id - 1 < len(m1):
                    self._apply_occupancy(("R", i, j, k), 0, m1[m_id - 1])
        for idx, pos in enumerate(self.data.get("z1_liein_p", [])):
            if len(pos) >= 4:
                m_id, i, j, k = pos[0], pos[1], pos[2], pos[3]
                if m_id - 1 < len(m2):
                    self._apply_occupancy(("P", i, j, k), 0, m2[m_id - 1])
        for idx, pos in enumerate(self.data.get("z1_liein_r", [])):
            if len(pos) >= 4:
                m_id, i, j, k = pos[0], pos[1], pos[2], pos[3]
                if m_id - 1 < len(m2):
                    self._apply_occupancy(("R", i, j, k), 0, m2[m_id - 1])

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
            skip_prob = min(0.9, 0.2 + 0.3 * over)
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

    def six_metrics(self):
        """六项硬指标统一计算 (与用户验收口径一致):
        C21(同箱位时间冲突) / C23(同栈上下层时序) / C24(上层非空下层空) /
        未分配数 / 公式不通过数 / 初始箱位与 dat 不符数"""
        from collections import defaultdict
        eps = 1e-6
        C = self.C; v = self.v
        data = self.data or {}
        # ---- C21 ----
        c21 = 0
        non_integer = 0   # issue0814#2/#3: 非整数时刻计数(整数网格是硬约束, 任何非整数即污染)
        for cal in self.occupancy.values():
            cs = sorted(cal, key=lambda x: x[0])
            for i in range(1, len(cs)):
                a1, l1 = cs[i-1]; a2, l2 = cs[i]
                # 严格分离: 前箱离开 == 后箱到达 视为冲突(用户验收口径, 禁止同箱位 l1==a2)
                if not (l1 < a2 - eps or l2 < a1 - eps):
                    c21 += 1
        # ---- C23: 同栈同刻互斥 (同一栈位(yard,i,j)同一时刻最多一个操作: 到达/离开) ----
        #     口径与 ALNS 参考校验器(constraints.py::_check_grouped_simultaneous_operations)一致:
        #     同一栈位在时间上聚类(容差 1e-3)后, 若同一时刻出现 >1 个操作(到达/离开)即计为违反;
        #     t=0 全部为到达(初始堆存/计划到达)不计入互斥。
        #     注意: 本项与 C24 不同 —— C24 检查"上层非空而下层为空"(下层合并覆盖须包含上层窗口),
        #     而 C23 检查同栈同刻的操作互斥, 二者不可混淆(原单箱包含式检查无规范依据, 已废弃)。
        # ---- C24: 垂直堆叠(上层非空而下层为空) —— 下层合并覆盖必须包含上层窗口 ----
        c23 = c24 = 0
        stack_events = defaultdict(list)  # (yard,i,j) -> [(t, 'a'/'d'), ...]
        for (yard, i, j, k), cal in self.occupancy.items():
            for (ar, le) in cal:
                stack_events[(yard, i, j)].append((ar, 'a'))
                stack_events[(yard, i, j)].append((le, 'd'))
        for stack, evs in stack_events.items():
            evs_sorted = sorted(evs, key=lambda x: x[0])
            groups = []
            if evs_sorted:
                cur = [evs_sorted[0]]
                for e in evs_sorted[1:]:
                    if abs(e[0] - cur[-1][0]) < TIME_EPS:
                        cur.append(e)
                    else:
                        groups.append(cur); cur = [e]
                groups.append(cur)
            for g in groups:
                if len(g) <= 1:
                    continue
                t0 = g[0][0]
                # t=0 全部为到达 -> 初始状态(已堆存集装箱到达 / N 型计划到达), 不计入互斥
                if abs(t0) < TIME_EPS and all(kd == 'a' for _, kd in g):
                    continue
                c23 += 1
        by_cell = defaultdict(dict)
        for (yard, i, j, k), cal in self.occupancy.items():
            by_cell[(yard, i, j)].setdefault(k, []).extend(cal)
        for cell, layers in by_cell.items():
            for k in sorted(layers):
                if k == 1:
                    continue
                lower = layers.get(k-1, [])
                lower_merged = self._merge_intervals(lower)
                for ua, ul in layers[k]:
                    if not any(la <= ua + eps and ll >= ul - eps for la, ll in lower_merged):
                        c24 += 1
        # ---- 未分配 (N1/N2 无首箱位) ----
        n_idx = [i for i, c in enumerate(self.containers) if c.get("type") in ("N1", "N2")]
        unassigned = sum(1 for i in n_idx if (i, 1) not in self.assignments)
        # ---- 公式核对 (简化时间模型: 到港+1 / 离港-2, 不依赖距离) ----
        formula_fail = 0; formula_total = 0
        for (idx, phase), (pos, t_ar, t_le) in self.assignments.items():
            c = self.containers[idx]; t = c.get("type")
            A = c.get("A", 0); L = c.get("L", 0)
            has_second = (idx, 2) in self.assignments
            # issue0814#2/#3: 整数网格是硬约束(见 exact/model.py NonNegativeIntegers 与
            # 简化时间模型)。任何非整数时刻都是污染, 既计为 formula_fail(纳入"公式不通过"
            # 验收口径) 也单独计数, 确保即便漏过 enforce 归一也能在此被发现。
            if not self._is_int_t(t_ar) or not self._is_int_t(t_le):
                non_integer += 1
                formula_fail += 1
            if phase == 1:
                # 首位到达: 待分配=到港+1; M 类已在位=0
                exp_ar = 0.0 if t in ("M1", "M2") else (A + 1)
                formula_total += 1
                if abs(t_ar - exp_ar) > 1e-4:
                    formula_fail += 1
                if not has_second:
                    # 无二次位: 首位离开 = 离港 - 2
                    formula_total += 1
                    if abs(t_le - (L - 2)) > 1e-4:
                        formula_fail += 1
                else:
                    # 有二次位: 首位离开仅需 ≥ 首位到达 + 1
                    formula_total += 1
                    if t_le < t_ar + 1 - 1e-4:
                        formula_fail += 1
            else:
                # 二次位: 到达 = 首位离开 + 1; 离开 = 离港 - 2
                first = self.assignments.get((idx, 1))
                if first:
                    f_le = first[2]
                    exp_ar = f_le + 1
                    exp_le = L - 2
                    formula_total += 1
                    if abs(t_ar - exp_ar) > 1e-4:
                        formula_fail += 1
                    formula_total += 1
                    if abs(t_le - exp_le) > 1e-4:
                        formula_fail += 1
        # ---- 初始箱位与 dat 不符 (M 类) ----
        init_mismatch = 0
        for idx, c in enumerate(self.containers):
            if c.get("type") not in ("M1", "M2"):
                continue
            ip = c.get("initial_pos")
            first = self.assignments.get((idx, 1))
            if ip is None or first is None or tuple(first[0]) != tuple(ip):
                init_mismatch += 1
        return {
            "C21": c21, "C23": c23, "C24": c24,
            "unassigned": unassigned, "n_total": len(n_idx),
            "formula_fail": formula_fail, "formula_total": formula_total,
            "init_mismatch": init_mismatch,
            "non_integer_times": non_integer,
        }

    def evaluate_constraints(self):
        time_total = 0
        time_pass = 0
        state_total = 0
        state_pass = 0
        for (ci, ph, pos, t_ar, t_le) in self._assign_list:
            time_total += 1
            # 时间计算约束(C11-C18): 最短停留. 模型最小停留为 1 (与独立验证器
            # verify_ppo_result 口径一致: 最短停留=1, 且公式核验用 t_le >= t_ar+1)。
            # 注意: 此前误用 self.C(=2) 作为阈值, 会把"二次位/转运位"停留=1 的合法
            # 交接箱全部误判为违反, 导致 C11-C18 假阴性. 统一按最小停留=1 校验。
            # M类首箱位为 dat 给定、t=0 前已在位, 不再单独豁免(停留>=1 自然成立)。
            if t_le >= t_ar + 1 - 1e-9:
                time_pass += 1
            state_total += 1
            # 检查状态有效性（排除自身占用）
            k = self._key(pos)
            others = []
            found_self = False
            eps = 1e-6
            for interval in self.occupancy.get(k, []):
                # 使用 epsilon 处理浮点数比较
                if abs(interval[0] - t_ar) < eps and abs(interval[1] - t_le) < eps and not found_self:
                    found_self = True
                else:
                    others.append(interval)
            
            is_valid = True
            for a, l in others:
                # 严格分离: 前箱离开 == 后箱到达 视为冲突(用户验收口径)
                if not (t_le < a - eps or t_ar > l + eps):
                    is_valid = False
                    with open("violations.log", "a") as vf:
                        vf.write(f"VIOLATION: State invalid for {pos} at [{t_ar}, {t_le}]. Conflict with [{a}, {l}]\n")
                    break
            if is_valid:
                state_pass += 1
        # occupancy conflicts count
        conflicts = 0
        for k_pos, cal in self.occupancy.items():
            cal_sorted = sorted(cal, key=lambda x: x[0])
            for i in range(1, len(cal_sorted)):
                a1,l1 = cal_sorted[i-1]
                a2,l2 = cal_sorted[i]
                eps = 1e-6
                # 严格分离: l1==a2 视为冲突
                if not (l1 < a2 - eps or l2 < a1 - eps):
                    conflicts += 1
                    with open("violations.log", "a") as vf:
                        vf.write(f"VIOLATION: Conflict at {k_pos}: [{a1}, {l1}] overlaps with [{a2}, {l2}]\n")
        f6 = self._compute_F6()
        balance_violation = 1 if f6 > self.tolerance else 0
        # vertical stacking stats
        up_total, up_invalid, up_rate = self._compute_vertical_stack_stats()
        
        # N类覆盖率检查
        n_type_indices = [idx for idx, c in enumerate(self.containers) if c.get("type") in ("N1", "N2")]
        assigned_n_first = len([1 for (idx, phase) in self.assignments.keys() if phase == 1 and idx in n_type_indices])
        coverage_ok = (assigned_n_first == len(n_type_indices))
        
        # 计算N1/N2的初始位置分布 (严格按照issue1222要求：初始箱位)
        n1_railway = 0
        n1_port = 0
        n2_coast = 0
        n2_non_coast_rail = 0
        
        for idx, c in enumerate(self.containers):
            # 获取初始位置（第一阶段分配）
            first = self.assignments.get((idx, 1))
            if not first:
                continue
            
            initial_pos = first[0]
            
            if c.get("type") == "N1":
                if initial_pos[0] == "R":
                    n1_railway += 1
                elif initial_pos[0] == "P":
                    n1_port += 1
                        
            elif c.get("type") == "N2":
                if initial_pos[0] == "P":
                    if initial_pos[2] <= 2: # 靠近海 (j=1,2)
                        n2_coast += 1
                    else:
                        n2_non_coast_rail += 1
                elif initial_pos[0] == "R":
                    n2_non_coast_rail += 1

        # 检查λ1约束: N1铁路 >= λ1 * N1港口
        lambda1_ok = True
        if n1_port > 0:
            lambda1_ok = (n1_railway / n1_port >= self.lambda1)
        
        # 检查λ2约束: N2靠海 >= λ2 * (N2非靠海 + N2铁路)
        lambda2_ok = True
        if n2_non_coast_rail > 0:
            lambda2_ok = (n2_coast / n2_non_coast_rail >= self.lambda2)
        
        # 六项硬指标 (用户验收口径): 硬可行性仅由这六项判定, F6/λ1/λ2 仅作参考
        six = self.six_metrics()
        hard_feasible = (six["C21"] == 0 and six["C23"] == 0 and six["C24"] == 0
                         and six["unassigned"] == 0 and six["formula_fail"] == 0
                         and six["init_mismatch"] == 0)
        # 计算满足的约束组数
        satisfied = 0
        total_groups = 8  # 8个约束组（时间、状态、冲突、均衡、垂直堆叠、覆盖率、λ1、λ2）
        satisfied += 1 if time_pass == time_total else 0  # 时间约束
        satisfied += 1 if state_pass == state_total else 0  # 箱位状态约束
        satisfied += 1 if conflicts == 0 else 0            # 箱位冲突
        satisfied += 1 if balance_violation == 0 else 0    # Zone均衡
        satisfied += 1 if up_invalid == 0 else 0           # 垂直堆叠
        satisfied += 1 if coverage_ok else 0               # N类覆盖率
        satisfied += 1 if lambda1_ok else 0                # λ1比例约束
        satisfied += 1 if lambda2_ok else 0                # λ2比例约束
        rate = 100.0 * satisfied / total_groups
        return {
            "six": six,
            "hard_feasible": hard_feasible,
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
            "coverage_ok":coverage_ok,
            "lambda1_ok":lambda1_ok,
            "n1_railway":n1_railway,
            "n1_port":n1_port,
            "lambda2_ok":lambda2_ok,
            "n2_coast":n2_coast,
            "n2_non_coast_rail":n2_non_coast_rail,
        }

    def _merge_intervals(self, intervals):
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
        # sum over all (yard,i,j): upper occupied total and invalid (upper occupied while lower empty)
        # 泛化到任意层数: 逐层 k>1 对照 k-1
        from collections import defaultdict
        by_cell = defaultdict(dict)
        for (yard,i,j,k), cal in self.occupancy.items():
            by_cell[(yard,i,j)].setdefault(k, []).extend(cal)
        upper_total = 0
        upper_invalid = 0
        for cell, layers in by_cell.items():
            for k in sorted(layers):
                if k == 1:
                    continue
                lower = self._merge_intervals(layers.get(k-1, []))
                upper = self._merge_intervals(layers.get(k, []))
                # total upper occupied time
                for a,l in upper:
                    upper_total += max(0, l - a)
                # invalid: time when upper occupied but lower not
                for ua, ul in upper:
                    remaining = [(ua, ul)]
                    # subtract lower covered parts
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

class _LegacyDataLoader:
    """[已废弃] 旧版内置数据加载器: 不构建 M1/M2 容器(丢失已存箱)、不解析 K1/K2。
    请使用 ppo_data.DataLoader(真实训练链路)。保留仅供历史对照。"""
    def load_example6C(self, path):
        with open(path, "r", encoding="utf-8") as f:
            txt = f.read()
        def parse_pairs(block):
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            arr = []
            for l in lines:
                parts = l.split()
                if len(parts)>=2 and parts[0].isdigit():
                    arr.append(int(parts[1]))
            return arr
        def parse_triples(block):
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            out = {}
            for l in lines:
                p = l.split()
                if len(p)>=3 and p[0].isdigit():
                    out[(int(p[0]), int(p[1]))] = float(p[2])
            return out
        def parse_quintuples(block):
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            out = {}
            for l in lines:
                p = l.split()
                if len(p)>=5 and p[0].isdigit():
                    out[(int(p[0]), int(p[1]), int(p[2]), int(p[3]))] = float(p[4])
            return out
        get = lambda key: self._extract(txt, key)
        I1 = self._extract_set(txt, "set I1 :=")
        I2 = self._extract_set(txt, "set I2 :=")
        J1coast = self._extract_set(txt, "set J1coast :=")
        J1notcoast = self._extract_set(txt, "set J1notcoast :=")
        J2 = self._extract_set(txt, "set J2 :=")
        Aimp = parse_pairs(get("param Aimp :="))
        Aexp = parse_pairs(get("param Aexp :="))
        Limp_n = parse_pairs(get("param Limp_n :="))
        Lexp_n = parse_pairs(get("param Lexp_n :="))
        Limp_m = parse_pairs(get("param Limp_m :="))
        Lexp_m = parse_pairs(get("param Lexp_m :="))
        w1_p = self._parse_positions(get("param w1_liein_p :="))
        w1_r = self._parse_positions(get("param w1_liein_r :="))
        z1_p = self._parse_positions(get("param z1_liein_p :="))
        z1_r = self._parse_positions(get("param z1_liein_r :="))
        Dship_to_p = parse_triples(get("Dship_to_p :="))
        Dship_to_r = parse_triples(get("Dship_to_r :="))
        Dtrain_to_p = parse_triples(get("Dtrain_to_p :="))
        Dtrain_to_r = parse_triples(get("Dtrain_to_r :="))  # 列车到铁路堆场距离
        Dp_to_ship = parse_triples(get("Dp_to_ship :="))
        Dr_to_ship = parse_triples(get("Dr_to_ship :="))
        Dr_to_train = parse_triples(get("Dr_to_train :="))  # 铁路堆场到列车距离
        Dp_to_train = parse_triples(get("Dp_to_train :="))  # 港口堆场到列车距离
        Dp_to_r = parse_quintuples(get("Dp_to_r :="))
        Dr_to_p = parse_quintuples(get("Dr_to_p :="))
        containers = []
        for i,a in enumerate(Aimp):
            l = Limp_n[i] if i < len(Limp_n) else a+2
            containers.append({"type":"N1","A":a,"L":l,"allow_second":True})
        for i,a in enumerate(Aexp):
            l = Lexp_n[i] if i < len(Lexp_n) else a+2
            containers.append({"type":"N2","A":a,"L":l,"allow_second":True})
        return {
            "I1":I1,"I2":I2,"J1coast":J1coast,"J1notcoast":J1notcoast,"J2":J2,
            "Aimp":Aimp,"Aexp":Aexp,"Limp_n":Limp_n,"Lexp_n":Lexp_n,"Limp_m":Limp_m,"Lexp_m":Lexp_m,
            "w1_liein_p":w1_p,"w1_liein_r":w1_r,"z1_liein_p":z1_p,"z1_liein_r":z1_r,
            "Dship_to_p":self._to_array(Dship_to_p, len(I1), len(J1coast)+len(J1notcoast)),
            "Dship_to_r":self._to_array(Dship_to_r, len(I2), len(J2)),
            "Dtrain_to_p":self._to_array(Dtrain_to_p, len(I1), len(J1coast)+len(J1notcoast)),
            "Dtrain_to_r":self._to_array(Dtrain_to_r, len(I2), len(J2)),
            "Dp_to_ship":self._to_array(Dp_to_ship, len(I1), len(J1coast)+len(J1notcoast)),
            "Dr_to_ship":self._to_array(Dr_to_ship, len(I2), len(J2)),
            "Dr_to_train":self._to_array(Dr_to_train, len(I2), len(J2)),
            "Dp_to_train":self._to_array(Dp_to_train, len(I1), len(J1coast)+len(J1notcoast)),
            "Dp_to_r":Dp_to_r,"Dr_to_p":Dr_to_p,
            "containers":containers
        }

    def _extract(self, txt, key):
        i = txt.find(key)
        if i == -1:
            return ""
        j = txt.find(";", i)
        return txt[i+len(key):j]

    def _extract_set(self, txt, key):
        block = self._extract(txt, key)
        return [int(x) for x in block.strip().split() if x.isdigit()]

    def _parse_positions(self, block):
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        out = []
        for l in lines:
            p = l.split()
            if len(p)>=6:
                # 返回 (m_id, i, j, k)
                out.append((int(p[1]), int(p[2]), int(p[3]), int(p[4])))
        return out

    def _to_array(self, mapping, h, w):
        arr = np.zeros((h, w), dtype=np.float32)
        for (i,j),v in mapping.items():
            if 1<=i<=h and 1<=j<=w:
                arr[i-1,j-1] = float(v)
        return arr

def run_episode(env, agent, data, ep_no, tag, action_log=None):
    done = False
    s = env.reset(data)
    ep_reward = 0.0
    prev_idx = -1
    rpt_same = 0
    times = []
    m_times = []
    p_times = []
    a_times = []
    e_times = []
    while not done:
        t0 = time.time()
        t_mask0 = time.time()
        mask = env.compute_action_mask(s)
        t_mask = time.time() - t_mask0
        t_pref0 = time.time()
        pref = env.alns_candidates()
        t_pref = time.time() - t_pref0
        t_act0 = time.time()
        a, lp, v = agent.act(s, mask=mask, preferred=pref)
        t_act = time.time() - t_act0
        t_env0 = time.time()
        curr_idx = env.idx
        curr_phase = env.phase
        pos_decoded = None
        pos_str = "skip" if a == len(env._all_positions()) else "unknown"
        if a != len(env._all_positions()):
            try:
                pos_decoded = env._decode_action(a)
                pos_str = ("港口堆场" if pos_decoded[0]=="P" else "铁路堆场") + str((pos_decoded[1], pos_decoded[2], pos_decoded[3]))
            except Exception:
                pos_str = "unknown"
        ns, r, done, info = env.step(a)
        t_env = time.time() - t_env0
        agent.store(s, a, r, done, lp, v)
        s = ns
        ep_reward += r
        if action_log and isinstance(info, dict) and "comp" in info:
            comp = info["comp"]
            action_log.write(f"COMP[{tag}] idx={curr_idx+1} phase={curr_phase} df={comp['distance_first']:.3f} dm={comp['distance_mid_final']:.3f} time={comp['time']:.3f} state={comp['state']:.3f} stack={comp['stack']:.3f} bal={comp['balance']:.3f} bi={comp['balance_improve']:.3f} inst={comp['progress_first']:.3f} cal={comp['progress_second']:.3f}\n")
        if action_log:
            try:
                f6_now = env._compute_F6()
                ctype = env.containers[curr_idx].get("type") if curr_idx < len(env.containers) else "NA"
                if curr_phase == 1:
                    if pos_decoded is not None:
                        t_ar, t_le = env._compute_times(env.containers[curr_idx], pos_decoded)
                        d_first = env._segment_distance_first(env.containers[curr_idx], pos_decoded)
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=1 type={ctype} action={pos_str} t_ar={t_ar} t_le={t_le} d_first={d_first} F6={f6_now} r={r}\n")
                    else:
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=1 type={ctype} action={pos_str} F6={f6_now} r={r}\n")
                else:
                    if pos_decoded is not None:
                        t_ar2, t_le2 = env._compute_times_second(env.containers[curr_idx], pos_decoded)
                        d_seg = env._segment_distance_second(env.containers[curr_idx], pos_decoded)
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=2 type={ctype} action={pos_str} t_ar={t_ar2} t_le={t_le2} d_mid+final={d_seg} F6={f6_now} r={r}\n")
                    else:
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=2 type={ctype} action={pos_str} F6={f6_now} r={r}\n")
            except Exception:
                pass
        if env.idx == prev_idx:
            rpt_same += 1
        else:
            if rpt_same > 0:
                print(f"EP[{tag}:{ep_no}] step:{prev_idx}/{len(env.containers)} repeated x{rpt_same}")
                rpt_same = 0
            print(f"EP[{tag}:{ep_no}] step:{env.idx}/{len(env.containers)} reward:{r:.3f} F6:{env._compute_F6():.3f}")
            prev_idx = env.idx
        t_step = time.time() - t0
        times.append(t_step)
        m_times.append(t_mask)
        p_times.append(t_pref)
        a_times.append(t_act)
        e_times.append(t_env)
        if t_step > 0.5:
            print(f"SLOW[{tag}:{ep_no}] step:{env.idx} total:{t_step:.3f}s mask:{t_mask:.3f}s pref:{t_pref:.3f}s act:{t_act:.3f}s env:{t_env:.3f}s")
    if rpt_same > 0:
        print(f"EP[{tag}:{ep_no}] step:{prev_idx}/{len(env.containers)} repeated x{rpt_same}")
    if len(times)>0:
        import numpy as _np
        avg_total = float(_np.mean(times))
        avg_mask = float(_np.mean(m_times))
        avg_pref = float(_np.mean(p_times))
        avg_act = float(_np.mean(a_times))
        avg_env = float(_np.mean(e_times))
        print(f"DIAG[{tag}:{ep_no}] avg_total:{avg_total:.3f}s mask:{avg_mask:.3f}s pref:{avg_pref:.3f}s act:{avg_act:.3f}s env:{avg_env:.3f}s")
        diag = {"ep":ep_no,"total":avg_total,"mask":avg_mask,"pref":avg_pref,"act":avg_act,"env":avg_env}
    else:
        diag = {"ep":ep_no,"total":0.0,"mask":0.0,"pref":0.0,"act":0.0,"env":0.0}
    return ep_reward, diag

def train_with_curriculum_and_search(dat_path, episodes=600, search=False, logdir="runs/ppo", first_ratio=0.7, alpha_schedule=(0.1,0.4), action_log_path=None):
    from ppo_data import DataLoader  # 统一数据链路: 含 M1/M2 与 initial_pos
    loader = DataLoader()
    data = loader.load_example6C(dat_path)
    env = YardEnvPPO()
    s = env.reset(data)
    vec_dim = s["vec"].shape[0]
    grid = s["grid"]
    grid_shape = (grid.shape[0], grid.shape[1], grid.shape[2])
    agent = PPOAgent(vec_dim, len(env._all_positions())+1, grid_shape=grid_shape)
    from torch.utils.tensorboard import SummaryWriter
    base_logdir = logdir
    curr_rewards = []
    train_rewards = []
    diag_curr = []
    diag_train = []
    best = {"score":-1e9, "alpha":env.alpha, "beta":env.beta, "entropy":agent.entropy_coef, "kl":agent.kl_target, "grad":agent.max_grad_norm}
    alphas = [1000.0]
    # 终局 F6 权重与评价目标对齐(issue0814#1): 1000.0 -> F_WEIGHT(=20.0)
    betas = [F_WEIGHT]
    ents = [0.01,0.02]
    kls = [0.01,0.02]
    grads = [0.5,1.0]
    combos = [(a,b,e,k,g) for a in alphas for b in betas for e in ents for k in kls for g in grads] if search else [(env.alpha, env.beta, agent.entropy_coef, agent.kl_target, agent.max_grad_norm)]
    import os as _os
    action_log = None
    if action_log_path:
        try:
            action_log = open(action_log_path, "a", encoding="utf-8")
        except Exception:
            action_log = None
    for a,b,e,k,g in combos:
        sublog = _os.path.join(base_logdir, f"alpha{a}_beta{b}_ent{e}_kl{k}_grad{g}")
        sub_writer = SummaryWriter(sublog)
        env.alpha = a
        env.beta = b
        agent.entropy_coef = e
        agent.kl_target = k
        agent.max_grad_norm = g
        env.curriculum_first_only = True
        first_ep = max(1, int(episodes * first_ratio))
        second_ep = max(1, episodes - first_ep)
        start_alpha = a
        end_alpha = alpha_schedule[1]
        start_lr = float(agent.opt.param_groups[0]["lr"])
        end_lr = start_lr * 0.5
        start_clip = float(agent.clip_eps)
        end_clip = 0.1 if start_clip > 0.1 else start_clip
        for ep in range(first_ep):
            ep_reward, diag = run_episode(env, agent, data, ep+1, "curr", action_log)
            diag_curr.append(diag)
            agent.entropy_coef = float(e) - (float(e) - 0.005) * (ep / max(1, first_ep - 1))
            agent.kl_target = float(k) - (float(k) - 0.01) * (ep / max(1, first_ep - 1))
            agent.clip_eps = float(start_clip) + (float(end_clip) - float(start_clip)) * (ep / max(1, first_ep - 1))
            lr_now = float(start_lr) + (float(end_lr) - float(start_lr)) * (ep / max(1, first_ep - 1))
            agent.opt.param_groups[0]["lr"] = lr_now
            loss, critic = agent.update_shuffled(epochs=4, batch_size=64, episode_reward=ep_reward, makespan=env._compute_F6(), batch_debug=True)
            sub_writer.add_scalar("train_curriculum/reward", ep_reward, ep)
            sub_writer.add_scalar("train_curriculum/loss", loss, ep)
            sub_writer.add_scalar("train_curriculum/F6", env._compute_F6(), ep)
            curr_rewards.append(ep_reward)
            print(f"The validation quality is: {float(env._compute_F6()):.4f}")
            env.alpha = start_alpha + (end_alpha - start_alpha) * (ep / max(1, first_ep - 1))
        env.curriculum_first_only = False
        score = 0.0
        for ep in range(second_ep):
            ep_reward, diag = run_episode(env, agent, data, ep+1, "train", action_log)
            diag_train.append(diag)
            agent.entropy_coef = float(e) - (float(e) - 0.005)
            agent.kl_target = float(k) - (float(k) - 0.01)
            agent.clip_eps = float(end_clip)
            agent.opt.param_groups[0]["lr"] = float(end_lr)
            loss, critic = agent.update_shuffled(epochs=4, batch_size=64, episode_reward=ep_reward, makespan=env._compute_F6(), batch_debug=True)
            sub_writer.add_scalar("train/reward", ep_reward, ep)
            sub_writer.add_scalar("train/loss", loss, ep)
            sub_writer.add_scalar("train/F6", env._compute_F6(), ep)
            score += ep_reward
            train_rewards.append(ep_reward)
            print(f"The validation quality is: {float(env._compute_F6()):.4f}")
        sub_writer.flush()
        sub_writer.close()
        if score > best["score"]:
            best = {"score":score, "alpha":a, "beta":b, "entropy":e, "kl":k, "grad":g}
    env.alpha = best["alpha"]
    env.beta = best["beta"]
    agent.entropy_coef = best["entropy"]
    agent.kl_target = best["kl"]
    agent.max_grad_norm = best["grad"]
    if action_log:
        try:
            action_log.flush()
            action_log.close()
        except Exception:
            pass
    return agent, env, best, {"curriculum_rewards":curr_rewards, "train_rewards":train_rewards, "diag_curr":diag_curr, "diag_train":diag_train}

def _build_minimal_data():
    I1 = [1,2,3,4]
    I2 = [1,2]
    J1coast = [1,2]
    J1notcoast = [3,4]
    J2 = [1,2]
    Dship_to_r = np.full((2,2), 30.0)
    Dtrain_to_p = np.full((4,4), 20.0)
    Dp_to_r = np.full((4,2), 15.0)
    Dr_to_p = np.full((2,4), 15.0)
    Dr_to_ship = np.full((2,2), 25.0)
    Dp_to_ship = np.full((4,4), 25.0)
    containers = [
        {"type":"N1","A":2,"L":6,"allow_second":True},
        {"type":"N2","A":3,"L":7,"allow_second":True}
    ]
    return {"I1":I1,"I2":I2,"J1coast":J1coast,"J1notcoast":J1notcoast,"J2":J2,
            "Dship_to_r":Dship_to_r,"Dtrain_to_p":Dtrain_to_p,"Dp_to_r":Dp_to_r,"Dr_to_p":Dr_to_p,
            "Dr_to_ship":Dr_to_ship,"Dp_to_ship":Dp_to_ship,"containers":containers}

if __name__ == "__main__":
    import os
    import datetime
    import ppo_train  # Import here to avoid circular import at module load time
    from ppo_report import save_all_reports  # 使用增强版报告生成函数
    
    # 生成并设置随机种子(支持命令行第二参数指定, 便于多种子对比)
    import time as _time
    import sys as _sys_seed
    if len(_sys_seed.argv) > 2:
        seed = int(_sys_seed.argv[2])
    else:
        seed = int(_time.time() * 1000) % (2**32)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    
    now = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join("results", "ppo", now)
    os.makedirs(out_dir, exist_ok=True)
    tb_dir = os.path.join(out_dir, "tensorboard")
    action_log_path = os.path.join(out_dir, "actions.txt")
    # 数据文件: 默认新版算例 example_bigger2.dat, 支持命令行参数覆盖
    import sys as _sys2
    if len(_sys2.argv) > 1:
        dat_path = _sys2.argv[1]
    else:
        dat_path = os.path.join(os.path.dirname(__file__), "..", "example_bigger2.dat")
    dat_path = os.path.abspath(dat_path)
    print(f"数据文件: {dat_path}")
    agent, env, best, hist = ppo_train.train_with_curriculum_and_search(dat_path, episodes=2000, search=False, logdir=tb_dir, first_ratio=0.2, alpha_schedule=(0.1,0.4), action_log_path=action_log_path, curriculum_beta_scale=2.0, tol_start=2, tol_end=0, curriculum_dist_scale=0.5)
    
    # 采用训练过程中跟踪到的最优硬可行解(而非末尾 episode 的解)
    best_sol = hist.get("best_solution")
    if best_sol is not None:
        print(f"[best] 采用训练中最优可行解: D={best_sol[1]:.1f} F6={best_sol[2]} obj={best_sol[0]:.1f}")
        env = best_sol[3]
    
    # 训练后确定性兜底修复(与探针/导出链路一致, 无待修复项时为空操作)
    unresolved = env.post_repair()
    if unresolved:
        print(f"[post_repair] 仍有 {unresolved} 个未解决冲突箱")
    six = env.six_metrics()
    print(f"六项硬指标: {six}")
    
    # 使用 ppo_report.py 中的增强版报告生成函数
    total_D, f6 = save_all_reports(out_dir, env, hist, seed=seed)
    
    print(f"报告已生成: {out_dir}")
    print(f"总距离成本 D: {total_D}")
    print(f"箱区作业量极差 F6: {f6}")
    print(f"随机种子: {seed}")

    print(env.render())

