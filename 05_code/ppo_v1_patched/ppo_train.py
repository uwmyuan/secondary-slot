"""
ppo_train.py - PPO算法训练主程序

该模块实现了基于PPO算法的强化学习训练流程，包括：
1. 单次episode运行函数run_episode
2. 带有课程学习和超参数搜索的完整训练函数train_with_curriculum_and_search
3. 性能监控和日志记录功能

作者：[作者名]
创建日期：[创建日期]
"""

import time
import copy
from torch.utils.tensorboard import SummaryWriter
import os as _os
from ppo_data import DataLoader
from ppo import YardEnvPPO, F_WEIGHT
from ppo_agent import PPOAgent

def run_episode(env, agent, data, ep_no, tag, action_log=None):
    """
    运行一个完整的episode（一个集装箱调度任务）
    
    Args:
        env (YardEnvPPO): 环境实例
        agent (PPOAgent): PPO智能体实例
        data (dict): 调度任务数据
        ep_no (int): episode编号
        tag (str): 标签（"curr"表示课程学习阶段，"train"表示训练阶段）
        action_log (file): 动作日志文件句柄，默认为None
        
    Returns:
        tuple: (ep_reward, diag) 
               - ep_reward: 本episode的总奖励
               - diag: 性能诊断信息字典
    """
    # 初始化episode状态
    done = False
    s = env.reset(data)  # 重置环境并获取初始状态
    ep_reward = 0.0  # 累计奖励
    prev_idx = -1  # 上一步处理的集装箱索引
    rpt_same = 0  # 重复步骤计数器
    # 性能计时数组
    times = []  # 总时间
    m_times = []  # 动作掩码计算时间
    p_times = []  # ALNS偏好动作生成时间
    a_times = []  # 智能体动作选择时间
    e_times = []  # 环境步骤执行时间
    
    # 循环直到episode结束
    while not done:
        t0 = time.time()  # 记录开始时间
        
        # 计算动作掩码的时间
        t_mask0 = time.time()
        mask = env.compute_action_mask(s)  # 获取当前状态下可用的动作掩码
        t_mask = time.time() - t_mask0
        
        # 生成ALNS偏好动作的时间
        t_pref0 = time.time()
        pref = env.alns_candidates()  # 获取ALNS推荐的偏好动作
        t_pref = time.time() - t_pref0
        
        # 智能体选择动作的时间
        t_act0 = time.time()
        a, lp, v = agent.act(s, mask=mask, preferred=pref)  # 智能体根据状态、掩码和偏好选择动作
        t_act = time.time() - t_act0
        
        # 执行环境步骤的时间
        t_env0 = time.time()
        curr_idx = env.idx  # 当前处理的集装箱索引
        curr_phase = env.phase  # 当前处理阶段（1或2）
        
        # 解析动作对应的物理位置
        pos_decoded = None
        pos_str = "skip" if a == len(env._all_positions()) else "unknown"
        if a != len(env._all_positions()):
            try:
                pos_decoded = env._decode_action(a)  # 解码动作到具体位置
                pos_str = ("港口堆场" if pos_decoded[0]=="P" else "铁路堆场") + str((pos_decoded[1], pos_decoded[2], pos_decoded[3]))
            except Exception:
                pos_str = "unknown"
                
        # 执行动作并获取下一个状态
        ns, r, done, info = env.step(a)  # 执行动作并获取结果
        t_env = time.time() - t_env0
        
        # 存储经验用于后续训练
        agent.store(s, a, r, done, lp, v)  # 将转移存储到回FFER区
        s = ns  # 更新状态
        ep_reward += r  # 累计奖励
        
        # 记录完成信息到action_log
        if action_log and isinstance(info, dict) and "comp" in info:
            comp = info["comp"]
            action_log.write(f"COMP[{tag}] idx={curr_idx+1} phase={curr_phase} df={comp['distance_first']:.3f} dm={comp['distance_mid_final']:.3f} time={comp['time']:.3f} state={comp['state']:.3f} stack={comp['stack']:.3f} bal={comp['balance']:.3f} bi={comp['balance_improve']:.3f} inst={comp['progress_first']:.3f} cal={comp['progress_second']:.3f}\n")
        
        # 记录动作细节到action_log
        if action_log:
            try:
                f6_now = env._compute_F6()  # 计算当前F6值（总作业时间）
                ctype = env.containers[curr_idx].get("type") if curr_idx < len(env.containers) else "NA"  # 获取集装箱类型
                
                # 第一阶段动作记录
                if curr_phase == 1:
                    if pos_decoded is not None:
                        t_ar, t_le = env._compute_times(env.containers[curr_idx], pos_decoded)  # 计算到达和离开时间
                        d_first = env._segment_distance_first(env.containers[curr_idx], pos_decoded)  # 计算第一段距离
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=1 type={ctype} action={pos_str} t_ar={t_ar} t_le={t_le} d_first={d_first} F6={f6_now} r={r}\n")
                    else:
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=1 type={ctype} action={pos_str} F6={f6_now} r={r}\n")
                # 第二阶段动作记录
                else:
                    if pos_decoded is not None:
                        t_ar2, t_le2 = env._compute_times_second(env.containers[curr_idx], pos_decoded)  # 计算第二阶段到达和离开时间
                        d_seg = env._segment_distance_second(env.containers[curr_idx], pos_decoded)  # 计算中间和最终段距离
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=2 type={ctype} action={pos_str} t_ar={t_ar2} t_le={t_le2} d_mid+final={d_seg} F6={f6_now} r={r}\n")
                    else:
                        action_log.write(f"EP[{tag}] idx={curr_idx+1} phase=2 type={ctype} action={pos_str} F6={f6_now} r={r}\n")
            except Exception:
                pass
        
        # 检测重复步骤并打印进度
        if env.idx == prev_idx:
            rpt_same += 1
        else:
            if rpt_same > 0:
                print(f"EP[{tag}:{ep_no}] step:{prev_idx}/{len(env.containers)} repeated x{rpt_same}")
                rpt_same = 0
            print(f"EP[{tag}:{ep_no}] step:{env.idx}/{len(env.containers)} reward:{r:.3f} F6:{env._compute_F6():.3f}")
            prev_idx = env.idx
            
        # 记录性能统计数据
        t_step = time.time() - t0
        times.append(t_step)
        m_times.append(t_mask)
        p_times.append(t_pref)
        a_times.append(t_act)
        e_times.append(t_env)
        
        # 如果步骤执行缓慢则打印警告
        if t_step > 0.5:
            print(f"SLOW[{tag}:{ep_no}] step:{env.idx} total:{t_step:.3f}s mask:{t_mask:.3f}s pref:{t_pref:.3f}s act:{t_act:.3f}s env:{t_env:.3f}s")
            
    # 处理最后可能的重复步骤
    if rpt_same > 0:
        print(f"EP[{tag}:{ep_no}] step:{prev_idx}/{len(env.containers)} repeated x{rpt_same}")
        
    # 计算并返回性能诊断信息
    if len(times)>0:
        import numpy as _np
        avg_total = float(_np.mean(times))  # 平均总时间
        avg_mask = float(_np.mean(m_times))  # 平均掩码计算时间
        avg_pref = float(_np.mean(p_times))  # 平均偏好动作生成时间
        avg_act = float(_np.mean(a_times))  # 平均动作选择时间
        avg_env = float(_np.mean(e_times))  # 平均环境执行时间
        print(f"DIAG[{tag}:{ep_no}] avg_total:{avg_total:.3f}s mask:{avg_mask:.3f}s pref:{avg_pref:.3f}s act:{avg_act:.3f}s env:{avg_env:.3f}s")
        diag = {"ep":ep_no,"total":avg_total,"mask":avg_mask,"pref":avg_pref,"act":avg_act,"env":avg_env}
    else:
        diag = {"ep":ep_no,"total":0.0,"mask":0.0,"pref":0.0,"act":0.0,"env":0.0}
    return ep_reward, diag

def train_with_curriculum_and_search(dat_path, episodes=600, search=False, logdir="runs/ppo", first_ratio=0.6, alpha_schedule=(0.1,0.4), action_log_path=None, curriculum_beta_scale=0.8, tol_start=2, tol_end=0, curriculum_dist_scale=0.5):
    """
    使用课程学习和超参数搜索进行PPO训练
    
    Args:
        dat_path (str): 数据文件路径
        episodes (int): 总训练episode数，默认600
        search (bool): 是否启用超参数搜索，默认False
        logdir (str): 日志保存目录，默认"runs/ppo"
        first_ratio (float): 课程学习阶段占总episode的比例，默认0.6
        alpha_schedule (tuple): alpha参数调度范围，默认(0.1,0.4)
        action_log_path (str): 动作日志文件路径，默认None
        curriculum_beta_scale (float): 课程学习阶段beta参数缩放因子，默认0.8
        tol_start (int): 课程学习阶段起始容忍度，默认2
        tol_end (int): 最终容忍度，默认1
        curriculum_dist_scale (float): 课程学习阶段距离惩罚缩放因子，默认0.5
        
    Returns:
        tuple: (agent, env, best, metrics_dict)
               - agent: 训练好的PPO智能体
               - env: 训练环境
               - best: 最佳超参数组合
               - metrics_dict: 训练指标字典
    """
    # 初始化数据加载器和环境
    loader = DataLoader()
    data = loader.load_example6C(dat_path)  # 加载调度数据
    env = YardEnvPPO()  # 创建环境实例
    s = env.reset(data)  # 重置环境获取初始状态
    
    # 获取状态维度信息
    vec_dim = s["vec"].shape[0]  # 向量特征维度
    grid = s["grid"]  # 网格特征
    grid_shape = (grid.shape[0], grid.shape[1], grid.shape[2])  # 网格形状
    
    # 初始化PPO智能体
    agent = PPOAgent(vec_dim, len(env._all_positions())+1, grid_shape=grid_shape)
    agent.value_coef = 0.4  # 设置价值函数损失系数
    
    # 初始化日志相关变量
    base_logdir = logdir
    curr_rewards = []  # 课程学习阶段奖励
    train_rewards = []  # 训练阶段奖励
    diag_curr = []  # 课程学习阶段诊断信息
    diag_train = []  # 训练阶段诊断信息
    curr_f6_list = []  # 课程学习阶段F6值
    curr_D_list = []  # 课程学习阶段距离值
    curr_pen_list = []  # 课程学习阶段惩罚值
    
    # 初始化最佳模型追踪
    best = {"score":-1e9, "alpha":env.alpha, "beta":env.beta, "entropy":agent.entropy_coef, "kl":agent.kl_target, "grad":agent.max_grad_norm}
    
    # 定义超参数搜索空间（如果启用搜索）
    alphas = [500.0]  # alpha参数候选值（与ppo.py一致）
    betas = [1000.0]  # beta参数候选值
    ents = [0.01,0.02,0.03]  # 熵系数候选值
    kls = [0.01,0.02]  # KL散度目标候选值
    grads = [0.5,1.0]  # 梯度裁剪候选值
    # 根据search参数决定是否进行超参数搜索
    combos = [(a,b,e,k,g) for a in alphas for b in betas for e in ents for k in kls for g in grads] if search else [(env.alpha, env.beta, agent.entropy_coef, agent.kl_target, agent.max_grad_norm)]
    
    # 打开动作日志文件
    action_log = None
    if action_log_path:
        try:
            action_log = open(action_log_path, "a", encoding="utf-8")
        except Exception:
            action_log = None
            
    # 遍历所有超参数组合
    for a,b,e,k,g in combos:
        # 为当前超参数组合创建日志目录
        sublog = _os.path.join(base_logdir, f"alpha{a}_beta{b}_ent{e}_kl{k}_grad{g}")
        sub_writer = SummaryWriter(sublog)  # TensorBoard写入器
        
        # 设置当前超参数
        env.alpha = a  # 设置alpha参数（第一阶段奖励权重）
        env.beta = b  # 设置beta参数（F6惩罚权重）
        agent.entropy_coef = e  # 设置策略熵系数
        agent.kl_target = k  # 设置KL散度目标
        agent.max_grad_norm = g  # 设置梯度裁剪阈值
        
        # 课程学习阶段设置
        env.curriculum_first_only = True  # 只训练第一阶段
        first_ep = max(1, int(episodes * first_ratio))  # 课程学习阶段episode数
        second_ep = max(1, episodes - first_ep)  # 训练阶段episode数
        start_alpha = a  # 初始alpha值
        end_alpha = alpha_schedule[1]  # 最终alpha值
        beta_orig = b  # 原始beta值
        env.beta = float(beta_orig) * float(curriculum_beta_scale)  # 缩放课程学习阶段的beta
        env.curriculum_dist_scale = float(curriculum_dist_scale)  # 设置课程学习阶段距离惩罚缩放
        
        # 学习率和裁剪参数调度
        start_lr = float(agent.opt.param_groups[0]["lr"]) * 0.5  # 初始学习率
        end_lr = start_lr * 0.5  # 最终学习率
        start_clip = min(float(agent.clip_eps), 0.05)  # 初始裁剪参数
        end_clip = 0.02 if start_clip > 0.02 else start_clip  # 最终裁剪参数
        
        # 课程学习阶段训练循环
        for ep in range(first_ep):
            # 运行一个episode
            ep_reward, diag = run_episode(env, agent, data, ep+1, "curr", action_log)
            diag_curr.append(diag)  # 记录诊断信息
            
            # 动态调整超参数
            agent.entropy_coef = float(e) - (float(e) - 0.01) * (ep / max(1, first_ep - 1))  # 逐渐减小熵系数
            agent.kl_target = float(k) - (float(k) - 0.01) * (ep / max(1, first_ep - 1))  # 逐渐减小KL目标
            env.tolerance = int(round(float(tol_start) + (float(tol_end) - float(tol_start)) * (ep / max(1, first_ep - 1))))  # 调整容忍度
            agent.clip_eps = float(start_clip) + (float(end_clip) - float(start_clip)) * (ep / max(1, first_ep - 1))  # 调整裁剪参数
            lr_now = float(start_lr) + (float(end_lr) - float(start_lr)) * (ep / max(1, first_ep - 1))  # 调整学习率
            agent.opt.param_groups[0]["lr"] = lr_now  # 更新优化器学习率
            
            # 执行PPO更新
            loss, critic = agent.update_shuffled(epochs=3, batch_size=64, episode_reward=ep_reward, makespan=env._compute_F6(), batch_debug=True)
            
            # 记录TensorBoard日志
            sub_writer.add_scalar("train_curriculum/reward", ep_reward, ep)  # 奖励曲线
            sub_writer.add_scalar("train_curriculum/loss", loss, ep)  # 损失曲线
            sub_writer.add_scalar("train_curriculum/F6", env._compute_F6(), ep)  # F6值曲线
            sub_writer.add_scalar("train_curriculum/D_first", env.D_first_total, ep)  # 第一段距离曲线
            sub_writer.add_scalar("train_curriculum/penalty_betaF6", env.beta * env._compute_F6(), ep)  # 惩罚项曲线
            
            # 记录训练指标
            curr_rewards.append(ep_reward)
            curr_f6_list.append(env._compute_F6())
            curr_D_list.append(env.D_first_total)
            curr_pen_list.append(env.beta * env._compute_F6())
            
            print(f"The validation quality is: {float(env._compute_F6()):.4f}")  # 打印当前F6值
            
            # 调整alpha参数
            env.alpha = start_alpha + (end_alpha - start_alpha) * (ep / max(1, first_ep - 1))
            
        # 训练阶段设置
        env.curriculum_first_only = False  # 启用完整两阶段训练
        env.beta = float(beta_orig)  # 恢复原始beta值
        env.tolerance = tol_end  # 设置最终容忍度
        env.curriculum_dist_scale = 0.0  # 关闭课程学习阶段的距离惩罚
        
        # 训练阶段循环
        score = 0.0  # 累计得分
        best_solution = None  # (obj, D, F6, env快照) 训练中最优硬可行解
        close_envs = []       # 快档修到"差一点"(仅 unassigned<=1 且其余五项全0)的 episode 配置,
                             # 供终验深档兜底修复找可验收解(深档不进训练主循环, 避免拖慢)
        stall = 0             # 距上次 BEST 改进的 episode 数
        anneal_base = 0       # 当前退火窗口起点(停滞热重启时前移)
        train_obj = []        # 逐 episode 可行解目标值(不可行为 nan), 供报告画 obj 曲线
        best_curve = []       # BEST 包络线
        restarts = 0          # 热重启次数(逐次抬高探索强度)
        for ep in range(second_ep):
            # 运行一个episode
            ep_reward, diag = run_episode(env, agent, data, ep+1, "train", action_log)
            diag_train.append(diag)  # 记录诊断信息
            
            # 探索退火: 相对当前热重启窗口线性衰减(停滞时回卷重来, 避免探索塌缩);
            # 每次重启后熵起点逐次抬高, 越停滞越用力探索
            frac = min(1.0, (ep - anneal_base) / max(1, second_ep - 1))
            e_start = min(0.08, max(float(e), 0.03) * (1.0 + 0.5 * restarts))
            agent.entropy_coef = e_start - (e_start - 0.01) * frac  # 熵系数 e_start→0.01
            agent.kl_target = float(k) - (float(k) - 0.01) * frac  # KL目标逐渐收紧
            agent.clip_eps = float(start_clip) + (float(end_clip) - float(start_clip)) * frac  # 裁剪逐渐收紧
            agent.opt.param_groups[0]["lr"] = float(start_lr) + (float(end_lr) - float(start_lr)) * frac  # 学习率逐渐降低
            
            # 执行PPO更新
            loss, critic = agent.update_shuffled(epochs=2, batch_size=64, episode_reward=ep_reward, makespan=env._compute_F6(), batch_debug=True)
            
            # 记录TensorBoard日志
            sub_writer.add_scalar("train/reward", ep_reward, ep)
            sub_writer.add_scalar("train/loss", loss, ep)
            sub_writer.add_scalar("train/F6", env._compute_F6(), ep)
            
            # 累计得分并记录奖励
            score += ep_reward
            train_rewards.append(ep_reward)
            print(f"The validation quality is: {float(env._compute_F6()):.4f}")
            
            # 跟踪最优硬可行解: 兜底修复后若六项硬指标全 0, 按 D+F_WEIGHT*F6 择优保留快照
            # (下一个 episode 开始会 reset, 此处对 env 的修复不影响后续训练)
            # issue0814#1: 权重从硬编码 1000.0 改为统一常量 F_WEIGHT(=20.0)
            try:
                env.post_repair()
                six = env.six_metrics()
                HARD = ("C21", "C23", "C24", "unassigned", "formula_fail", "init_mismatch")
                if all(six[kk] == 0 for kk in HARD):
                    from _objective_check import total_distance
                    D_now = total_distance(env)
                    f6_now = env._compute_F6()
                    obj = D_now + F_WEIGHT * f6_now
                    train_obj.append(obj)
                    if best_solution is None or obj < best_solution[0]:
                        best_solution = (obj, D_now, f6_now, copy.deepcopy(env))
                        stall = 0
                        print(f"BEST[train:{ep+1}] obj={obj:.1f} D={D_now:.1f} F6={f6_now}")
                    else:
                        stall += 1
                else:
                    train_obj.append(float("nan"))
                    # 快档差一点: 六项硬指标合计 <=2 时保留该配置供终验深档兜底修复。
                    # 放宽到 <=2(而非仅 un<=1 其余0)以捕获更多样布局 —— 有些 episode 快档留
                    # 2 项违规但深档可修到0; 部分 episode 布局快档修不到0但深档可修到0, 不捕获会丢掉可验收解。
                    if sum(six[k] for k in HARD) <= 2:
                        if len(close_envs) < 12:
                            close_envs.append(copy.deepcopy(env))
                    stall += 1
            except Exception as _exc:
                train_obj.append(float("nan"))
                stall += 1
                print(f"WARN best-tracking failed at ep {ep+1}: {_exc}")
            best_curve.append(best_solution[0] if best_solution is not None else float("nan"))
            
            # 停滞热重启: 连续80轮无 BEST 改进 → 熵/lr/clip 退火回卷到起点重新探索
            if stall >= 80:
                anneal_base = ep + 1
                stall = 0
                restarts += 1
                print(f"RESTART[train:{ep+1}] 停滞80轮无改进, 探索热重启(第{restarts}次)")
            
        # 关闭当前超参数组合的日志写入器
        sub_writer.flush()
        sub_writer.close()
        
        # 更新最佳模型（如果当前得分更高）
        if score > best["score"]:
            best = {"score":score, "alpha":a, "beta":b, "entropy":e, "kl":k, "grad":g}
            
    # 设置最佳超参数
    env.alpha = best["alpha"]
    env.beta = best["beta"]
    agent.entropy_coef = best["entropy"]
    agent.kl_target = best["kl"]
    agent.max_grad_norm = best["grad"]
    
    # 关闭动作日志文件
    if action_log:
        try:
            action_log.flush()
            action_log.close()
        except Exception:
            pass
            
    # 返回训练结果
    return agent, env, best, {"curriculum_rewards":curr_rewards, "train_rewards":train_rewards, "diag_curr":diag_curr, "diag_train":diag_train, "curriculum_f6": curr_f6_list, "curriculum_D_first": curr_D_list, "curriculum_penalty": curr_pen_list, "best_solution": best_solution, "close_envs": close_envs, "train_obj": train_obj, "best_curve": best_curve}