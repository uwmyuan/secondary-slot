"""
数据提取层：从 DQN ContainerYardEnv 提取统一解字典和数据字典。

关键转换：
- 铁路堆场 yard_id 统一为 i+4（ALNS 惯例：1-4 港口，5-8 铁路）
- 容器ID统一为 (ctype, oid) 元组
"""

from typing import Dict, Any

C = 0
v = 1


def _to_unified_pos(yard, slot) -> tuple:
    """将DQN位置(P/R + (i,j,k))转换为统一坐标"""
    i, j, k = slot
    if yard == 'R':
        return (i + 4, j, k)
    else:
        return (i, j, k)


def extract_solution_dict(env) -> Dict[str, Any]:
    """
    从 DQN ContainerYardEnv 提取统一解字典，与 ALNS/GA Solution 对齐。
    """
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

    for c in env.decision_log:
        cid = (c['type'], c['id'])
        sol['container_type_map'][cid] = {'original_id': c['id'], 'type': c['type']}

        # 初始箱位
        if c['init_slot'] and c['init_yard']:
            fp = _to_unified_pos(c['init_yard'], c['init_slot'])
            sol['first_position'][cid] = fp
            sol['arrival_time'][cid] = float(c['t_arr'])
            sol['departure_time'][cid] = float(c['t_dep'])

            # 距离段
            segments = {}
            if c['type'] == 'N1':
                # N1: 船→初始位
                if c['init_yard'] == 'P':
                    i, j, _ = c['init_slot']
                    d_src = env.params.get('Dship_to_p', {}).get((i, j), 0)
                    segments['ship_to_first'] = d_src
                else:
                    i, j, _ = c['init_slot']
                    d_src = env.params.get('Dship_to_r', {}).get((i, j), 0)
                    segments['ship_to_first'] = d_src
            elif c['type'] == 'N2':
                # N2: 列车→初始位
                if c['init_yard'] == 'P':
                    i, j, _ = c['init_slot']
                    d_src = env.params.get('Dtrain_to_p', {}).get((i, j), 0)
                    segments['train_to_first'] = d_src
                else:
                    i, j, _ = c['init_slot']
                    d_src = env.params.get('Dtrain_to_r', {}).get((i, j), 0)
                    segments['train_to_first'] = d_src

            # 第二箱位
            if c['has_second'] and c['second_yard'] and c['second_slot']:
                sp = _to_unified_pos(c['second_yard'], c['second_slot'])
                sol['second_position'][cid] = sp
                sol['second_arrival_time'][cid] = float(c['t_arr2'])
                sol['second_departure_time'][cid] = float(c['t_decal'])

                segments['first_to_second'] = c['d3']

                if c['type'] in ('M1', 'N1'):
                    segments['second_to_train'] = c['d2']
                else:
                    segments['second_to_ship'] = c['d2']
            else:
                # 无第二箱位：从初始位到目的地
                if c['type'] in ('M1', 'N1'):
                    if c['init_yard'] == 'P':
                        i, j, _ = c['init_slot']
                        segments['first_to_train'] = env.params.get('Dp_to_train', {}).get((i, j), 0)
                    else:
                        i, j, _ = c['init_slot']
                        segments['first_to_train'] = env.params.get('Dr_to_train', {}).get((i, j), 0)
                else:
                    if c['init_yard'] == 'P':
                        i, j, _ = c['init_slot']
                        segments['first_to_ship'] = env.params.get('Dp_to_ship', {}).get((i, j), 0)
                    else:
                        i, j, _ = c['init_slot']
                        segments['first_to_ship'] = env.params.get('Dr_to_ship', {}).get((i, j), 0)

            sol['transport_segments'][cid] = segments
            sol['transport_distance'][cid] = c['total_dist']

    # 未决策箱（rollout死胡同遭遗弃）：仅登记类型映射，不写 first_position，
    # 使 missing_first_position 计真、repair 可见全部箱
    for c in env.containers:
        cid = (c['type'], c['id'])
        if cid not in sol['container_type_map']:
            sol['container_type_map'][cid] = {'original_id': c['id'], 'type': c['type']}

    return sol


def extract_data_dict(env) -> Dict[str, Any]:
    """从 DQN ContainerYardEnv 提取距离矩阵等数据"""
    data = {}
    params = env.params
    sets = env.sets

    # 距离矩阵
    for param_name in ['Dship_to_p', 'Dship_to_r', 'Dtrain_to_p', 'Dtrain_to_r',
                       'Dp_to_train', 'Dr_to_train', 'Dp_to_ship', 'Dr_to_ship',
                       'Dp_to_r', 'Dr_to_p']:
        data[param_name] = params.get(param_name, {})

    # 时间窗参数 — convert index to int
    for param_name in ['Aimp', 'Aexp', 'Limp_n', 'Lexp_n', 'Limp_m', 'Lexp_m']:
        d = {}
        raw = params.get(param_name, {})
        for idx, val in raw.items():
            d[int(idx)] = float(val)
        data[param_name] = d

    # Tier范围
    data['K1_max'] = max(sets.get('K1', [1, 2]))
    data['K2_max'] = max(sets.get('K2', [1, 2]))

    # 初始堆存（统一坐标），供 incorrect_initial_position 检查
    init_pos = {}
    for mtype in ('M1', 'M2'):
        for oid, val in params.get('initial_storage', {}).get(mtype, {}).items():
            yard, i, j, k = val
            ui = i + 4 if yard == 'R' else i
            init_pos[(mtype, int(oid))] = (ui, j, k)
    data['initial_storage'] = init_pos

    return data