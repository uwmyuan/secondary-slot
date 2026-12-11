import random
from typing import Any, Dict

from solution import Solution

class YardUtilsMixin:
    """混入类：封装与堆场负载、位置选择、时间相关的通用方法。
    期望宿主类提供属性：self.data, self.C, self.v
    """
    def _yard_key(self, pos):
        """返回位置所属箱区键，按2×2地理网格划分。
        
        港口堆场箱区划分：
        - 第1箱区: i=1,2 AND j=1,2 (左上角)
        - 第2箱区: i=3,4 AND j=1,2 (右上角)
        - 第3箱区: i=1,2 AND j=3,4 (左下角)
        - 第4箱区: i=3,4 AND j=3,4 (右下角)
        
        铁路堆场箱区划分：
        - 第5箱区: i=5,6 (i2=1,2)
        - 第6箱区: i=7,8 (i2=3,4)
        """
        if isinstance(pos, tuple) and len(pos) == 3:
            i, j = pos[0], pos[1]
            if i <= 4:  # 港口堆场
                # 按2×2网格划分
                if i <= 2 and j <= 2:
                    return "P-1"  # 左上角
                elif i <= 2 and j >= 3:
                    return "P-3"  # 左下角
                elif i >= 3 and j <= 2:
                    return "P-2"  # 右上角
                else:
                    return "P-4"  # 右下角
            else:  # 铁路堆场
                return f"R-{1 if i in (5, 6) else 2}"
        if isinstance(pos, int):
            return f"P-{pos}" if pos <= 100 else f"R-{pos - 100}"
        return "UNKNOWN"

    def _compute_yard_workload(self, solution: Solution) -> Dict[str, int]:
        """计算当前解的各堆场作业箱量，与约束(29)定义一致：
        - N1/N2 的 first_position 计入工作量
        - 所有集装箱（N1/N2/M1/M2）的 second_position 计入工作量
        - M1/M2 的 first_position 不计入工作量
        """
        workload: Dict[str, int] = {}
        # 仅统计 N1/N2 的首箱位
        for c, pos in solution.first_position.items():
            ctype = c[0] if isinstance(c, tuple) else c
            if ctype in ('N1', 'N2'):
                key = self._yard_key(pos)
                workload[key] = workload.get(key, 0) + 1
        # 统计所有集装箱的第二箱位
        for c, pos in solution.second_position.items():
            key = self._yard_key(pos)
            workload[key] = workload.get(key, 0) + 1
        # 补齐所有6个箱区键
        for i in range(1, 5):
            workload.setdefault(f"P-{i}", 0)
        for i in range(1, 3):
            workload.setdefault(f"R-{i}", 0)
        return workload

    def _compute_position_occupation(self, solution: Solution):
        """构建当前的位置占用表（按位置唯一占用），支持均衡修复使用。"""
        position_occupation: Dict[Any, Any] = {}
        for c, pos in solution.first_position.items():
            position_occupation[pos] = c
        for c, pos in solution.second_position.items():
            position_occupation[pos] = c
        return position_occupation

    def _choose_balanced_position(self, available_positions, yard_workload, prefer_j_values=None):
        """在可用位置中按堆场当前工作量选择更均衡的箱位"""
        if not available_positions:
            return None
        # 过滤列偏好（用于J1coast/J1notcoast）
        if prefer_j_values is not None:
            filtered = [pos for pos in available_positions
                        if isinstance(pos, tuple) and len(pos) == 3 and pos[1] in prefer_j_values]
            candidates = filtered if filtered else list(available_positions)
        else:
            candidates = list(available_positions)
        # 按堆场分组
        by_yard: Dict[str, list] = {}
        for pos in candidates:
            if isinstance(pos, tuple) and len(pos) == 3:
                i = pos[0]
                key = f"P-{i}" if i <= 4 else f"R-{i}"
                by_yard.setdefault(key, []).append(pos)
        if not by_yard:
            return candidates[0]
        # 选择当前负载最小的堆场；在负载相同的堆场间随机打散，避免偏向首个堆场
        loads = {key: yard_workload.get(key, 0) for key in by_yard.keys()}
        min_load = min(loads.values())
        tie_keys = [key for key, load in loads.items() if load == min_load]
        chosen_key = random.choice(tie_keys)
        positions = by_yard[chosen_key]
        positions.sort(key=lambda p: (p[2], p[1], p[0]))
        return positions[0]

    def _get_transport_time(self, pos1, pos2):
        """计算两个位置之间的运输时间（仅用于目标函数距离评估，不再用于时间计算）"""
        # 新模型时间计算不依赖距离，此函数保留用于距离计算
        distance = self._get_distance(pos1, pos2)
        speed = self.v if self.v > 0 else 1  # 避免除零
        transport_time = distance / speed
        return max(0.1, transport_time)  # 最小运输时间0.1

    def _get_time_window(self, container_type, container_id):
        """获取集装箱的时间窗约束"""
        earliest_arrival = 0
        latest_departure = 100
        if container_type == 'N1':
            earliest_arrival = self.data.get('Aimp', {}).get(container_id, 0)
            latest_departure = self.data.get('Limp_n', {}).get(container_id, 100)
        elif container_type == 'N2':
            earliest_arrival = self.data.get('Aexp', {}).get(container_id, 0)
            latest_departure = self.data.get('Lexp_n', {}).get(container_id, 100)
        elif container_type == 'M1':
            earliest_arrival = 0
            latest_departure = self.data.get('Limp_m', {}).get(container_id, 100)
        elif container_type == 'M2':
            earliest_arrival = 0
            latest_departure = self.data.get('Lexp_m', {}).get(container_id, 100)
        return earliest_arrival, latest_departure