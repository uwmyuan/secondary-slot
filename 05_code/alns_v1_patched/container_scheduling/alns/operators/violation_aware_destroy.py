"""
违反感知Destroy算子 (Violation-Aware Destroy Operators)
根据当前解的约束违反类型，有针对性地选择移除策略
"""
import random
from typing import Dict, List, Tuple, Set, Any
from solution import Solution


class ViolationAwareDestroyMixin:
    """
    违反感知Destroy算子集合
    
    核心思想：
    1. 通过分析当前解的约束违反，识别"问题容器"
    2. 针对不同类型的违反，采用不同的移除策略
    3. 优先移除对约束违反贡献最大的容器
    """
    
    # ========== 核心入口 ==========
    
    def _violation_aware_destroy(self, solution: Solution, percentage: float = 0.2):
        """
        违反感知Destroy主入口
        自动分析当前解的违反类型，选择最合适的destroy策略
        """
        # 分析当前解的违反情况
        violation_analysis = self._analyze_violations(solution)
        
        # 根据主要违反类型选择策略
        primary_violation = violation_analysis['primary']
        
        if primary_violation == 'stacking':
            self._destroy_stacking_violators(solution, percentage)
        elif primary_violation == 'simultaneous':
            self._destroy_simultaneous_violators(solution, percentage)
        elif primary_violation == 'time_calculation':
            self._destroy_time_violators(solution, percentage)
        elif primary_violation == 'position_state':
            self._destroy_position_conflicts(solution, percentage)
        elif primary_violation == 'ratio':
            self._destroy_ratio_violators(solution, percentage)
        elif primary_violation == 'balance':
            self._destroy_balance_violators(solution, percentage)
        else:
            # 无明确违反，回退到随机移除
            self._random_destroy_fallback(solution, percentage)
    
    def _analyze_violations(self, solution: Solution) -> Dict[str, Any]:
        """
        分析当前解的约束违反情况
        返回各类违反的统计和主要违反类型
        """
        analysis = {
            'primary': 'none',
            'counts': {},
            'containers': {},
            'details': {}
        }
        
        # 1. 分析垂直堆叠违反
        stacking_violations = self._find_stacking_violations(solution)
        analysis['counts']['stacking'] = len(stacking_violations)
        analysis['containers']['stacking'] = list(set(
            v['container'] for v in stacking_violations
        ))
        
        # 2. 分析同栈互斥违反
        simultaneous_violations = self._find_simultaneous_violations(solution)
        analysis['counts']['simultaneous'] = len(simultaneous_violations)
        analysis['containers']['simultaneous'] = list(set(
            v['container'] for v in simultaneous_violations
        ))
        
        # 3. 分析时间计算违反
        time_violations = self._find_time_violations(solution)
        analysis['counts']['time_calculation'] = len(time_violations)
        analysis['containers']['time_calculation'] = list(set(
            v['container'] for v in time_violations
        ))
        
        # 4. 分析位置状态违反
        position_violations = self._find_position_violations(solution)
        analysis['counts']['position_state'] = len(position_violations)
        analysis['containers']['position_state'] = list(set(
            v['container'] for v in position_violations
        ))
        
        # 5. 分析比例违反
        ratio_issues = self._find_ratio_issues(solution)
        analysis['counts']['ratio'] = sum(ratio_issues.values())
        
        # 6. 分析箱区均衡违反
        balance_issues = self._find_balance_issues(solution)
        analysis['counts']['balance'] = balance_issues.get('diff', 0)
        
        # 确定主要违反类型
        if analysis['counts']:
            analysis['primary'] = max(
                analysis['counts'].items(),
                key=lambda x: x[1]
            )[0]
        
        return analysis
    
    # ========== 各类违反检测 ==========
    
    def _find_stacking_violations(self, solution: Solution) -> List[Dict]:
        """检测垂直堆叠违反 (Rule 24): 下层为空但上层被占用，或上层时间不被下层覆盖"""
        violations = []
        
        # 按栈分组
        stacks = {}
        for c, p in solution.first_position.items():
            key = (p[0], p[1]) if p[0] <= 4 else (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 'tier': p[2], 'type': 'first',
                'arr': solution.arrival_time.get(c, 0),
                'dep': solution.departure_time.get(c, 100)
            })
        for c, p in solution.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 'tier': p[2], 'type': 'second',
                'arr': solution.second_arrival_time.get(c, 0),
                'dep': solution.second_departure_time.get(c, 100)
            })
        
        for key, items in stacks.items():
            if len(items) <= 1:
                continue
            items.sort(key=lambda x: x['tier'])
            
            # 检查tier-1是否为空但上层有箱
            tiers = {it['tier'] for it in items}
            if 2 in tiers and 1 not in tiers:
                for it in items:
                    if it['tier'] == 2:
                        violations.append({
                            'container': it['c'],
                            'type': 'hanging',
                            'stack': key,
                            'reason': f'tier-2悬空: {it["c"]}在{key} tier-2但tier-1为空'
                        })
            
            # 检查上层时间是否被下层覆盖
            for i in range(len(items) - 1):
                low = items[i]
                up = items[i + 1]
                if low['tier'] == up['tier']:
                    continue
                
                if up['arr'] < low['arr'] - 0.5 or up['dep'] > low['dep'] + 0.5:
                    violations.append({
                        'container': up['c'],
                        'type': 'time_coverage',
                        'stack': key,
                        'reason': f'时间覆盖违反: {up["c"]}不被{low["c"]}覆盖'
                    })
        
        return violations
    
    def _find_simultaneous_violations(self, solution: Solution) -> List[Dict]:
        """检测同栈同刻操作互斥 (Rule 23)"""
        violations = []
        
        stacks = {}
        for c, p in solution.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 'arr': solution.arrival_time.get(c, 0),
                'dep': solution.departure_time.get(c, 100)
            })
        for c, p in solution.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 'arr': solution.second_arrival_time.get(c, 0),
                'dep': solution.second_departure_time.get(c, 100)
            })
        
        for key, items in stacks.items():
            if len(items) <= 1:
                continue
            
            # 检查同时刻到达/离开
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    c1, c2 = items[i], items[j]
                    if abs(c1['arr'] - c2['arr']) < 0.5 and c1['arr'] > 0.5:
                        violations.append({
                            'container': c1['c'],
                            'type': 'simultaneous_arrival',
                            'stack': key
                        })
                        violations.append({
                            'container': c2['c'],
                            'type': 'simultaneous_arrival',
                            'stack': key
                        })
                    if abs(c1['dep'] - c2['dep']) < 0.5 and c1['dep'] < 99:
                        violations.append({
                            'container': c1['c'],
                            'type': 'simultaneous_departure',
                            'stack': key
                        })
                        violations.append({
                            'container': c2['c'],
                            'type': 'simultaneous_departure',
                            'stack': key
                        })
        
        return violations
    
    def _find_time_violations(self, solution: Solution) -> List[Dict]:
        """
        检测时间计算违反 - 增强版
        分类：
        1. departure_too_short: M1/M2 departure被缩短（最常见问题）
        2. departure_too_long: departure超过公式值
        3. arrival_mismatch: N1/N2到达时刻不匹配
        4. second_position_time_error: 第二箱位时间错误
        """
        violations = []
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        
        for c in solution.first_position:
            ctype = c[0]
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            first_pos = solution.first_position[c]
            
            # 获取L
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(oid, 100.0))
            dst = 'train' if ctype in ('N1', 'M1') else 'ship'
            
            a1 = solution.arrival_time.get(c, 0)
            d1 = solution.departure_time.get(c, 0)
            
            if c in solution.second_position:
                sp = solution.second_position[c]

                expected_d1 = int(a1) + 1
                expected_a2 = int(d1) + 1
                expected_d2 = int(L) - 2
                
                a2 = solution.second_arrival_time.get(c, 0)
                d2 = solution.second_departure_time.get(c, 0)
                
                # 分类违反类型
                if abs(d1 - expected_d1) > 0.5:
                    if d1 < expected_d1 - 5:  # 严重缩短
                        violations.append({
                            'container': c, 'type': 'departure_too_short',
                            'expected': expected_d1, 'actual': d1,
                            'severity': expected_d1 - d1
                        })
                    else:
                        violations.append({'container': c, 'type': 'departure_mismatch'})
                
                if abs(a2 - expected_a2) > 0.5:
                    violations.append({'container': c, 'type': 'arrival2_mismatch'})
                
                if abs(d2 - expected_d2) > 0.5:
                    if d2 > expected_d2 + 5:  # 严重超出
                        violations.append({
                            'container': c, 'type': 'departure2_too_long',
                            'expected': expected_d2, 'actual': d2,
                            'severity': d2 - expected_d2
                        })
                    else:
                        violations.append({'container': c, 'type': 'departure2_mismatch'})
            else:
                # 无第二箱位
                expected_d1 = int(L) - 2
                
                if abs(d1 - expected_d1) > 0.5:
                    if d1 < expected_d1 - 5:  # 严重缩短（M1/M2常见）
                        violations.append({
                            'container': c, 'type': 'departure_too_short',
                            'expected': expected_d1, 'actual': d1,
                            'severity': expected_d1 - d1
                        })
                    elif d1 > expected_d1 + 5:  # 严重超出
                        violations.append({
                            'container': c, 'type': 'departure_too_long',
                            'expected': expected_d1, 'actual': d1,
                            'severity': d1 - expected_d1
                        })
                    else:
                        violations.append({'container': c, 'type': 'departure_mismatch'})
                
                # N1/N2到达时刻检查
                if ctype in ('N1', 'N2'):
                    base_a = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(oid, 0.0))
                    expected_a1 = int(base_a) + 1
                    if abs(a1 - expected_a1) > 0.5:
                        violations.append({
                            'container': c, 'type': 'arrival_mismatch',
                            'expected': expected_a1, 'actual': a1
                        })
        
        return violations
    
    def _find_position_violations(self, solution: Solution) -> List[Dict]:
        """检测位置冲突违反"""
        violations = []
        
        # 检查同一位置时间重叠
        pos_occupancy = {}
        for c, p in solution.first_position.items():
            pos_occupancy.setdefault(p, []).append({
                'c': c, 'arr': solution.arrival_time.get(c, 0),
                'dep': solution.departure_time.get(c, 100), 'type': 'first'
            })
        for c, p in solution.second_position.items():
            pos_occupancy.setdefault(p, []).append({
                'c': c, 'arr': solution.second_arrival_time.get(c, 0),
                'dep': solution.second_departure_time.get(c, 100), 'type': 'second'
            })
        
        for pos, occupants in pos_occupancy.items():
            if len(occupants) <= 1:
                continue
            for i in range(len(occupants)):
                for j in range(i + 1, len(occupants)):
                    o1, o2 = occupants[i], occupants[j]
                    if not (o1['dep'] + 0.01 < o2['arr'] or o2['dep'] + 0.01 < o1['arr']):
                        violations.append({'container': o1['c'], 'type': 'position_overlap'})
                        violations.append({'container': o2['c'], 'type': 'position_overlap'})
        
        return violations
    
    def _find_ratio_issues(self, solution: Solution) -> Dict[str, int]:
        """检测比例约束问题"""
        issues = {'n1_ratio': 0, 'n2_coast': 0}
        
        # N1 rail/port比例
        n1_rail = sum(1 for c, p in solution.first_position.items() 
                      if c[0] == 'N1' and p[0] > 4)
        n1_port = sum(1 for c, p in solution.first_position.items() 
                       if c[0] == 'N1' and p[0] <= 4)
        if n1_port > 0 and n1_rail / n1_port < 1.0:
            issues['n1_ratio'] = 1
        
        # N2 coast比例
        port_export = [(c, p) for c, p in solution.first_position.items() 
                       if c[0] in ('N2', 'M2') and p[0] <= 4]
        coast_count = sum(1 for c, p in port_export if p[1] <= 2)
        other_count = len(port_export) - coast_count
        if other_count > 0 and coast_count / other_count < 1.0:
            issues['n2_coast'] = 1
        
        return issues
    
    def _find_balance_issues(self, solution: Solution) -> Dict[str, Any]:
        """检测箱区均衡问题"""
        wl = {}
        for c, p in solution.first_position.items():
            if c[0] in ('N1', 'N2'):
                yk = self._yard_key(p)
                wl[yk] = wl.get(yk, 0) + 1
        for c, p in solution.second_position.items():
            yk = self._yard_key(p)
            wl[yk] = wl.get(yk, 0) + 1
        
        if wl:
            diff = max(wl.values()) - min(wl.values())
            return {'diff': max(0, diff - 2), 'workload': wl}
        return {'diff': 0, 'workload': {}}
    
    # ========== Destroy策略 ==========
    
    def _destroy_stacking_violators(self, solution: Solution, percentage: float):
        """移除导致垂直堆叠违反的容器"""
        violations = self._find_stacking_violations(solution)
        if not violations:
            self._random_destroy_fallback(solution, percentage)
            return
        
        # 获取问题容器（优先移除上层的、非锁定的容器）
        violator_ids = list(set(v['container'] for v in violations))
        
        # 过滤掉锁定的M1/M2
        removable = []
        for c in violator_ids:
            info = solution.container_type_map.get(c, {})
            if not (isinstance(info, dict) and info.get('locked_first')):
                removable.append(c)
        
        if not removable:
            self._random_destroy_fallback(solution, percentage)
            return
        
        # 计算移除数量
        total = len(solution.first_position)
        num_remove = max(1, min(int(total * percentage), len(removable)))
        
        # 优先移除tier更高的容器（对堆叠影响更大）
        def get_tier(c):
            if c in solution.first_position:
                return solution.first_position[c][2]
            if c in solution.second_position:
                return solution.second_position[c][2]
            return 1
        
        removable.sort(key=get_tier, reverse=True)
        to_remove = removable[:num_remove]
        
        self._remove_containers(solution, to_remove)
    
    def _destroy_simultaneous_violators(self, solution: Solution, percentage: float):
        """移除导致同栈互斥的容器"""
        violations = self._find_simultaneous_violations(solution)
        if not violations:
            self._random_destroy_fallback(solution, percentage)
            return
        
        # 按栈分组，每组至少移除一个
        stack_violators = {}
        for v in violations:
            stack_violators.setdefault(v['stack'], set()).add(v['container'])
        
        to_remove = set()
        for stack, containers in stack_violators.items():
            # 选择该栈中时间最冲突的容器移除
            removable = [c for c in containers 
                        if not solution.container_type_map.get(c, {}).get('locked_first')]
            if removable:
                to_remove.add(random.choice(removable))
        
        # 如果移除数量不足，补充随机移除
        total = len(solution.first_position)
        num_remove = max(1, int(total * percentage))
        while len(to_remove) < num_remove:
            candidates = [c for c in solution.first_position 
                         if c not in to_remove and 
                         not solution.container_type_map.get(c, {}).get('locked_first')]
            if not candidates:
                break
            to_remove.add(random.choice(candidates))
        
        self._remove_containers(solution, list(to_remove))
    
    def _destroy_time_violators(self, solution: Solution, percentage: float):
        """
        针对时间计算违反的增强destroy策略
        
        策略分级：
        1. departure_too_short: M1/M2 departure被堆叠修复缩短 → 移除上层的N容器，让M恢复公式值
        2. departure_too_long: departure超出公式值 → 直接移除该容器重新分配
        3. arrival_mismatch: N1/N2到达时刻错误 → 移除并重新插入
        4. 其他: 按严重程度排序移除
        """
        violations = self._find_time_violations(solution)
        if not violations:
            self._random_destroy_fallback(solution, percentage)
            return
        
        # 分类统计
        short_departures = [v for v in violations if v['type'] == 'departure_too_short']
        long_departures = [v for v in violations if v['type'] == 'departure_too_long']
        arrival_mismatches = [v for v in violations if v['type'] == 'arrival_mismatch']
        others = [v for v in violations if v['type'] not in ('departure_too_short', 'departure_too_long', 'arrival_mismatch')]
        
        to_remove = set()
        
        # === 策略1: 处理departure_too_short ===
        # 根源：M1/M2的departure被缩短以覆盖上层N容器
        # 解决：移除导致覆盖需求的上层N容器
        for v in short_departures:
            c = v['container']
            # 找到同栈上层的N容器（这些是导致M被缩短的原因）
            if c in solution.first_position:
                pos = solution.first_position[c]
                stack_key = (pos[0], pos[1])
                
                # 找同栈上层的非锁定容器
                for c2, cal in list(solution.first_position.items()):
                    if cal[0] == pos[0] and cal[1] == pos[1] and cal[2] > pos[2]:
                        # 上层容器！如果它是N1/N2且非锁定，移除它
                        if c2[0] in ('N1', 'N2') and not solution.container_type_map.get(c2, {}).get('locked_first'):
                            to_remove.add(c2)
                
                # 也检查second_position
                for c2, cal in list(solution.second_position.items()):
                    if cal[0] == pos[0] and cal[1] == pos[1] and cal[2] > pos[2]:
                        if c2[0] in ('N1', 'N2') and not solution.container_type_map.get(c2, {}).get('locked_first'):
                            to_remove.add(c2)
        
        # === 策略2: 处理departure_too_long ===
        # 直接移除这些容器
        for v in long_departures:
            c = v['container']
            if not solution.container_type_map.get(c, {}).get('locked_first'):
                to_remove.add(c)
        
        # === 策略3: 处理arrival_mismatch ===
        for v in arrival_mismatches:
            c = v['container']
            if not solution.container_type_map.get(c, {}).get('locked_first'):
                to_remove.add(c)
        
        # === 策略4: 处理其他违反 ===
        for v in others:
            c = v['container']
            if not solution.container_type_map.get(c, {}).get('locked_first'):
                to_remove.add(c)
        
        # 如果移除数量不足，补充随机移除
        total = len(solution.first_position)
        num_remove = max(1, int(total * percentage))
        
        while len(to_remove) < num_remove:
            candidates = [c for c in solution.first_position 
                         if c not in to_remove and 
                         not solution.container_type_map.get(c, {}).get('locked_first')]
            if not candidates:
                break
            # 优先选择与时间违反容器同栈的容器
            if short_departures:
                c_ref = short_departures[0]['container']
                if c_ref in solution.first_position:
                    pos_ref = solution.first_position[c_ref]
                    same_stack = [c for c in candidates 
                                 if solution.first_position[c][0] == pos_ref[0] 
                                 and solution.first_position[c][1] == pos_ref[1]]
                    if same_stack:
                        to_remove.add(random.choice(same_stack))
                        continue
            to_remove.add(random.choice(candidates))
        
        if to_remove:
            self._remove_containers(solution, list(to_remove))
        else:
            self._random_destroy_fallback(solution, percentage)
    
    def _destroy_position_conflicts(self, solution: Solution, percentage: float):
        """移除位置冲突的容器"""
        violations = self._find_position_violations(solution)
        if not violations:
            self._random_destroy_fallback(solution, percentage)
            return
        
        violator_ids = list(set(v['container'] for v in violations))
        removable = [c for c in violator_ids 
                    if not solution.container_type_map.get(c, {}).get('locked_first')]
        
        if not removable:
            self._random_destroy_fallback(solution, percentage)
            return
        
        total = len(solution.first_position)
        num_remove = max(1, min(int(total * percentage), len(removable)))
        
        to_remove = removable[:num_remove]
        self._remove_containers(solution, to_remove)
    
    def _destroy_ratio_violators(self, solution: Solution, percentage: float):
        """移除导致比例违反的容器"""
        # 分析具体比例问题
        n1_rail = sum(1 for c, p in solution.first_position.items() 
                      if c[0] == 'N1' and p[0] > 4)
        n1_port = sum(1 for c, p in solution.first_position.items() 
                       if c[0] == 'N1' and p[0] <= 4)
        
        to_remove = []
        
        # N1比例不足：移除一些港口的N1
        if n1_port > 0 and n1_rail / n1_port < 1.0:
            port_n1 = [c for c, p in solution.first_position.items() 
                      if c[0] == 'N1' and p[0] <= 4 and
                      not solution.container_type_map.get(c, {}).get('locked_first')]
            to_remove.extend(port_n1[:max(2, int(len(solution.first_position) * percentage * 0.5))])
        
        # N2 coast比例
        port_export = [(c, p) for c, p in solution.first_position.items() 
                       if c[0] in ('N2', 'M2') and p[0] <= 4]
        noncoast = [c for c, p in port_export if p[1] > 2 and 
                   not solution.container_type_map.get(c, {}).get('locked_first')]
        
        if noncoast:
            to_remove.extend(noncoast[:max(2, int(len(solution.first_position) * percentage * 0.3))])
        
        if to_remove:
            self._remove_containers(solution, to_remove)
        else:
            self._random_destroy_fallback(solution, percentage)
    
    def _destroy_balance_violators(self, solution: Solution, percentage: float):
        """移除导致箱区不均衡的容器"""
        balance = self._find_balance_issues(solution)
        wl = balance.get('workload', {})
        
        if not wl or balance.get('diff', 0) <= 0:
            self._random_destroy_fallback(solution, percentage)
            return
        
        # 找出工作量最大和最小的箱区
        max_zone = max(wl.items(), key=lambda x: x[1])[0]
        min_zone = min(wl.items(), key=lambda x: x[1])[0]
        
        # 从最大工作量箱区移除N1/N2
        to_remove = []
        for c, p in list(solution.first_position.items()):
            if c[0] not in ('N1', 'N2'):
                continue
            if solution.container_type_map.get(c, {}).get('locked_first'):
                continue
            yk = self._yard_key(p)
            if yk == max_zone:
                to_remove.append(c)
        
        num_remove = max(1, int(len(solution.first_position) * percentage))
        if to_remove:
            random.shuffle(to_remove)
            self._remove_containers(solution, to_remove[:num_remove])
        else:
            self._random_destroy_fallback(solution, percentage)
    
    def _random_destroy_fallback(self, solution: Solution, percentage: float):
        """回退到随机移除"""
        removable = []
        for c in solution.first_position:
            info = solution.container_type_map.get(c, {})
            if not (isinstance(info, dict) and info.get('locked_first')):
                removable.append(c)
        
        if not removable:
            return
        
        num_remove = max(1, min(int(len(removable) * percentage), len(removable)))
        to_remove = random.sample(removable, num_remove)
        self._remove_containers(solution, to_remove)
    
    def _remove_containers(self, solution: Solution, containers: List[Tuple[str, int]]):
        """从解中移除指定容器及其关联信息"""
        for c in containers:
            if c in solution.first_position:
                del solution.first_position[c]
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.arrival_time:
                del solution.arrival_time[c]
            if c in solution.departure_time:
                del solution.departure_time[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]