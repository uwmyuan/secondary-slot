# Enhanced ALNS MixIn modules
# 从 algorithm_enhanced.py 提取的增强功能模块
# 2026-05-23 新增: 约束感知N分配架构重构 (REPRO-CAL)

from .stacking_fixes_mixin import StackingFixesMixin
from .balance_fixes_mixin import BalanceFixesMixin
from .position_fixes_mixin import PositionFixesMixin
from .second_position_mixin import SecondPositionEnhancedMixin
from .time_fixes_mixin import TimeFixesMixin
from .destroy_ops_mixin import DestroyOpsEnhancedMixin
from .repair_ops_mixin import RepairOpsEnhancedMixin
from .movement_mixin import MovementMixin
from .gurobi_style_mixin import GurobiStyleMixin

# INST: 时间窗口图系统
from .time_window_graph_mixin import TimeWindowGraphMixin

# REPRO: 约束感知N分配器
from .constraint_aware_n_alloc_mixin import ConstraintAwareNAllocMixin

# CAL: 堆叠安全分配
from .stacking_safe_alloc_mixin import StackingSafeAllocMixin

# EQ: 冲突解决系统 (2026-05-23)
from .conflict_resolution_mixin import ConflictResolutionMixin

# P4: 约束感知ALNS算子 (2026-05-23)
from .constraint_aware_operators_mixin import ConstraintAwareOperatorsMixin

# CSP: 全局约束满足分配器 (2026-05-23)
from .csc_allocator_mixin import CSCAllocatorMixin

__all__ = [
    'StackingFixesMixin',
    'BalanceFixesMixin',
    'PositionFixesMixin',
    'SecondPositionEnhancedMixin',
    'TimeFixesMixin',
    'DestroyOpsEnhancedMixin',
    'RepairOpsEnhancedMixin',
    'MovementMixin',
    'GurobiStyleMixin',
    # 新增 (2026-05-23)
    'TimeWindowGraphMixin',
    'ConstraintAwareNAllocMixin',
    'StackingSafeAllocMixin',
    # EQ: 冲突解决系统 (2026-05-23)
    'ConflictResolutionMixin',
    # P4: 约束感知ALNS算子 (2026-05-23)
    'ConstraintAwareOperatorsMixin',
    # CSP: 全局约束满足分配器 (2026-05-23)
    'CSCAllocatorMixin',
]
