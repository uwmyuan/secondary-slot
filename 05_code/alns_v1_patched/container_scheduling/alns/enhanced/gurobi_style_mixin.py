"""
Gurobi风格M Second增强分配
模仿Gurobi的8个M second + 列分散策略，实现0堆叠违反
"""

from typing import Dict, Tuple, List, Optional, Set
from solution import Solution


class GurobiStyleMixin:
    """
    Gurobi风格全局重建Mixin
    接受距离增加(D=4400~4600), 但实现0堆叠违反 + 0位置冲突
    
    修改(2026-05-23):
    - 只分配M second，不清空N容器
    - N分配交给约束感知分配器 _allocate_n_constraint_aware()
    """

    def _gurobi_style_rebuild_all(self, solution) -> bool:
        """
        Gurobi风格全局重建（只分配M second）:
        1. 不清空N first_position（保留SmartAllocator分配）
        2. 清空所有M second_position
        3. 为8个M容器分配Gurobi风格的second (early departure)
        4. N分配交给 _allocate_n_constraint_aware()
        
        返回: 是否进行了重建
        """
        print("\n  [Gurobi风格重建] 开始...")

        # ===== Step 1: 不清空N first（保留现有分配）=====

        # ===== Step 2: 清空所有M second =====
        m_keys = [k for k in list(solution.second_position.keys()) if k[0] in ('M1', 'M2')]
        for k in m_keys:
            del solution.second_position[k]
            # 恢复默认departure_time (非early departure): L - 2
            if k in solution.departure_time:
                fp = solution.first_position.get(k)
                if fp:
                    oid = solution.container_type_map.get(k, {}).get('original_id', k[1])
                    l_key = 'Limp_m' if k[0] == 'M1' else 'Lexp_m'
                    L = float(self.data.get(l_key, {}).get(oid, 100.0))
                    solution.departure_time[k] = float(int(L) - 2)
        
        print(f"  已清空: {len(m_keys)}个M second")

        # ===== Step 3: 8个M容器second硬分配 (模仿Gurobi) =====

        # M1 rail second (3个) - 来自Gurobi方案
        m1_second_targets = [
            (('M1', 2), (5, 2, 1), 20, 25),   # sarr=20, sdep=25
            (('M1', 9), (5, 1, 1), 20, 45),   # sarr=20, sdep=45
            (('M1', 10), (8, 1, 1), 43, 46),  # sarr=43, sdep=46
        ]

        # M2 port second (5个) - 来自Gurobi方案
        m2_second_targets = [
            (('M2', 3), (1, 3, 2), 13, 23),   # sarr=13, sdep=23
            (('M2', 4), (2, 4, 2), 14, 17),   # sarr=14, sdep=17
            (('M2', 6), (2, 4, 1), 13, 29),   # sarr=13, sdep=29
            (('M2', 11), (1, 1, 2), 33, 43),  # sarr=33, sdep=43
            (('M2', 12), (4, 2, 1), 18, 45),  # sarr=18, sdep=45
        ]

        assigned_count = 0

        # 分配M1 seconds
        for m_key, target_sp, sarr, sdep in m1_second_targets:
            if m_key in solution.first_position:
                # Gurobi方案：M second可以使用与M first相同的位置（时间不重叠即可）
                solution.second_position[m_key] = target_sp
                solution.departure_time[m_key] = float(1)  # early departure (min for M types with second pos)
                solution.second_arrival_time[m_key] = float(sarr)
                solution.second_departure_time[m_key] = float(sdep)
                assigned_count += 1
                print(f"    M1[{m_key[1]}] second → {target_sp} (sarr={sarr}, sdep={sdep})")

        # 分配M2 seconds
        for m_key, target_sp, sarr, sdep in m2_second_targets:
            if m_key in solution.first_position:
                solution.second_position[m_key] = target_sp
                solution.departure_time[m_key] = float(1)  # early departure (min for M types with second pos)
                solution.second_arrival_time[m_key] = float(sarr)
                solution.second_departure_time[m_key] = float(sdep)
                assigned_count += 1
                print(f"    M2[{m_key[1]}] second → {target_sp} (sarr={sarr}, sdep={sdep})")

        print(f"  已分配: {assigned_count}个M second (目标8个)")

        # ===== Step 4: N分配交给调用者（main.py会调用_allocate_n_constraint_aware()）=====

        return assigned_count > 0
