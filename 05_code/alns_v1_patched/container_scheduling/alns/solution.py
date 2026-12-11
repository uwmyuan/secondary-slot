from dataclasses import dataclass
from typing import Dict, Tuple, Dict as TypingDict


@dataclass
class Solution:
    """表示一个调度解（独立数据模型）"""
    first_position: Dict[Tuple[str, int], Tuple[int, int, int]]  # 首箱位分配
    second_position: Dict[Tuple[str, int], Tuple[int, int, int]]  # 第二箱位分配
    arrival_time: Dict[Tuple[str, int], float]  # 到达时间
    departure_time: Dict[Tuple[str, int], float]  # 出发时间
    second_arrival_time: Dict[Tuple[str, int], float]  # 第二箱位到达时间
    second_departure_time: Dict[Tuple[str, int], float]  # 第二箱位出发时间
    container_type_map: TypingDict[Tuple[str, int], str]  # 集装箱类型映射
    transport_distance: Dict[Tuple[str, int], float]  # 运输距离
    transport_segments: TypingDict[Tuple[str, int], TypingDict[str, float]]  # 运输段距离

    def __init__(self):
        self.first_position = {}
        self.second_position = {}
        self.arrival_time = {}
        self.departure_time = {}
        self.second_arrival_time = {}
        self.second_departure_time = {}
        self.container_type_map = {}
        self.transport_distance = {}
        self.transport_segments = {}
        self.violation_penalty = 0.0
        # 标记departure被延长以覆盖同栈上层（防止_restore_normal_departure覆盖）
        self.departure_extended_for_stacking: Dict[Tuple[str, int], bool] = {}

    def copy(self):
        """创建解的副本"""
        new_solution = Solution()
        new_solution.first_position = self.first_position.copy()
        new_solution.second_position = self.second_position.copy()
        new_solution.arrival_time = self.arrival_time.copy()
        new_solution.departure_time = self.departure_time.copy()
        new_solution.second_arrival_time = self.second_arrival_time.copy()
        new_solution.second_departure_time = self.second_departure_time.copy()
        new_solution.container_type_map = self.container_type_map.copy()
        new_solution.transport_distance = self.transport_distance.copy()
        new_solution.transport_segments = self.transport_segments.copy()
        new_solution.violation_penalty = self.violation_penalty
        new_solution.departure_extended_for_stacking = self.departure_extended_for_stacking.copy()
        return new_solution

    @property
    def objective_value(self):
        """计算目标函数值：总运输距离 + 强力约束违反惩罚 (FEASIBILITY FIRST)"""
        obj = 0.0
        # 1. 基础运输距离
        if hasattr(self, 'transport_distance') and self.transport_distance:
            obj += sum(self.transport_distance.values())
        
        # 惩罚系数定义
        p_unassigned = 1000000.0   # 未分配首箱位
        p_missing_sec = 500000.0   # 应分配而未分配第二箱位
        p_balance = 100000.0       # 堆场极差 > 1 惩罚
        p_ratio = 200000.0         # 比例约束违反惩罚
        p_stacking = 300000.0      # 垂直堆叠/互斥违反惩罚（2026-05-24 翻倍强化）

        if not hasattr(self, 'container_type_map') or not self.container_type_map:
            return obj
            
        # 2. 分配完整性与比例统计
        n1_rail, n1_port = 0, 0
        port_export_count = 0
        n2_coast_count = 0
        
        for container in self.container_type_map:
            ctype = self.get_container_type(container)
            
            # 初始箱位缺失
            if container not in self.first_position:
                obj += p_unassigned
                continue
                
            first_pos = self.first_position[container]
            is_port = isinstance(first_pos, (tuple, list)) and len(first_pos) >= 1 and first_pos[0] <= 4
            
            # N1 比例统计
            if ctype == 'N1':
                if is_port: n1_port += 1
                else: n1_rail += 1
            
            # N2/M2 比例统计
            if is_port and ctype in ('N2', 'M2'):
                port_export_count += 1
                # 检查是否为沿海位置 (j=1,2)
                if isinstance(first_pos, (tuple, list)) and len(first_pos) >= 2 and first_pos[1] in (1, 2):
                    n2_coast_count += 1
            
            # 第二箱位缺失检查
            needs_second = False
            if ctype == 'N1' and is_port:
                needs_second = True
            elif ctype == 'N2' and not is_port:
                needs_second = True
                
            if needs_second and container not in self.second_position:
                obj += p_missing_sec

        # 2.5 第二箱位奖励：激励 ALNS 探索第二箱位
        # 根据Gurobi分析，不同类型的第二箱位收益不同：
        # - N2 rail→port: 收益最高（通常缩短距离+释放rail位置）
        # - M1 port→rail: 高价值（释放港口位置）
        # - M2 rail→port: 中等价值
        # - N1 port→rail: 收益较低（Gurobi也只有3/22）
        p_second_bonus_m1 = -80000.0   # M1 port→rail
        p_second_bonus_m2 = -80000.0   # M2 rail→port
        p_second_bonus_n1 = -50000.0   # N1 port→rail（较低，因为Gurobi也只有3个）
        p_second_bonus_n2 = -120000.0  # N2 rail→port（最高，Gurobi有11个）
        
        for container in self.container_type_map:
            if container in self.second_position:
                ctype = self.get_container_type(container)
                if ctype == 'M1':
                    obj += p_second_bonus_m1
                elif ctype == 'M2':
                    obj += p_second_bonus_m2
                elif ctype == 'N1':
                    obj += p_second_bonus_n1
                elif ctype == 'N2':
                    obj += p_second_bonus_n2

        # 3. 比例约束惩罚
        # N1 比例
        if n1_port > 0 and (n1_rail / n1_port) < 1.0:
            obj += p_ratio
        
        # N2 沿海比例
        if port_export_count > 0 and (n2_coast_count / port_export_count) < 0.5:
            obj += p_ratio

        # 4. 堆场平衡惩罚
        wl = {}
        for container, pos in self.first_position.items():
            if self.get_container_type(container) in ['N1', 'N2']:
                yk = self._yard_key_internal(pos)
                wl[yk] = wl.get(yk, 0) + 1
        for pos in self.second_position.values():
            yk = self._yard_key_internal(pos)
            wl[yk] = wl.get(yk, 0) + 1
            
        if wl:
            agg = {f"P-{i}": 0 for i in range(1, 5)}
            agg["R-all-1"] = 0 
            agg["R-all-2"] = 0 
            for k, v in wl.items():
                if k.startswith('P-'):
                    agg[k] += v
                elif k in ['R-1', 'R-2']:
                    agg["R-all-1"] += v
                elif k in ['R-3', 'R-4']:
                    agg["R-all-2"] += v
            
            vals = list(agg.values())
            diff = max(vals) - min(vals)
            if diff > 1:
                obj += (diff - 1) * p_balance
        
        # 5. 垂直堆叠与互斥惩罚 (Rule 23, 24)
        # 收集所有箱位使用情况
        stacks = {}
        for c, p in self.first_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 't': p[2], 'arr': self.arrival_time.get(c, 0), 'dep': self.departure_time.get(c, 0)
            })
        for c, p in self.second_position.items():
            key = (p[0], p[1])
            stacks.setdefault(key, []).append({
                'c': c, 't': p[2], 'arr': self.second_arrival_time.get(c, 0), 'dep': self.second_departure_time.get(c, 0)
            })
            
        for key, items in stacks.items():
            if len(items) <= 1: continue
            items.sort(key=lambda x: x['t'])
            for i in range(len(items)-1):
                low, up = items[i], items[i+1]
                # Stacking rule 24 and Simultaneous rule 23
                if up['arr'] < low['arr'] + 0.9 or up['dep'] > low['dep'] or abs(up['dep'] - low['dep']) < 1e-3:
                    obj += p_stacking
                # 同时到达 (Rule 23)
                if abs(up['arr'] - low['arr']) < 1e-3 and up['arr'] > 0.5:
                    obj += p_stacking

        # 6. 显式累计的附加惩罚
        obj += getattr(self, 'violation_penalty', 0.0)
        return obj



    def _yard_key_internal(self, pos) -> str:
        """内部简单的箱区转换逻辑"""
        if not isinstance(pos, (tuple, list)) or len(pos) < 1:
            return "Unknown"
        yid = pos[0]
        if yid <= 4: return f"P-{yid}"
        return f"R-{yid-4}"


    def get_container_type(self, container_id: Tuple[str, int]) -> str:
        """获取集装箱类型"""
        if container_id in self.container_type_map:
            container_info = self.container_type_map[container_id]
            if isinstance(container_info, dict):
                return container_info.get('type', container_id[0])
            else:
                return container_info
        return container_id[0]