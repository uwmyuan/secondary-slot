#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
智能初始分配算法模块 - 最终版

设计目标:
1. 生成满足所有约束的可行初始解
2. 与ALNS算法完全兼容
3. 使用相同的距离计算和时间公式
4. 避免位置冲突和同栈同时操作
"""

import math
from typing import Dict, List, Tuple, Optional, Set
from dataclasses import dataclass, field
from copy import deepcopy


@dataclass
class Container:
    """集装箱数据类"""
    cid: Tuple[str, int]
    ctype: str
    oid: int
    arrival: float  # 最早到达时间
    latest: float   # 最晚离开时间
    src: str        # 'ship' 或 'train'
    dst: str        # 'ship' 或 'train'
    is_locked: bool = False
    
    # 分配结果
    first_pos: Optional[Tuple[int, int, int]] = None
    first_arr: float = 0.0
    first_dep: float = 0.0
    second_pos: Optional[Tuple[int, int, int]] = None
    second_arr: float = 0.0
    second_dep: float = 0.0


@dataclass
class PositionState:
    """位置状态"""
    yard_id: int
    stack: int
    tier: int
    occupants: List[Tuple[float, float, Tuple[str, int]]] = field(default_factory=list)
    
    @property
    def key(self) -> Tuple[int, int, int]:
        return (self.yard_id, self.stack, self.tier)
    
    def is_available(self, arr: float, dep: float) -> bool:
        """检查指定时间窗是否可用"""
        for occ_arr, occ_dep, _ in self.occupants:
            # 检查时间重叠（含1单位安全间隔）
            if not (dep + 1.0 <= occ_arr or arr >= occ_dep + 1.0):
                return False
        return True
    
    def add_occupant(self, arr: float, dep: float, cid: Tuple[str, int]):
        self.occupants.append((arr, dep, cid))

    def remove_occupant(self, cid: Tuple[str, int]):
        self.occupants = [(a, d, c) for a, d, c in self.occupants if c != cid]

    def get_coverage(self):
        """返回所有occupant的时间覆盖的合并区间列表"""
        if not self.occupants:
            return []
        intervals = sorted([(a, d) for a, d, _ in self.occupants])
        merged = [intervals[0]]
        for s, e in intervals[1:]:
            if s <= merged[-1][1] + 0.01:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        return merged


class SmartAllocator:
    """智能分配器"""
    
    def __init__(self, data: Dict, C: float = 0.0, v: float = 1.0):
        self.data = data
        self.C = C  # 新模型不再使用，保留兼容
        self.v = v  # 新模型不再使用，保留兼容
        
        # 初始化所有位置
        self.positions: Dict[Tuple[int, int, int], PositionState] = {}
        # 【v18】从数据文件动态读取K1(港口)和K2(铁路)层数
        port_tiers = max([int(k) for k in data.get('K1', [1, 2, 3])]) if data.get('K1') else 2
        rail_tiers = max([int(k) for k in data.get('K2', [1, 2, 3])]) if data.get('K2') else 2
        for yard_id in range(1, 9):
            num_stacks = 4 if yard_id <= 4 else 2
            max_tier = port_tiers if yard_id <= 4 else rail_tiers
            for stack in range(1, num_stacks + 1):
                for tier in range(1, max_tier + 1):
                    key = (yard_id, stack, tier)
                    self.positions[key] = PositionState(yard_id, stack, tier)
        
        # 箱区计数
        self.yard_counts = {'P-1': 0, 'P-2': 0, 'P-3': 0, 'P-4': 0, 'R-1': 0, 'R-2': 0}
        
        # 集装箱列表
        self.containers: List[Container] = []
    
    def _get_distance(self, inst, cal) -> float:
        """
        计算距离 - 使用与ALNS完全相同的逻辑
        """
        # 船 -> 箱位
        if inst == 'ship':
            if isinstance(cal, tuple):
                if cal[0] <= 4:  # 港口堆场
                    return float(self.data.get('Dship_to_p', {}).get((cal[0], cal[1]), 50.0))
                else:  # 铁路堆场
                    return float(self.data.get('Dship_to_r', {}).get((cal[0]-4, cal[1]), 50.0))
            return 50.0
        
        # 列车 -> 箱位
        if inst == 'train':
            if isinstance(cal, tuple):
                if cal[0] <= 4:  # 港口堆场
                    return float(self.data.get('Dtrain_to_p', {}).get((cal[0], cal[1]), 50.0))
                else:  # 铁路堆场
                    return float(self.data.get('Dtrain_to_r', {}).get((cal[0]-4, cal[1]), 50.0))
            return 50.0
        
        # 箱位 -> 船
        if cal == 'ship':
            if isinstance(inst, tuple):
                if inst[0] <= 4:  # 港口堆场
                    return float(self.data.get('Dp_to_ship', {}).get((inst[0], inst[1]), 50.0))
                else:  # 铁路堆场
                    return float(self.data.get('Dr_to_ship', {}).get((inst[0]-4, inst[1]), 50.0))
            return 50.0
        
        # 箱位 -> 列车
        if cal == 'train':
            if isinstance(inst, tuple):
                if inst[0] <= 4:  # 港口堆场
                    return float(self.data.get('Dp_to_train', {}).get((inst[0], inst[1]), 50.0))
                else:  # 铁路堆场
                    return float(self.data.get('Dr_to_train', {}).get((inst[0]-4, inst[1]), 50.0))
            return 50.0
        
        # 箱位 -> 箱位
        if isinstance(inst, tuple) and isinstance(cal, tuple):
            if inst[0] <= 4 and cal[0] > 4:  # 港口 -> 铁路
                return float(self.data.get('Dp_to_r', {}).get((inst[0], inst[1], cal[0]-4, cal[1]), 100.0))
            if inst[0] > 4 and cal[0] <= 4:  # 铁路 -> 港口
                return float(self.data.get('Dr_to_p', {}).get((inst[0]-4, inst[1], cal[0], cal[1]), 100.0))
            # 同堆场内部移动
            if inst[0] <= 4 and cal[0] <= 4:
                return 20.0  # 港口内部
            if inst[0] > 4 and cal[0] > 4:
                return 15.0  # 铁路内部
        
        return 10.0
    
    def _calculate_times(self, container: Container, pos: Tuple[int, int, int]) -> Tuple[float, float]:
        """
        计算时间 - 新模型（不依赖D/v/C）

        到达: N1/N2: A+1, M1/M2: 0
        离开(无第二箱位): L - 2
        """
        ctype = container.ctype
        A = container.arrival
        L = container.latest

        # 到达时刻
        if ctype in ('M1', 'M2'):
            arr = 0
        else:
            arr = int(A) + 1

        # 离开时刻（无第二箱位）: L - 2
        dep = int(L) - 2

        # 确保离开 > 到达
        if dep <= arr:
            dep = arr + 1

        return float(arr), float(dep)

    def _get_max_tier(self, yard_id: int) -> int:
        """获取指定堆场的最大层数"""
        port_tiers = max([int(k) for k in self.data.get('K1', [1, 2, 3])]) if self.data.get('K1') else 2
        rail_tiers = max([int(k) for k in self.data.get('K2', [1, 2, 3])]) if self.data.get('K2') else 2
        return port_tiers if yard_id <= 4 else rail_tiers

    def _yard_key(self, pos: Tuple[int, int, int]) -> str:
        """获取箱区键"""
        i, j = pos[0], pos[1]
        if i <= 4:  # 港口堆场
            if i <= 2 and j <= 2:
                return "P-1"
            elif i <= 2 and j >= 3:
                return "P-3"
            elif i >= 3 and j <= 2:
                return "P-2"
            else:
                return "P-4"
        else:  # 铁路堆场
            return f"R-{1 if i in (5, 6) else 2}"
    
    def _score_position(self, container: Container, pos: Tuple[int, int, int],
                        arr: float, dep: float) -> float:
        """评分函数 - 越低越好
        
        2026-05-19 修复N2分配：
        - N2铁路bonus: 鼓励N2去铁路（解锁second_position资格，Gurobi策略）
        - N1港口bonus: 鼓励N1去港口（对等策略，减少N1抢占铁路）
        """
        dist_src = self._get_distance(container.src, pos)
        dist_dst = self._get_distance(pos, container.dst)
        distance_cost = dist_src + dist_dst
        
        yard_key = self._yard_key(pos)
        current_count = self.yard_counts.get(yard_key, 0)
        balance_cost = (current_count - min(self.yard_counts.values())) * 100
        
        tier_cost = 0 if pos[2] == 1 else 500

        # 【v35】C24覆盖margin惩罚：tier-2+位置如果下层覆盖margin小，加大惩罚
        # 下层容器可能被后续dep-shorten操作缩短dep，导致C24 gap
        # margin = 下层最大dep - 本容器dep，margin越小越容易产生gap
        c24_margin_cost = 0
        if pos[2] >= 2:
            lower_pos = (pos[0], pos[1], pos[2] - 1)
            if lower_pos in self.positions:
                lower_state = self.positions[lower_pos]
                if lower_state.occupants:
                    max_lower_dep = max(t_dep for _, t_dep, _ in lower_state.occupants)
                    margin = max_lower_dep - dep
                    if margin < 0:
                        c24_margin_cost = 100000  # 已经不覆盖
                    elif margin < 2:
                        c24_margin_cost = 10000   # 几乎必然产生gap
                    elif margin < 5:
                        c24_margin_cost = 3000    # 高风险
                    elif margin < 10:
                        c24_margin_cost = 1000    # 中等风险
            else:
                c24_margin_cost = 100000  # 无下层，极高风险

        score = distance_cost + balance_cost + tier_cost + c24_margin_cost

        # 【C23预防】同栈同刻事件互斥（约束23）：候选箱的 arr/dep 事件不得与
        # 同栈 (pos[0],pos[1]) 任一已放置箱（首/二箱位、任意层）的 arr/dep 事件同刻。
        # 判定口径与 constraints._check_grouped_simultaneous_operations 完全一致：
        #   - t=0 的到达事件（已堆存 M 型初始状态）不计入互斥；
        #   - 同刻容忍度 0.5（时间为整数，等价于严格相等）。
        # 此惩罚覆盖此前仅 N1-vs-N1 同 L 的局限（漏掉 N1/N2/M 跨类型同 dep 冲突）。
        stack_key = (pos[0], pos[1])
        my_events = ([] if abs(arr) < 1e-3 else [arr]) + [dep]
        for c2 in self.containers:
            if c2.cid == container.cid:
                continue
            hit = False
            if c2.first_pos is not None and (c2.first_pos[0], c2.first_pos[1]) == stack_key:
                oe = ([] if abs(c2.first_arr) < 1e-3 else [c2.first_arr]) + [c2.first_dep]
                if any(abs(me - o) < 0.5 for me in my_events for o in oe):
                    hit = True
            if not hit and c2.second_pos is not None and (c2.second_pos[0], c2.second_pos[1]) == stack_key:
                oe = [c2.second_arr, c2.second_dep]
                if any(abs(me - o) < 0.5 for me in my_events for o in oe):
                    hit = True
            if hit:
                score += 200000  # C23 同刻冲突强惩罚（高于 C24 的 100000，优先规避）
                break

        # 【2026-05-19】类型偏好修正：引导目标分配模式
        if container.ctype == 'N2' and pos[0] > 4:
            # N2在铁路：解锁second_position资格（约束6要求）
            # Gurobi策略: 60% N2在铁路→可分配port second
            score -= 15  # 铁路奖励
        elif container.ctype == 'N1' and pos[0] <= 4:
            # N1在港口：减少对铁路的独占
            # N1本应占铁路50%，适度引导到港口
            score -= 10  # 港口奖励
        
        return score
    
    def create_containers(self, container_type_map: Dict) -> List[Container]:
        """创建集装箱对象"""
        containers = []
        
        for cid, info in container_type_map.items():
            ctype = cid[0]
            oid = info.get('original_id', cid[1])
            
            if ctype == 'N1':
                arrival = float(self.data.get('Aimp', {}).get(oid, 0.0))
                latest = float(self.data.get('Limp_n', {}).get(oid, 100.0))
                src, dst = 'ship', 'train'
                is_locked = False
            elif ctype == 'N2':
                arrival = float(self.data.get('Aexp', {}).get(oid, 0.0))
                latest = float(self.data.get('Lexp_n', {}).get(oid, 100.0))
                src, dst = 'train', 'ship'
                is_locked = False
            elif ctype == 'M1':
                arrival = 0.0
                latest = float(self.data.get('Limp_m', {}).get(oid, 100.0))
                src, dst = 'ship', 'train'
                is_locked = False  # M1也可移动（Gurobi策略）
            else:  # M2
                arrival = 0.0
                latest = float(self.data.get('Lexp_m', {}).get(oid, 100.0))
                src, dst = 'train', 'ship'
                is_locked = False  # M2也可移动（Gurobi策略）
            
            container = Container(cid, ctype, oid, arrival, latest, src, dst, is_locked)
            containers.append(container)
        
        return containers
    
    def allocate(self, container_type_map: Dict, n1_sort_key=None, n2_sort_key=None) -> Dict:
        """
        执行智能初始分配
        
        Returns:
            分配结果字典
        """
        print("\n[智能初始分配算法 - 最终版]")
        
        self.containers = self.create_containers(container_type_map)
        print(f"  待分配集装箱: {len(self.containers)} 个")
        
        # 按类型分组
        n1_list = [c for c in self.containers if c.ctype == 'N1']
        n2_list = [c for c in self.containers if c.ctype == 'N2']
        m1_list = [c for c in self.containers if c.ctype == 'M1']
        m2_list = [c for c in self.containers if c.ctype == 'M2']
        
        # 【v26c】经典M-before-N + enhanced C24保护：
        # M型先分配到tier-1（经典方式），N型后分配（时间共享tier-1）。
        # Step B0使用增强C24保护防止dep缩短破坏覆盖。
        
        # 1. 首先锁定M1/M2的初始位置（优先tier-1）
        print("  锁定M1/M2初始位置...")
        self._lock_m1_m2_positions(m1_list, m2_list)
        
        # 2. 分配N2（确保C2出口比例：港口靠海≥11）
        print("  分配N2集装箱（港口靠海优先）...")
        self._allocate_n2_with_ratio(n2_list)
        
        # 3. 分配N1（确保铁路/港口比例，填剩余铁路）
        print("  分配N1集装箱...")
        self._allocate_n1_with_ratio(n1_list, sort_key=n1_sort_key)
        
        # 4. 检查未分配的并尝试重新分配
        failed = [c for c in self.containers if c.first_pos is None]
        if failed:
            print(f"  首次分配失败: {len(failed)} 个，尝试重新分配...")
            allocated = 0
            for container in failed:
                success = self._allocate_container_relaxed(container)
                if success:
                    allocated += 1
                else:
                    print(f"  警告: 无法分配 {container.cid}")
            print(f"  重新分配成功: {allocated}/{len(failed)} 个")
        
        allocated = sum(1 for c in self.containers if c.first_pos is not None)
        print(f"  成功分配: {allocated}/{len(self.containers)} 个")
        
        return self._build_result()
    
    def _lock_m1_m2_positions(self, m1_list: List[Container], m2_list: List[Container]):
        """分配M1/M2位置：先分配initial_positions锁定的，再自由分配剩余的。

        【v28】2026-06-18: 尊重数据集中的 initial_positions，避免ALNS后期恢复时产生大量C21/C24冲突。
        """
        used_positions = set()
        ip = self.data.get('initial_positions', {})

        def lock_container(container, pos):
            cid = container.cid
            arr, dep = self._calculate_times(container, pos)
            container.first_pos = pos
            container.first_arr = arr
            container.first_dep = dep
            container.is_locked = True
            self.positions[pos].add_occupant(arr, dep, cid)
            used_positions.add(pos)
            yard_key = self._yard_key(pos)
            self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            print(f"  [锁定] {cid} -> {pos} (initial_position)")

        # 1. 先分配所有在 initial_positions 中的 M1
        for container in m1_list:
            if container.cid in ip:
                lock_container(container, ip[container.cid])

        # 2. 先分配所有在 initial_positions 中的 M2
        for container in m2_list:
            if container.cid in ip:
                lock_container(container, ip[container.cid])

        # 3. 剩余 M1 自由分配
        for container in m1_list:
            if container.first_pos is not None:
                continue
            cid = container.cid
            pos = self._find_best_position(container, target_yards=[1, 2, 3, 4], exclude_positions=used_positions)
            if not pos:
                pos = self._find_best_position(container, target_yards=[5, 6, 7, 8], exclude_positions=used_positions)
            if pos:
                arr, dep = self._calculate_times(container, pos)
                container.first_pos = pos
                container.first_arr = arr
                container.first_dep = dep
                self.positions[pos].add_occupant(arr, dep, cid)
                used_positions.add(pos)
                yard_key = self._yard_key(pos)
                self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            else:
                print(f"  [警告] {cid} 无法分配位置")

        # 4. 剩余 M2 自由分配
        for container in m2_list:
            if container.first_pos is not None:
                continue
            cid = container.cid
            pos = self._find_best_position(container, target_yards=[5, 6, 7, 8], exclude_positions=used_positions)
            if not pos:
                pos = self._find_best_position(container, target_yards=[1, 2, 3, 4], exclude_positions=used_positions)
            if pos:
                arr, dep = self._calculate_times(container, pos)
                container.first_pos = pos
                container.first_arr = arr
                container.first_dep = dep
                self.positions[pos].add_occupant(arr, dep, cid)
                used_positions.add(pos)
                yard_key = self._yard_key(pos)
                self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            else:
                print(f"  [警告] {cid} 无法分配位置")


    def _fix_locked_c24(self, m_list):
        """修复locked M-type在tier-2+时下层覆盖不足的C24违反。
        策略：给上层M-type分配second position → 缩短dep → dep ≤ 下层容器dep"""
        for container in m_list:
            if not container.is_locked or container.first_pos is None:
                continue
            pos = container.first_pos
            if pos[2] < 2:
                continue  # tier-1不需要下层覆盖
            # 检查下层覆盖
            lower_pos = (pos[0], pos[1], pos[2] - 1)
            lower_entries = self.positions.get(lower_pos, None)
            if lower_entries is None:
                # 下层位置不存在 → C24违反，需要缩短dep
                pass
            else:
                # 检查下层覆盖是否完整覆盖[arr, dep]
                intervals = lower_entries.get_coverage()
                covered = any(s <= container.first_arr and e >= container.first_dep for s, e in intervals)
                if covered:
                    continue  # C24满足
            # C24不满足 → 需要缩短dep
            # 找下层最大dep
            max_lower_dep = 0
            for s, e in (lower_entries.get_coverage() if lower_entries else []):
                max_lower_dep = max(max_lower_dep, e)
            needed_dep = max_lower_dep  # dep缩短到下层最大覆盖时刻
            if needed_dep <= container.first_arr:
                needed_dep = container.first_arr  # 至少arr+0
            # 分配second position
            ctype = container.cid[0]
            if ctype == 'M1':
                # M1 second必须在铁路(C3)
                target_yards = list(range(5, 9))
            else:
                # M2 second必须在港口(C5)
                target_yards = list(range(1, 5))
            # 找一个空闲second position
            best_sp = None
            best_score = float('inf')
            for yi in target_yards:
                max_sj = 5 if yi <= 4 else 3
                for sj in range(1, max_sj):
                    for sk in range(1, 4):
                        sp = (yi, sj, sk)
                        if sp in self.positions and len(self.positions[sp].occupants) > 0:
                            continue  # 位置已被占用
                        # C24: second在tier-2+需要下层覆盖
                        if sk >= 2:
                            lcal = (yi, sj, sk - 1)
                            lcal_entries = self.positions.get(lcal, None)
                            if lcal_entries is None:
                                continue
                            sarr = needed_dep + 1
                            sdep = container.first_dep  # 原始dep作为sdep
                            covered2 = any(s <= sarr and e >= sdep for s, e in lcal_entries.get_coverage())
                            if not covered2:
                                continue
                        # Score: 距离
                        try:
                            d1 = self._get_distance(pos, sp)
                            d2 = self._get_distance(sp, 'train' if ctype == 'M1' else 'ship')
                            s = d1 + d2
                        except:
                            s = 100
                        if s < best_score:
                            best_score = s
                            best_sp = sp
            if best_sp is not None:
                sarr = needed_dep + 1
                sdep = container.first_dep  # second的dep=原始dep
                container.second_pos = best_sp
                container.second_arr = sarr
                container.second_dep = sdep
                container.first_dep = needed_dep
                # 更新position occupancy
                self.positions[pos].remove_occupant(container.cid)
                self.positions[pos].add_occupant(container.first_arr, needed_dep, container.cid)
                self.positions[best_sp].add_occupant(sarr, sdep, container.cid)
                print(f"  [C24-fix] {container.cid} at {pos} dep={container.first_dep}->{needed_dep}, second={best_sp} [{sarr},{sdep}]")
    def _fix_m_tier_ordering(self, m_list: List[Container]):
        """
        按departure降序重新分配同一栈内M型集装箱的tier。
        departure更大的集装箱（更晚离开）必须放在更低的tier（tier-1）。
        
        【2026-05-21 修复】按 (yard_id, stack, ctype) 分组，
        M1（进口已堆存）和M2（出口已堆存）类型独立排序tier，避免互相替换。
        """
        # 按 (yard_id, stack, ctype) 分组
        from collections import defaultdict
        stacks = defaultdict(list)
        for container in m_list:
            if container.first_pos:
                y, s, t = container.first_pos
                # 关键修复：按 (yard, stack, type) 三元组分组，区分 M1 和 M2
                stacks[(y, s, container.ctype)].append(container)
        
        for (y, s, ctype), containers in stacks.items():
            if len(containers) < 2:
                continue
            
            # 按 departure 降序排序（更晚离开在前）
            sorted_containers = sorted(containers, key=lambda c: c.first_dep, reverse=True)
            
            # 检查当前tier分配是否正确
            needs_swap = False
            for idx, container in enumerate(sorted_containers):
                expected_tier = idx + 1
                current_tier = container.first_pos[2]
                if current_tier != expected_tier:
                    needs_swap = True
                    break
            
            if not needs_swap:
                continue
            
            # 需要调整：先移除所有occupants，再按正确tier重新添加
            for container in containers:
                pos = container.first_pos
                state = self.positions[pos]
                state.occupants = [(a, d, c) for a, d, c in state.occupants if c != container.cid]
            
            # 按departure降序分配tier
            for idx, container in enumerate(sorted_containers):
                new_tier = idx + 1
                new_pos = (y, s, new_tier)
                container.first_pos = new_pos
                self.positions[new_pos].add_occupant(container.first_arr, container.first_dep, container.cid)
                print(f"  [Tier排序] {container.cid} dep={container.first_dep:.1f} → {new_pos}")
    
    def _find_best_position(self, container, target_yards, exclude_positions=None, min_tier=1):
        """在目标堆场中找到最优位置

        【2026-05-25】增加exclude_positions参数，避免重复位置分配
        【v26】增加min_tier参数，支持M型强制tier-2/3
        """
        if exclude_positions is None:
            exclude_positions = set()
        best_pos = None
        best_score = float('inf')
        for yard_id in target_yards:
            num_stacks = 4 if yard_id <= 4 else 2
            max_tier = self._get_max_tier(yard_id)
            for stack in range(1, num_stacks + 1):
                for tier in range(min_tier, max_tier + 1):  # 【v26】从min_tier开始搜索
                    pos = (yard_id, stack, tier)
                    if pos in exclude_positions:
                        continue
                    if pos in self.positions:
                        arr, dep = self._calculate_times(container, pos)
                        if dep <= container.latest and arr >= container.arrival:
                            if tier == 1 and self.positions[pos].is_available(arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
                            elif tier >= 2 and self.positions[pos].is_available(arr, dep) and self._can_place_upper_tier(pos, arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
        return best_pos
    
    def _allocate_n1_with_ratio(self, n1_list: List[Container], sort_key=None):
        """分配N1，确保铁路/港口比例 >= 1

        2026-05-19 修复：为N2预留铁路容量
        Gurobi策略: N2需要铁路首箱位 → 才能分配港口second → 总距离最优
        N1不应独占所有铁路tier-1槽位。
        """
        # 计算铁路tier-1容量和N2需求
        n2_list = [c for c in self.containers if c.ctype == 'N2']
        total_rail_tier1 = 4 * 2  # 4个铁路堆场 × 每区2栈 = 8个tier-1
        # Gurobi策略: ~60% N2应在铁路，但至少为N2预留2个铁路tier-1
        n2_need_rail = max(1, int(len(n2_list) * 0.6))
        rail_available_for_n1 = max(2, total_rail_tier1 - n2_need_rail)

        # N1铁路目标：不超过可用容量，且确保至少50%
        target_rail = min(len(n1_list), rail_available_for_n1)
        target_rail = max(target_rail, len(n1_list) // 2)

        print(f"    N2需铁路: {n2_need_rail}, N1铁路目标: {target_rail}/{len(n1_list)}")
        rail_count = 0
        
        # 按排序策略分配
        if sort_key is None:
            # 默认: 按latest排序
            n1_sorted = sorted(n1_list, key=lambda c: c.latest)
        elif sort_key == 'L_desc':
            # L大的先分配→优先占tier-1(C24-safe)
            n1_sorted = sorted(n1_list, key=lambda c: c.latest, reverse=True)
        elif sort_key == 'shuffle_0':
            import random; random.seed(0)
            n1_sorted = list(n1_list); random.shuffle(n1_sorted)
        elif sort_key == 'shuffle_1':
            import random; random.seed(1)
            n1_sorted = list(n1_list); random.shuffle(n1_sorted)
        elif sort_key == 'shuffle_2':
            import random; random.seed(2)
            n1_sorted = list(n1_list); random.shuffle(n1_sorted)
        elif sort_key == 'shuffle_3':
            import random; random.seed(3)
            n1_sorted = list(n1_list); random.shuffle(n1_sorted)
        elif sort_key == 'shuffle_4':
            import random; random.seed(4)
            n1_sorted = list(n1_list); random.shuffle(n1_sorted)
        elif sort_key == 'C24_risk':
            # dep大的先分配(L大→dep大→tier-2时C24风险高→优先tier-1)
            n1_sorted = sorted(n1_list, key=lambda c: c.latest, reverse=True)
        else:
            n1_sorted = sorted(n1_list, key=lambda c: c.latest)
        
        # 先分配N1到铁路（优先级高）
        for container in n1_sorted:
            if container.first_pos is not None:
                if container.first_pos[0] > 4:
                    rail_count += 1
                continue
            
            if rail_count < target_rail:
                # 优先分配到铁路
                success = self._allocate_to_rail(container)
                if success:
                    rail_count += 1
                    continue
            
            # 分配到港口或其他位置
            self._allocate_container(container)
        
        # 如果铁路数量不足，尝试重新分配一些到铁路
        current_rail = sum(1 for c in n1_list if c.first_pos and c.first_pos[0] > 4)
        print(f"    N1铁路分配: {current_rail}/{len(n1_list)}, 目标: {target_rail}")
        
        if current_rail < target_rail:
            print(f"    尝试将更多N1分配到铁路...")
            # 按latest升序尝试移动（时间窗紧的优先保留在原地）
            for container in sorted(n1_list, key=lambda c: c.latest, reverse=True):
                if container.first_pos and container.first_pos[0] <= 4:
                    # 尝试移到铁路
                    success = self._allocate_to_rail(container, force=True)
                    if success:
                        current_rail += 1
                        if current_rail >= target_rail:
                            break
        
        final_rail = sum(1 for c in n1_list if c.first_pos and c.first_pos[0] > 4)
        final_port = len(n1_list) - final_rail
        print(f"    N1最终铁路分配: {final_rail}/{len(n1_list)}, 港口: {final_port}")
        print(f"    比例: 铁路/港口 = {final_rail}/{final_port} = {final_rail/max(final_port,1):.2f}")
    
    def _allocate_to_rail(self, container: Container, force: bool = False) -> bool:
        """分配集装箱到铁路堆场"""
        best_pos = None
        best_score = float('inf')

        for yard_id in [5, 6, 7, 8]:
            max_tier = self._get_max_tier(yard_id)
            for stack in range(1, 3):
                # L分离守卫：N1不能放到已有同L值N1的栈上（避免C23 dep冲突）
                if container.ctype == 'N1':
                    stack_key = (yard_id, stack)
                    same_L_conflict = False
                    for other_c in self.containers:
                        if other_c.cid == container.cid or other_c.ctype != 'N1': continue
                        if other_c.first_pos and isinstance(other_c.first_pos, tuple):
                            if (other_c.first_pos[0], other_c.first_pos[1]) == stack_key:
                                if abs(other_c.latest - container.latest) < 0.5:
                                    same_L_conflict = True
                                    break
                    if same_L_conflict: continue

                for tier in range(1, max_tier + 1):
                    pos = (yard_id, stack, tier)
                    arr, dep = self._calculate_times(container, pos)

                    if dep <= container.latest and arr >= container.arrival:
                        if tier == 1:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
                        elif not container.is_locked:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep) and self._can_place_upper_tier(pos, arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
        
        if best_pos:
            # 如果是强制重新分配，先清除旧位置
            if force and container.first_pos:
                self._remove_container(container)
            
            arr, dep = self._calculate_times(container, best_pos)
            container.first_pos = best_pos
            container.first_arr = arr
            container.first_dep = dep
            
            self.positions[best_pos].add_occupant(arr, dep, container.cid)
            
            yard_key = self._yard_key(best_pos)
            self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            
            return True
        
        return False
    
    def _remove_container(self, container: Container):
        """从当前位置移除集装箱"""
        if container.first_pos:
            pos = container.first_pos
            state = self.positions[pos]
            state.occupants = [(a, d, c) for a, d, c in state.occupants if c != container.cid]
            
            yard_key = self._yard_key(pos)
            self.yard_counts[yard_key] = max(0, self.yard_counts.get(yard_key, 0) - 1)
            
            container.first_pos = None
            container.first_arr = 0.0
            container.first_dep = 0.0
    
    def _allocate_n2_with_ratio(self, n2_list: List[Container]):
        """分配N2集装箱，确保C2出口比例：港口靠海(j=1,2) ≥ N2总数/2

        2026-06-23：新增C2出口比例约束
        策略：先分配11个N2到港口靠海(j=1,2)，再分配其余到铁路(5-8)或港口非靠海
        """
        total_n2 = len(n2_list)
        target_coast = total_n2 // 2  # C2出口：靠海数 ≥ 总数/2
        coast_count = 0

        # 按latest排序
        n2_sorted = sorted(n2_list, key=lambda c: c.latest)

        for container in n2_sorted:
            if container.first_pos is not None:
                if container.first_pos[0] <= 4 and container.first_pos[1] <= 2:
                    coast_count += 1
                continue

            if coast_count < target_coast:
                # 优先分配到港口靠海(j=1,2)
                success = self._allocate_to_port_coast(container)
                if success:
                    coast_count += 1
                    continue

            # 剩余分配到最优位置（铁路优先以获得港口second）
            self._allocate_container(container)

        final_coast = sum(1 for c in n2_list if c.first_pos and c.first_pos[0] <= 4 and c.first_pos[1] <= 2)
        print(f"    N2靠海分配: {final_coast}/{total_n2}, 目标: {target_coast}")

        # 如果靠海数量不足，尝试将非靠海的N2移到靠海
        if final_coast < target_coast:
            print(f"    尝试将更多N2分配到港口靠海...")
            for container in sorted(n2_list, key=lambda c: c.latest, reverse=True):
                if container.first_pos and container.first_pos[0] <= 4 and container.first_pos[1] > 2:
                    success = self._allocate_to_port_coast(container, force=True)
                    if success:
                        final_coast += 1
                        if final_coast >= target_coast:
                            break

        final_coast = sum(1 for c in n2_list if c.first_pos and c.first_pos[0] <= 4 and c.first_pos[1] <= 2)
        print(f"    N2最终靠海分配: {final_coast}/{total_n2}")

    def _allocate_to_port_coast(self, container: Container, force: bool = False) -> bool:
        """分配N2到港口靠海侧(j=1,2)"""
        best_pos = None
        best_score = float('inf')

        for yard_id in [1, 2, 3, 4]:  # 港口
            for stack in [1, 2]:  # 靠海侧 j=1,2
                max_tier = self._get_max_tier(yard_id)
                for tier in range(1, max_tier + 1):
                    pos = (yard_id, stack, tier)
                    arr, dep = self._calculate_times(container, pos)

                    if dep <= container.latest and arr >= container.arrival:
                        if tier == 1:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
                        elif not container.is_locked:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep) and self._can_place_upper_tier(pos, arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos

        if best_pos:
            if force and container.first_pos:
                self._remove_container(container)

            arr, dep = self._calculate_times(container, best_pos)
            container.first_pos = best_pos
            container.first_arr = arr
            container.first_dep = dep

            self.positions[best_pos].add_occupant(arr, dep, container.cid)

            yard_key = self._yard_key(best_pos)
            self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1

            return True

        return False
    
    def _allocate_container(self, container: Container) -> bool:
        """分配单个集装箱"""
        target_yards = self._get_target_yards(container)

        best_pos = None
        best_score = float('inf')

        for yard_id in target_yards:
            num_stacks = 4 if yard_id <= 4 else 2
            max_tier = self._get_max_tier(yard_id)
            for stack in range(1, num_stacks + 1):
                for tier in range(1, max_tier + 1):
                    pos = (yard_id, stack, tier)
                    arr, dep = self._calculate_times(container, pos)


                    if dep <= container.latest and arr >= container.arrival:
                        if tier == 1:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
                        elif not container.is_locked:
                            if pos in self.positions and self.positions[pos].is_available(arr, dep) and self._can_place_upper_tier(pos, arr, dep):
                                score = self._score_position(container, pos, arr, dep)
                                if score < best_score:
                                    best_score = score
                                    best_pos = pos
        
        if best_pos:
            arr, dep = self._calculate_times(container, best_pos)
            container.first_pos = best_pos
            container.first_arr = arr
            container.first_dep = dep
            
            # 更新位置状态
            self.positions[best_pos].add_occupant(arr, dep, container.cid)
            
            # 更新箱区计数
            yard_key = self._yard_key(best_pos)
            self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            
            return True
        
        return False
    
    def _allocate_container_relaxed(self, container: Container) -> bool:
        """宽松模式分配"""
        target_yards = self._get_target_yards(container)

        best_pos = None
        best_score = float('inf')

        for yard_id in target_yards:
            num_stacks = 4 if yard_id <= 4 else 2
            max_tier = self._get_max_tier(yard_id)
            for stack in range(1, num_stacks + 1):
                for tier in range(1, max_tier + 1):
                    pos = (yard_id, stack, tier)
                    arr, dep = self._calculate_times(container, pos)

                    # 【v34】C23预防：检查同栈是否已有同dep容器
                    same_dep = False
                    for other_tier in range(1, max_tier + 1):
                        other_key = (yard_id, stack, other_tier)
                        if other_key in self.positions:
                            for occ_arr, occ_dep, _ in self.positions[other_key].occupants:
                                if abs(occ_dep - dep) < 0.5:
                                    same_dep = True
                                    break
                        if same_dep:
                            break
                    if same_dep and container.ctype in ('N1', 'N2'):
                        continue

                    if tier == 1:
                        if pos in self.positions and self.positions[pos].is_available(arr, dep):
                            score = self._score_position(container, pos, arr, dep)
                            if score < best_score:
                                best_score = score
                                best_pos = pos
                    elif not container.is_locked:
                        if pos in self.positions and self.positions[pos].is_available(arr, dep) and self._can_place_upper_tier(pos, arr, dep):
                            score = self._score_position(container, pos, arr, dep)
                            if score < best_score:
                                best_score = score
                                best_pos = pos

        if best_pos:
            arr, dep = self._calculate_times(container, best_pos)
            container.first_pos = best_pos
            container.first_arr = arr
            container.first_dep = dep
            
            self.positions[best_pos].add_occupant(arr, dep, container.cid)
            
            yard_key = self._yard_key(best_pos)
            self.yard_counts[yard_key] = self.yard_counts.get(yard_key, 0) + 1
            
            return True
        
        return False
    
    def _can_place_tier1(self, pos: Tuple[int, int, int], arr: float, dep: float) -> bool:
        """检查是否可以在tier-1放置"""
        return self.positions[pos].is_available(arr, dep)
    
    def _can_place_upper_tier(self, pos: Tuple[int, int, int], arr: float, dep: float) -> bool:
        """检查是否可以在tier≥2的位置放置

        【v36】使用延迟模型检查C24覆盖：
        检查器延迟模型：arrive在t→占用从t+1开始，depart在t→占用到t+1结束。
        有效占用区间 = [arr+1, dep+1)。
        上层需要[arr+1, dep+1)被下层有效占用完全包含。
        """
        yard_id, stack, tier = pos
        if tier < 2:
            return self.positions[pos].is_available(arr, dep)

        # 直接下层(tier-1)必须有容器覆盖上层有效占用区间
        lower_pos = (yard_id, stack, tier - 1)
        if lower_pos not in self.positions:
            return False
        lower_state = self.positions[lower_pos]

        if not lower_state.occupants:
            return False

        # 【v36】延迟模型：下层有效占用区间 = [arr_l+1, dep_l+1)
        # 上层需要 = [arr+1, dep+1)
        upper_eff_start = arr + 1
        upper_eff_end = dep + 1
        intervals = [(t_arr + 1, t_dep + 1) for t_arr, t_dep, _ in lower_state.occupants]
        intervals.sort()
        merged = []
        for s, e in intervals:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        covered = any(s <= upper_eff_start and e >= upper_eff_end for s, e in merged)
        if not covered:
            return False

        # 检查位置本身是否可用
        return self.positions[pos].is_available(arr, dep)
    
    def _get_target_yards(self, container: Container) -> List[int]:
        """获取目标堆场
        
        2026-05-19 修复：按类型调整搜索顺序
        - N2: 铁路优先(5-8→1-4)，解锁second_position资格（约束6）
        - M2: 铁路优先(5-8→1-4)，Gurobi策略
        - N1/M1: 港口优先(1-4→5-8)
        """
        ctype = container.ctype
        
        if ctype in ('N2', 'M2'):
            # 铁路优先：N2需要铁路首箱位才能有port second
            return list(range(5, 9)) + list(range(1, 5))
        else:
            # 港口优先：N1/M1倾向于港口
            return list(range(1, 9))
    
    def _build_result(self) -> Dict:
        """构建结果"""
        result = {
            'first_position': {},
            'arrival_time': {},
            'departure_time': {},
            'second_position': {},
            'second_arrival_time': {},
            'second_departure_time': {},
            
            'yard_counts': dict(self.yard_counts)
        }
        
        for container in self.containers:
            if container.first_pos:
                result['first_position'][container.cid] = container.first_pos
                result['arrival_time'][container.cid] = container.first_arr
                result['departure_time'][container.cid] = container.first_dep
            if container.second_pos:
                result['second_position'][container.cid] = container.second_pos
                result['second_arrival_time'][container.cid] = container.second_arr
                result['second_departure_time'][container.cid] = container.second_dep
        
        return result
    
    def get_violations(self) -> List[str]:
        """获取所有违反"""
        violations = []
        
        # 检查垂直堆叠
        for yard_id in range(1, 9):
            num_stacks = 4 if yard_id <= 4 else 2
            for stack in range(1, num_stacks + 1):
                tier1_pos = (yard_id, stack, 1)
                tier2_pos = (yard_id, stack, 2)
                
                tier1_occupants = self.positions[tier1_pos].occupants
                tier2_occupants = self.positions[tier2_pos].occupants
                
                if tier2_occupants and not tier1_occupants:
                    violations.append(f"垂直堆叠违反: {tier2_pos} 有箱但 {tier1_pos} 为空")
                
                if tier2_occupants and tier1_occupants:
                    for t2_arr, t2_dep, t2_cid in tier2_occupants:
                        covered = False
                        for t1_arr, t1_dep, _ in tier1_occupants:
                            if t1_arr <= t2_arr + 0.01 and t1_dep >= t2_dep - 0.01:
                                covered = True
                                break
                        if not covered:
                            violations.append(f"垂直堆叠违反: {t2_cid} 在 {tier2_pos} 未被覆盖")
        
        return violations


def apply_to_solution(sol, allocation: Dict):
    """将分配结果应用到Solution对象"""
    for cid, pos in allocation['first_position'].items():
        sol.first_position[cid] = pos
    for cid, arr in allocation['arrival_time'].items():
        sol.arrival_time[cid] = arr
    for cid, dep in allocation['departure_time'].items():
        sol.departure_time[cid] = dep
    for cid, pos in allocation.get('second_position', {}).items():
        sol.second_position[cid] = pos
    for cid, arr in allocation.get('second_arrival_time', {}).items():
        sol.second_arrival_time[cid] = arr
    for cid, dep in allocation.get('second_departure_time', {}).items():
        sol.second_departure_time[cid] = dep


if __name__ == "__main__":
    import sys
    sys.path.insert(0, 'C:\\Users\\admin\\WorkBuddy\\container\\alns1118')
    
    from data_loader import DataLoader
    
    loader = DataLoader('example_bigger.dat')
    data = loader.data
    
    allocator = SmartAllocator(data)
    
    container_type_map = {}
    for i in range(1, 23):
        container_type_map[('N1', i)] = {'original_id': i, 'type': 'N1'}
        container_type_map[('N2', i)] = {'original_id': i, 'type': 'N2'}
    for i in range(1, 13):
        container_type_map[('M1', i)] = {'original_id': i, 'type': 'M1'}
        container_type_map[('M2', i)] = {'original_id': i, 'type': 'M2'}
    
    result = allocator.allocate(container_type_map)
    
    print("\n分配结果:")
    print(f"  已分配: {len(result['first_position'])} 个")
    print(f"  箱区作业量: {result['yard_counts']}")
    
    violations = allocator.get_violations()
    if violations:
        print(f"\n违反 ({len(violations)}):")
        for v in violations[:10]:
            print(f"  {v}")
    else:
        print("\n无违反!")
