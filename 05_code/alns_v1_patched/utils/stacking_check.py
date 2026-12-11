"""
堆叠检查和可行性检查模块
"""


def check_vertical_stacking(sol):
    """检查垂直堆叠约束 - 按时间轴逐时刻检查"""
    lines = []

    # 构建每个箱位的位置信息：(yard, i, j, k) -> [(arrival, departure), ...]
    position_events = {}

    def add_container_events(c, pos, arr, dep):
        if not isinstance(pos, tuple) or len(pos) != 3:
            return
        yard_idx, j, k = pos
        # 转换为 (yard, i, j, k) 格式
        if yard_idx <= 4:
            key = ('P', yard_idx, j, k)
        else:
            key = ('R', yard_idx - 4, j, k)

        if key not in position_events:
            position_events[key] = []
        # 记录到达和离开事件：(时刻, 类型, 容器)
        position_events[key].append((arr, 'arrival', c))
        position_events[key].append((dep, 'departure', c))

    # 收集所有集装箱的事件
    for c, fp in sol.first_position.items():
        arr = sol.arrival_time.get(c, 0)
        dep = sol.departure_time.get(c, 0)
        add_container_events(c, fp, arr, dep)

        sp = sol.second_position.get(c)
        if sp:
            sarr = sol.second_arrival_time.get(c, 0)
            sdep = sol.second_departure_time.get(c, 0)
            add_container_events(c, sp, sarr, sdep)

    # 按栈位分组（去掉tier）
    stack_positions = {}  # (yard, i, j) -> [(tier, events), ...]
    for key, events in position_events.items():
        stack_key = (key[0], key[1], key[2])  # (yard, i, j)
        tier = key[3]
        if stack_key not in stack_positions:
            stack_positions[stack_key] = []
        stack_positions[stack_key].append((tier, events))

    # 收集所有事件时刻
    all_times = set()
    for events in position_events.values():
        for t, _, _ in events:
            all_times.add(int(t))

    if not all_times:
        lines.append("无事件可检查")
        return lines

    # 按时间轴检查垂直堆叠约束
    violations = 0
    violation_details = []

    for time in sorted(all_times):
        t = int(time)
        t_next = t + 1

        # 检查每个栈位
        for stack_key, tier_events in stack_positions.items():
            # 检查每对相邻层
            tier_events_sorted = sorted(tier_events, key=lambda x: x[0])

            for idx in range(len(tier_events_sorted) - 1):
                lower_tier, lower_events = tier_events_sorted[idx]
                upper_tier, upper_events = tier_events_sorted[idx + 1]

                # 检查下层是否为空，上层是否非空
                # 状态判断：时刻t的事件在t_next生效
                lower_occupied = False
                upper_occupied = False

                # 下层状态
                for et, etype, _ in lower_events:
                    if etype == 'arrival' and int(et) <= t:
                        lower_occupied = True
                    if etype == 'departure' and int(et) < t:
                        lower_occupied = False

                # 上层状态
                for et, etype, _ in upper_events:
                    if etype == 'arrival' and int(et) <= t:
                        upper_occupied = True
                    if etype == 'departure' and int(et) < t:
                        upper_occupied = False

                # 约束(24)：不能出现上层非空而下层空
                if not lower_occupied and upper_occupied:
                    violations += 1
                    violation_details.append(
                        f"时刻 {t}: 栈位 {stack_key} 下层 tier-{lower_tier} 为空，但上层 tier-{upper_tier} 被占用"
                    )

    lines.append(f"垂直堆叠约束(24)违反次数: {violations}")
    if violation_details:
        lines.append("违反详情:")
        for detail in violation_details[:10]:  # 最多显示10条
            lines.append(f"  {detail}")
        if len(violation_details) > 10:
            lines.append(f"  ... 还有 {len(violation_details) - 10} 项")
    else:
        lines.append("约束(24)满足：未发现上层非空而下层空的违反情况")

    # 统计各层箱位使用情况
    lines.append("")
    lines.append("各栈位层数统计:")
    for stack_key, tier_events in sorted(stack_positions.items()):
        tiers = sorted([t for t, _ in tier_events])
        lines.append(f"  {stack_key}: {len(tiers)} 层 {tiers}")

    return lines


def check_feasibility(sol, checker):
    """生成严格综合可行性检查报告"""
    lines = []

    total_violations = sum(checker.constraint_results.values())

    if total_violations == 0:
        lines.append("结论: [ 可行 (FEASIBLE) ]")
    else:
        lines.append(f"结论: [ 不可行 (INFEASIBLE) ] - 发现 {total_violations} 类约束违规！")

    # 分类统计
    violation_categories = {}
    for key, count in checker.constraint_results.items():
        if count > 0:
            if 'time_calculation' in key or 'time_window' in key:
                cat = 'time_calculation_violations'
            elif 'position_state' in key or 'mutex' in key:
                cat = 'position_state_violations'
            else:
                cat = key
            violation_categories[cat] = violation_categories.get(cat, 0) + count

    for cat, count in violation_categories.items():
        lines.append(f" --> {cat}: {count} 项")

    # 详细违反信息
    for key, details in checker.violation_details.items():
        if details:
            lines.append(f"[{key} 详情]:")
            for detail in details[:5]:
                lines.append(f"  {detail}")
            if len(details) > 5:
                lines.append(f"  ... 还有 {len(details) - 5} 项")

    return lines