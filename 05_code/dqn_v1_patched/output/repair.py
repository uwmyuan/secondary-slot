"""
DQN后处理修复模块：在greedy rollout后修复约束违反。

核心策略：
1. 公式重算所有时间
2. 迭代修复：位置冲突→重分配N1/N2→重算时间→堆叠检查
3. 悬空下移
4. 距离重算
"""

from typing import Dict, Any


def repair_solution(sol: Dict[str, Any], data: Dict[str, Any]) -> int:
    """
    对sol_dict执行后处理修复。
    只在有必要时介入：有未分配容器或有位置时间冲突。
    否则只重算距离。
    """
    # 检查未分配容器
    unassigned = [cid for cid in sol['container_type_map'] if cid not in sol['first_position']]
    if not unassigned:
        # 检查位置时间冲突
        pos_map = {}
        has_conflict = False
        for cid, p in sol['first_position'].items():
            if isinstance(p, tuple):
                arr = sol['arrival_time'].get(cid, 0)
                dep = sol['departure_time'].get(cid, 100)
                for other in pos_map.get(p, []):
                    oa = sol['arrival_time'].get(other, 0)
                    od = sol['departure_time'].get(other, 100)
                    if arr < od and oa < dep:
                        has_conflict = True; break
                pos_map.setdefault(p, []).append(cid)
                if has_conflict: break
        if not has_conflict:
            for cid, p in sol['second_position'].items():
                if isinstance(p, tuple):
                    sarr = sol['second_arrival_time'].get(cid, 0)
                    sdep = sol['second_departure_time'].get(cid, 100)
                    for other in pos_map.get(p, []):
                        if other in sol['second_arrival_time']:
                            oa = sol['second_arrival_time'].get(other, 0)
                            od = sol['second_departure_time'].get(other, 100)
                        else:
                            oa = sol['arrival_time'].get(other, 0)
                            od = sol['departure_time'].get(other, 100)
                        if sarr < od and oa < sdep:
                            has_conflict = True; break
                    pos_map.setdefault(p, []).append(cid)
                    if has_conflict: break

        if not has_conflict:
            _recalculate_distances(sol, data)
            return 0

    fixes = 0

    # EQ 防线：快照 M 型首位，修复过程不得改动（dat 初始位锁定）
    m_snapshot = {cid: pos for cid, pos in sol['first_position'].items()
                  if cid[0] in ('M1', 'M2')}

    # 0. 未分配容器贪心分配
    fixes += _assign_unassigned(sol, data)

    # 1. 公式重算所有时间
    fixes += _repair_time_formulas(sol, data)

    # 2. 迭代修复位置冲突（最多20轮）
    for iteration in range(20):
        n = _fix_position_conflicts(sol, data)
        if n == 0:
            break
        fixes += n
        _repair_time_formulas(sol, data)

    # 3. 悬空下移
    fixes += _demote_upper_containers(sol)

    # 4. 距离重算
    _recalculate_distances(sol, data)

    # EQ 防线：M 型首位若被意外改动，强制恢复
    for cid, pos in m_snapshot.items():
        if sol['first_position'].get(cid) != pos:
            sol['first_position'][cid] = pos

    return fixes


def _repair_time_formulas(sol, data):
    """按简化公式重算N1/N2容器时间。M1/M2时间由堆叠约束决定，不重算。"""
    fixes = 0
    for cid in list(sol['container_type_map'].keys()):
        if cid[0] in ('M1', 'M2'):
            continue  # M型位置锁定，堆叠约束已由DQN处理
        if cid not in sol['first_position']:
            continue
        ctype = cid[0]
        oid = sol['container_type_map'][cid].get('original_id', cid[1])

        if ctype in ('M1', 'M2'):
            arr = 0.0
        else:
            a_key = 'Aimp' if ctype == 'N1' else 'Aexp'
            A = float(data.get(a_key, {}).get(oid, 0))
            arr = float(int(A) + 1)

        l_key = ('Limp_n' if ctype == 'N1' else 'Limp_m' if ctype == 'M1'
                 else 'Lexp_n' if ctype == 'N2' else 'Lexp_m')
        L = float(data.get(l_key, {}).get(oid, 100.0))

        has_second = cid in sol['second_position']

        if has_second:
            min_dep = 1.0 if ctype in ('M1', 'M2') else arr + 1.0
            max_dep = float(int(L) - 4)
            if min_dep > max_dep:
                # 不可行，删除第二箱位
                del sol['second_position'][cid]
                sol['second_arrival_time'].pop(cid, None)
                sol['second_departure_time'].pop(cid, None)
                dep = max(float(int(L) - 2), arr + 1.0)
            else:
                # 保留 DQN 已算好的合法 dep（范围语义），仅 clamp 到可行域
                cur = float(sol['departure_time'].get(cid, max_dep))
                dep = min(max(cur, min_dep), max_dep)
                sol['second_arrival_time'][cid] = float(int(dep) + 1)
                sol['second_departure_time'][cid] = float(int(L) - 2)
        else:
            dep = max(float(int(L) - 2), arr + 1.0)

        old_dep = sol.get('departure_time', {}).get(cid, -1)
        sol['arrival_time'][cid] = arr
        sol['departure_time'][cid] = dep
        if abs(dep - old_dep) > 0.01:
            fixes += 1
    return fixes


def _fix_position_conflicts(sol, data):
    """检测并修复位置时间冲突：移动N1/N2到新位置。"""
    fixes = 0

    # 构建位置时间线
    pos_timeline = {}
    for cid, p in sol['first_position'].items():
        if isinstance(p, tuple):
            arr = sol['arrival_time'].get(cid, 0)
            dep = sol['departure_time'].get(cid, 100)
            pos_timeline.setdefault(p, []).append((arr, dep, cid))

    # 找冲突位置
    conflict_positions = set()
    for pos, items in pos_timeline.items():
        if len(items) <= 1:
            continue
        items.sort(key=lambda x: x[0])
        for i in range(len(items) - 1):
            if items[i][1] > items[i+1][0]:  # dep > next_arr
                conflict_positions.add(pos)

    if not conflict_positions:
        return 0

    # 对每个冲突位置，找出N1/N2容器，移走一个
    occupied = set()
    for cid, p in sol['first_position'].items():
        if isinstance(p, tuple):
            occupied.add(p)
    for cid, p in sol['second_position'].items():
        if isinstance(p, tuple):
            occupied.add(p)

    for pos in conflict_positions:
        items = pos_timeline.get(pos, [])
        n_candidates = [(arr, dep, cid) for arr, dep, cid in items if cid[0] in ('N1', 'N2')]
        if not n_candidates:
            continue

        # 保留1个，移走其余
        n_candidates.sort(key=lambda x: x[0])
        for _, _, move_cid in n_candidates[1:]:  # 跳过第一个
            new_pos = _find_free_position(sol, move_cid, occupied, pos_timeline, data)
            if new_pos:
                occupied.discard(sol['first_position'][move_cid])
                sol['first_position'][move_cid] = new_pos
                occupied.add(new_pos)
                old_items = pos_timeline.get(pos, [])
                pos_timeline[pos] = [(a, d, c) for a, d, c in old_items if c != move_cid]
                arr = sol['arrival_time'].get(move_cid, 0)
                dep = sol['departure_time'].get(move_cid, 100)
                pos_timeline.setdefault(new_pos, []).append((arr, dep, move_cid))
                fixes += 1

    return fixes


def _support_covered(arr, dep, below_items):
    """支撑判定：下层区间合并后须无缝覆盖 [arr+1, dep]（与 dqn_solver._is_supported 对齐）"""
    need_start, need_end = arr + 1.0, dep
    if need_start >= need_end:
        return True
    ivs = []
    for a, d, _ in below_items:
        s, e = max(need_start, a), min(need_end, d)
        if s < e:
            ivs.append((s, e))
    if not ivs:
        return False
    ivs.sort()
    if ivs[0][0] > need_start:
        return False
    cur_end = ivs[0][1]
    for s, e in ivs[1:]:
        if s > cur_end:
            return False
        cur_end = max(cur_end, e)
    return cur_end >= need_end


def _find_free_position(sol, cid, occupied, pos_timeline, data):
    """为容器找一个时间不冲突的空位。"""
    arr = sol['arrival_time'].get(cid, 0)
    dep = sol['departure_time'].get(cid, 100)

    for yi in range(1, 9):
        max_j = 4 if yi <= 4 else 2
        max_k = int(data.get('K1_max', 2)) if yi <= 4 else int(data.get('K2_max', 2))
        for yj in range(1, max_j + 1):
            for yk in range(1, max_k + 1):
                pos = (yi, yj, yk)
                if pos in occupied and pos != sol['first_position'].get(cid):
                    continue
                if pos == sol['first_position'].get(cid):
                    continue

                # 时间不重叠
                time_ok = True
                for a, d, _ in pos_timeline.get(pos, []):
                    if arr < d and dep > a:
                        time_ok = False; break
                if not time_ok:
                    continue

                # 堆叠安全（合并区间无缝覆盖）
                if yk > 1:
                    below = (yi, yj, yk - 1)
                    if below not in pos_timeline:
                        continue
                    if not _support_covered(arr, dep, pos_timeline[below]):
                        continue

                return pos
    return None


def _assign_unassigned(sol, data):
    """贪心分配未分配容器。"""
    fixes = 0

    occupied = set()
    pos_timeline = {}
    for cid, p in sol['first_position'].items():
        if isinstance(p, tuple):
            occupied.add(p)
            arr = sol['arrival_time'].get(cid, 0)
            dep = sol['departure_time'].get(cid, 100)
            pos_timeline.setdefault(p, []).append((arr, dep, cid))
    for cid, p in sol['second_position'].items():
        if isinstance(p, tuple):
            occupied.add(p)
            sarr = sol['second_arrival_time'].get(cid, 0)
            sdep = sol['second_departure_time'].get(cid, 100)
            pos_timeline.setdefault(p, []).append((sarr, sdep, cid))

    for cid, info in sol['container_type_map'].items():
        if cid in sol['first_position']:
            continue
        ctype = cid[0]
        oid = info.get('original_id', cid[1])
        if ctype in ('M1', 'M2'):
            continue

        if ctype == 'N1':
            A = float(data.get('Aimp', {}).get(oid, 0))
            L = float(data.get('Limp_n', {}).get(oid, 100))
        else:
            A = float(data.get('Aexp', {}).get(oid, 0))
            L = float(data.get('Lexp_n', {}).get(oid, 100))

        arr = float(int(A) + 1)
        dep = float(int(L) - 2)

        new_pos = _find_free_position_simple(arr, dep, occupied, pos_timeline, data)
        if new_pos:
            sol['first_position'][cid] = new_pos
            sol['arrival_time'][cid] = arr
            sol['departure_time'][cid] = dep
            occupied.add(new_pos)
            pos_timeline.setdefault(new_pos, []).append((arr, dep, cid))
            fixes += 1
        else:
            # 二箱位兑底：dep 可在 [arr+1, L-4]（范围语义），二箱位窗 [dep+1, L-2]
            fixes += _assign_with_second(sol, cid, ctype, arr, L, occupied, pos_timeline, data)
    return fixes


def _find_slot_for_window(a, d, pos_timeline, data, yard_range, exclude=None):
    """在指定堆场范围内搜索能容纳时间窗 [a, d] 的箱位（含支撑判定）。"""
    for yi in yard_range:
        max_j = 4 if yi <= 4 else 2
        max_k = int(data.get('K1_max', 2)) if yi <= 4 else int(data.get('K2_max', 2))
        for yj in range(1, max_j + 1):
            for yk in range(1, max_k + 1):
                pos = (yi, yj, yk)
                if exclude and pos in exclude:
                    continue
                time_ok = True
                for ta, td, _ in pos_timeline.get(pos, []):
                    if a < td and d > ta:
                        time_ok = False; break
                if not time_ok:
                    continue
                if yk > 1:
                    below = (yi, yj, yk - 1)
                    if below not in pos_timeline:
                        continue
                    if not _support_covered(a, d, pos_timeline[below]):
                        continue
                return pos
    return None


def _assign_with_second(sol, cid, ctype, arr, L, occupied, pos_timeline, data):
    """二箱位路径分配：与求解器掩码规则一致（N1 首位港口+二箱位铁路，N2 首位铁路+二箱位港口）。"""
    first_yards = range(1, 5) if ctype == 'N1' else range(5, 9)
    second_yards = range(5, 9) if ctype == 'N1' else range(1, 5)
    sdep = float(int(L) - 2)

    # 在 [arr+1, L-4] 全域搜索 dep（范围语义）：从大到小，优先短二箱位窗
    dep_hi = int(L) - 4
    dep_lo = int(arr) + 1
    for dep_i in range(dep_hi, dep_lo - 1, -1):
        dep = float(dep_i)
        sarr = float(dep_i + 1)
        fp = _find_slot_for_window(arr, dep, pos_timeline, data, first_yards)
        if fp is None:
            continue
        sp = _find_slot_for_window(sarr, sdep, pos_timeline, data, second_yards, exclude={fp})
        if sp is None:
            continue
        sol['first_position'][cid] = fp
        sol['arrival_time'][cid] = arr
        sol['departure_time'][cid] = dep
        sol['second_position'][cid] = sp
        sol['second_arrival_time'][cid] = sarr
        sol['second_departure_time'][cid] = sdep
        occupied.add(fp); occupied.add(sp)
        pos_timeline.setdefault(fp, []).append((arr, dep, cid))
        pos_timeline.setdefault(sp, []).append((sarr, sdep, cid))
        return 1
    return 0


def _find_free_position_simple(arr, dep, occupied, pos_timeline, data):
    """简单搜索空闲位置（按时间线判重叠，允许错峰复用同一箱位）。"""
    for yi in range(1, 9):
        max_j = 4 if yi <= 4 else 2
        max_k = int(data.get('K1_max', 2)) if yi <= 4 else int(data.get('K2_max', 2))
        for yj in range(1, max_j + 1):
            for yk in range(1, max_k + 1):
                pos = (yi, yj, yk)
                time_ok = True
                for a, d, _ in pos_timeline.get(pos, []):
                    if arr < d and dep > a:
                        time_ok = False; break
                if not time_ok:
                    continue
                if yk > 1:
                    below = (yi, yj, yk - 1)
                    if below not in pos_timeline:
                        continue
                    if not _support_covered(arr, dep, pos_timeline[below]):
                        continue
                return pos
    return None


def _demote_upper_containers(sol):
    """N1/N2下移到最低空闲层。只在下层完全为空时下移（无时间覆盖）。"""
    fixes = 0

    # 收集所有位置的时间线
    pos_timeline = {}
    for cid, p in sol['first_position'].items():
        if isinstance(p, tuple):
            arr = sol['arrival_time'].get(cid, 0)
            dep = sol['departure_time'].get(cid, 100)
            pos_timeline.setdefault(p, []).append((arr, dep, cid))
    for cid, p in sol['second_position'].items():
        if isinstance(p, tuple):
            sarr = sol['second_arrival_time'].get(cid, 0)
            sdep = sol['second_departure_time'].get(cid, 100)
            pos_timeline.setdefault(p, []).append((sarr, sdep, cid))

    occupied = set(pos_timeline.keys())

    for cid, fp in list(sol['first_position'].items()):
        if cid[0] not in ('N1', 'N2'): continue
        if not isinstance(fp, tuple) or fp[2] <= 1: continue

        below = (fp[0], fp[1], fp[2] - 1)
        # 只在下层完全无容器时下移
        if below in occupied:
            continue

        # 下层为空，找到最低空闲层
        target = fp[2]
        for t in range(1, fp[2]):
            if (fp[0], fp[1], t) not in occupied:
                target = t; break
        if target == fp[2]: continue

        new_pos = (fp[0], fp[1], target)
        occupied.discard(fp); occupied.add(new_pos)
        # 更新时间线
        items = pos_timeline.pop(fp, [])
        arr = sol['arrival_time'].get(cid, 0)
        dep = sol['departure_time'].get(cid, 100)
        pos_timeline.setdefault(new_pos, []).append((arr, dep, cid))
        sol['first_position'][cid] = new_pos
        fixes += 1
    return fixes


def _recalculate_distances(sol, data):
    """重算所有距离。"""
    for cid in sol['first_position']:
        fp = sol['first_position'][cid]
        ctype = cid[0]
        d_src = _get_src_dist(fp, ctype, data)
        if cid in sol['second_position']:
            sp = sol['second_position'][cid]
            d_mid = _get_inter_yard_dist(fp, sp, data)
            d_dst = _get_dst_dist(sp, ctype, data)
            sol['transport_distance'][cid] = d_src + d_mid + d_dst
        else:
            d_dst = _get_dst_dist(fp, ctype, data)
            sol['transport_distance'][cid] = d_src + d_dst


def _get_src_dist(pos, ctype, data):
    if ctype == 'N1':
        if pos[0] <= 4:
            return float(data.get('Dship_to_p', {}).get((pos[0], pos[1]), 0))
        return float(data.get('Dship_to_r', {}).get((pos[0]-4, pos[1]), 0))
    elif ctype == 'N2':
        if pos[0] <= 4:
            return float(data.get('Dtrain_to_p', {}).get((pos[0], pos[1]), 0))
        return float(data.get('Dtrain_to_r', {}).get((pos[0]-4, pos[1]), 0))
    return 0.0


def _get_dst_dist(pos, ctype, data):
    if ctype in ('M1', 'N1'):
        if pos[0] <= 4:
            return float(data.get('Dp_to_train', {}).get((pos[0], pos[1]), 0))
        return float(data.get('Dr_to_train', {}).get((pos[0]-4, pos[1]), 0))
    else:
        if pos[0] <= 4:
            return float(data.get('Dp_to_ship', {}).get((pos[0], pos[1]), 0))
        return float(data.get('Dr_to_ship', {}).get((pos[0]-4, pos[1]), 0))


def _get_inter_yard_dist(inst, cal, data):
    if inst[0] <= 4 and cal[0] <= 4: return 20.0
    if inst[0] > 4 and cal[0] > 4: return 15.0
    if inst[0] <= 4:
        return float(data.get('Dp_to_r', {}).get((inst[0], inst[1], cal[0]-4, cal[1]), 100.0))
    return float(data.get('Dr_to_p', {}).get((inst[0]-4, inst[1], cal[0], cal[1]), 100.0))
