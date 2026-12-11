"""
PPO算法实现文件
包含PPO策略网络和PPO智能体的完整实现
"""

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical
import time

class PPOPolicy(nn.Module):
    """
    PPO策略网络类
    包含卷积层（可选）和全连接层，用于输出动作概率分布和状态价值
    """
    
    def __init__(self, state_dim, action_dim, grid_shape=None):
        """
        初始化PPO策略网络
        
        Args:
            state_dim: 状态向量维度
            action_dim: 动作空间维度
            grid_shape: 网格特征形状（可选），格式为(channel, height, width)
        """
        super().__init__()
        # 是否使用网格特征
        self.use_grid = grid_shape is not None
        
        if self.use_grid:
            # 如果使用网格特征，则添加卷积层处理网格输入
            c,h,w = grid_shape
            # 第一层卷积：输入通道c，输出通道8，卷积核大小3，padding=1保持尺寸不变
            self.conv1 = nn.Conv2d(c, 8, 3, padding=1)
            # 第二层卷积：输入通道8，输出通道16，卷积核大小3，padding=1保持尺寸不变
            self.conv2 = nn.Conv2d(8, 16, 3, padding=1)
            # 自适应平均池化，将特征图压缩为1x1大小
            self.pool = nn.AdaptiveAvgPool2d((1,1))
            # 卷积层输出特征数
            conv_out = 16
            # 全连接层：将状态向量和卷积特征拼接后输入
            self.fc1 = nn.Linear(state_dim + conv_out, 256)
        else:
            # 不使用网格特征时，直接将状态向量输入全连接层
            self.fc1 = nn.Linear(state_dim, 256)
            
        # 第二层全连接层
        self.fc2 = nn.Linear(256, 128)
        # Actor网络：输出动作概率分布的logits
        self.actor = nn.Linear(128, action_dim)
        # Critic网络：输出状态价值
        self.critic = nn.Linear(128, 1)
        
        # 权重初始化
        nn.init.orthogonal_(self.fc1.weight, gain=np.sqrt(2))
        nn.init.orthogonal_(self.fc2.weight, gain=np.sqrt(2))
        nn.init.orthogonal_(self.actor.weight, gain=0.01)
        nn.init.orthogonal_(self.critic.weight, gain=1.0)

    def forward(self, x, grid=None):
        """
        前向传播函数
        
        Args:
            x: 状态向量
            grid: 网格特征（可选）
            
        Returns:
            logits: 动作概率分布的logits
            value: 状态价值
        """
        if self.use_grid and grid is not None:
            # 处理网格特征
            g = F.relu(self.conv1(grid))
            g = F.relu(self.conv2(g))
            g = self.pool(g)
            g = torch.flatten(g, 1)
            # 将状态向量和网格特征拼接
            x = torch.cat([x, g], dim=1)
            
        # 通过全连接层
        x = F.relu(self.fc1(x))
        x = F.relu(self.fc2(x))
        # 输出动作logits和状态价值
        logits = self.actor(x)
        value = self.critic(x)
        return logits, value

class PPOAgent:
    """
    PPO智能体类
    实现了完整的PPO算法，包括动作选择、经验存储和策略更新
    """
    
    def __init__(self, state_dim, action_dim, lr=3e-4, gamma=0.99, lam=0.95, clip_eps=0.2, 
                 entropy_coef=0.01, value_coef=0.5, max_grad_norm=0.5, kl_target=0.02, grid_shape=None):
        """
        初始化PPO智能体
        
        Args:
            state_dim: 状态向量维度
            action_dim: 动作空间维度
            lr: 学习率
            gamma: 折扣因子
            lam: GAE参数lambda
            clip_eps: PPO裁剪参数epsilon
            entropy_coef: 熵正则化系数
            value_coef: 价值函数损失系数
            max_grad_norm: 梯度裁剪阈值
            kl_target: KL散度目标值（用于自适应early stopping）
            grid_shape: 网格特征形状（可选）
        """
        # 策略网络
        self.policy = PPOPolicy(state_dim, action_dim, grid_shape=grid_shape)
        # 优化器
        self.opt = torch.optim.Adam(self.policy.parameters(), lr=lr, eps=1e-5)
        
        # PPO超参数
        self.gamma = gamma  # 折扣因子
        self.lam = lam      # GAE参数
        self.clip_eps = clip_eps  # PPO裁剪参数
        self.entropy_coef = entropy_coef  # 熵正则化系数
        self.value_coef = value_coef      # 价值函数损失系数
        self.max_grad_norm = max_grad_norm  # 梯度裁剪阈值
        self.kl_target = kl_target  # KL散度目标值
        
        # 经验存储缓冲区
        self.states = []    # 状态序列
        self.actions = []   # 动作序列
        self.rewards = []   # 奖励序列
        self.dones = []     # 终止标志序列
        self.logps = []     # 动作对数概率序列
        self.values = []    # 状态价值序列
        
        # 奖励标准化: 用折扣回报的运行方差缩放奖励(不减均值, 保留符号),
        # 使 critic 目标量级稳定在 O(1~10), 避免被 clip_v 冻结
        self.rew_norm = True
        self._ret_running = 0.0      # 折扣回报的运行值
        self._ret_mean = 0.0         # 运行均值
        self._ret_var = 1.0          # 运行方差
        self._ret_count = 1e-4       # 样本计数

    def _normalize_rewards(self, rewards, dones):
        """基于折扣回报运行方差的奖励缩放 (VecNormalize 同款做法)"""
        if not self.rew_norm:
            return rewards
        rew_np = rewards.numpy() if hasattr(rewards, "numpy") else np.asarray(rewards, dtype=np.float32)
        done_np = dones.numpy() if hasattr(dones, "numpy") else np.asarray(dones, dtype=np.float32)
        # 逐步更新折扣回报及其运行均值/方差 (Welford)
        for i in range(len(rew_np)):
            self._ret_running = self._ret_running * self.gamma * (1.0 - done_np[i]) + float(rew_np[i])
            self._ret_count += 1
            delta = self._ret_running - self._ret_mean
            self._ret_mean += delta / self._ret_count
            self._ret_var += (delta * (self._ret_running - self._ret_mean) - self._ret_var) / self._ret_count
        std = float(np.sqrt(max(self._ret_var, 1e-8)))
        return rewards / max(std, 1e-6)

    def act(self, state, mask=None, preferred=None):
        """
        根据当前状态选择动作
        
        Args:
            state: 当前状态，可以是numpy数组或字典(dict包含vec和grid字段)
            mask: 动作掩码，标记非法动作（可选）
            preferred: 偏好动作索引列表（可选）
            
        Returns:
            action: 选择的动作
            logp: 动作的对数概率
            value: 状态价值
        """
        with torch.no_grad():
            # 处理不同类型的输入状态
            if isinstance(state, dict):
                # 字典形式的状态（包含向量和网格特征）
                s = torch.as_tensor(state["vec"], dtype=torch.float32).unsqueeze(0)
                g = None
                if state.get("grid") is not None:
                    arr = state["grid"]
                    g = torch.as_tensor(arr, dtype=torch.float32).unsqueeze(0)
                logits, value = self.policy(s, grid=g)
            else:
                # 数组形式的状态
                s = torch.as_tensor(state, dtype=torch.float32).unsqueeze(0)
                logits, value = self.policy(s)
                
        # 处理动作掩码
        if mask is not None:
            masked_logits = logits.clone()
            # 将非法动作的logits设为极小值(-1e9)，使其概率接近0
            illegal = torch.as_tensor(~mask, dtype=torch.bool).unsqueeze(0)
            masked_logits[illegal] = -1e9
            
            # 如果有偏好动作，则增加其logits值
            if preferred is not None and len(preferred) > 0:
                boost = torch.zeros_like(masked_logits)
                for i in preferred:
                    if i < masked_logits.shape[1]:
                        boost[0, i] = 1.0
                masked_logits = masked_logits + boost
                
            # 创建基于掩码logits的概率分布
            dist = Categorical(logits=masked_logits)
        else:
            # 创建基于原始logits的概率分布
            dist = Categorical(logits=logits)
            
        # 采样动作
        a = dist.sample()
        # 计算动作的对数概率
        lp = dist.log_prob(a)
        # 返回动作、对数概率和状态价值
        return a.item(), lp.item(), value.item()

    def store(self, state, action, reward, done, logp, value):
        """
        存储经验到缓冲区
        
        Args:
            state: 状态
            action: 动作
            reward: 奖励
            done: 是否终止
            logp: 动作对数概率
            value: 状态价值
        """
        self.states.append(state)
        self.actions.append(action)
        self.rewards.append(reward)
        self.dones.append(done)
        self.logps.append(logp)
        self.values.append(value)

    def update(self, epochs=4, batch_size=None, clip_v=0.2, episode_reward=None, makespan=None, batch_debug=False):
        """
        更新策略网络参数
        
        Args:
            epochs: 更新轮数
            batch_size: 批处理大小
            clip_v: 价值函数裁剪参数
            episode_reward: 回合奖励（用于调试）
            makespan: 完成时间（用于调试）
            batch_debug: 是否打印批处理调试信息
            
        Returns:
            total_loss: 总损失
            total_critic: 评论家网络损失
        """
        # 如果没有经验数据则直接返回
        if not self.states:
            return 0.0
            
        # 准备训练数据
        if isinstance(self.states[0], dict):
            # 处理字典形式的状态
            vecs = np.array([s["vec"] for s in self.states], dtype=np.float32)
            grids = [s.get("grid") for s in self.states]
            states = torch.as_tensor(vecs, dtype=torch.float32)
            grid_tensor = None
            if grids[0] is not None:
                grid_tensor = torch.as_tensor(np.stack(grids, axis=0), dtype=torch.float32)
        else:
            # 处理数组形式的状态
            states = torch.as_tensor(np.array(self.states), dtype=torch.float32)
            grid_tensor = None
            
        # 转换其他经验数据为张量
        actions = torch.as_tensor(self.actions, dtype=torch.long)
        old_logps = torch.as_tensor(self.logps, dtype=torch.float32)
        values = torch.as_tensor(self.values, dtype=torch.float32)
        rewards = torch.as_tensor(self.rewards, dtype=torch.float32)
        dones = torch.as_tensor(self.dones, dtype=torch.float32)
        
        # 奖励标准化后再计算 GAE, 使 critic 目标与 clip_v 量级匹配
        rewards = self._normalize_rewards(rewards, dones)
        
        # 计算优势函数和回报
        adv, ret = self._compute_gae(rewards, values, dones)
        # 标准化优势函数
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        
        # 保存旧的价值函数值
        old_values = values.clone()
        
        # 初始化损失统计
        total_loss = 0.0
        total_critic = 0.0
        
        # 数据集大小
        N = states.size(0)
        # 批处理大小
        bs = batch_size or N
        bs = min(bs, N)
        # 总批次数
        total_batches = (N + bs - 1) // bs
        
        # 多轮更新
        for ep in range(epochs):
            # 随机打乱数据索引
            perm = torch.randperm(N)
            stop_ep = False
            
            # 分批处理
            for bi in range(total_batches):
                # 计算当前批次的起始和结束索引
                start = bi*bs
                end = min((bi+1)*bs, N)
                idxs = perm[start:end]
                
                # 获取当前批次的数据
                s_batch = states[idxs]
                a_batch = actions[idxs]
                olp_batch = old_logps[idxs]
                adv_batch = adv[idxs]
                ret_batch = ret[idxs]
                
                # 处理网格特征
                if grid_tensor is not None:
                    g_batch = grid_tensor[idxs] if grid_tensor is not None else None
                    logits, v = self.policy(s_batch, grid=g_batch)
                else:
                    logits, v = self.policy(s_batch)
                    
                # 创建动作概率分布
                dist = Categorical(logits=logits)
                # 计算新动作的对数概率
                new_logps = dist.log_prob(a_batch)
                
                # 计算重要性比率
                ratio = torch.exp(new_logps - olp_batch)
                
                # 计算PPO损失
                surr1 = ratio * adv_batch
                surr2 = torch.clamp(ratio, 1 - self.clip_eps, 1 + self.clip_eps) * adv_batch
                actor_loss = -torch.min(surr1, surr2).mean()
                
                # 计算价值函数损失
                if clip_v is not None:
                    # 使用裁剪的价值函数损失
                    v_clipped = old_values[idxs] + torch.clamp(v.squeeze() - old_values[idxs], -clip_v, clip_v)
                    vf1 = (v.squeeze() - ret_batch).pow(2)
                    vf2 = (v_clipped - ret_batch).pow(2)
                    critic_loss = 0.5 * torch.max(vf1, vf2).mean()
                else:
                    # 不使用裁剪的价值函数损失
                    critic_loss = 0.5 * (v.squeeze() - ret_batch).pow(2).mean()
                    
                # 计算熵正则化项
                entropy = dist.entropy().mean()
                
                # 总损失 = 策略损失 + 价值损失系数*价值损失 - 熵系数*熵
                loss = actor_loss + self.value_coef * critic_loss - self.entropy_coef * entropy
                
                # 梯度更新
                t0 = time.time()
                self.opt.zero_grad()
                loss.backward()
                # 梯度裁剪防止梯度爆炸
                torch.nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
                self.opt.step()
                took = time.time() - t0
                
                # 打印调试信息
                if batch_debug:
                    rprt = episode_reward if episode_reward is not None else float(rewards.sum().item())
                    mk = makespan if makespan is not None else 0.0
                    print(f"DEBUG: 正在处理批次 {bi+1}/{total_batches}")
                    print(f"  Epoch {ep+1}, Batch {bi+1}/{total_batches}, reward: {rprt:.3f}, makespan: {mk:.3f}, loss: {loss.item():.4f},critic_loss:{critic_loss.item():.4f},took: {took:.4f}s")
                
                # 计算KL散度用于early stopping
                with torch.no_grad():
                    kl = (olp_batch - new_logps).mean().abs().item()
                    
                # 累计损失
                total_loss += loss.item()
                total_critic += critic_loss.item()
                
                # 如果KL散度超过目标值，则提前停止本轮更新
                if kl > self.kl_target:
                    stop_ep = True
                    break
                    
            # 如果触发early stopping则跳出循环
            if stop_ep:
                break
                
        # 清空经验缓冲区
        self.states = []
        self.actions = []
        self.rewards = []
        self.dones = []
        self.logps = []
        self.values = []
        
        return total_loss, total_critic

    def _compute_gae(self, rewards, values, dones):
        """
        计算广义优势估计(GAE)
        
        Args:
            rewards: 奖励序列
            values: 状态价值序列
            dones: 终止标志序列
            
        Returns:
            adv: 优势函数值
            ret: 回报值
        """
        # 初始化优势函数数组
        adv = torch.zeros_like(rewards)
        # 上一步的GAE值
        lastgaelam = 0.0
        
        # 在价值序列末尾添加0作为终止状态的价值
        values_ext = torch.cat([values, torch.zeros(1)])
        
        # 反向遍历计算GAE
        for t in reversed(range(rewards.size(0))):
            # 如果不是终止状态，则nonterminal=1，否则为0
            nonterminal = 1.0 - dones[t]
            # 计算TD误差
            delta = rewards[t] + self.gamma * values_ext[t + 1] * nonterminal - values[t]
            # 计算GAE值
            lastgaelam = delta + self.gamma * self.lam * nonterminal * lastgaelam
            adv[t] = lastgaelam
            
        # 计算回报值 = 优势函数 + 状态价值
        ret = adv + values
        return adv, ret

    def update_shuffled(self, epochs=4, batch_size=None, clip_v=0.2, episode_reward=None, makespan=None, batch_debug=False):
        """
        更新策略网络参数（带随机打乱的版本）
        与update方法基本相同，只是在数据处理方式上有细微差别
        
        Args:
            epochs: 更新轮数
            batch_size: 批处理大小
            clip_v: 价值函数裁剪参数
            episode_reward: 回合奖励（用于调试）
            makespan: 完成时间（用于调试）
            batch_debug: 是否打印批处理调试信息
            
        Returns:
            total_loss: 总损失
            total_critic: 评论家网络损失
        """
        # 注：此方法与update方法几乎完全相同，可能是为了提供另一种更新方式
        # 或者是为了兼容不同的训练需求而保留的冗余方法
        
        # 如果没有经验数据则直接返回
        if not self.states:
            return 0.0
            
        # 准备训练数据
        if isinstance(self.states[0], dict):
            # 处理字典形式的状态
            vecs = np.array([s["vec"] for s in self.states], dtype=np.float32)
            grids = [s.get("grid") for s in self.states]
            states = torch.as_tensor(vecs, dtype=torch.float32)
            grid_tensor = None
            if grids[0] is not None:
                grid_tensor = torch.as_tensor(np.stack(grids, axis=0), dtype=torch.float32)
        else:
            # 处理数组形式的状态
            states = torch.as_tensor(np.array(self.states), dtype=torch.float32)
            grid_tensor = None
            
        # 转换其他经验数据为张量
        actions = torch.as_tensor(self.actions, dtype=torch.long)
        old_logps = torch.as_tensor(self.logps, dtype=torch.float32)
        values = torch.as_tensor(self.values, dtype=torch.float32)
        rewards = torch.as_tensor(self.rewards, dtype=torch.float32)
        dones = torch.as_tensor(self.dones, dtype=torch.float32)
        
        # 奖励标准化后再计算 GAE, 使 critic 目标与 clip_v 量级匹配
        rewards = self._normalize_rewards(rewards, dones)
        
        # 计算优势函数和回报
        adv, ret = self._compute_gae(rewards, values, dones)
        # 标准化优势函数
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        
        # 保存旧的价值函数值
        old_values = values.clone()
        
        # 初始化损失统计
        total_loss = 0.0
        total_critic = 0.0
        
        # 数据集大小
        N = states.size(0)
        # 批处理大小
        bs = batch_size or N
        bs = min(bs, N)
        # 总批次数
        total_batches = (N + bs - 1) // bs
        
        # 多轮更新
        for ep in range(epochs):
            # 随机打乱数据索引
            perm = torch.randperm(N)
            stop_ep = False
            
            # 分批处理
            for bi in range(total_batches):
                # 计算当前批次的起始和结束索引
                start = bi*bs
                end = min((bi+1)*bs, N)
                idxs = perm[start:end]
                
                # 获取当前批次的数据
                s_batch = states[idxs]
                a_batch = actions[idxs]
                olp_batch = old_logps[idxs]
                adv_batch = adv[idxs]
                ret_batch = ret[idxs]
                
                # 处理网格特征
                if grid_tensor is not None:
                    g_batch = grid_tensor[idxs] if grid_tensor is not None else None
                    logits, v = self.policy(s_batch, grid=g_batch)
                else:
                    logits, v = self.policy(s_batch)
                    
                # 创建动作概率分布
                dist = Categorical(logits=logits)
                # 计算新动作的对数概率
                new_logps = dist.log_prob(a_batch)
                
                # 计算重要性比率
                ratio = torch.exp(new_logps - olp_batch)
                
                # 计算PPO损失
                surr1 = ratio * adv_batch
                surr2 = torch.clamp(ratio, 1 - self.clip_eps, 1 + self.clip_eps) * adv_batch
                actor_loss = -torch.min(surr1, surr2).mean()
                
                # 计算价值函数损失
                if clip_v is not None:
                    # 使用裁剪的价值函数损失
                    v_clipped = old_values[idxs] + torch.clamp(v.squeeze() - old_values[idxs], -clip_v, clip_v)
                    vf1 = (v.squeeze() - ret_batch).pow(2)
                    vf2 = (v_clipped - ret_batch).pow(2)
                    critic_loss = 0.5 * torch.max(vf1, vf2).mean()
                else:
                    # 不使用裁剪的价值函数损失
                    critic_loss = 0.5 * (v.squeeze() - ret_batch).pow(2).mean()
                    
                # 计算熵正则化项
                entropy = dist.entropy().mean()
                
                # 总损失 = 策略损失 + 价值损失系数*价值损失 - 熵系数*熵
                loss = actor_loss + self.value_coef * critic_loss - self.entropy_coef * entropy
                
                # 梯度更新
                t0 = time.time()
                self.opt.zero_grad()
                loss.backward()
                # 梯度裁剪防止梯度爆炸
                torch.nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
                self.opt.step()
                took = time.time() - t0
                
                # 打印调试信息
                if batch_debug:
                    rprt = episode_reward if episode_reward is not None else float(rewards.sum().item())
                    mk = makespan if makespan is not None else 0.0
                    print(f"DEBUG: 正在处理批次 {bi+1}/{total_batches}")
                    print(f"  Epoch {ep+1}, Batch {bi+1}/{total_batches}, reward: {rprt:.3f}, makespan: {mk:.3f}, loss: {loss.item():.4f},critic_loss:{critic_loss.item():.4f},took: {took:.4f}s")
                
                # 计算KL散度用于early stopping
                with torch.no_grad():
                    kl = (olp_batch - new_logps).mean().abs().item()
                    
                # 累计损失
                total_loss += loss.item()
                total_critic += critic_loss.item()
                
                # 如果KL散度超过目标值，则提前停止本轮更新
                if kl > self.kl_target:
                    stop_ep = True
                    break
                    
            # 如果触发early stopping则跳出循环
            if stop_ep:
                break
                
        # 清空经验缓冲区
        self.states = []
        self.actions = []
        self.rewards = []
        self.dones = []
        self.logps = []
        self.values = []
        
        return total_loss, total_critic