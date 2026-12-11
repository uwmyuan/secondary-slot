from typing import Tuple, Dict


def first_position_preference_score(container_type: str, pos: Tuple[int, int, int]) -> float:
    """根据类别与位置偏好计算首箱位评分（selection.py 行为一致，分数越低越好）"""
    score = 0.0
    if container_type in ['N1', 'M1']:
        # 进口集装箱偏好靠近船舶卸货区域（港口堆场前排）
        if isinstance(pos, tuple) and len(pos) == 3:
            if pos[0] <= 4:
                score += pos[0] * 2.0
            else:
                score += (pos[0] - 4) * 1.5
    elif container_type in ['N2', 'M2']:
        # 出口集装箱偏好靠近装船区域
        if isinstance(pos, tuple) and len(pos) == 3:
            if pos[0] <= 4:
                score += (5 - pos[0]) * 1.5
            else:
                score += pos[0] * 2.0
    # 堆叠高度偏好：越低越好
    if isinstance(pos, tuple) and len(pos) == 3:
        score += pos[2] * 0.5
    return float(score)


def first_position_balanced_score(
    pos: Tuple[int, int, int],
    prefer_port: bool,
    yard_workload: Dict[str, int],
    yard_balance_penalty_weight: float,
) -> float:
    """考虑堆场作业量均衡的首箱位评分（分数越低越好）
    - 局部负载（8键：P-1..P-4, R-1..R-4）。
    - 铁路分组（6键聚合：R-1+R-2 与 R-3+R-4）的动态比例惩罚：
      当候选位置归属的分组更重时，按当前分组差值的平方加权惩罚，差异越大惩罚越强。
    """
    # 类别偏好惩罚：首箱位类别与类型偏好不一致时强惩罚
    category_penalty = 0.0 if ((pos[0] <= 4) == prefer_port) else 100.0

    # 规范化堆场键（8键）：P-1..P-4，R-1..R-4（铁路键为 i-4）
    if isinstance(pos, tuple) and len(pos) >= 2:
        yk = f"P-{pos[0]}" if pos[0] <= 4 else f"R-{pos[0] - 4}"
    else:
        yk = "UNKNOWN"

    # 局部负载（该具体堆场的当前作业量）
    wl = yard_workload.get(yk, 0)

    # 铁路分组聚合（6键）：GroupA=R-1+R-2，GroupB=R-3+R-4
    group_a = yard_workload.get("R-1", 0) + yard_workload.get("R-2", 0)
    group_b = yard_workload.get("R-3", 0) + yard_workload.get("R-4", 0)

    # 若候选位置属于铁路，则对重载分组施加动态比例惩罚；港口不加该分组惩罚
    group_penalty = 0.0
    if yk.startswith("R-"):
        try:
            r_idx = int(yk.split("-")[1])
        except Exception:
            r_idx = 0
        if r_idx in (1, 2):
            diff = group_a - group_b
            diff_val = float(max(0, diff))
            base_penalty = diff_val ** 2 * float(yard_balance_penalty_weight)
            aggressiveness = 1.0 + (diff_val - 1.0) * 1.5 if diff_val >= 2.0 else 1.0
            group_penalty = base_penalty * aggressiveness
        elif r_idx in (3, 4):
            diff = group_b - group_a
            diff_val = float(max(0, diff))
            base_penalty = diff_val ** 2 * float(yard_balance_penalty_weight)
            aggressiveness = 1.0 + (diff_val - 1.0) * 1.5 if diff_val >= 2.0 else 1.0
            group_penalty = base_penalty * aggressiveness

    # 6键聚合极差惩罚：P-1..P-4 + (R-1+R-2) + (R-3+R-4)
    # 目标：after_range <= 1，否则施加强惩罚，避免进一步扩大不均衡
    inst = yard_workload.get("P-1", 0)
    cal = yard_workload.get("P-2", 0)
    eq = yard_workload.get("P-3", 0)
    p4 = yard_workload.get("P-4", 0)
    g12 = group_a
    g34 = group_b

    current_values = [inst, cal, eq, p4, g12, g34]
    current_range = float(max(current_values) - min(current_values)) if current_values else 0.0

    # 根据候选位置模拟更新后的聚合值
    if yk.startswith("P-"):
        try:
            p_idx = int(yk.split("-")[1])
        except Exception:
            p_idx = 0
        if p_idx == 1:
            inst += 1
        elif p_idx == 2:
            cal += 1
        elif p_idx == 3:
            eq += 1
        elif p_idx == 4:
            p4 += 1
    elif yk.startswith("R-"):
        try:
            r_idx2 = int(yk.split("-")[1])
        except Exception:
            r_idx2 = 0
        if r_idx2 in (1, 2):
            g12 += 1
        elif r_idx2 in (3, 4):
            g34 += 1

    after_values = [inst, cal, eq, p4, g12, g34]
    after_range = float(max(after_values) - min(after_values)) if after_values else 0.0

    # 软惩罚：鼓励更小的极差（平方放大）
    range_soft_penalty = (after_range ** 2) * float(yard_balance_penalty_weight) * 0.5
    # 硬惩罚：若超过阈值1，则按超出量线性加大（系数足够大以主导选择）
    range_hard_penalty = max(0.0, after_range - 1.0) * float(yard_balance_penalty_weight) * 800.0
    balance_cap_penalty = range_soft_penalty + range_hard_penalty

    # 轻度高度惩罚（栈高偏好更低）
    height = pos[2] if len(pos) >= 3 else 0

    # 综合评分：局部负载 + 分组惩罚 + 6键极差惩罚 + 高度偏好 + 类别偏好
    score = (
        wl * float(yard_balance_penalty_weight)
        + group_penalty
        + balance_cap_penalty
        + height * 0.5
        + category_penalty
    )
    return float(score)


def second_position_distance_wait_score(
    transport_distance: float,
    yard_factor: float,
    wait_penalty: float,
) -> float:
    return 0.50 * float(transport_distance) + 0.40 * float(yard_factor) + 0.10 * float(wait_penalty)


def second_position_time_score(
    time_score: float,
    workload_score: float,
    final_leg_score: float,
) -> float:
    return 0.5 * float(time_score) + 0.2 * float(workload_score) + 0.3 * float(final_leg_score)

def second_position_composite_score(
    transport_distance: float,
    yard_factor: float,
    wait_penalty: float,
    group_penalty: float,
    range_penalty: float,
    conflict_penalty: float,
) -> float:
    return (
        0.30 * float(transport_distance)
        + 0.20 * float(yard_factor)
        + 0.10 * float(wait_penalty)
        + 0.20 * float(group_penalty)
        + 0.10 * float(range_penalty)
        + 0.10 * float(conflict_penalty)
    )
