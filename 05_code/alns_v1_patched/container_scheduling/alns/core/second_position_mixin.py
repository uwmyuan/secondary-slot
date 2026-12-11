"""
第二箱位分配MixIn

包含方法：
- _try_assign_second_positions() - 第二箱位分配主逻辑
- _assign_second_position_for_m_container() - M型容器第二箱位分配
"""
from typing import Any, Optional, Tuple
import random


class SecondPositionMixin:
    """第二箱位分配MixIn"""
    
    def _try_assign_second_positions(self, solution: Any, C: float = None, v: float = None) -> bool:
        """
        根据约束(3)-(6)分配第二箱位：
        - N1/M1 初始在港口(p[0]<=4): 可以有第二箱位，必须在铁路(p[0]>4)
        - N1/M1 初始在铁路(p[0]>4): 不能有第二箱位
        - N2/M2 初始在铁路(p[0]>4): 可以有第二箱位，必须在港口(p[0]<=4)
        - N2/M2 初始在港口(p[0]<=4): 不能有第二箱位
        
        只有在时间完全可行时才分配第二箱位。
        """
        changed = False
        C = float(getattr(self, 'C', 2)) if C is None else C
        v = float(getattr(self, 'v', 6)) if v is None else v
        
        for c, p in list(solution.first_position.items()):
            ctype = self.get_container_type(c)
            first_pos = p
            
            # 获取L和时间参数
            oid = solution.container_type_map[c].get('original_id', c[1])
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(oid, 100.0))
            dst = 'train' if ctype in ('N1', 'M1') else 'ship'
            
            # 判断初始箱位是在港口堆场还是铁路堆场
            is_port = first_pos[0] <= 4  # 港口堆场: i=1-4
            
            # 首先清除任何违反规则的第二箱位
            if c in solution.second_position:
                sp = solution.second_position[c]
                # 检查规则违反
                rule_violated = False
                if ctype in ('N1', 'M1'):
                    if not is_port:  # 初始在铁路
                        rule_violated = True
                    elif sp[0] <= 4:  # 第二箱位在港口
                        rule_violated = True
                elif ctype in ('N2', 'M2'):
                    if is_port:  # 初始在港口
                        rule_violated = True
                    elif sp[0] > 4:  # 第二箱位在铁路
                        rule_violated = True
                
                if rule_violated:
                    del solution.second_position[c]
                    changed = True
                    continue
            
            # 根据类型决定是否分配第二箱位
            if ctype in ('N1', 'M1'):
                # 初始在铁路堆场 -> 不能有第二箱位
                if not is_port:
                    continue
                
                # 初始在港口堆场 -> 检查时间可行性
                # 如果没有第二箱位，尝试分配一个
                if c not in solution.second_position:
                    # 计算直接离开所需时间（无第二箱位）
                    # 新公式: departure = int(L) - 2
                    direct_departure = int(L) - 2
                    # 到达时刻
                    arrival = solution.arrival_time.get(c, 0)
                    if ctype.startswith('M'):
                        arrival = 0.0
                    else:
                        src = 'ship'
                        base_a = float(self.data.get('Aimp', {}).get(oid, 0.0))
                        arrival = int(base_a) + 1

                    # 如果直接离开可行（dep > arr），尝试分配第二箱位
                    if direct_departure > arrival:
                        # 构建时间窗：first_departure ~ L
                        first_dep = int(arrival) + 1 if not ctype.startswith('M') else 1
                        # 估算 second_arrival 和 second_departure
                        est_sarr = int(first_dep) + 1  # 新公式: int(dep) + 1
                        
                        # 构建位置时间占用表
                        pos_timeline = {}
                        for c2, cal in solution.first_position.items():
                            if c2 == c: continue
                            t_arr = solution.arrival_time.get(c2, 0)
                            t_dep = solution.departure_time.get(c2, 100)
                            pos_timeline.setdefault(cal, []).append((t_arr, t_dep))
                        for c2, cal in solution.second_position.items():
                            if c2 == c: continue
                            t_arr = solution.second_arrival_time.get(c2, 0)
                            t_dep = solution.second_departure_time.get(c2, 100)
                            pos_timeline.setdefault(cal, []).append((t_arr, t_dep))
                        
                        def _is_second_pos_available(pos, sarr, sdep):
                            """检查位置在指定时间窗是否可用"""
                            if pos not in pos_timeline:
                                return True
                            for arr, dep in pos_timeline[pos]:
                                if not (sdep <= arr - 0.01 or sarr >= dep + 0.01):
                                    return False
                            return True
                        
                        # 查找最近的铁路堆场箱位（所有铁路堆场 i2=1..4）
                        for i2 in [1, 2, 3, 4]:
                            for j2 in [1, 2]:
                                for k2 in self._get_ks(i2 + 4):  # 使用动态层数
                                    second_pos = (i2 + 4, j2, k2)  # 铁路堆场
                                    # 计算第二箱位时间（新公式）
                                    d_mid_actual = self._get_distance(first_pos, second_pos)
                                    d_r2train = self._get_distance(second_pos, 'train')
                                    sarr = int(first_dep) + 1
                                    sdep = int(L) - 2
                                    # 可行性检查
                                    if sdep <= sarr:
                                        continue
                                    if sdep >= L:
                                        continue
                                    # 非tier-1位置需要同栈tier-1支撑
                                    if k2 != 1:
                                        tier1 = (i2 + 4, j2, 1)
                                        tier1_covered = False
                                        for c3, eq in solution.first_position.items():
                                            if eq == tier1:
                                                t1_arr = solution.arrival_time.get(c3, 0)
                                                t1_dep = solution.departure_time.get(c3, 100)
                                                if t1_arr <= sarr and t1_dep >= sdep:
                                                    tier1_covered = True
                                                    break
                                        if not tier1_covered:
                                            continue
                                    # 检查时间可用性
                                    if _is_second_pos_available(second_pos, sarr, sdep):
                                        # 额外安全检查：确保该位置没有被其他容器的 first_position 锁定占用
                                        pos_conflict = False
                                        for c4, p4 in solution.first_position.items():
                                            if c4 == c: continue
                                            if p4 == second_pos:
                                                pos_conflict = True
                                                break
                                        if pos_conflict:
                                            continue
                                        solution.second_position[c] = second_pos
                                        changed = True
                                        break
                                if changed and c in solution.second_position:
                                    break
                            if changed and c in solution.second_position:
                                break
            
            elif ctype in ('N2', 'M2'):
                # 初始在港口堆场 -> 不能有第二箱位
                if is_port:
                    continue
                
                # 初始在铁路堆场 -> 检查时间可行性
                if c not in solution.second_position:
                    # 到达时刻
                    arrival = solution.arrival_time.get(c, 0)
                    if ctype.startswith('M'):
                        arrival = 0.0
                    else:
                        src = 'train'
                        base_a = float(self.data.get('Aexp', {}).get(oid, 0.0))
                        arrival = int(base_a) + 1

                    first_dep = int(arrival) + 1 if not ctype.startswith('M') else 1
                    
                    # 构建位置时间占用表
                    pos_timeline = {}
                    for c2, cal in solution.first_position.items():
                        if c2 == c: continue
                        t_arr = solution.arrival_time.get(c2, 0)
                        t_dep = solution.departure_time.get(c2, 100)
                        pos_timeline.setdefault(cal, []).append((t_arr, t_dep))
                    for c2, cal in solution.second_position.items():
                        if c2 == c: continue
                        t_arr = solution.second_arrival_time.get(c2, 0)
                        t_dep = solution.second_departure_time.get(c2, 100)
                        pos_timeline.setdefault(cal, []).append((t_arr, t_dep))
                    
                    def _is_second_pos_available_n2(pos, sarr, sdep):
                        if pos not in pos_timeline:
                            return True
                        for arr, dep in pos_timeline[pos]:
                            if not (sdep <= arr - 0.01 or sarr >= dep + 0.01):
                                return False
                        return True
                    
                    # 查找最近的港口堆场箱位
                    for i1 in [1, 2, 3, 4]:
                        for j1 in [1, 2, 3, 4]:
                            for k1 in self._get_ks(i1):  # 使用动态层数
                                second_pos = (i1, j1, k1)  # 港口堆场
                                # 计算第二箱位时间（新公式）
                                d_r2p = self._get_distance(first_pos, second_pos)
                                d_calship = self._get_distance(second_pos, 'ship')
                                sarr = int(first_dep) + 1
                                sdep = int(L) - 2
                                # 可行性检查
                                if sdep <= sarr:
                                    continue
                                if sdep >= L:
                                    continue
                                # 非tier-1位置需要同栈tier-1支撑
                                if k1 != 1:
                                    tier1 = (i1, j1, 1)
                                    tier1_has_container = False
                                    for c3, eq in solution.first_position.items():
                                        if eq == tier1:
                                            tier1_has_container = True
                                            t1_arr = solution.arrival_time.get(c3, 0)
                                            t1_dep = solution.departure_time.get(c3, 100)
                                            if t1_arr <= sarr and t1_dep >= sdep:
                                                break
                                    if not tier1_has_container:
                                        continue
                                # 检查时间可用性
                                if _is_second_pos_available_n2(second_pos, sarr, sdep):
                                    # 额外安全检查：确保该位置没有被其他容器的 first_position 锁定占用
                                    pos_conflict = False
                                    for c4, p4 in solution.first_position.items():
                                        if c4 == c: continue
                                        if p4 == second_pos:
                                            pos_conflict = True
                                            break
                                    if pos_conflict:
                                        continue
                                    solution.second_position[c] = second_pos
                                    changed = True
                                    break
                            if changed and c in solution.second_position:
                                break
                        if changed and c in solution.second_position:
                            break
        
        return changed

    def _assign_second_position_for_m_container(self, solution: Any, container, first_pos, C: float = None, v: float = None) -> Optional[Tuple[int, int, int]]:
        """
        方案B: 为M型集装箱分配第二箱位以解决堆叠冲突。
        
        当M型集装箱在同一栈中作为上层箱，而下层箱的departure时间早于上层箱时，
        给上层M型分配第二箱位，让它提前离开，避免下层为空上层有箱的违反。
        """
        C = float(getattr(self, 'C', 2)) if C is None else C
        v = float(getattr(self, 'v', 6)) if v is None else v
        
        ctype = container[0]
        oid = solution.container_type_map.get(container, {}).get('original_id', container[1])
        
        if ctype == 'M1':
            L = float(self.data.get('Limp_m', {}).get(oid, 100.0))
            dst = 'train'
            target_yards = [5, 6, 7, 8]  # 铁路堆场
        elif ctype == 'M2':
            L = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
            dst = 'ship'
            target_yards = [1, 2, 3, 4]  # 港口堆场
        else:
            return None
        
        # 获取所有已占用位置
        occupied = set(list(solution.first_position.values()) + list(solution.second_position.values()))
        
        # 构建位置时间占用表
        pos_timeline = {}
        for c2, cal in solution.first_position.items():
            pos_timeline.setdefault(cal, []).append(
                (solution.arrival_time.get(c2, 0), solution.departure_time.get(c2, 200)))
        for c2, cal in solution.second_position.items():
            pos_timeline.setdefault(cal, []).append(
                (solution.second_arrival_time.get(c2, 0), solution.second_departure_time.get(c2, 200)))
        
        def _pos_free(pos, t_arr, t_dep):
            if pos not in pos_timeline:
                return True
            for a, d in pos_timeline[pos]:
                if not (t_dep <= a - 0.01 or t_arr >= d + 0.01):
                    return False
            return True
        
        best_sp = None
        best_score = float('inf')
        
        for yard_id in target_yards:
            js = [1, 2] if yard_id > 4 else [1, 2, 3, 4]
            for j in js:
                for tier in [1, 2]:  # tier-1优先，tier-2需要tier-1支撑
                    sp = (yard_id, j, tier)
                    if sp in occupied:
                        continue
                    
                    # tier-2需要tier-1支撑
                    if tier == 2:
                        tier1 = (yard_id, j, 1)
                        if tier1 not in occupied:
                            continue
                    
                    # 计算第二箱位时间
                    d_mid = self._get_distance(first_pos, sp)
                    d_dst = self._get_distance(sp, dst)
                    
                    # M型使用early departure (新公式: min_dep = 1 for M types)
                    first_dep = 1.0
                    sarr = int(first_dep) + 1
                    sdep = int(L) - 2

                    # 可行性检查（新公式: dep > arr）
                    if sdep <= sarr:
                        continue
                    if sdep >= L:
                        continue
                    
                    # 检查时间可用性
                    if not _pos_free(sp, sarr, sdep):
                        continue
                    
                    # 评分：优先距离近的、tier-1的
                    tier_penalty = 0 if tier == 1 else 50
                    score = d_mid + d_dst + tier_penalty
                    if score < best_score:
                        best_score = score
                        best_sp = sp
        
        if best_sp:
            # 分配second_position
            solution.second_position[container] = best_sp
            solution.departure_time[container] = float(int(first_dep))
            solution.second_arrival_time[container] = float(int(first_dep) + 1)
            solution.second_departure_time[container] = float(int(L) - 2)
            return best_sp
        
        return None
