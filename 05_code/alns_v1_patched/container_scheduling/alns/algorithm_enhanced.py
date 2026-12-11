"""
增强版ALNS主算法
集成：
1. 违反感知Destroy算子 (Violation-Aware Destroy)
2. 自适应算子选择 (Adaptive Operator Selection)
3. 动态约束违反跟踪
4. 多阶段搜索策略
5. Gurobi联合分配算子

此文件已模块化，方法已提取到 enhanced/ 下的MixIn文件：
- enhanced/stacking_fixes_mixin.py → StackingFixesMixin
- enhanced/balance_fixes_mixin.py → BalanceFixesMixin
- enhanced/position_fixes_mixin.py → PositionFixesMixin
- enhanced/second_position_mixin.py → SecondPositionEnhancedMixin
- enhanced/time_fixes_mixin.py → TimeFixesMixin
- enhanced/destroy_ops_mixin.py → DestroyOpsEnhancedMixin
- enhanced/repair_ops_mixin.py → RepairOpsEnhancedMixin
- enhanced/movement_mixin.py → MovementMixin

此文件仅保留：
- 类定义和__init__()
- run_enhanced_alns() 主循环
- _get_current_violations() 辅助方法
"""
import random
import math
import time
from typing import Dict, List, Tuple, Optional, Any

from .algorithm import ContainerSchedulingALNS
from .enhanced import (
    StackingFixesMixin,
    BalanceFixesMixin,
    PositionFixesMixin,
    SecondPositionEnhancedMixin,
    TimeFixesMixin,
    DestroyOpsEnhancedMixin,
    RepairOpsEnhancedMixin,
    MovementMixin,
    GurobiStyleMixin,
    # 2026-05-23 新增: 约束感知N分配架构重构
    TimeWindowGraphMixin,
    ConstraintAwareNAllocMixin,
    StackingSafeAllocMixin,
    # 2026-05-23 EQ: 冲突解决系统
    ConflictResolutionMixin,
    # 2026-05-23 P4: 约束感知ALNS算子
    ConstraintAwareOperatorsMixin,
    # 2026-05-23 CSP: 全局约束满足分配器
    CSCAllocatorMixin,
)
from .operators.violation_aware_destroy import ViolationAwareDestroyMixin
from .operators.gurobi_inspired_repair import GurobiInspiredRepairMixin
from .operators.adaptive_selector import AdaptiveOperatorSelector
from constraints import ConstraintChecker
from .solution import Solution


class EnhancedALNS(ContainerSchedulingALNS, 
                    ViolationAwareDestroyMixin,
                    GurobiInspiredRepairMixin,
                    StackingFixesMixin,
                    BalanceFixesMixin,
                    PositionFixesMixin,
                    SecondPositionEnhancedMixin,
                    TimeFixesMixin,
                    DestroyOpsEnhancedMixin,
                    RepairOpsEnhancedMixin,
                    MovementMixin,
                    GurobiStyleMixin,
                    # 2026-05-23 新增: 约束感知N分配架构重构
                    TimeWindowGraphMixin,
                    ConstraintAwareNAllocMixin,
                    StackingSafeAllocMixin,
                    # 2026-05-23 EQ: 冲突解决系统
                    ConflictResolutionMixin,
                    # 2026-05-23 P4: 约束感知ALNS算子
                    ConstraintAwareOperatorsMixin,
                    # 2026-05-23 CSP: 全局约束满足分配器
                    CSCAllocatorMixin):
    """
    增强版ALNS算法
    
    核心增强：
    1. 自适应算子选择替代随机选择
    2. 违反感知Destroy替代盲目移除
    3. 约束违反跟踪指导搜索方向
    4. 多阶段搜索：探索→利用→精修
    5. Gurobi联合分配算子
    6. 增强MixIn（从algorithm.py和algorithm_enhanced.py提取）
    """
    
    def __init__(self, data: Dict[str, Any], C: int = 0,
                 max_runtime_sec: Optional[float] = None,
                 yard_balance_penalty_weight: float = 1.0,
                 enable_adaptive: bool = True,
                 enable_violation_aware: bool = True,
                 yard_balance_tolerance: int = 2):
        super().__init__(data, C, max_runtime_sec, yard_balance_penalty_weight, yard_balance_tolerance)
        
        self.enable_adaptive = enable_adaptive
        self.enable_violation_aware = enable_violation_aware
        
        # 扩展算子列表
        self.destroy_operators = [
            'random_remove', 'worst_remove', 'related_remove',
            'm1_second_aware', 'ratio_swap', 'coordinated_restart_destroy',
            'violation_aware',
            'gurobi_joint_destroy',
            'ratio_balancing_destroy',
            'topa', 'sfa', 'mdd',
            'n1_rail_quota',
            'joint_second_reservation',
            # P4: 约束感知Destroy算子 (修正调度名)
            'n_stacking_aware',    # → _n_stacking_aware_destroy()
            'n_conflict_aware',    # → _n_conflict_aware_destroy()
            'n_coverage_aware',    # → _n_lower_coverage_destroy()
        ]
        
        self.repair_operators = [
            'greedy_insert', 'regret_insert', 'm1_second_aware',
            'ratio_swap', 'early_departure_batch', 'n2_port_ratio',
            'coordinated_restart_repair',
            'gurobi_joint_repair',
            'ratio_balancing_repair',
            'ucfr', 'ipgr',
            'n1_rail_quota',
            'joint_second_reservation',
            # P4: 约束感知Repair算子 (修正调度名)
            'n_constraint_aware',  # → _n_constraint_aware_repair()
        ]
        
        # 初始化自适应选择器
        if self.enable_adaptive:
            self.selector = AdaptiveOperatorSelector(
                destroy_operators=self.destroy_operators,
                repair_operators=self.repair_operators,
                initial_score=10.0,
                score_min=1.0,
                score_max=100.0,
                decay_factor=0.98,  # 减慢衰减，让算子有更多时间收集分数
                reward_improvement=15.0,
                reward_violation_reduce=25.0,
                reward_new_best=50.0,
                penalty_no_improvement=2.0,
                exploration_boost=2.0,  # 增加探索强度
                recency_window=20
            )
            # 给新算子更高的初始分数，增加被选中概率
            for op_name in ['violation_aware', 'ratio_balancing_destroy']:
                if op_name in self.selector.destroy_stats:
                    self.selector.destroy_stats[op_name].score = 25.0
            for op_name in ['gurobi_joint_repair', 'ratio_balancing_repair']:
                if op_name in self.selector.repair_stats:
                    self.selector.repair_stats[op_name].score = 25.0
            # REPRO operators: n1_rail_quota + joint_second_reservation
            for op_name in ['n1_rail_quota', 'joint_second_reservation']:
                if op_name in self.selector.destroy_stats:
                    self.selector.destroy_stats[op_name].score = 35.0
                if op_name in self.selector.repair_stats:
                    self.selector.repair_stats[op_name].score = 35.0
            
            # P4: 约束感知ALNS算子 - 初始分数提升
            for op_name in ['n_stacking_aware', 'n_conflict_aware', 'n_coverage_aware']:
                if op_name in self.selector.destroy_stats:
                    self.selector.destroy_stats[op_name].score = 30.0
            for op_name in ['n_constraint_aware']:
                if op_name in self.selector.repair_stats:
                    self.selector.repair_stats[op_name].score = 30.0
        
        # 搜索阶段配置 - 增加探索比例，使新算子有更多机会被选择
        self.phase_configs = {
            'exploration': {'destroy_weight': 0.6, 'repair_weight': 0.4},
            'exploitation': {'destroy_weight': 0.4, 'repair_weight': 0.6},
            'refinement': {'destroy_weight': 0.3, 'repair_weight': 0.7},
        }
        self.current_phase = 'exploration'
        self.phase_iterations = 0
        self.phase_switch_interval = 50  # 每50次迭代切换阶段
        
        # 违反跟踪
        self.violation_history = []
        self.best_violations = None
        
        print(f"[EnhancedALNS] 初始化完成，自适应={'开启' if enable_adaptive else '关闭'}")
        if self.enable_adaptive:
            print(f"  Destroy算子: {len(self.destroy_operators)}个")
            print(f"  Repair算子: {len(self.repair_operators)}个")
    
    def _get_current_violations(self, solution: Solution) -> Dict[str, int]:
        """获取当前解决方案的违反统计"""
        checker = ConstraintChecker(self.data)
        result = checker.check_all(solution)
        
        violations = {
            'total': result['total_violations'],
            'position': result['detail'].get(' Rule_21_position_conflict', 0),
            'stacking': result['detail'].get(' Rule_24_vertical_stacking', 0),
            'time_calculation': result['detail'].get('time_calculation', 0),
            'ratio': result['detail'].get('n1_ratio', 0),
            'balance': result['detail'].get('yard_balance', 0),
        }
        return violations
    
    def run_enhanced_alns(self, max_iterations: int = 500, 
                           time_limit_sec: Optional[float] = None) -> Solution:
        """
        增强版ALNS主循环
        
        改进：
        1. 自适应算子选择
        2. 违反感知Destroy
        3. 多阶段搜索
        4. 违反跟踪和自适应调整
        """
        print(f"\n{'='*80}")
        print(f"开始增强版ALNS优化 (max_iter={max_iterations})")
        print(f"{'='*80}")
        
        start_time = time.time()
        self._run_start_time = start_time
        
        # 初始解
        current = self.greedy_construct()
        if current is None:
            print("[EnhancedALNS] 无法构造初始解")
            return None
        
        current = self._enhanced_post_construct(current)
        current_cost = self.evaluate_solution(current)
        current_violations = self._get_current_violations(current)
        
        best = current
        best_cost = current_cost
        best_violations = current_violations.copy()
        
        print(f"\n[Initial] 距离={current_cost:.2f}, 违反={current_violations['total']}")
        print(f"  位置冲突={current_violations['position']}, 堆叠={current_violations['stacking']}")
        print(f"  时间计算={current_violations['time_calculation']}, 比例={current_violations['ratio']}, 均衡={current_violations['balance']}")
        
        no_improve_count = 0
        temp = current_cost * 0.1  # 初始温度
        
        for iteration in range(max_iterations):
            # 检查时间限制
            if time_limit_sec and (time.time() - start_time) > time_limit_sec:
                print(f"\n[EnhancedALNS] 达到时间限制 ({time_limit_sec}s)")
                break
            
            # 检查全局时间限制
            if self.max_runtime_sec and (time.time() - self._run_start_time) > self.max_runtime_sec:
                print(f"\n[EnhancedALNS] 达到全局时间限制 ({self.max_runtime_sec}s)")
                break
            
            # 阶段切换
            self.phase_iterations += 1
            if self.phase_iterations >= self.phase_switch_interval:
                self._switch_phase()
                self.phase_iterations = 0
            
            # 选择算子
            if self.enable_adaptive and hasattr(self, 'selector'):
                destroy_op = self.selector.select_destroy()
                repair_op = self.selector.select_repair()
            else:
                destroy_op = random.choice(self.destroy_operators)
                repair_op = random.choice(self.repair_operators)
            
            # Apply destroy
            candidate = self._apply_destroy_operator(current, destroy_op, 0.3)
            if candidate is None:
                continue
            
            # Apply repair
            candidate = self._apply_repair_operator(candidate, repair_op)
            if candidate is None:
                continue
            
            # 增强后处理
            candidate = self._enhanced_post_repair(candidate)
            
            # 评估
            candidate_cost = self.evaluate_solution(candidate)
            candidate_violations = self._get_current_violations(candidate)
            
            # 接受准则 (Simulated Annealing) - 【v37】改进
            # 强化堆叠约束：stacking_violations 减少优先，增加即拒绝（除非SA温度很高）
            delta = candidate_cost - current_cost
            stacking_delta = candidate_violations['stacking'] - current_violations['stacking']
            accept = False

            # 【v37】堆叠违反减少 → 强制接受（即使成本增加）
            if stacking_delta < 0:
                accept = True
            # 铁律：堆叠违反增加 → 拒绝（除非温度>100的极早期阶段）
            elif stacking_delta > 0 and temp < 100:
                accept = False
            elif delta < 0:
                accept = True
            else:
                if temp > 0:
                    prob = math.exp(-delta / temp)
                    accept = random.random() < prob
            
            if accept:
                current = candidate
                current_cost = candidate_cost
                current_violations = candidate_violations
                no_improve_count = 0
            else:
                no_improve_count += 1
            
            # 更新最优解
            if current_cost < best_cost:
                best = current
                best_cost = current_cost
                best_violations = current_violations.copy()
                no_improve_count = 0
                
                # 更新自适应选择器
                if self.enable_adaptive and hasattr(self, 'selector'):
                    self.selector.update_score(destroy_op, repair_op, 'new_best')
                
                print(f"  [Iter {iteration+1}] 新最优! 距离={best_cost:.2f}, 违反={best_violations['total']}")
            
            # 更新温度
            temp *= 0.995
            
            # 定期输出进度
            if (iteration + 1) % 50 == 0:
                elapsed = time.time() - start_time
                print(f"  [Iter {iteration+1}/{max_iterations}] 距离={current_cost:.2f}, "
                      f"违反={current_violations['total']}, 温度={temp:.2f}, 用时={elapsed:.1f}s")
            
            # 更新自适应选择器
            if self.enable_adaptive and hasattr(self, 'selector'):
                self.selector.update_score(destroy_op, repair_op, 
                                          'improvement' if accept else 'no_improvement')
        
        # 最终修复
        print(f"\n{'='*80}")
        print(f"增强版ALNS完成")
        print(f"  最优距离: {best_cost:.2f}")
        print(f"  违反数: {best_violations['total']}")
        print(f"  位置冲突: {best_violations['position']}")
        print(f"  堆叠违反: {best_violations['stacking']}")
        print(f"  时间计算: {best_violations['time_calculation']}")
        print(f"  比例: {best_violations['ratio']}")
        print(f"  均衡: {best_violations['balance']}")
        print(f"{'='*80}\n")
        
        return best
    
    def _switch_phase(self):
        """切换搜索阶段"""
        phases = list(self.phase_configs.keys())
        current_idx = phases.index(self.current_phase)
        self.current_phase = phases[(current_idx + 1) % len(phases)]
        print(f"  [Phase] 切换到 {self.current_phase} 阶段")
    
    def _enhanced_post_construct(self, solution: Solution) -> Solution:
        """增强版构造后处理"""
        # 调用父类方法
        solution = super()._post_construct(solution)
        
        # 增强修复
        if hasattr(self, '_fix_position_and_stacking_hard'):
            solution = self._fix_position_and_stacking_hard(solution)
        
        return solution
    
    def _enhanced_post_repair(self, solution: Solution) -> Solution:
        """增强版修复后处理"""
        # 调用父类方法
        solution = super()._post_repair(solution)
        
        # 增强修复
        if hasattr(self, '_fix_position_and_stacking_hard'):
            solution = self._fix_position_and_stacking_hard(solution)
        
        return solution
