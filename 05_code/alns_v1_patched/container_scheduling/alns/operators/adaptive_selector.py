"""
自适应算子选择模块 (Adaptive Operator Selection)
基于增强Roulette Wheel + 动态分数衰减的自适应机制
"""
import random
import math
from typing import Dict, List, Tuple, Callable, Any
from dataclasses import dataclass, field


@dataclass
class OperatorStats:
    """单个算子的统计信息"""
    name: str
    score: float = 10.0  # 初始分数
    usage_count: int = 0
    success_count: int = 0  # 改善解的次数
    violation_reduction_count: int = 0  # 减少约束违反的次数
    consecutive_failures: int = 0  # 连续失败次数
    last_used_iteration: int = -1
    
    # 各类违反的修复成功率
    violation_repair_success: Dict[str, int] = field(default_factory=lambda: {
        'position_state': 0, 'time_calculation': 0, 
        'stacking': 0, 'simultaneous': 0,
        'ratio': 0, 'balance': 0
    })
    violation_repair_total: Dict[str, int] = field(default_factory=lambda: {
        'position_state': 0, 'time_calculation': 0,
        'stacking': 0, 'simultaneous': 0,
        'ratio': 0, 'balance': 0
    })


class AdaptiveOperatorSelector:
    """
    自适应算子选择器
    
    核心特性：
    1. 多维度评分：目标改善 + 约束违反减少 + 修复成功率
    2. 动态衰减：避免算子垄断，保持探索
    3. 违反感知：根据当前违反类型，优先选择擅长修复该违反的算子
    4. 温度感知：高温时增加探索，低温时增加利用
    """
    
    def __init__(self, 
                 destroy_operators: List[str],
                 repair_operators: List[str],
                 initial_score: float = 10.0,
                 score_min: float = 1.0,
                 score_max: float = 100.0,
                 decay_factor: float = 0.95,  # 分数衰减因子
                 reward_improvement: float = 15.0,  # 改善目标奖励
                 reward_violation_reduce: float = 25.0,  # 减少违反奖励
                 reward_new_best: float = 50.0,  # 新最优解奖励
                 penalty_no_improvement: float = 2.0,  # 无改善惩罚
                 exploration_boost: float = 1.5,  # 探索增强系数
                 recency_window: int = 20):  # 近期窗口大小
        
        self.destroy_operators = destroy_operators
        self.repair_operators = repair_operators
        
        # 初始化destroy算子统计
        self.destroy_stats = {
            name: OperatorStats(name=name, score=initial_score)
            for name in destroy_operators
        }
        
        # 初始化repair算子统计
        self.repair_stats = {
            name: OperatorStats(name=name, score=initial_score)
            for name in repair_operators
        }
        
        self.score_min = score_min
        self.score_max = score_max
        self.decay_factor = decay_factor
        self.reward_improvement = reward_improvement
        self.reward_violation_reduce = reward_violation_reduce
        self.reward_new_best = reward_new_best
        self.penalty_no_improvement = penalty_no_improvement
        self.exploration_boost = exploration_boost
        self.recency_window = recency_window
        
        self.iteration = 0
        self.history: List[Tuple[str, str, bool, bool, int, int]] = []  # (d, r, improved, new_best, old_v, new_v)
        
        # 违反类型到擅长算子的映射（动态学习）
        self.violation_operator_affinity: Dict[str, Dict[str, float]] = {
            'position_state': {name: 0.0 for name in destroy_operators + repair_operators},
            'time_calculation': {name: 0.0 for name in destroy_operators + repair_operators},
            'stacking': {name: 0.0 for name in destroy_operators + repair_operators},
            'simultaneous': {name: 0.0 for name in destroy_operators + repair_operators},
            'ratio': {name: 0.0 for name in destroy_operators + repair_operators},
            'balance': {name: 0.0 for name in destroy_operators + repair_operators},
        }
    
    def select_operators(self, 
                        current_violations: Dict[str, int],
                        temperature_ratio: float = 1.0) -> Tuple[str, str]:
        """
        根据当前违反情况和温度选择一对destroy-repair算子
        
        Args:
            current_violations: 当前各类约束违反数量
            temperature_ratio: 当前温度比例 (0-1)，1表示高温
        """
        # 1. 识别当前最严重的违反类型
        dominant_violation = self._get_dominant_violation(current_violations)
        
        # 2. 根据违反类型调整算子权重
        destroy_weights = self._compute_operator_weights(
            self.destroy_stats, 
            self.destroy_operators,
            dominant_violation,
            temperature_ratio
        )
        
        repair_weights = self._compute_operator_weights(
            self.repair_stats,
            self.repair_operators,
            dominant_violation,
            temperature_ratio
        )
        
        # 3. 使用Roulette Wheel选择
        destroy_op = self._roulette_select(self.destroy_operators, destroy_weights)
        repair_op = self._roulette_select(self.repair_operators, repair_weights)
        
        # 更新使用记录
        self.destroy_stats[destroy_op].usage_count += 1
        self.destroy_stats[destroy_op].last_used_iteration = self.iteration
        self.repair_stats[repair_op].usage_count += 1
        self.repair_stats[repair_op].last_used_iteration = self.iteration
        
        return destroy_op, repair_op
    
    def _get_dominant_violation(self, violations: Dict[str, int]) -> str:
        """识别当前最严重的违反类型"""
        if not violations:
            return 'none'
        
        # 优先级映射
        priority = {
            'position_state': 100,
            'time_calculation': 90,
            'stacking': 80,
            'simultaneous': 70,
            'ratio': 60,
            'balance': 50,
        }
        
        best_violation = max(
            violations.items(),
            key=lambda x: x[1] * priority.get(x[0], 1)
        )[0]
        
        return best_violation
    
    def _compute_operator_weights(self,
                                   stats: Dict[str, OperatorStats],
                                   operators: List[str],
                                   dominant_violation: str,
                                   temperature_ratio: float) -> List[float]:
        """计算算子权重"""
        weights = []
        
        for op in operators:
            stat = stats[op]
            
            # 基础分数（带衰减）
            base_score = stat.score
            
            # 根据主导违反类型增加亲和性加分
            violation_bonus = 0.0
            if dominant_violation != 'none':
                affinity = self.violation_operator_affinity.get(dominant_violation, {}).get(op, 0.0)
                violation_bonus = affinity * 20.0  # 亲和性加权
            
            # 近期使用惩罚（避免近期频繁使用的算子）
            recency_penalty = 0.0
            if stat.last_used_iteration >= 0:
                iterations_since_used = self.iteration - stat.last_used_iteration
                if iterations_since_used < self.recency_window:
                    recency_penalty = (self.recency_window - iterations_since_used) * 0.5
            
            # 连续失败惩罚
            failure_penalty = stat.consecutive_failures * 2.0
            
            # 探索增强：高温时增加随机性
            exploration = 0.0
            if temperature_ratio > 0.5:
                exploration = random.uniform(0, self.exploration_boost * temperature_ratio * 5)
            
            weight = base_score + violation_bonus - recency_penalty - failure_penalty + exploration
            weight = max(self.score_min, min(self.score_max, weight))
            weights.append(weight)
        
        return weights
    
    def _roulette_select(self, operators: List[str], weights: List[float]) -> str:
        """Roulette Wheel选择"""
        total = sum(weights)
        if total <= 0:
            return random.choice(operators)
        
        r = random.uniform(0, total)
        cumulative = 0.0
        for op, w in zip(operators, weights):
            cumulative += w
            if r <= cumulative:
                return op
        
        return operators[-1]
    
    def update_scores(self,
                     destroy_op: str,
                     repair_op: str,
                     old_objective: float,
                     new_objective: float,
                     best_objective: float,
                     old_violations: Dict[str, int],
                     new_violations: Dict[str, int]):
        """
        根据迭代结果更新算子分数
        """
        d_stat = self.destroy_stats[destroy_op]
        r_stat = self.repair_stats[repair_op]
        
        improved = new_objective < old_objective
        new_best = new_objective < best_objective
        
        # 计算违反减少量
        total_old_v = sum(old_violations.values())
        total_new_v = sum(new_violations.values())
        violation_reduced = total_new_v < total_old_v
        
        # 记录历史
        self.history.append((destroy_op, repair_op, improved, new_best, total_old_v, total_new_v))
        
        # 更新destroy算子分数
        if new_best:
            d_stat.score = min(self.score_max, d_stat.score + self.reward_new_best)
            d_stat.success_count += 1
            d_stat.consecutive_failures = 0
        elif improved:
            d_stat.score = min(self.score_max, d_stat.score + self.reward_improvement)
            d_stat.success_count += 1
            d_stat.consecutive_failures = 0
        elif violation_reduced:
            d_stat.score = min(self.score_max, d_stat.score + self.reward_violation_reduce)
            d_stat.violation_reduction_count += 1
            d_stat.consecutive_failures = 0
        else:
            d_stat.score = max(self.score_min, d_stat.score - self.penalty_no_improvement)
            d_stat.consecutive_failures += 1
        
        # 更新repair算子分数（与destroy同理）
        if new_best:
            r_stat.score = min(self.score_max, r_stat.score + self.reward_new_best)
            r_stat.success_count += 1
            r_stat.consecutive_failures = 0
        elif improved:
            r_stat.score = min(self.score_max, r_stat.score + self.reward_improvement)
            r_stat.success_count += 1
            r_stat.consecutive_failures = 0
        elif violation_reduced:
            r_stat.score = min(self.score_max, r_stat.score + self.reward_violation_reduce)
            r_stat.violation_reduction_count += 1
            r_stat.consecutive_failures = 0
        else:
            r_stat.score = max(self.score_min, r_stat.score - self.penalty_no_improvement)
            r_stat.consecutive_failures += 1
        
        # 更新违反类型亲和性
        if violation_reduced:
            for v_type, old_count in old_violations.items():
                new_count = new_violations.get(v_type, 0)
                if new_count < old_count:
                    # 这个算子组合成功减少了该类型的违反
                    affinity_d = self.violation_operator_affinity[v_type].get(destroy_op, 0.0)
                    self.violation_operator_affinity[v_type][destroy_op] = affinity_d + 1.0
                    
                    affinity_r = self.violation_operator_affinity[v_type].get(repair_op, 0.0)
                    self.violation_operator_affinity[v_type][repair_op] = affinity_r + 1.0
        
        # 每轮迭代后对所有分数进行衰减
        self._apply_score_decay()
        self.iteration += 1
    
    def _apply_score_decay(self):
        """对所有算子分数应用衰减，防止垄断"""
        for stat in self.destroy_stats.values():
            if stat.consecutive_failures >= 3:
                # 连续失败时衰减更快
                stat.score = max(self.score_min, stat.score * (self.decay_factor ** 2))
            else:
                stat.score = max(self.score_min, stat.score * self.decay_factor)
        
        for stat in self.repair_stats.values():
            if stat.consecutive_failures >= 3:
                stat.score = max(self.score_min, stat.score * (self.decay_factor ** 2))
            else:
                stat.score = max(self.score_min, stat.score * self.decay_factor)
    
    def get_operator_report(self) -> Dict[str, Any]:
        """生成算子使用报告"""
        report = {
            'iteration': self.iteration,
            'destroy_operators': {},
            'repair_operators': {},
            'violation_affinity': {}
        }
        
        for name, stat in self.destroy_stats.items():
            report['destroy_operators'][name] = {
                'score': round(stat.score, 2),
                'usage': stat.usage_count,
                'success_rate': round(stat.success_count / max(1, stat.usage_count), 3),
                'violation_repair_rate': round(stat.violation_reduction_count / max(1, stat.usage_count), 3)
            }
        
        for name, stat in self.repair_stats.items():
            report['repair_operators'][name] = {
                'score': round(stat.score, 2),
                'usage': stat.usage_count,
                'success_rate': round(stat.success_count / max(1, stat.usage_count), 3),
                'violation_repair_rate': round(stat.violation_reduction_count / max(1, stat.usage_count), 3)
            }
        
        # 亲和性报告
        for v_type, affinities in self.violation_operator_affinity.items():
            sorted_ops = sorted(affinities.items(), key=lambda x: x[1], reverse=True)
            report['violation_affinity'][v_type] = sorted_ops[:3]
        
        return report