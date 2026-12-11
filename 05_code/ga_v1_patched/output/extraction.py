"""
数据提取层：从 Pyomo 模型实例提取统一解字典和数据字典。
"""

import pyomo.environ as pyo
from typing import Dict, Any


C = 0
v = 1


def safe_val(comp, *idx, default=0.0):
    """安全取值，兼容多维索引、越界、未赋值"""
    try:
        val = pyo.value(comp[idx])
        return val if val is not None else default
    except Exception:
        return default


def extract_solution_dict(model_info: Dict[str, Any], best_chrom) -> Dict[str, Any]:
    """
    从 Pyomo 模型实例中提取统一解字典，与 ALNS Solution 对齐。

    关键转换：
    - 铁路堆场 yard_id 统一为 i2+4（ALNS 惯例：1-4 港口，5-8 铁路）
    - 容器ID统一为 (ctype, oid) 元组
    """
    inst = model_info['instance']

    # 赋值最优染色体到模型 — 只遍历primary变量以加速
    primary_names = {'y1_ar_p', 'y1_ar_r', 'x1_ar_p', 'x1_ar_r',
                     'y2_ar_r', 'x2_ar_p', 'w2_ar_r', 'z2_ar_p'}
    for var_info, val in zip(model_info['var_flat'], best_chrom):
        name = var_info['pyomo_name']
        if name in primary_names:
            var_info['ref'].set_value(val, skip_validation=True)

    sol = {
        'first_position': {},
        'second_position': {},
        'arrival_time': {},
        'departure_time': {},
        'second_arrival_time': {},
        'second_departure_time': {},
        'transport_distance': {},
        'transport_segments': {},
        'container_type_map': {},
    }

    # ---- M1 (已堆存进口) ----
    for m1 in list(inst.M1):
        cid = ('M1', int(m1))
        sol['container_type_map'][cid] = {'original_id': int(m1), 'type': 'M1'}

        init_yard, init_loc = _find_init_loc(inst, m1, is_imp=True)
        if init_loc is not None:
            fp = _to_unified_pos(init_yard, init_loc)
            sol['first_position'][cid] = fp
        else:
            continue

        i, j, _ = init_loc
        L = safe_val(inst.Limp_m, m1)
        sol['arrival_time'][cid] = 0.0

        sec_loc = _find_sec_loc(inst, m1, is_imp=True)
        segments = {}
        if sec_loc and sec_loc[1] is not None:
            sp = _to_unified_pos(sec_loc[0], sec_loc[1])
            sol['second_position'][cid] = sp

            i2, j2, _ = sec_loc[1]
            d_trans = safe_val(inst.Dp_to_r, i, j, i2, j2)
            d_final = safe_val(inst.Dr_to_train, i2, j2)

            # 一致性推导（C=0, v=1简化公式）
            t2_le = int(L) - 2  # 二离开=L简化公式
            t2_ar_from_t2le = int(t2_le) - 1  # 从二离开反推二到达
            t1_le_from_t2ar = t2_ar_from_t2le - 1  # 首离开从二到达反推
            t1_le = min(max(t1_le_from_t2ar, 1), int(L) - 4)  # M型: 1 ≤ dep ≤ L-4
            # 重新前向推导保证一致性
            t2_ar = int(t1_le) + 1  # 二到达=首离开+1
            # 保证 t2_le >= t2_ar + 1
            if t2_le < t2_ar + 1:
                t2_le = t2_ar + 1
            # 保证 t2_le < L
            if t2_le >= L:
                t2_le = L - 0.001

            sol['departure_time'][cid] = t1_le
            sol['second_arrival_time'][cid] = t2_ar
            sol['second_departure_time'][cid] = t2_le

            segments['first_to_second'] = d_trans
            segments['second_to_train'] = d_final
            sol['transport_distance'][cid] = d_trans + d_final
        else:
            if init_yard == "港口堆场":
                d_final = safe_val(inst.Dp_to_train, i, j)
            else:
                d_final = safe_val(inst.Dr_to_train, i, j)
            t1_le = int(L) - 2
            sol['departure_time'][cid] = t1_le
            segments['first_to_train'] = d_final
            sol['transport_distance'][cid] = d_final

        sol['transport_segments'][cid] = segments

    # ---- M2 (已堆存出口) ----
    for m2 in list(inst.M2):
        cid = ('M2', int(m2))
        sol['container_type_map'][cid] = {'original_id': int(m2), 'type': 'M2'}

        init_yard, init_loc = _find_init_loc(inst, m2, is_imp=False)
        if init_loc is not None:
            fp = _to_unified_pos(init_yard, init_loc)
            sol['first_position'][cid] = fp
        else:
            continue

        i, j, _ = init_loc
        L = safe_val(inst.Lexp_m, m2)
        sol['arrival_time'][cid] = 0.0

        sec_loc = _find_sec_loc(inst, m2, is_imp=False)
        segments = {}
        if sec_loc and sec_loc[1] is not None:
            sp = _to_unified_pos(sec_loc[0], sec_loc[1])
            sol['second_position'][cid] = sp

            i1, j1, _ = sec_loc[1]
            d_trans = safe_val(inst.Dr_to_p, i, j, i1, j1)
            d_final = safe_val(inst.Dp_to_ship, i1, j1)

            # 一致性推导（C=0, v=1简化公式）
            t2_le = int(L) - 2  # 二离开=L简化公式
            t2_ar_from_t2le = int(t2_le) - 1  # 从二离开反推二到达
            t1_le_from_t2ar = t2_ar_from_t2le - 1  # 首离开从二到达反推
            t1_le = min(max(t1_le_from_t2ar, 1), int(L) - 4)  # M型: 1 ≤ dep ≤ L-4
            t2_ar = int(t1_le) + 1  # 二到达=首离开+1
            if t2_le < t2_ar + 1:
                t2_le = t2_ar + 1
            if t2_le >= L:
                t2_le = L - 0.001

            sol['departure_time'][cid] = t1_le
            sol['second_arrival_time'][cid] = t2_ar
            sol['second_departure_time'][cid] = t2_le

            segments['first_to_second'] = d_trans
            segments['second_to_ship'] = d_final
            sol['transport_distance'][cid] = d_trans + d_final
        else:
            if init_yard == "港口堆场":
                d_final = safe_val(inst.Dp_to_ship, i, j)
            else:
                d_final = safe_val(inst.Dr_to_ship, i, j)
            t1_le = int(L) - 2
            sol['departure_time'][cid] = t1_le
            segments['first_to_ship'] = d_final
            sol['transport_distance'][cid] = d_final

        sol['transport_segments'][cid] = segments

    # ---- M型初始栈内离场顺序修复（与 ga_solver._precompute_m_data 一致）----
    # 上层必须先于下层离开（C24），且离开时刻互不相同（C23）；
    # 有二箱位的M型公式仅要求 1<=dep<L（区间），dep可下调；无二箱位 dep==L-2 固定不动
    m_stacks = {}
    for cid in sol['container_type_map']:
        if cid[0] not in ('M1', 'M2'):
            continue
        fp = sol['first_position'].get(cid)
        if fp:
            m_stacks.setdefault((fp[0], fp[1]), []).append((fp[2], cid))
    for skey, items in m_stacks.items():
        if len(items) < 2:
            continue
        items.sort()  # 自下而上
        dep_below = None
        for k, cid in items:
            dep = sol['departure_time'].get(cid, 0)
            has_sec = cid in sol['second_position']
            if dep_below is not None and dep >= dep_below and has_sec:
                dep = max(1, int(dep_below) - 1)
                sol['departure_time'][cid] = dep
                sol['second_arrival_time'][cid] = dep + 1
                # sdep保持 L-2 不变；dep只会变小，sdep>=sarr+1 仍成立
            dep_below = dep

    # ---- N1 (待分配进口) ----
    for n1 in list(inst.N1):
        cid = ('N1', int(n1))
        sol['container_type_map'][cid] = {'original_id': int(n1), 'type': 'N1'}

        init_yard, init_loc = _find_init_loc_N(inst, n1, is_imp=True)
        if init_loc is not None:
            fp = _to_unified_pos(init_yard, init_loc)
            sol['first_position'][cid] = fp
        else:
            continue

        i, j, _ = init_loc
        A = safe_val(inst.Aimp, n1)
        L = safe_val(inst.Limp_n, n1)

        if init_yard == "港口堆场":
            d_in = safe_val(inst.Dship_to_p, i, j)
        else:
            d_in = safe_val(inst.Dship_to_r, i, j)
        t1_ar = int(A) + 1
        sol['arrival_time'][cid] = t1_ar

        sec_loc = _find_sec_loc_N(inst, n1, is_imp=True)
        segments = {'ship_to_first': d_in}
        if sec_loc and sec_loc[1] is not None:
            sp = _to_unified_pos(sec_loc[0], sec_loc[1])
            sol['second_position'][cid] = sp

            i2, j2, _ = sec_loc[1]
            d_trans = safe_val(inst.Dp_to_r, i, j, i2, j2)
            d_out = safe_val(inst.Dr_to_train, i2, j2)

            # 一致性推导（C=0, v=1简化公式）
            t2_le = int(L) - 2  # 二离开=L简化公式
            t2_ar_from_t2le = int(t2_le) - 1  # 从二离开反推二到达
            t1_le_from_t2ar = t2_ar_from_t2le - 1  # 首离开从二到达反推
            t1_le = min(max(t1_le_from_t2ar, int(t1_ar) + 1), int(L) - 4)  # N型: arr+1 ≤ dep ≤ L-4
            t2_ar = int(t1_le) + 1  # 二到达=首离开+1
            if t2_le < t2_ar + 1:
                t2_le = t2_ar + 1
            if t2_le >= L:
                t2_le = L - 0.001

            sol['departure_time'][cid] = t1_le
            sol['second_arrival_time'][cid] = t2_ar
            sol['second_departure_time'][cid] = t2_le

            segments['first_to_second'] = d_trans
            segments['second_to_train'] = d_out
            sol['transport_distance'][cid] = d_in + d_trans + d_out
        else:
            if init_yard == "港口堆场":
                d_out = safe_val(inst.Dp_to_train, i, j)
            else:
                d_out = safe_val(inst.Dr_to_train, i, j)
            t1_le = max(int(L) - 2, int(t1_ar) + 1)
            sol['departure_time'][cid] = t1_le
            segments['first_to_train'] = d_out
            sol['transport_distance'][cid] = d_in + d_out

        sol['transport_segments'][cid] = segments

    # ---- N2 (待分配出口) ----
    for n2 in list(inst.N2):
        cid = ('N2', int(n2))
        sol['container_type_map'][cid] = {'original_id': int(n2), 'type': 'N2'}

        init_yard, init_loc = _find_init_loc_N(inst, n2, is_imp=False)
        if init_loc is not None:
            fp = _to_unified_pos(init_yard, init_loc)
            sol['first_position'][cid] = fp
        else:
            continue

        i, j, _ = init_loc
        A = safe_val(inst.Aexp, n2)
        L = safe_val(inst.Lexp_n, n2)

        if init_yard == "港口堆场":
            d_in = safe_val(inst.Dtrain_to_p, i, j)
        else:
            d_in = safe_val(inst.Dtrain_to_r, i, j)
        t1_ar = int(A) + 1
        sol['arrival_time'][cid] = t1_ar

        sec_loc = _find_sec_loc_N(inst, n2, is_imp=False)
        segments = {'train_to_first': d_in}
        if sec_loc and sec_loc[1] is not None:
            sp = _to_unified_pos(sec_loc[0], sec_loc[1])
            sol['second_position'][cid] = sp

            i1, j1, _ = sec_loc[1]
            d_trans = safe_val(inst.Dr_to_p, i, j, i1, j1)
            d_out = safe_val(inst.Dp_to_ship, i1, j1)

            # 一致性推导（C=0, v=1简化公式）
            t2_le = int(L) - 2  # 二离开=L简化公式
            t2_ar_from_t2le = int(t2_le) - 1  # 从二离开反推二到达
            t1_le_from_t2ar = t2_ar_from_t2le - 1  # 首离开从二到达反推
            t1_le = min(max(t1_le_from_t2ar, int(t1_ar) + 1), int(L) - 4)  # N型: arr+1 ≤ dep ≤ L-4
            t2_ar = int(t1_le) + 1  # 二到达=首离开+1
            if t2_le < t2_ar + 1:
                t2_le = t2_ar + 1
            if t2_le >= L:
                t2_le = L - 0.001

            sol['departure_time'][cid] = t1_le
            sol['second_arrival_time'][cid] = t2_ar
            sol['second_departure_time'][cid] = t2_le

            segments['first_to_second'] = d_trans
            segments['second_to_ship'] = d_out
            sol['transport_distance'][cid] = d_in + d_trans + d_out
        else:
            if init_yard == "港口堆场":
                d_out = safe_val(inst.Dp_to_ship, i, j)
            else:
                d_out = safe_val(inst.Dr_to_ship, i, j)
            t1_le = max(int(L) - 2, int(t1_ar) + 1)
            sol['departure_time'][cid] = t1_le
            segments['first_to_ship'] = d_out
            sol['transport_distance'][cid] = d_in + d_out

        sol['transport_segments'][cid] = segments

    return sol


def extract_data_dict(model_info: Dict[str, Any]) -> Dict[str, Any]:
    """从 Pyomo 模型实例提取距离矩阵等数据，对齐 ALNS data dict 格式"""
    inst = model_info['instance']
    data = {}

    # 距离矩阵
    for param_name in ['Dship_to_p', 'Dship_to_r', 'Dtrain_to_p', 'Dtrain_to_r',
                       'Dp_to_train', 'Dr_to_train', 'Dp_to_ship', 'Dr_to_ship',
                       'Dp_to_r', 'Dr_to_p']:
        d = {}
        comp = getattr(inst, param_name, None)
        if comp is not None:
            for idx in comp:
                d[idx] = float(pyo.value(comp[idx]))
        data[param_name] = d

    # 时间窗参数
    for param_name in ['Aimp', 'Aexp', 'Limp_n', 'Lexp_n', 'Limp_m', 'Lexp_m']:
        d = {}
        comp = getattr(inst, param_name, None)
        if comp is not None:
            for idx in comp:
                d[int(idx)] = float(pyo.value(comp[idx]))
        data[param_name] = d

    return data


# ======================== 内部辅助 ========================

def _to_unified_pos(yard_name, loc_tuple):
    """将 Pyomo 位置转换为统一坐标 (i,j,k)，铁路 i+4"""
    if yard_name == "铁路堆场":
        return (loc_tuple[0] + 4, loc_tuple[1], loc_tuple[2])
    else:
        return (loc_tuple[0], loc_tuple[1], loc_tuple[2])


def _find_init_loc(inst, m_id, is_imp=True):
    """查找已堆存箱的初始箱位 (M1/M2)"""
    t0 = list(inst.T0)[0]
    comp_p = inst.w1_liein_p if is_imp else inst.z1_liein_p
    comp_r = inst.w1_liein_r if is_imp else inst.z1_liein_r

    for i1 in inst.I1:
        for j1 in inst.J1:
            for k1 in inst.K1:
                if safe_val(comp_p, t0, m_id, i1, j1, k1) > 0.5:
                    return "港口堆场", (i1, j1, k1)
    for i2 in inst.I2:
        for j2 in inst.J2:
            for k2 in inst.K2:
                if safe_val(comp_r, t0, m_id, i2, j2, k2) > 0.5:
                    return "铁路堆场", (i2, j2, k2)
    return "未知", None


def _find_sec_loc(inst, m_id, is_imp=True):
    """查找已堆存箱的第二箱位"""
    comp = inst.w2_ar_r if is_imp else inst.z2_ar_p
    is_rail = is_imp
    yard = "铁路堆场" if is_rail else "港口堆场"
    I, J, K = (inst.I2, inst.J2, inst.K2) if is_rail else (inst.I1, inst.J1, inst.K1)
    for i in I:
        for j in J:
            for k in K:
                if safe_val(comp, m_id, i, j, k) > 0.5:
                    return yard, (i, j, k)
    return None


def _find_init_loc_N(inst, n_id, is_imp=True):
    """查找待分配箱的初始箱位 (N1/N2)"""
    comp_p = inst.y1_ar_p if is_imp else inst.x1_ar_p
    comp_r = inst.y1_ar_r if is_imp else inst.x1_ar_r
    for i1 in inst.I1:
        for j1 in inst.J1:
            for k1 in inst.K1:
                if safe_val(comp_p, n_id, i1, j1, k1) > 0.5:
                    return "港口堆场", (i1, j1, k1)
    for i2 in inst.I2:
        for j2 in inst.J2:
            for k2 in inst.K2:
                if safe_val(comp_r, n_id, i2, j2, k2) > 0.5:
                    return "铁路堆场", (i2, j2, k2)
    return "未知", None


def _find_sec_loc_N(inst, n_id, is_imp=True):
    """查找待分配箱的第二箱位"""
    comp = inst.y2_ar_r if is_imp else inst.x2_ar_p
    is_rail = is_imp
    yard = "铁路堆场" if is_rail else "港口堆场"
    I, J, K = (inst.I2, inst.J2, inst.K2) if is_rail else (inst.I1, inst.J1, inst.K1)
    for i in I:
        for j in J:
            for k in K:
                if safe_val(comp, n_id, i, j, k) > 0.5:
                    return yard, (i, j, k)
    return None
