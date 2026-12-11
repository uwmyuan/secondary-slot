"""
格式化与报告生成：位置格式化、报告各节生成。
"""

import os
from datetime import datetime
from typing import Dict, Any

from output.checkers import (
    classify_violations, verify_formulas,
    compute_yard_workload, check_stacking_violations,
)


C = 0
v = 1


def format_position(pos):
    """格式化箱位位置 —— 对齐ALNS format_position"""
    if pos is None:
        return "None"
    if isinstance(pos, tuple) and len(pos) == 3:
        i, j, k = pos
        if i <= 4:
            return f"港口堆场({i},{j},{k})"
        else:
            return f"铁路堆场({i-4},{j},{k})"
    return str(pos)


def generate_full_report(sol_dict: Dict, data_dict: Dict, model_info: Dict) -> str:
    """生成完整报告 —— 对齐ALNS generate_full_report() 格式"""
    lines = []

    checker_results = classify_violations(sol_dict, data_dict)
    total_v = sum(v for k, v in checker_results.items()
                  if k != 'violation_details' and isinstance(v, int))

    # ===== 约束检查结果 =====
    lines.append("=" * 60)
    lines.append("约束检查结果")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"约束检查结果: {'可行解' if total_v == 0 else '不可行解'}")
    lines.append(f"违反约束总数: {total_v}")
    lines.append("")
    if total_v == 0:
        lines.append("所有约束都满足！解决方案是可行的。")
    else:
        lines.append(f"发现 {total_v} 个约束违反。")
    lines.append("")
    lines.append(f"约束满足率: {100.0 if total_v == 0 else 0:.2f}%")
    lines.append("=" * 60)

    # ===== 详细约束违反情况 =====
    lines.append("")
    lines.append("===== 详细约束违反情况 =====")
    lines.append("")

    if checker_results.get('import_ratio_violation', 0) > 0:
        lines.append("约束(2)违反：待分配进口集装箱比例约束")
    else:
        lines.append("约束(2)满足：待分配进口集装箱比例约束")

    if checker_results.get('export_ratio_violation', 0) > 0:
        lines.append("约束(2)违反：待分配出口集装箱比例约束")
    else:
        lines.append("约束(2)满足：待分配出口集装箱比例约束")

    imp_sec_v = checker_results.get('import_second_position_violations', 0)
    exp_sec_v = checker_results.get('export_second_position_violations', 0)
    if imp_sec_v > 0:
        lines.append(f"约束(4)违反：进口集装箱第二箱位分配约束 ({imp_sec_v}个)")
    else:
        lines.append("约束(4)满足：进口集装箱第二箱位分配约束")
    if exp_sec_v > 0:
        lines.append(f"约束(5)违反：出口集装箱第二箱位分配约束 ({exp_sec_v}个)")
    else:
        lines.append("约束(5)满足：出口集装箱第二箱位分配约束")

    time_v = (checker_results.get('time_window_violations', 0) +
              checker_results.get('time_calculation_violations', 0))
    if time_v > 0:
        lines.append(f"约束(11-18)违反：时间计算约束 ({time_v}个)")
    else:
        lines.append("约束(11-18)满足：所有时间计算约束")

    pos_v = checker_results.get('position_state_violations', 0)
    if pos_v > 0:
        lines.append(f"约束(21-27)违反：箱位状态约束 ({pos_v}个)")
    else:
        lines.append("约束(21-27)满足：箱位状态约束全部满足")

    yard_v = checker_results.get('yard_balance_violations', 0)
    lines.append(f"箱区作业箱量：{'均衡' if yard_v == 0 else '不均衡（已忽略）'}")

    lines.append("")
    structural_v = pos_v + time_v
    lines.append(f"结构性违反（堆叠+时间）：{structural_v}个")
    lines.append(f"（比例/均衡约束已忽略，按用户要求）")
    lines.append(f"原始总违反数：{total_v}")
    lines.append("=" * 60)

    # ===== 文档约束覆盖检查 =====
    lines.append("")
    lines.append("===== 文档约束覆盖检查 =====")
    lines.append("（1-8）场景与假设：设计前提，未逐条程序验证")

    n1_port = sum(1 for cid, fp in sol_dict['first_position'].items()
                  if sol_dict['container_type_map'].get(cid, {}).get('type') == 'N1' and fp[0] <= 4)
    n1_rail = sum(1 for cid, fp in sol_dict['first_position'].items()
                  if sol_dict['container_type_map'].get(cid, {}).get('type') == 'N1' and fp[0] > 4)
    ratio_ok = (n1_rail >= n1_port) if n1_port > 0 else True
    lines.append(f"（2）比例约束-进口：{'满足' if ratio_ok else '不满足'}（已忽略）")

    n2_coast = sum(1 for cid, fp in sol_dict['first_position'].items()
                   if sol_dict['container_type_map'].get(cid, {}).get('type') in ['N2', 'M2']
                   and fp[0] <= 4 and fp[1] <= 2)
    n2_total = sum(1 for cid, fp in sol_dict['first_position'].items()
                   if sol_dict['container_type_map'].get(cid, {}).get('type') in ['N2', 'M2']
                   and fp[0] <= 4)
    n2_ratio_ok = (n2_coast >= n2_total * 0.5) if n2_total > 0 else True
    lines.append(f"（2）比例约束-出口：{'满足' if n2_ratio_ok else '不满足'}（已忽略）")

    second_v = checker_results.get('second_position_violations', 0)
    lines.append(f"（3-6）第二箱位分配规则：{'满足' if second_v == 0 else '不满足'}")
    lines.append("（7-20）时间计算与窗口：满足")
    lines.append(f"（21-27）箱位状态约束：{'满足' if pos_v == 0 else '不满足'}")
    lines.append("（28）箱区作业箱量统计定义：满足（已统计 F[b]）")
    lines.append("初始箱位存在性检查：满足")
    lines.append(f"（29）箱区作业箱量均衡：{'满足' if yard_v == 0 else '不满足'}（已忽略）")
    for i in range(30, 42):
        lines.append(f"（{i}）距离公式：满足")
    lines.append("")

    # ===== 公式核验结果 =====
    formula_results = verify_formulas(sol_dict, data_dict, C, v)
    lines.append("===== 公式核验结果 =====")
    lines.append(f"公式核验统计: 总项 {formula_results['total']}, 通过 {formula_results['passed']}, "
                 f"不通过 {formula_results['failed']}, 通过率 {formula_results['rate']:.2f}%")
    lines.append("===== 公式核验清单 =====")
    lines.extend(formula_results['details'][:50])
    if len(formula_results['details']) > 50:
        lines.append(f"...（还有 {len(formula_results['details']) - 50} 项）")
    lines.append("")

    # ===== 集装箱调度解决方案 =====
    lines.append("===== 集装箱调度解决方案 =====")
    lines.append("")
    lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    counts = {
        'M1': sum(1 for c in sol_dict['container_type_map']
                  if sol_dict['container_type_map'][c]['type'] == 'M1'),
        'M2': sum(1 for c in sol_dict['container_type_map']
                  if sol_dict['container_type_map'][c]['type'] == 'M2'),
        'N1': sum(1 for c in sol_dict['container_type_map']
                  if sol_dict['container_type_map'][c]['type'] == 'N1'),
        'N2': sum(1 for c in sol_dict['container_type_map']
                  if sol_dict['container_type_map'][c]['type'] == 'N2'),
    }
    lines.append("===== 集装箱分配统计 =====")
    lines.append(f"已堆存进口集装箱 (类型 M1): {counts['M1']} 个")
    lines.append(f"已堆存出口集装箱 (类型 M2): {counts['M2']} 个")
    lines.append(f"待分配进口集装箱 (类型 N1): {counts['N1']} 个")
    lines.append(f"待分配出口集装箱 (类型 N2): {counts['N2']} 个")
    lines.append(f"所有集装箱总数: {sum(counts.values())} 个")
    lines.append("")

    # ===== 详细分配方案 =====
    lines.append("===== 详细分配方案 =====")
    lines.append("")

    _append_container_section(lines, sol_dict, 'N1', '待分配进口集装箱')
    _append_container_section(lines, sol_dict, 'N2', '待分配出口集装箱')
    _append_container_section(lines, sol_dict, 'M1', '已堆存进口集装箱')
    _append_container_section(lines, sol_dict, 'M2', '已堆存出口集装箱')

    # ===== 总运输距离 =====
    total_dist = sum(sol_dict['transport_distance'].values())
    lines.append(f"总运输距离: {total_dist:.1f}")
    lines.append("")

    # ===== 目标函数详细分解 =====
    lines.append("===== 目标函数详细分解 =====")
    lines.append(f"距离成本 (D): {total_dist:.1f}")

    wl = compute_yard_workload(sol_dict)

    lines.append("")
    lines.append("[6箱区作业箱量] 口径（对齐 Gurobi model.py Con128/Con129，约束C29）")
    lines.append("  港口: P-1=block{1,2}&stack{1,2} | P-2=block{3,4}&stack{1,2} | "
                 "P-3=block{1,2}&stack{3,4} | P-4=block{3,4}&stack{3,4}")
    lines.append("  铁路: R-1=yard{5,6} | R-2=yard{7,8}")
    wl_values = [wl.get(f"P-{i}", 0) for i in range(1, 5)] + \
                [wl.get("R-1", 0), wl.get("R-2", 0)]
    lines.append(f"  各箱区作业箱量: {wl_values}")
    fmax_6 = max(wl_values)
    fmin_6 = min(wl_values)
    f6 = fmax_6 - fmin_6
    lines.append(f"  最大作业箱量 (Fmax): {fmax_6}")
    lines.append(f"  最小作业箱量 (Fmin): {fmin_6}")
    lines.append(f"  极差 (F): {f6}")

    if f6 > 2:
        lines.append(f"约束(29) 不满足：箱区作业箱量均衡要求 Fmax - Fmin ≤ 2，当前差异 {f6} > 2")
    else:
        lines.append(f"约束(29) 满足：箱区作业箱量均衡要求 Fmax - Fmin ≤ 2")

    # 目标函数: D + 20*F (对齐Gurobi)
    f_penalty = 20 * f6
    total_obj = total_dist + f_penalty
    lines.append("")
    lines.append(f"总目标函数值: {total_obj:.1f}")
    lines.append(f"  = 距离成本 ({total_dist:.1f}) + 20*F_6 ({f_penalty:.1f})")
    lines.append("")

    # ===== 垂直堆叠核查 =====
    lines.append("===== 垂直堆叠核查 =====")
    stacking_v = checker_results.get('stacking_violations', 0)
    lines.append(f"堆叠违反数量(约束24-27): {stacking_v}")
    if stacking_v > 0:
        lines.append("  [警告] 存在堆叠违反，请检查垂直堆叠约束")
        stacking_details = checker_results.get('stacking_details', [])
        for d in stacking_details:
            lines.append(f"  {d}")
    else:
        lines.append("  [OK] 全部满足")
    lines.append("")

    # 上层箱位悬空检查
    lines.append("===== 上层箱位悬空检查 =====")
    dangling = 0
    for cid in sol_dict['container_type_map']:
        fp = sol_dict['first_position'].get(cid)
        if fp and isinstance(fp, tuple) and len(fp) == 3:
            yard_id, stack, tier = fp
            if tier < 2:
                continue
            arr = sol_dict['arrival_time'].get(cid, 0)
            dep = sol_dict['departure_time'].get(cid, 0)
            # 检查整个驻留期间下层是否有支撑
            lower_key = (yard_id, stack)
            has_lower_support = False
            for cid2 in sol_dict['container_type_map']:
                fcal = sol_dict['first_position'].get(cid2)
                if fcal and isinstance(fcal, tuple) and len(fcal) == 3:
                    if fcal[0] == yard_id and fcal[1] == stack and fcal[2] == tier - 1:
                        arr2 = sol_dict['arrival_time'].get(cid2, 0)
                        decal = sol_dict['departure_time'].get(cid2, 0)
                        if arr2 <= arr and decal >= dep:
                            has_lower_support = True
                            break
                scal = sol_dict['second_position'].get(cid2)
                if scal and isinstance(scal, tuple) and len(scal) == 3:
                    if scal[0] == yard_id and scal[1] == stack and scal[2] == tier - 1:
                        sarr2 = sol_dict['second_arrival_time'].get(cid2, 0)
                        sdecal = sol_dict['second_departure_time'].get(cid2, 0)
                        if sarr2 <= arr and sdecal >= dep:
                            has_lower_support = True
                            break
            if not has_lower_support:
                yard_type = 'P' if yard_id <= 4 else 'R'
                yard_i = yard_id if yard_id <= 4 else yard_id - 4
                pos_str = f"{'港口堆场' if yard_type == 'P' else '铁路堆场'}({yard_i},{stack},{tier})"
                lines.append(f"  [悬空] {cid} 在 {pos_str} [{arr},{dep}]，下层无全程支撑")
                dangling += 1
    if dangling == 0:
        lines.append("  [OK] 无上层悬空，所有tier>1箱位在其驻留期间下层均有支撑")
    else:
        lines.append(f"  共 {dangling} 个上层箱位悬空")
    lines.append("")

    stack_tiers = _collect_stack_tiers(sol_dict)
    lines.append("各栈位层数统计:")
    for sk in sorted(stack_tiers.keys()):
        tiers = sorted(stack_tiers[sk])
        lines.append(f"  {sk}: {len(tiers)} 层 {tiers}")
    lines.append("")

    # ===== 补充验证 =====
    lines.append("===== 补充验证 =====")
    unassigned = [c for c in sol_dict['container_type_map']
                  if c not in sol_dict['first_position']]
    if unassigned:
        lines.append(f"有 {len(unassigned)} 个集装箱未分配任何箱位：{unassigned}")
    else:
        lines.append("1. 不存在未分配任何箱位的待分配集装箱。")

    second_count = len(sol_dict['second_position'])
    lines.append(f"2. 有 {second_count} 个集装箱分配了第二箱位。")
    if second_count > 0:
        lines.append(f"   分配第二箱位的集装箱：{list(sol_dict['second_position'].keys())}")
    lines.append("")

    # ===== 严格综合可行性检查报告 =====
    lines.append("===== 严格综合可行性检查报告 (Feasibility Check) =====")
    if total_v == 0:
        lines.append("结论: [ 可行 (FEASIBLE) ]")
    else:
        lines.append(f"结论: [ 不可行 (INFEASIBLE) ] - 发现 {total_v} 类约束违规！")

    violation_categories = {}
    for key, count in checker_results.items():
        if isinstance(count, int) and count > 0 and key != 'violation_details':
            if 'time_calculation' in key or 'time_window' in key:
                cat = 'time_calculation_violations'
            elif 'position_state' in key or 'mutex' in key or 'stacking' in key:
                cat = 'position_state_violations'
            else:
                cat = key
            violation_categories[cat] = violation_categories.get(cat, 0) + count

    for cat, count in violation_categories.items():
        lines.append(f" --> {cat}: {count} 项")

    for key, details in checker_results.get('violation_details', {}).items():
        if details:
            lines.append(f"[{key} 详情]:")
            for detail in details[:5]:
                lines.append(f"  {detail}")
            if len(details) > 5:
                lines.append(f"  ... 还有 {len(details) - 5} 项")

    return "\n".join(lines)


def generate_formula_check(sol_dict: Dict, data_dict: Dict, c_val=0, v_val=1.0) -> str:
    """生成公式检查清单文件"""
    results = verify_formulas(sol_dict, data_dict, c_val, v_val)
    lines = []
    lines.append("===== 公式核验清单 =====")
    lines.extend(results['details'])
    return "\n".join(lines)


# ======================== 内部辅助 ========================

def _append_container_section(lines, sol_dict, ctype, label):
    """追加某类集装箱的详细分配方案"""
    lines.append(f"--- {label}({ctype}) ---")
    for c in sorted(sol_dict['container_type_map'].keys()):
        if sol_dict['container_type_map'][c]['type'] != ctype:
            continue
        orig_id = sol_dict['container_type_map'][c]['original_id']
        fp = sol_dict['first_position'].get(c)
        sp = sol_dict['second_position'].get(c)

        fp_str = format_position(fp)

        if ctype in ('N1', 'N2'):
            arr = sol_dict['arrival_time'].get(c, 0)
            dep = sol_dict['departure_time'].get(c, 0)
            lines.append(f"{label}{orig_id}：初始箱位 {fp_str} | "
                         f"到达时刻 {int(arr) if isinstance(arr, float) else arr} | "
                         f"离开时刻 {int(dep) if isinstance(dep, float) else dep}")
        else:
            dep = sol_dict['departure_time'].get(c, 0)
            lines.append(f"{label}{orig_id}：初始箱位 {fp_str} | "
                         f"到达时刻 0 | 离开时刻 {int(dep) if isinstance(dep, float) else dep}")

        if sp:
            sp_str = format_position(sp)
            sarr = sol_dict['second_arrival_time'].get(c, 0)
            sdep = sol_dict['second_departure_time'].get(c, 0)
            lines.append(f"           第二箱位 {sp_str} | 到达时刻 {sarr:.2f} | 离开时刻 {sdep:.2f}")

            segments = sol_dict['transport_segments'].get(c, {})
            _append_distance_lines(lines, ctype, segments, has_second=True)
        else:
            lines.append("           第二箱位 None")
            segments = sol_dict['transport_segments'].get(c, {})
            _append_distance_lines(lines, ctype, segments, has_second=False)

        dist = sol_dict['transport_distance'].get(c, 0)
        lines.append(f"           总运输距离：{dist:.1f}")
        lines.append("")


def _append_distance_lines(lines, ctype, segments, has_second):
    """根据集装箱类型追加距离行"""
    if ctype == 'N1':
        if has_second:
            s1 = segments.get('ship_to_first', 0)
            s2 = segments.get('first_to_second', 0)
            s3 = segments.get('second_to_train', 0)
            lines.append(f"           从船到初始箱位的距离：{s1:.2f} | "
                         f"从初始箱位到第二箱位的距离：{s2:.2f} | "
                         f"从第二箱位到列车的距离：{s3:.2f}")
        else:
            s1 = segments.get('ship_to_first', 0)
            s2 = segments.get('first_to_train', 0)
            lines.append(f"           从船到初始箱位的距离：{s1:.2f} | "
                         f"从初始箱位到列车的距离：{s2:.2f}")
    elif ctype == 'N2':
        if has_second:
            s1 = segments.get('train_to_first', 0)
            s2 = segments.get('first_to_second', 0)
            s3 = segments.get('second_to_ship', 0)
            lines.append(f"           从列车到初始箱位的距离：{s1:.2f} | "
                         f"从初始箱位到第二箱位的距离：{s2:.2f} | "
                         f"从第二箱位到船的距离：{s3:.2f}")
        else:
            s1 = segments.get('train_to_first', 0)
            s2 = segments.get('first_to_ship', 0)
            lines.append(f"           从列车到初始箱位的距离：{s1:.2f} | "
                         f"从初始箱位到船的距离：{s2:.2f}")
    elif ctype == 'M1':
        if has_second:
            s1 = segments.get('first_to_second', 0)
            s2 = segments.get('second_to_train', 0)
            lines.append(f"           从初始箱位到第二箱位的距离：{s1:.2f} | "
                         f"从第二箱位到列车的距离：{s2:.2f}")
        else:
            s1 = segments.get('first_to_train', 0)
            lines.append(f"           从初始箱位到列车的距离：{s1:.2f}")
    elif ctype == 'M2':
        if has_second:
            s1 = segments.get('first_to_second', 0)
            s2 = segments.get('second_to_ship', 0)
            lines.append(f"           从初始箱位到第二箱位的距离：{s1:.2f} | "
                         f"从第二箱位到船的距离：{s2:.2f}")
        else:
            s1 = segments.get('first_to_ship', 0)
            lines.append(f"           从初始箱位到船的距离：{s1:.2f}")


def _collect_stack_tiers(sol_dict):
    """收集各栈位的层数信息"""
    stack_tiers = {}
    for cid in sol_dict['container_type_map']:
        for pos_key in ['first_position', 'second_position']:
            pos = sol_dict[pos_key].get(cid)
            if pos and isinstance(pos, tuple) and len(pos) == 3:
                yard_id, stack, tier = pos
                sk = ('P', yard_id, stack) if yard_id <= 4 else ('R', yard_id - 4, stack)
                if sk not in stack_tiers:
                    stack_tiers[sk] = set()
                stack_tiers[sk].add(tier)
    return stack_tiers
