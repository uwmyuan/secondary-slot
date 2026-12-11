from typing import Tuple, Any, Dict


def yard_key(position: Tuple[int, int, int]) -> str:
    """根据位置生成堆场键，港口 P-1..P-4，铁路 R-1..R-2"""
    i = position[0]
    if i <= 4:
        return f"P-{i}"
    else:
        return f"R-{i - 4}"


def is_port_position(position: Tuple[int, int, int]) -> bool:
    """检查是否为港口位置（i ∈ {1,2,3,4}）"""
    return isinstance(position, tuple) and len(position) >= 2 and position[0] in (1, 2, 3, 4)


def is_coast_position(position: Tuple[int, int, int], data: Dict[str, Any]) -> bool:
    """检查是否为沿海位置（J1coast），依据数据中的 J1coast 列表或默认规则"""
    if not (isinstance(position, tuple) and len(position) == 3):
        return False
    # 仅港口堆场内存在 J1coast/J1notcoast 划分
    if position[0] <= 4:
        j_value = position[1]
        j1coast = data.get('J1coast', []) if isinstance(data, dict) else []
        if j1coast:
            return j_value in j1coast
        # 兼容无数据时的默认划分：j ∈ {1,2} 为 coast
        return j_value in (1, 2)
    return False


def get_yard_id_from_position(position: Tuple[int, int, int]) -> int:
    """从位置获取堆场ID（i）"""
    return position[0]