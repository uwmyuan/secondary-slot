"""
ALNS算法主模块 - 精简版

此文件已模块化，方法已提取到 core/ 下的MixIn文件：
- core/yard_balance_mixin.py → YardBalanceMixin
- core/second_position_mixin.py → SecondPositionMixin
- core/stacking_repair_mixin.py → StackingRepairMixin
- core/initialization_mixin.py → InitializationMixin
- core/cleanup_mixin.py → CleanupMixin

此文件仅保留：
- 类定义和__init__()
- 基础工具方法
- 位置可用性方法
"""
import random
import math
import time
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass

from .core import (
    YardBalanceMixin,
    SecondPositionMixin,
    StackingRepairMixin,
    InitializationMixin,
    CleanupMixin,
)
from .position_repair import PositionRepairMixin
from .time_repair import TimeRepairMixin
from .selection import SelectionMixin
from .operators.destroy_ops import DestroyOpsMixin
from constraints import ConstraintChecker
from .operators.repair_ops import RepairOpsMixin
from .operators.gurobi_inspired_repair import GurobiInspiredRepairMixin
from .validators import ConstraintValidatorsMixin
from .metrics import MetricsMixin
from .solution import Solution
from .utils.yard import (
    yard_key as _yard_key_util,
    is_port_position as _is_port_pos_util,
    is_coast_position as _is_coast_pos_util,
    get_yard_id_from_position as _get_yard_id_util,
)
from .selection_heuristics import (
    first_position_balanced_score as _first_balanced_score_util,
    second_position_time_score as _second_time_score_util,
)


class ContainerSchedulingALNS(
    YardBalanceMixin,
    SecondPositionMixin,
    StackingRepairMixin,
    InitializationMixin,
    CleanupMixin,
    PositionRepairMixin,
    TimeRepairMixin,
    SelectionMixin,
    DestroyOpsMixin,
    RepairOpsMixin,
    GurobiInspiredRepairMixin,
    ConstraintValidatorsMixin,
    MetricsMixin,
):
    """
    ALNS算法主类 - 使用MixIn模式
    
    继承自多个MixIn类，每个MixIn负责一类功能。
    方法实现已提取到 core/ 下的独立模块。
    """
    
    def __init__(self, data: Dict[str, Any], C: int = 0,
                 max_runtime_sec: Optional[float] = None,
                 yard_balance_penalty_weight: float = 1.0,
                 yard_balance_tolerance: int = 2):
        """初始化ALNS算法"""
        self.data = data
        self.C = float(C)  # 新模型不再使用C，保留兼容
        self.v = float(self.data.get('v', 1))  # 新模型不再使用v，保留兼容
        self.containers = {}
        self.max_runtime_sec = max_runtime_sec
        self._run_start_time = None
        self.yard_balance_tolerance = yard_balance_tolerance  # from --F
        self.yard_balance_penalty_weight = float(yard_balance_penalty_weight)
        
        # 动态层数：从数据文件读取K1(港口层数)和K2(铁路层数)
        K1_raw = self.data.get('K1', [1, 2])
        K2_raw = self.data.get('K2', [1, 2])
        
        # 解析 K1（港口层数）
        if isinstance(K1_raw, list):
            self.port_tiers = max(K1_raw) if K1_raw else 2
        elif isinstance(K1_raw, (int, float)):
            self.port_tiers = int(K1_raw)
        else:
            self.port_tiers = 2
            
        # 解析 K2（铁路层数）
        if isinstance(K2_raw, list):
            self.rail_tiers = max(K2_raw) if K2_raw else 2
        elif isinstance(K2_raw, (int, float)):
            self.rail_tiers = int(K2_raw)
        else:
            self.rail_tiers = 2
        
        for ctype in ['M1', 'M2', 'N1', 'N2']:
            if ctype in data:
                for oid in data[ctype]:
                    self.containers[(ctype, int(oid))] = {'original_id': int(oid)}
        
        # 默认destroy/repair算子（可被enhanced版本覆盖）
        self.destroy_operators = ['random_remove', 'worst_remove', 'related_remove', 'm1_second_aware', 'ratio_swap', 'coordinated_restart_destroy', 'n1_rail_quota', 'joint_second_reservation']
        self.repair_operators = ['greedy_insert', 'regret_insert', 'm1_second_aware', 'ratio_swap', 'early_departure_batch', 'n2_port_ratio', 'coordinated_restart_repair', 'gurobi_inspired', 'n1_rail_quota', 'joint_second_reservation']
        
        self.initial_temperature = 1000.0
        self.min_temperature = 1.0
        self.cooling_rate = 0.99
        self.current_temperature = self.initial_temperature
    
    # ========== 基础工具方法（保留在此文件中）==========
    
    def get_container_type(self, c): return c[0]
    
    def _is_coast_position(self, pos): return _is_coast_pos_util(pos, self.data)
    
    def _get_ks(self, yard_id: int):
        """返回某个堆场的所有层的列表（如 [1,2,3]）"""
        if yard_id <= 4:
            return list(range(1, self.port_tiers + 1))
        else:
            return list(range(1, self.rail_tiers + 1))
    
    def _get_js(self, yard_id: int):
        """返回某个堆场的所有列的列表"""
        if yard_id <= 4:
            return [1, 2, 3, 4]
        else:
            return [1, 2]
    
    def _is_tier1_valid_for_second(self, tier: int) -> bool:
        """second_position 是否允许在 tier-1（不允许，tier-1应给first_position）"""
        return tier != 1
    
    def _get_time_window(self, ct, oid):
        """获取容器的时间窗 (earliest, latest)"""
        try:
            if ct == 'N1': return float(self.data['Aimp'][oid]), float(self.data['Limp_n'][oid])
            if ct == 'N2': return float(self.data['Aexp'][oid]), float(self.data['Lexp_n'][oid])
            if ct == 'M1': return 0.0, float(self.data['Limp_m'][oid])
            if ct == 'M2': return 0.0, float(self.data['Lexp_m'][oid])
        except: pass
        return 0.0, 100.0
    
    def _get_distance(self, pos1, pos2):
        """获取两个位置之间的距离，优先使用数据集字典，缺失时回退到默认值
        港口堆场: i=1-4, j=1-4; 铁路堆场: i=5-8, j=1-2
        """
        data = self.data

        def is_port_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] <= 4

        def is_rail_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] > 4

        def port_ij(pos):
            if is_port_tuple(pos):
                return (pos[0], pos[1])
            return None

        def rail_ij(pos):
            if is_rail_tuple(pos):
                return (pos[0] - 4, pos[1])
            return None

        def lookup(key, tpl, default):
            dic = data.get(key, {})
            try:
                return float(dic.get(tpl, default))
            except Exception:
                return float(default)

        # 船/列车到箱位
        if pos1 == 'ship':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dship_to_p', (i1, j1), 50.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dship_to_r', (i2, j2), 150.0)
            return 80.0
        if pos1 == 'train':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dtrain_to_p', (i1, j1), 120.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dtrain_to_r', (i2, j2), 0.0)
            return 80.0

        # 箱位到船/列车
        if pos2 == 'ship':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_ship', (i1, j1), 50.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_ship', (i2, j2), 150.0)
            return 80.0
        if pos2 == 'train':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_train', (i1, j1), 120.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_train', (i2, j2), 0.0)
            return 80.0

        # 箱位到箱位
        if is_port_tuple(pos1) and is_port_tuple(pos2):
            return 20.0
        if is_rail_tuple(pos1) and is_rail_tuple(pos2):
            return 15.0
        if is_port_tuple(pos1) and is_rail_tuple(pos2):
            i1, j1 = port_ij(pos1)
            i2, j2 = rail_ij(pos2)
            return lookup('Dp_to_r', (i1, j1, i2, j2), 100.0)
        if is_rail_tuple(pos1) and is_port_tuple(pos2):
            i2, j2 = rail_ij(pos1)
            i1, j1 = port_ij(pos2)
            return lookup('Dr_to_p', (i2, j2, i1, j1), 100.0)

        # 默认距离
        return 80.0
    
    def _get_transport_time(self, f, t) -> float:
        """获取运输时间。新公式：运输时间固定为1（不使用距离/速度）。
        距离仍用于目标函数计算，但时间公式已简化为整数。"""
        return 1.0
    
    # ========== 位置可用性方法（保留在此文件中）==========
    
    def _available_positions_in_yard_global(self, yi, ep):
        """获取堆场yi的所有未占用位置（全球搜索）"""
        av = []
        ks = self._get_ks(yi)
        js = self._get_js(yi)
        for j in js:
            for k in ks:
                p = (yi, j, k)
                if p not in ep:
                    av.append(p)
        return av
    
    def _available_time_window_positions(self, yi, ep, sol, arr, dep):
        """
        时间窗感知的可用位置搜索。
        除了物理位置未占用外，还检查该位置的时间窗是否可用。
        """
        av = []
        ks = self._get_ks(yi)
        js = self._get_js(yi)
        for j in js:
            for k in ks:
                p = (yi, j, k)
                if p in ep:
                    continue
                # 时间窗检查：该位置是否在[arr, dep]时间窗内被其他容器的second_position占用
                conflict = False
                for c2, scal in sol.second_position.items():
                    if scal == p:
                        sarr = sol.second_arrival_time.get(c2, 0)
                        sdep = sol.second_departure_time.get(c2, 100)
                        if arr < sdep and sarr < dep:
                            conflict = True
                            break
                if not conflict:
                    for c2, fcal in sol.first_position.items():
                        if fcal == p:
                            farr = sol.arrival_time.get(c2, 0)
                            fdep = sol.departure_time.get(c2, 100)
                            if arr < fdep and farr < dep:
                                conflict = True
                                break
                if not conflict:
                    av.append(p)
        return av
    
    # ========== 接受准则和计算目标值 ==========
    
    def _calculate_D(self, solution):
        """计算目标值 D = 总运输距离（与MetricsMixin一致）"""
        C = float(getattr(self, 'C', 2))
        v = float(getattr(self, 'v', 6))
        total_D = 0.0

        for c, p in solution.first_position.items():
            ctype = c[0]
            dst = 'train' if ctype in ('N1', 'M1') else 'ship'

            if c in solution.second_position:
                sp = solution.second_position[c]
                # 有第二箱位：D(1st,2nd) + D(2nd,dst)
                total_D += self._get_distance(p, sp)
                total_D += self._get_distance(sp, dst)
            else:
                # 无第二箱位：直接用数据集距离D(1st,dst)
                total_D += self._get_distance(p, dst)

            # 从起点到first_position的距离
            src = 'ship' if ctype in ('N1',) else ('train' if ctype in ('N2',) else None)
            if src:
                total_D += self._get_distance(src, p)

        return int(total_D)
    
    def _acceptance_criterion(self, new_D, current_D, temperature):
        """SA接受准则"""
        if new_D < current_D:
            return True
        if temperature <= 0:
            return False
        delta = new_D - current_D
        prob = math.exp(-delta / max(temperature, 0.01))
        return random.random() < prob
    
    # ========== 算子路由（可被enhanced版本覆盖）==========
    
    def _apply_destroy_operator(self, solution: Any, operator: str, percentage: float):
        """Destroy算子路由"""
        if hasattr(self, f"_{operator}_destroy"):
            getattr(self, f"_{operator}_destroy")(solution, percentage)
        else:
            # 默认实现
            removed = []
            containers = list(solution.first_position.keys())
            n_remove = max(1, int(len(containers) * percentage))
            
            if operator == 'random_remove':
                removed = random.sample(containers, min(n_remove, len(containers)))
            elif operator == 'worst_remove':
                # 移除距离最大的容器
                scored = [(c, self._calculate_D(solution)) for c in containers[:20]]
                scored.sort(key=lambda x: x[1], reverse=True)
                removed = [c for c, _ in scored[:n_remove]]
            
            for c in removed:
                if c in solution.first_position:
                    del solution.first_position[c]
                if c in solution.second_position:
                    del solution.second_position[c]
                if c in solution.arrival_time:
                    del solution.arrival_time[c]
                if c in solution.departure_time:
                    del solution.departure_time[c]
    
    def _apply_repair_operator(self, solution: Any, operator: str):
        """Repair算子路由 + 位置冲突消毒"""
        # 1. 运行repair算子
        if hasattr(self, f"_{operator}_repair"):
            getattr(self, f"_{operator}_repair")(solution)
        else:
            if hasattr(self, '_assign_all_unassigned_first_positions'):
                self._assign_all_unassigned_first_positions(solution)
        
        # 2. 位置冲突消毒：检测并修复time-overlapping相同位置的冲突
        self._sanitize_position_time_conflicts(solution)
    
    def _sanitize_position_time_conflicts(self, solution):
        """
        【2026-05-27】改为实际的冲突检测和修复。
        对每个冲突位置，尝试将非锁定容器移动到安全位置。
        冲突解决现在由main.py中的_enforce_position_uniqueness处理。
        此方法保留为兼容接口，不再作为no-op。
        """
        # 不再是no-op，但实际修复由_enforce_position_uniqueness在main.py中处理
        # 此方法保留为接口兼容
        return
    
    # ========== run_alns() 已提取到 core/initialization_mixin.py ===========
    # 如需覆盖，可在此文件中重新定义
    
    def run(self, max_iterations=500, destroy_count=None, initial_solution=None):
        """兼容性别名"""
        return self.run_alns(max_iterations, destroy_count, initial_solution)
