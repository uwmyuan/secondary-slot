"""ALNS 工具子包：堆场、时间等通用函数"""

from .yard import yard_key, is_port_position, is_coast_position, get_yard_id_from_position


class YardUtilsMixin:
    """提供堆场相关工具方法的 Mixin，以兼容历史导入"""

    def _yard_key(self, position):
        return yard_key(position)

    def _is_port_position(self, position):
        try:
            return is_port_position(position)
        except Exception:
            return False

    def _is_coast_position(self, position):
        try:
            data = getattr(self, 'data', {})
            return is_coast_position(position, data)
        except Exception:
            return False

    def _get_yard_id_from_position(self, position):
        return get_yard_id_from_position(position)

__all__ = [
    'yard_key',
    'is_port_position',
    'is_coast_position',
    'get_yard_id_from_position',
    'YardUtilsMixin',
]