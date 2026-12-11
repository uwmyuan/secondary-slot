"""
Destroy算子增强MixIn

包含方法：
- _ratio_balancing_destroy() - 比例平衡Destroy (实现版)
- _gurobi_joint_destroy() - Gurobi联合Destroy

注: stack_group_destroy, second_position_benefit_destroy 已删除 (Ghost算子)
"""
import random
from typing import Any, Dict, List, Tuple, Optional
from solution import Solution


class DestroyOpsEnhancedMixin:
    """Destroy算子增强MixIn"""
    
    def _apply_destroy_operator(self, solution: Solution, operator: str, percentage: float):
        """扩展destroy操作，集成违反感知算子和Gurobi联合算子"""
        if hasattr(self, f"_{operator}_destroy"):
            # 动态调度到对应方法
            method = getattr(self, f"_{operator}_destroy")
            result = method(solution, percentage)
            # 如果返回generator (P4算子)，遍历它来移除容器
            if hasattr(result, '__iter__') and not isinstance(result, (str, bytes, dict)):
                for c in result:
                    if c in solution.first_position:
                        del solution.first_position[c]
                    solution.arrival_time.pop(c, None)
                    solution.departure_time.pop(c, None)
                    solution.second_position.pop(c, None)
                    solution.second_arrival_time.pop(c, None)
                    solution.second_departure_time.pop(c, None)
        else:
            # 调用父类方法
            super()._apply_destroy_operator(solution, operator, percentage)

    def _ratio_balancing_destroy(self, solution: Solution, percentage: float):
        """
        比例平衡Destroy算子 - 移除违反比例的N型容器
        核心：若N1 rail/port < 1.0，移除port N1；若N2 J1coast/port < 0.5，移除non-coast N2
        """
        total = len(solution.first_position)
        if total == 0:
            return
        n1_port, n1_rail = [], []
        n2_coast, n2_notcoast, n2_rail_c = [], [], []
        for c, p in solution.first_position.items():
            if not isinstance(p, tuple):
                continue
            if c[0] == 'N1':
                (n1_port if p[0] <= 4 else n1_rail).append(c)
            elif c[0] == 'N2':
                if p[0] <= 4:
                    (n2_coast if p[1] in [1, 2] else n2_notcoast).append(c)
                else:
                    n2_rail_c.append(c)
        to_remove = []
        n1p, n1r = len(n1_port), len(n1_rail)
        if n1p > 0 and n1r / n1p < 1.0:
            deficit = n1p - n1r
            sorted_n1 = sorted(n1_port, key=lambda c: solution.departure_time.get(c, 100))
            to_remove.extend(sorted_n1[:deficit])
        n2p = len(n2_coast) + len(n2_notcoast)
        if n2p > 0 and len(n2_coast) / n2p < 0.5:
            deficit = int(n2p * 0.5) - len(n2_coast)
            sorted_n2 = sorted(n2_notcoast, key=lambda c: solution.departure_time.get(c, 100))
            to_remove.extend(sorted_n2[:deficit])
        if not to_remove:
            max_rm = max(1, int(total * percentage))
            cands = n1_port + n2_notcoast
            if cands:
                to_remove = random.sample(cands, min(len(cands), max_rm))
        for c in to_remove:
            for attr in ['first_position', 'second_position', 'arrival_time', 'departure_time', 'second_arrival_time', 'second_departure_time']:
                if hasattr(solution, attr) and c in getattr(solution, attr):
                    del getattr(solution, attr)[c]

    def _gurobi_joint_destroy(self, solution: Solution, percentage: float):
        """
        Gurobi联合destroy算子：
        移除N1/N2的所有位置，保留M型的locked位置。
        为下一步的联合repair做准备。
        """
        to_remove = []
        for c in list(solution.first_position.keys()):
            if c[0] in ('N1', 'N2'):
                to_remove.append(c)
        
        for c in to_remove:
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
        
        # 只清30%的M1/M2 second_position，而不是100%
        to_remove_second = []
        for c in list(solution.second_position.keys()):
            if c[0] in ('M1', 'M2'):
                to_remove_second.append(c)
        if to_remove_second:
            remove_count = max(1, int(len(to_remove_second) * 0.3))
            to_remove_second = random.sample(to_remove_second, min(remove_count, len(to_remove_second)))
        for c in to_remove_second:
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]
