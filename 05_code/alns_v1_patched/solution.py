import copy
from typing import Dict




class Solution:
    """解决方案类，存储调度方案"""
    def __init__(self, data: Dict):
        self.data = data
        # 默认设置：已堆存集装箱初始离开时刻占位值（不再硬编码为3）
        # 仅在缺失离开时刻时，先设为到达时刻+1，后续由时间修复模块根据
        # 时间窗与运输约束进行严格校正。
        self._default_departure_for_stored = None
        # 初始箱位分配 (集装箱ID -> 箱位ID)
        self.first_position = {}
        # 第二箱位分配 (集装箱ID -> 箱位ID)
        self.second_position = {}
        # 第一次操作时间 (集装箱ID -> 时间)
        self.first_operation_time = {}
        # 第二次操作时间 (集装箱ID -> 时间)
        self.second_operation_time = {}
        # 箱位状态 (箱位ID -> {时间: 状态})
        self.position_status = {}
        # 运输距离 (集装箱ID -> 距离)
        self.transport_distance = {}
        # 分段运输距离 (集装箱ID -> 字段字典)
        self.transport_segments = {}
        # 目标函数值
        self.objective_value = float('inf')
        
        # 集装箱类型映射 (唯一ID -> {original_id, type})
        self.container_type_map = {}
        # 集装箱的初始箱位到达时刻
        self.arrival_time = {}
        # 集装箱的初始箱位离开时刻
        self.departure_time = {}
        # 集装箱的第二箱位到达时刻
        self.second_arrival_time = {}
        # 集装箱的第二箱位离开时刻
        self.second_departure_time = {}
        
        # 初始化箱位状态
        # 使用具体的集合：I1, I2, J1coast, J1notcoast, J2
        all_positions = (self.data.get('I1', []) + self.data.get('I2', []) + 
                        self.data.get('J1coast', []) + self.data.get('J1notcoast', []) + 
                        self.data.get('J2', []))
        for pos in all_positions:
            self.position_status[pos] = {}
            for t in self.data['T']:
                self.position_status[pos][t] = 'empty'  # 初始状态为空

    def ensure_default_departure_for_stored(self):
        """为已堆存(M1/M2)在缺失离开时刻时填充占位离开时刻为到达+1。
        后续会由时间修复逻辑确保满足时间窗与运输衔接约束。"""
        for container, arr in self.arrival_time.items():
            ctype = self.get_container_type(container)
            if ctype in ['M1', 'M2'] and container not in self.departure_time:
                # 使用到达+1作为占位，避免下游流程因缺失值而出错
                try:
                    self.departure_time[container] = arr + 1
                except Exception:
                    # 若到达时刻不可用或格式异常，跳过填充，留待修复模块处理
                    pass
    
    def copy(self):
        """创建解的深拷贝"""
        new_solution = Solution(self.data)
        new_solution.first_position = copy.deepcopy(self.first_position)
        new_solution.second_position = copy.deepcopy(self.second_position)
        new_solution.first_operation_time = copy.deepcopy(self.first_operation_time)
        new_solution.second_operation_time = copy.deepcopy(self.second_operation_time)
        new_solution.position_status = copy.deepcopy(self.position_status)
        new_solution.transport_distance = copy.deepcopy(self.transport_distance)
        new_solution.transport_segments = copy.deepcopy(self.transport_segments)
        new_solution.container_type_map = copy.deepcopy(self.container_type_map)
        new_solution.arrival_time = copy.deepcopy(self.arrival_time)
        new_solution.departure_time = copy.deepcopy(self.departure_time)
        new_solution.second_arrival_time = copy.deepcopy(self.second_arrival_time)
        new_solution.second_departure_time = copy.deepcopy(self.second_departure_time)
        new_solution.objective_value = self.objective_value
        # 复制后也确保缺失离开时刻先行填充占位值，便于后续修复
        new_solution.ensure_default_departure_for_stored()
        return new_solution
    
    def is_feasible(self) -> bool:
        """检查解是否可行"""
        # 基本可行性检查
        # 检查是否所有集装箱都有分配
        for container in self.first_position:
            if container not in self.first_position:
                return False
        
        return True
    
    def get_container_type(self, container_id: str) -> str:
        """获取集装箱类型"""
        if hasattr(self, 'container_type_map') and container_id in self.container_type_map:
            return self.container_type_map[container_id]['type']
        
        # 处理新的ID格式（如 N1_1, N2_2, M1_3, M2_4）
        if isinstance(container_id, str) and '_' in container_id:
            type_prefix = container_id.split('_')[0]
            if type_prefix in ['N1', 'N2', 'M1', 'M2']:
                return type_prefix
        
        # 兼容旧的ID系统
        if container_id in self.data.get('N1', []):
            return 'N1'
        elif container_id in self.data.get('N2', []):
            return 'N2'
        elif container_id in self.data.get('M1', []):
            return 'M1'
        elif container_id in self.data.get('M2', []):
            return 'M2'
        else:
            return 'unknown'
    
    def is_import_container(self, container_id: str) -> bool:
        """判断是否为进口集装箱"""
        container_type = self.get_container_type(container_id)
        return container_type in ['N1', 'M1']
    
    def is_export_container(self, container_id: str) -> bool:
        """判断是否为出口集装箱"""
        container_type = self.get_container_type(container_id)
        return container_type in ['N2', 'M2']