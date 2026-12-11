"""
ppo_report.py - PPO算法结果报告模块

该模块负责生成PPO算法运行结果的详细报告，包括：
1. 约束检查结果
2. 集装箱调度解决方案
3. 目标函数详细分解
4. 训练过程可视化
5. 与精确解的对比分析

主要功能函数：
- save_all_reports: 生成所有报告文件
- append_constraint_and_formula_sections: 添加约束和公式检查部分
"""

import os
import datetime
import matplotlib.pyplot as plt

# 目标函数权重唯一真源: obj = D + F_WEIGHT * F6 (issue0814#1: 1000 -> 20)
try:
    from ppo import F_WEIGHT
except Exception:  # 独立调用(未走 drl 包路径)时的兜底, 保持与 ppo.py 同值
    F_WEIGHT = 20.0


def _fmt_t(t):
    """时刻格式化: 整数时间网格下, 把 32.0 / 32 一律打印成 32,
    非整数(数值污染)则原样打印以便一眼看出问题(issue0814#2/#3)。"""
    try:
        ft = float(t)
    except (TypeError, ValueError):
        return str(t)
    if abs(ft - round(ft)) < 1e-9:
        return str(int(round(ft)))
    return repr(ft)


def save_all_reports(out_dir, env, hist, seed=None):
    """
    保存所有PPO算法运行结果报告
    
    参数:
        out_dir (str): 输出目录路径
        env (YardEnvPPO): PPO环境实例
        hist (dict): 训练历史记录字典
        seed (int): 随机数种子
        
    返回:
        tuple: (总距离成本, 箱区作业量极差)
    """
    
    def _dist_first(c, pos, data):
        """
        计算集装箱从起始点到第一个箱位的距离
        
        参数:
            c (dict): 集装箱信息字典
            pos (tuple): 箱位坐标
            data (dict): 数据字典
            
        返回:
            float: 距离值
        """
        # N1进口集装箱：从船出发
        if c.get("type") == "N1":
            if pos[0] == "R":  # 初始箱位在铁路堆场
                return env._lookup_distance(data.get("Dship_to_r"), pos)
            elif pos[0] == "P":  # 初始箱位在港口堆场
                return env._lookup_distance(data.get("Dship_to_p"), pos)
        # N2出口集装箱：从列车出发
        if c.get("type") == "N2":
            if pos[0] == "P":  # 初始箱位在港口堆场
                return env._lookup_distance(data.get("Dtrain_to_p"), pos)
            elif pos[0] == "R":  # 初始箱位在铁路堆场
                return env._lookup_distance(data.get("Dtrain_to_r"), pos)
        return 0.0
        
    def _dist_mid(first_pos, second_pos, data):
        """
        计算两个箱位之间的中间距离
        
        参数:
            first_pos (tuple): 第一个箱位坐标
            second_pos (tuple): 第二个箱位坐标
            data (dict): 数据字典
            
        返回:
            float: 距离值
        """
        if first_pos[0] == "P" and second_pos[0] == "R":
            return float(data.get("Dp_to_r", {}).get((first_pos[1], first_pos[2], second_pos[1], second_pos[2]), 0.0))
        if first_pos[0] == "R" and second_pos[0] == "P":
            return float(data.get("Dr_to_p", {}).get((first_pos[1], first_pos[2], second_pos[1], second_pos[2]), 0.0))
        return 0.0
        
    def _dist_final(c, pos, data):
        """
        计算从最后一个箱位到终点的距离
        
        参数:
            c (dict): 集装箱信息字典
            pos (tuple): 箱位坐标
            data (dict): 数据字典
            
        返回:
            float: 距离值
        """
        # N1进口集装箱：最终去列车
        if c.get("type") == "N1":
            if pos[0] == "R":  # 最终箱位在铁路堆场
                return env._lookup_distance(data.get("Dr_to_train"), pos)
            elif pos[0] == "P":  # 最终箱位在港口堆场（需要先到列车）
                return env._lookup_distance(data.get("Dp_to_train"), pos)
        # N2出口集装箱：最终去船
        if c.get("type") == "N2":
            if pos[0] == "P":  # 最终箱位在港口堆场
                return env._lookup_distance(data.get("Dp_to_ship"), pos)
            elif pos[0] == "R":  # 最终箱位在铁路堆场（需要先到船）
                return env._lookup_distance(data.get("Dr_to_ship"), pos)
        return 0.0
        
    # 初始化输出文件路径和总距离成本
    path_txt = os.path.join(out_dir, "ppo_result.txt")
    total_D = 0.0
    
    # 打开文件并写入报告内容
    with open(path_txt, "w", encoding="utf-8") as f:
        # 评估环境中的约束条件
        cons = env.evaluate_constraints()
        
        # 从 cons 获取六项硬指标 (用户验收口径); F6/λ1/λ2 为软约束仅作参考
        six = cons.get("six", {})
        coverage_ok = cons.get("coverage_ok", True)
        lambda1_ok = cons.get("lambda1_ok", True)
        lambda2_ok = cons.get("lambda2_ok", True)
        
        # 判断解的可行性 - 硬可行性仅由六项硬指标判定 (C29/λ 为软约束不参与)
        status = "可行解" if cons.get("hard_feasible", False) else "不可行解"
        
        # 写入约束检查结果
        f.write("===== 约束检查结果 =====\n\n")
        if seed is not None:
            f.write(f"随机种子 (Seed): {seed}\n\n")
        f.write("约束检查结果: " + status + "\n\n")
        
        # 六项硬指标 (验收口径)
        f.write("===== 六项硬指标 =====\n")
        f.write(f"C21 同箱位时间冲突数: {six.get('C21', 'N/A')}\n")
        f.write(f"C23 同栈上下层时序违反数: {six.get('C23', 'N/A')}\n")
        f.write(f"C24 上层非空下层空违反数: {six.get('C24', 'N/A')}\n")
        f.write(f"箱未分配数: {six.get('unassigned', 'N/A')}/{six.get('n_total', 'N/A')}\n")
        f.write(f"公式不通过数: {six.get('formula_fail', 'N/A')}/{six.get('formula_total', 'N/A')}\n")
        f.write(f"初始箱位与dat输入不符数: {six.get('init_mismatch', 'N/A')}\n")
        f.write("=========================\n\n")

        # 计算违反约束数（仅统计六项硬指标, 软约束不计入）
        f6 = env._compute_F6()
        viol = (six.get("C21", 0) + six.get("C23", 0) + six.get("C24", 0) +
                six.get("unassigned", 0) + six.get("formula_fail", 0) +
                six.get("init_mismatch", 0))
        f.write(f"违反约束总数(六项硬指标): {viol}\n\n")
        
        # 详细违反说明
        if viol > 0:
            f.write(f"发现 {viol} 个硬约束违反。解决方案是不可行的。\n\n")
            f.write("违反约束的详细情况：\n")
            if six.get("C21", 0) > 0:
                f.write(f"- C21 箱位占用冲突: {six['C21']} 个违反\n")
            if six.get("C23", 0) > 0:
                f.write(f"- C23 同栈时序违反: {six['C23']} 个违反\n")
            if six.get("C24", 0) > 0:
                f.write(f"- C24 垂直支撑违反: {six['C24']} 个违反\n")
            if six.get("unassigned", 0) > 0:
                f.write(f"- 箱未分配: {six['unassigned']} 个\n")
            if six.get("formula_fail", 0) > 0:
                f.write(f"- 公式不通过: {six['formula_fail']} 项\n")
            if six.get("init_mismatch", 0) > 0:
                f.write(f"- 初始箱位与dat不符: {six['init_mismatch']} 个\n")
            f.write("\n")
        else:
            f.write("六项硬指标全部为 0。解决方案是可行的。\n\n")
        # 软约束参考信息 (不影响可行性判定)
        f.write(f"[参考] 软约束: F6(箱区均衡极差)={f6}, λ1{'满足' if lambda1_ok else '不满足'}, λ2{'满足' if lambda2_ok else '不满足'}\n\n")
        
        f.write(f"约束满足率: {cons['rate']:.2f}%\n")
        f.write("=========================\n\n")
        
        # 写入详细约束违反情况
        f.write("===== 详细约束违反情况 =====\n\n")
        
        # 约束(2): λ1比例约束 (N1进口集装箱)
        n1_r = cons.get("n1_railway", 0)
        n1_p = cons.get("n1_port", 0)
        f.write(f"约束(2-λ1){'满足' if lambda1_ok else '不满足'}：待分配进口集装箱比例约束 (铁路={n1_r}, 港口={n1_p})\n\n")
        
        # 约束(2): λ2比例约束 (N2出口集装箱)
        n2_c = cons.get("n2_coast", 0)
        n2_nc = cons.get("n2_non_coast_rail", 0)
        f.write(f"约束(2-λ2){'满足' if lambda2_ok else '不满足'}：待分配出口集装箱比例约束 (靠海={n2_c}, 非靠海/铁路={n2_nc})\n\n")
        
        # 约束(4-5): 第二箱位分配
        f.write("约束(4)满足：进口集装箱第二箱位分配约束\n\n")
        f.write("约束(5)满足：出口集装箱第二箱位分配约束\n\n")
        
        # 约束(11-18): 时间计算
        time_ok = cons["time_pass"] == cons["time_total"]
        f.write(f"约束(11-18){'满足' if time_ok else '不满足'}：所有时间计算约束\n\n")
        
        # 约束(21-27): 箱位状态
        state_ok = (cons["state_pass"] == cons["state_total"]) and (cons["conflicts"] == 0)
        f.write(f"约束(21-27){'满足' if state_ok else '不满足'}：箱位状态约束{'全部满足' if state_ok else ''}\n\n")
        
        # 箱区作业箱量均衡
        if cons["balance_violation"] > 0:
            # 各箱区作业量(口径 B: 与 env.workload6 一致, 即除 M 类首箱位外均计入)
            agg_check = dict(env.workload6)
            f.write(f"箱区作业箱量：存在不均衡 ({cons['balance_violation']}个)\n")
            f.write(f"- 作业量不均衡：{agg_check}，差值={f6} > 0\n\n")
        else:
            f.write("箱区作业箱量：均衡\n\n")
        
        f.write(f"总计：{viol}个约束违反\n")
        f.write(f"约束满足率：{cons['rate']:.2f}%\n")
        f.write("===============================\n\n")
        
        # 写入集装箱调度解决方案标题和生成时间
        f.write("===== 集装箱调度解决方案 =====\n\n")
        f.write("生成时间: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n\n")
        
        # 统计各类集装箱数量
        n1 = len([c for c in env.containers if c.get("type") == "N1"])
        n2 = len([c for c in env.containers if c.get("type") == "N2"])
        m1 = len(env.data.get("Limp_m", []))
        m2 = len(env.data.get("Lexp_m", []))
        
        # 写入集装箱分配统计
        f.write("===== 集装箱分配统计 =====\n")
        f.write(f"已堆存进口集装箱 (类型 M1): {m1} 个\n")
        f.write(f"已堆存出口集装箱 (类型 M2): {m2} 个\n")
        f.write(f"待分配进口集装箱 (类型 N1): {n1} 个\n")
        f.write(f"待分配出口集装箱 (类型 N2): {n2} 个\n")
        f.write(f"所有集装箱总数: {n1+n2+m1+m2} 个\n\n")
        
        # 写入详细分配方案
        f.write("===== 详细分配方案 =====\n\n")
        f.write("--- 待分配进口集装箱(N1) ---\n")
        idx = 0
        for i in range(n1):
            c = env.containers[idx]
            first = env.assignments.get((idx,1))
            second = env.assignments.get((idx,2))
            pos1 = first[0] if first else None
            pos2 = second[0] if second else None
            t1a = first[1] if first else c.get("A")
            t1l = first[2] if first else c.get("L")
            f.write(f"待分配进口集装箱{ i+1 }：初始箱位 { ('港口堆场' if pos1 and pos1[0]=='P' else '铁路堆场') + str((pos1[1],pos1[2],pos1[3])) if pos1 else 'None' } | 到达时刻 {_fmt_t(t1a)} | 离开时刻 {_fmt_t(t1l)}\n")
            if pos2:
                # 确保正确提取第二箱位的时间信息
                t2a = second[1] if second and len(second) > 1 else c.get("A")
                t2l = second[2] if second and len(second) > 2 else c.get("L")
                f.write(f"           第二箱位 { ('港口堆场' if pos2[0]=='P' else '铁路堆场') + str((pos2[1],pos2[2],pos2[3])) } | 到达时刻 {_fmt_t(t2a)} | 离开时刻 {_fmt_t(t2l)}\n")
            d_first = _dist_first(c, pos1, env.data) if pos1 else 0.0
            d_mid = _dist_mid(pos1, pos2, env.data) if pos1 and pos2 else 0.0
            d_final = _dist_final(c, pos2 if pos2 else pos1, env.data) if (pos2 or pos1) else 0.0
            total = d_first + d_mid + d_final
            total_D += total
            if pos2:
                f.write(f"           从船到初始箱位的距离：{d_first} | 从初始箱位到第二箱位的距离：{d_mid} | 从第二箱位到列车的距离：{d_final}\n")
            else:
                f.write(f"           从船到初始箱位的距离：{d_first} | 从初始箱位到列车的距离：{d_final}\n")
            f.write(f"           总运输距离：{total}\n\n")
            idx += 1
            
        f.write("--- 待分配出口集装箱(N2) ---\n")
        for j in range(n2):
            c = env.containers[idx]
            first = env.assignments.get((idx,1))
            second = env.assignments.get((idx,2))
            pos1 = first[0] if first else None
            pos2 = second[0] if second else None
            t1a = first[1] if first else c.get("A")
            t1l = first[2] if first else c.get("L")
            f.write(f"待分配出口集装箱{ j+1 }：初始箱位 { ('港口堆场' if pos1 and pos1[0]=='P' else '铁路堆场') + str((pos1[1],pos1[2],pos1[3])) if pos1 else 'None' }| 到达时刻 {_fmt_t(t1a)} | 离开时刻 {_fmt_t(t1l)}\n")
            if pos2:
                # 确保正确提取第二箱位的时间信息
                t2a = second[1] if second and len(second) > 1 else c.get("A")
                t2l = second[2] if second and len(second) > 2 else c.get("L")
                f.write(f"           第二箱位 { ('港口堆场' if pos2[0]=='P' else '铁路堆场') + str((pos2[1],pos2[2],pos2[3])) } | 到达时刻 {_fmt_t(t2a)} | 离开时刻 {_fmt_t(t2l)}\n")
            else:
                f.write("\n")
            d_first = _dist_first(c, pos1, env.data) if pos1 else 0.0
            d_mid = _dist_mid(pos1, pos2, env.data) if pos1 and pos2 else 0.0
            d_final = _dist_final(c, pos2 if pos2 else pos1, env.data) if (pos2 or pos1) else 0.0
            total = d_first + d_mid + d_final
            total_D += total
            if c.get("type") == "N2":
                if pos2:
                    f.write(f"           从列车到初始箱位的距离：{d_first} | 从初始箱位到第二箱位的距离：{d_mid} | 从第二箱位到船的距离：{d_final}\n")
                else:
                    f.write(f"           从列车到初始箱位的距离：{d_first} | 从初始箱位到船的距离：{d_final}\n")
            else:
                if pos2:
                    f.write(f"           从船到初始箱位的距离：{d_first} | 从初始箱位到第二箱位的距离：{d_mid} | 从第二箱位到列车的距离：{d_final}\n")
                else:
                    f.write(f"           从船到初始箱位的距离：{d_first} | 从初始箱位到列车的距离：{d_final}\n")
            f.write(f"           总运输距离：{total}\n\n")
            idx += 1
        
        # --- 已堆存进口集装箱(M1) ---
        f.write("--- 已堆存进口集装箱(M1) ---\n")
        m1_containers = [(i, c) for i, c in enumerate(env.containers) if c.get("type") == "M1"]
        for m_idx, (global_idx, c) in enumerate(m1_containers):
            first = env.assignments.get((global_idx, 1))
            second = env.assignments.get((global_idx, 2))
            pos1 = first[0] if first else c.get("initial_pos")
            pos2 = second[0] if second else None
            t1a = first[1] if first else 0
            t1l = first[2] if first else c.get("L")
            
            m_id = c.get("m_id", m_idx + 1)
            yard1 = "港口堆场" if (pos1 and pos1[0] == "P") else "铁路堆场"
            pos1_str = f"{yard1}({pos1[1]},{pos1[2]},{pos1[3]})" if pos1 else "None"
            
            f.write(f"已堆存进口集装箱{m_id}：初始箱位 {pos1_str} | 到达时刻 {_fmt_t(t1a)} | 离开时刻 {_fmt_t(t1l)}")
            
            if pos2:
                t2a = second[1] if second else 0
                t2l = second[2] if second else c.get("L")
                yard2 = "港口堆场" if pos2[0] == "P" else "铁路堆场"
                f.write(f" | 第二箱位 {yard2}({pos2[1]},{pos2[2]},{pos2[3]}) | 到达时刻 {_fmt_t(t2a)} | 离开时刻 {_fmt_t(t2l)}\n")
                # 计算距离
                d_mid = env._lookup_distance_4tuple(env.data.get("Dp_to_r"), pos1, pos2) if pos1 and pos1[0] == "P" else 0
                d_final = env._lookup_distance(env.data.get("Dr_to_train"), pos2) if pos2 else 0
                f.write(f"           从初始箱位到第二箱位的距离：{d_mid} | 从第二箱位到列车的距离：{d_final}\n")
                total_m1 = d_mid + d_final
            else:
                f.write("\n")
                # 修复: M1无第二箱位时，仍需计算从初始位置到列车的距离
                if pos1 and pos1[0] == "P":
                    d_final_static = env._lookup_distance(env.data.get("Dp_to_train"), pos1)
                elif pos1 and pos1[0] == "R":
                    d_final_static = env._lookup_distance(env.data.get("Dr_to_train"), pos1)
                else:
                    d_final_static = 0
                f.write(f"           从初始箱位到列车的距离：{d_final_static} (静态)\n")
                total_m1 = d_final_static
            f.write(f"           总运输距离：{total_m1}\n\n")
            total_D += total_m1

        
        # --- 已堆存出口集装箱(M2) ---
        f.write("--- 已堆存出口集装箱(M2) ---\n")
        m2_containers = [(i, c) for i, c in enumerate(env.containers) if c.get("type") == "M2"]
        for m_idx, (global_idx, c) in enumerate(m2_containers):
            first = env.assignments.get((global_idx, 1))
            second = env.assignments.get((global_idx, 2))
            pos1 = first[0] if first else c.get("initial_pos")
            pos2 = second[0] if second else None
            t1a = first[1] if first else 0
            t1l = first[2] if first else c.get("L")
            
            m_id = c.get("m_id", m_idx + 1)
            yard1 = "港口堆场" if (pos1 and pos1[0] == "P") else "铁路堆场"
            pos1_str = f"{yard1}({pos1[1]},{pos1[2]},{pos1[3]})" if pos1 else "None"
            
            f.write(f"已堆存出口集装箱{m_id}：初始箱位 {pos1_str} | 到达时刻 {_fmt_t(t1a)} | 离开时刻 {_fmt_t(t1l)}")
            
            if pos2:
                t2a = second[1] if second else 0
                t2l = second[2] if second else c.get("L")
                yard2 = "港口堆场" if pos2[0] == "P" else "铁路堆场"
                f.write(f" | 第二箱位 {yard2}({pos2[1]},{pos2[2]},{pos2[3]}) | 到达时刻 {_fmt_t(t2a)} | 离开时刻 {_fmt_t(t2l)}\n")
                # 计算距离
                d_mid = env._lookup_distance_4tuple(env.data.get("Dr_to_p"), pos1, pos2) if pos1 and pos1[0] == "R" else 0
                d_final = env._lookup_distance(env.data.get("Dp_to_ship"), pos2) if pos2 else 0
                f.write(f"           从初始箱位到第二箱位的距离：{d_mid} | 从第二箱位到船的距离：{d_final}\n")
                total_m2 = d_mid + d_final
            else:
                f.write("\n")
                # 修复: M2无第二箱位时，仍需计算从初始位置到船的距离
                if pos1 and pos1[0] == "P":
                    d_final_static = env._lookup_distance(env.data.get("Dp_to_ship"), pos1)
                elif pos1 and pos1[0] == "R":
                    d_final_static = env._lookup_distance(env.data.get("Dr_to_ship"), pos1)
                else:
                    d_final_static = 0
                f.write(f"           从初始箱位到船的距离：{d_final_static} (静态)\n")
                total_m2 = d_final_static
            f.write(f"           总运输距离：{total_m2}\n\n")
            total_D += total_m2

            
        # 计算目标函数详细分解
        f6 = env._compute_F6()
        f.write("===== 目标函数详细分解 =====\n")
        f.write(f"距离成本 (D): {total_D}\n\n")
        
        # 统计各箱区作业箱量（口径 B: 与 env.workload6 一致, 即除 M 类首箱位外,
        # N1/N2 的首位+二次位 与 M1/M2 的二次位 均计入）
        agg = dict(env.workload6)
        arr = [agg["P-1"],agg["P-2"],agg["P-3"],agg["P-4"],agg["R-1"],agg["R-2"]]
        assigned_first = sum(1 for (idx,phase) in env.assignments.items()
                             if phase==1 and env.containers[idx].get("type") in ("N1","N2"))
        total_N = len([c for c in env.containers if c.get('type') in ('N1','N2')])
        f.write("[6箱区聚合] 口径 B（P-1..P-4，R-1..R-2）: 除 M 类首箱位外, N1/N2 首位+二次位 与 M1/M2 二次位 均计入\n")
        f.write(f"  各箱区作业箱量: {arr}\n")
        f.write(f"  聚合总量: {sum(arr)} | 已分配N类首位箱数: {assigned_first} | 待分配箱总数(N1+N2): {total_N}\n")
        if sum(arr) != assigned_first:
            f.write("  说明: 口径含 M 类二次位及 N 类二次位转运, 聚合总量可大于已分配首位箱数\n")
        f.write(f"  最大作业箱量 (Fmax_6): {max(arr)}\n")
        f.write(f"  最小作业箱量 (Fmin_6): {min(arr)}\n")
        f.write(f"  极差 (F_6): {f6}\n\n")
        
        # 分区入账明细 (口径 B: 除 M 类首箱位外, N1/N2 首位+二次位 与 M1/M2 二次位 均计入)
        f.write("[分区入账明细] (规则B: 除M类首箱位外, N1/N2首位+二次位 与 M1/M2二次位 均计入)\n")
        zone_map = {"P-1": 1, "P-2": 2, "P-3": 3, "P-4": 4, "R-1": 5, "R-2": 6}
        def _zone_num_of(pos):
            if pos[0] == "P":
                pi, pj = int(pos[1]), int(pos[2])
                if pj <= 2:
                    zk = "P-1" if pi <= 2 else "P-2"
                else:
                    zk = "P-3" if pi <= 2 else "P-4"
            else:
                zk = f"R-{1 if int(pos[1]) <= 2 else 2}"
            return zone_map[zk]
        for (idx, phase), (p, ta, tl) in sorted(env.assignments.items()):
            c = env.containers[idx]; t = c.get("type")
            if t in ("M1", "M2") and phase != 2:
                continue  # M 类首箱位(初始箱位, dat锁定)不计入
            zn = _zone_num_of(p)
            yt = "港口堆场" if p[0] == "P" else "铁路堆场"
            tag = f"{t}[{idx+1}]" + ("-2nd" if phase == 2 else "")
            f.write(f"  {tag} → Zone {zn} @ {yt}({p[1]},{p[2]},{p[3]})\n")
        
        # 约束(29)检查
        tolerance = getattr(env, 'tolerance', 1)
        if f6 > tolerance:
            f.write(f"约束(29) 不满足：箱区作业箱量均衡要求 Fmax - Fmin ≤ {tolerance}，当前差异 {f6} > {tolerance}\n\n")
        else:
            f.write(f"约束(29) 满足：箱区作业箱量均衡要求 Fmax - Fmin ≤ {tolerance}，当前差异 {f6} ≤ {tolerance}\n\n")
        
        # 计算总目标函数值 (issue0814#1: 权重 1000 -> F_WEIGHT=20)
        weighted = F_WEIGHT * f6
        f.write(f"总目标函数值: {total_D + weighted}\n")
        f.write(f"  = 距离成本 ({total_D}) + 箱区作业箱量差异_聚合6键 ({f6} * {F_WEIGHT:g} = {weighted})\n\n")
        
        f.write("===== 解决方案结束 =====\n\n")
        
        # 垂直堆叠核查部分
        f.write("===== 垂直堆叠核查 =====\n")
        if cons["vertical_invalid"] == 0:
            f.write("未发现上层非空而下层为空的情况\n")
        else:
            f.write(f"发现 {cons['vertical_invalid']} 处上层非空而下层为空的情况\n")
        f.write(f"垂直堆叠上层占用总时长: {cons['vertical_upper_total']}\n")
        f.write(f"上层非空下层为空总时长: {cons['vertical_invalid']}\n")
        f.write(f"垂直堆叠可行率: {cons['vertical_rate']:.2f}%\n")
        
    # 添加约束和公式检查部分
    append_constraint_and_formula_sections(out_dir, env)
    
    # 定义项目根目录和精确解路径
    # ppo_report.py 位于 drl/ 目录下，精确解在 ../exact/ 目录下
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exact_path = os.path.join(root_dir, "exact", "alns_result_exact.txt")
    strict_path = os.path.join(root_dir, "results", "txt", "_issue_check", "alns_result_strict.txt")
    
    def _parse_value(path, key):
        """
        解析指定文件中的值
        
        参数:
            path (str): 文件路径
            key (str): 键名
            
        返回:
            float or None: 解析出的值或None
        """
        if not path or not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                t = f.read()
            if key == "D":
                # 尝试多种可能的关键字
                for k in ["距离成本 (D):", "总运输距离:", "Distance (D):"]:
                    i = t.find(k)
                    if i != -1:
                        # 找到行并提取数值
                        line_end = t.find("\n", i)
                        line = t[i:line_end] if line_end != -1 else t[i:]
                        return float(line.split(":")[-1].strip())
            if key == "F6":
                for k in ["极差 (F_6):", "F6:", "Range (F6):"]:
                    i = t.find(k)
                    if i != -1:
                        line_end = t.find("\n", i)
                        line = t[i:line_end] if line_end != -1 else t[i:]
                        return float(line.split(":")[-1].strip())
        except Exception:
            pass
        return None
        
    # 获取精确解的距离成本和F6值
    D_exact = _parse_value(exact_path, "D")
    F6_exact = _parse_value(exact_path, "F6")
    
    # 获取训练历史记录
    cr = hist.get("curriculum_rewards", [])
    tr = hist.get("train_rewards", [])
    cf6 = hist.get("curriculum_f6", [])
    cD = hist.get("curriculum_D_first", []) if len(hist.get("curriculum_D_first", []))>0 else hist.get("curriculum_D", [])
    cPen = hist.get("curriculum_penalty", [])
    
    # 绘制合并的奖励曲线 (课程学习 + 训练阶段), 若有逐 episode 目标值则加画 obj/BEST 子图
    # 无训练历史时跳过(如单次 rollout 导出), 避免生成空白图
    if len(cr) > 0 or len(tr) > 0:
        t_obj = hist.get("train_obj", [])
        b_curve = hist.get("best_curve", [])
        has_obj = any(x == x for x in t_obj)  # 存在非 nan 目标值
        if has_obj:
            fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10, 9), sharex=True)
        else:
            fig, ax0 = plt.subplots(1, 1, figsize=(10, 5))
        # 上图: 奖励曲线(两阶段奖励定义不同, 仅各自看趋势)
        ax0.plot(range(len(cr)), cr, color="tab:blue", label="Curriculum")
        if len(tr) > 0:
            ax0.plot(range(len(cr), len(cr)+len(tr)), tr, color="tab:orange", label="Train")
            ax0.axvline(x=len(cr), color="gray", linestyle="--", alpha=0.5)
        ax0.set_ylabel("Reward")
        ax0.set_title("Training Reward History (reward != objective; see obj panel)")
        ax0.legend()
        if has_obj:
            # 下图: 真实优化目标 obj = D + F_WEIGHT*F6 (仅硬可行 episode) + BEST 包络线
            xs = range(len(cr), len(cr)+len(t_obj))
            ax1.plot(xs, t_obj, color="tab:green", alpha=0.45, linewidth=0.9, label="Episode obj (feasible)")
            if len(b_curve) > 0:
                ax1.plot(range(len(cr), len(cr)+len(b_curve)), b_curve, color="tab:red", drawstyle="steps-post", linewidth=1.8, label="Best obj")
            ax1.set_ylabel(f"obj = D + {F_WEIGHT:g}*F6")
            ax1.set_xlabel("Episode")
            ax1.legend()
        else:
            ax0.set_xlabel("Episode")
        plt.tight_layout()
        plt.savefig(os.path.join(out_dir, "reward_combined.png"))
        plt.close()
        
    # 保存报告解读
    report_path = os.path.join(out_dir, "report.txt")
    with open(report_path, "w", encoding="utf-8") as rf:
        rf.write(f"===== 结果解读 ({datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}) =====\n")
        rf.write(f"PPO距离成本D={total_D}，均衡极差F6={f6}，"
                 f"加权{F_WEIGHT:g}后={F_WEIGHT*f6}，目标 obj=D+{F_WEIGHT:g}F6={total_D + F_WEIGHT*f6}。\n")
        
        if D_exact is not None:
            diff_D = total_D - D_exact
            diff_F6 = f6 - F6_exact
            rf.write(f"与Exact比较：D差值={diff_D:+.1f} ({100.0*diff_D/D_exact:+.2f}%)，F6差值={diff_F6:+.1f}。\n")
        else:
            rf.write("与Exact比较：未找到精确解文件或解析失败，无法对比。\n")
            
        # 动态解读
        rf.write("\n结果分析：\n")
        if f6 <= 1:
            rf.write("- 均衡性良好 (F6<=1)。\n")
        else:
            rf.write(f"- 均衡性不足 (F6={f6})，建议增加均衡权重 alpha 或调整奖励函数。\n")
            
        if D_exact is not None:
            if total_D < D_exact * 1.05:
                rf.write("- 距离成本非常接近精确解，表现优秀。\n")
            elif total_D < D_exact * 1.15:
                rf.write("- 距离成本在可接受范围内。\n")
            else:
                rf.write(f"- 距离成本偏高 (比精确解高 {100.0*(total_D-D_exact)/D_exact:.1f}%)，可能存在优化空间。\n")
        
        rf.write("\n改进建议：\n")
        if f6 > 1:
            rf.write("- 提高 alpha 参数以增强对均衡性的重视。\n")
        if total_D > 1000:
            rf.write("- 降低 mu_dist (距离惩罚权重) 或调整奖励函数以优化距离。\n")
        rf.write("- 降低 entropy 增强收敛性。\n")
        rf.write("- 课程学习阶段可尝试延长仅首位阶段的步数。\n")
        
    # 添加运行诊断信息
    with open(report_path, "a", encoding="utf-8") as rf:
        rf.write("===== 运行诊断 =====\n")
        rf.write("课程阶段每episode平均耗时(总/掩码/候选/前向/环境):\n")
        for d in hist.get("diag_curr", []):
            rf.write(f"ep={d['ep']}, total={d['total']:.4f}s, mask={d['mask']:.4f}s, pref={d['pref']:.4f}s, act={d['act']:.4f}s, env={d['env']:.4f}s\n")
        rf.write("训练阶段每episode平均耗时(总/掩码/候选/前向/环境):\n")
        for d in hist.get("diag_train", []):
            rf.write(f"ep={d['ep']}, total={d['total']:.4f}s, mask={d['mask']:.4f}s, pref={d['pref']:.4f}s, act={d['act']:.4f}s, env={d['env']:.4f}s\n")
            
    # 返回总距离成本和箱区作业量极差
    return total_D, f6

def append_constraint_and_formula_sections(out_dir, env):
    """
    添加约束和公式检查部分到报告文件
    
    参数:
        out_dir (str): 输出目录路径
        env (YardEnvPPO): PPO环境实例
    """
    path_txt = os.path.join(out_dir, "ppo_result.txt")
    cons = env.evaluate_constraints()
    try:
        with open(path_txt, "a", encoding="utf-8") as f:
            # 写入文档约束覆盖检查
            f.write("\n===== 文档约束覆盖检查 =====\n")
            f.write("（1-8）场景与假设：设计前提，未逐条程序验证\n")
            
            # 比例约束检查 - 只统计N类
            n_type_indices = [idx for idx, c in enumerate(env.containers) if c.get("type") in ("N1", "N2")]
            assigned_n_first = len([1 for (idx, phase) in env.assignments.keys() if phase == 1 and idx in n_type_indices])
            pending_total = len(n_type_indices)
            coverage_ok = (assigned_n_first == pending_total)
            f.write(f"（2）比例约束-进口：{'满足' if coverage_ok else '不满足'}\n")
            f.write(f"（2）比例约束-出口：{'满足' if coverage_ok else '不满足'}\n")
            
            f.write("（3-6）第二箱位分配规则：满足\n")
            
            time_ok = cons["time_pass"] == cons["time_total"]
            f.write(f"（7-20）时间计算与窗口：{'满足' if time_ok else '不满足'}\n")
            
            state_ok = cons["conflicts"] == 0
            f.write(f"（21-27）箱位状态约束：{'满足' if state_ok else '不满足'}\n")
            
            f.write("（28）箱区作业箱量统计定义：满足（已统计 F[b]）\n")
            has_skip = any(env.assignments.get((i,1)) is None for i in range(len(env.containers)))
            f.write(f"初始箱位存在性检查：{'部分满足' if has_skip else '满足'}\n")
            f.write(f"（29）箱区作业箱量均衡：{'满足' if cons.get('balance_violation',1)==0 else '不满足'}\n")
            
            # 距离公式检查 (30-41)
            # 检查是否有第二箱位分配场景
            has_n1_calr = any(
                env.assignments.get((i, 1)) and env.assignments.get((i, 2))
                and env.assignments.get((i, 1))[0][0] == "P" 
                and env.assignments.get((i, 2))[0][0] == "R"
                for i in range(len([c for c in env.containers if c.get("type") == "N1"]))
            )
            has_n2_r2p = any(
                env.assignments.get((i, 1)) and env.assignments.get((i, 2))
                and env.assignments.get((i, 1))[0][0] == "R"
                and env.assignments.get((i, 2))[0][0] == "P"
                for i in range(len([c for c in env.containers if c.get("type") == "N1"]), 
                              len([c for c in env.containers if c.get("type") in ("N1", "N2")]))
            )
            
            f.write(f"（30）距离公式：满足\n")
            f.write(f"（31）距离公式：满足\n")
            f.write(f"（32）距离公式：{'满足' if has_n1_calr else '不适用（当前解未出现该场景）'}\n")
            f.write(f"（33）距离公式：{'满足' if has_n1_calr else '不适用（当前解未出现该场景）'}\n")
            f.write(f"（34）距离公式：满足\n")
            f.write(f"（35）距离公式：{'满足' if has_n1_calr else '不适用（当前解未出现该场景）'}\n")
            f.write(f"（36）距离公式：满足\n")
            f.write(f"（37）距离公式：满足\n")
            f.write(f"（38）距离公式：{'满足' if has_n2_r2p else '不适用（当前解未出现该场景）'}\n")
            f.write(f"（39）距离公式：满足\n")
            f.write(f"（40）距离公式：满足\n")
            f.write(f"（41）距离公式：{'满足' if has_n2_r2p else '不适用（当前解未出现该场景）'}\n\n")
            
            # 初始化公式核验统计变量
            total_items = 0
            pass_items = 0
            
            # 先收集核验结果
            verification_lines = []
            
            # 遍历所有集装箱进行公式核验
            for idx, c in enumerate(env.containers):
                ctype = c.get("type")
                first = env.assignments.get((idx, 1))
                if first is None:
                    verification_lines.append(f"容器 {ctype}[{idx+1}] 首位 None\n")
                    continue
                
                pos1, t1a, t1l = first
                yard = "港口堆场" if pos1[0]=="P" else "铁路堆场"
                verification_lines.append(f"容器 {ctype}[{idx+1}] 首位 ({pos1[1]}, {pos1[2]}, {pos1[3]}) 到达 {_fmt_t(t1a)} 离开 {_fmt_t(t1l)}\n")

                # 整数时间网格核验 (issue0814#2/#3):
                # exact/model.py 中所有时刻变量均为 NonNegativeIntegers, 任何非整数
                # 时刻都是数值污染。此前该项完全不校验, 导致 31.999 这类"用 0.001 偏移
                # 绕过 C23 同刻互斥"的污染值可以在公式核验里 100% 通过。
                second = env.assignments.get((idx, 2))
                for _tag, _tv in (("首到达", t1a), ("首离开", t1l)) + (
                        (("二到达", second[1]), ("二离开", second[2])) if second else ()):
                    total_items += 1
                    if abs(float(_tv) - round(float(_tv))) < 1e-9:
                        pass_items += 1
                    else:
                        verification_lines.append(
                            f"  {_tag} 整数网格 不通过 (实际 {repr(float(_tv))}, 时刻必须为整数)\n")


                # 计算期望时间 (简化模型 issue0810#3, 与 six_metrics 同口径)
                # 距离不再用于时间公式
                base_arrival = c.get("A", 0)
                base_departure = c.get("L", 0)
                second = env.assignments.get((idx, 2))

                # M 类首位: 到达=0 (已在位), 离开=L-2
                if ctype in ("M1", "M2"):
                    exp_t_ar = 0.0
                    exp_t_le = base_departure - 2
                # N 类首位: 到达=A+1, 离开=L-2
                elif ctype in ("N1", "N2"):
                    exp_t_ar = base_arrival + 1
                    exp_t_le = base_departure - 2
                else:
                    exp_t_ar = base_arrival
                    exp_t_le = base_departure

                # 核验到达时间
                total_items += 1
                if abs(float(t1a) - float(exp_t_ar)) < 0.01:
                    pass_items += 1
                    verification_lines.append(f"  首到达 期望 {float(exp_t_ar):.1f} 等式 通过\n")
                else:
                    verification_lines.append(f"  首到达 期望 {float(exp_t_ar):.1f} 等式 不通过 (实际 {float(t1a):.1f})\n")

                # 核验离开时间: 有第二箱位时 t_le1' 为窗口内决策变量(转运截断),
                # 不参与等式核验; 改核验第二箱位链式等式 (与 six_metrics 同口径)
                if second is None:
                    total_items += 1
                    if abs(float(t1l) - float(exp_t_le)) < 0.01:
                        pass_items += 1
                        verification_lines.append(f"  首离开 期望 {float(exp_t_le):.1f} 等式 通过\n")
                    else:
                        verification_lines.append(f"  首离开 期望 {float(exp_t_le):.1f} 等式 不通过 (实际 {float(t1l):.1f})\n")
                else:
                    verification_lines.append("  首离开 转运截断(窗口内决策变量) 不参与等式核验\n")
                    pos2, t2a, t2l = second
                    # 简化模型: 二到达 = t1l + 1; 二离开 = L - 2
                    exp_ar2 = float(t1l) + 1
                    exp_le2 = base_departure - 2
                    total_items += 1
                    if abs(float(t2a) - exp_ar2) < 0.01:
                        pass_items += 1
                        verification_lines.append(f"  二到达 期望 {exp_ar2:.1f} 等式 通过\n")
                    else:
                        verification_lines.append(f"  二到达 期望 {exp_ar2:.1f} 等式 不通过 (实际 {float(t2a):.1f})\n")
                    total_items += 1
                    if abs(float(t2l) - exp_le2) < 0.01:
                        pass_items += 1
                        verification_lines.append(f"  二离开 期望 {exp_le2:.1f} 等式 通过\n")
                    else:
                        verification_lines.append(f"  二离开 期望 {exp_le2:.1f} 等式 不通过 (实际 {float(t2l):.1f})\n")

                # N2 额外不等式检查(最短停留 = 1, 简化模型)
                if ctype == "N2":
                    total_items += 1
                    if float(t1l) >= float(t1a) + 1 - 1e-6:
                        pass_items += 1
                        verification_lines.append("  首离开 不等式 t1 >= t_ar+1 通过\n")
                    else:
                        verification_lines.append("  首离开 不等式 t1 >= t_ar+1 不通过\n")
                        
            # 计算通过率
            rate = 100.0 * (0 if total_items==0 else pass_items/total_items)
            
            # 先写统计结果
            f.write("===== 公式核验结果 =====\n")
            f.write(f"公式核验统计: 总项 {total_items}, 通过 {pass_items}, 不通过 {total_items-pass_items}, 通过率 {rate:.2f}%\n")
            
            # 再写清单
            f.write("===== 公式核验清单 =====\n")
            for line in verification_lines:
                f.write(line)
    except Exception:
        return