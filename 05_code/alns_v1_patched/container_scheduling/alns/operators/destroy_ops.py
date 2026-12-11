import random
from typing import Any
from solution import Solution


class DestroyOpsMixin:
    def _apply_destroy_operator(self, solution: Solution, operator: str, percentage: float):
        """应用破坏操作符。
        - 支持 `random_remove`、`worst_remove`、`related_remove` 三种移除策略。
        - 跳过锁定首箱位的 M1/M2 集装箱。
        """
        total_containers = len(solution.first_position)
        if total_containers == 0:
            return

        # 获取可移除的集装箱（排除锁定的M1/M2集装箱）
        removable_containers = []
        for container in solution.first_position.keys():
            info: Any = solution.container_type_map.get(container, {})
            if not (isinstance(info, dict) and info.get('locked_first')):
                removable_containers.append(container)

        if not removable_containers:
            return  # 没有可移除的集装箱

        num_to_remove = max(1, min(int(len(removable_containers) * percentage), len(removable_containers)))

        if operator == 'random_remove':
            # 随机移除
            containers_to_remove = random.sample(removable_containers, num_to_remove)
        elif operator == 'worst_remove':
            # 移除最差的位置（简化实现：取序列前缀）
            containers_to_remove = removable_containers[:num_to_remove]
        elif operator == 'related_remove':
            # 移除相关集装箱（简化实现：取序列前缀）
            containers_to_remove = removable_containers[:num_to_remove]
        elif operator == 'm1_second_aware':
            return self._m1_second_aware_destroy(solution, percentage)
        elif operator == 'ratio_swap':
            return self._ratio_swap_destroy(solution, percentage)
        elif operator == 'coordinated_restart_destroy':
            return self._coordinated_restart_destroy(solution, percentage)
        elif operator == 'topa':
            return self._topa_destroy(solution, percentage)
        elif operator == 'sfa':
            return self._sfa_destroy(solution, percentage)
        elif operator == 'mdd':
            return self._mdd_destroy(solution, percentage)
        elif operator == 'n1_rail_quota':
            return self._n1_rail_quota_destroy(solution, percentage)
        elif operator == 'joint_second_reservation':
            return self._joint_second_destroy(solution, percentage)
        else:
            containers_to_remove = random.sample(removable_containers, num_to_remove)

        # 移除选中的集装箱及其关联的时间信息
        for container in containers_to_remove:
            if container in solution.first_position:
                del solution.first_position[container]
            if container in solution.second_position:
                del solution.second_position[container]
            if container in solution.arrival_time:
                del solution.arrival_time[container]
            if container in solution.departure_time:
                del solution.departure_time[container]
            if container in solution.second_arrival_time:
                del solution.second_arrival_time[container]
            if container in solution.second_departure_time:
                del solution.second_departure_time[container]

    def _m1_second_aware_destroy(self, solution, percentage=0.15):
        """
        同步 destroy：优先删除堵塞 M1 第二箱位铁路位置的 N1 容器。
        """
        # 找出需要第二箱位的 M1
        m1_needing = []
        for c, fp in solution.first_position.items():
            info = solution.container_type_map.get(c, {})
            if c[0] == 'M1' and isinstance(fp, tuple) and fp[0] <= 4:
                if c not in solution.second_position:
                    m1_needing.append(c)
        if not m1_needing:
            return
        
        # 统计铁路占用情况
        occupied_rail = set()
        for cc, pp in solution.first_position.items():
            if isinstance(pp, tuple) and pp[0] in (5,6,7,8):
                occupied_rail.add(pp)
        for cc, pp in solution.second_position.items():
            if isinstance(pp, tuple) and pp[0] in (5,6,7,8):
                occupied_rail.add(pp)
        
        # 计算需要腾出多少位置
        free_rail = 16 - len(occupied_rail)
        need_free = max(0, len(m1_needing) - free_rail)
        if need_free <= 0:
            return
        
        # 找出位于铁路上的 N1，删除它们
        rail_n1 = []
        for cc, pp in list(solution.first_position.items()):
            info = solution.container_type_map.get(cc, {})
            if info.get('locked_first'): continue
            if cc[0] != 'N1': continue
            if isinstance(pp, tuple) and pp[0] in (5,6,7,8):
                rail_n1.append(cc)
        
        to_remove = rail_n1[:min(len(rail_n1), need_free * 2)]
        for container in to_remove:
            if container in solution.first_position:
                del solution.first_position[container]
            if container in solution.second_position:
                del solution.second_position[container]
            if container in solution.arrival_time:
                del solution.arrival_time[container]
            if container in solution.departure_time:
                del solution.departure_time[container]
            if container in solution.second_arrival_time:
                del solution.second_arrival_time[container]
            if container in solution.second_departure_time:
                del solution.second_departure_time[container]
    def _ratio_swap_destroy(self, solution, percentage=0.1):
        """当 N1 rail/port < 1 时，删除一些港口 N1 释放到铁路"""
        rail_n1 = sum(1 for c in solution.first_position if c[0] == 'N1' and solution.first_position[c][0] > 4)
        port_n1 = sum(1 for c in solution.first_position if c[0] == 'N1' and solution.first_position[c][0] <= 4)
        if port_n1 <= 0 or rail_n1 / port_n1 >= 1.0:
            return
        to_remove = []
        for cc, pp in list(solution.first_position.items()):
            info = solution.container_type_map.get(cc, {})
            if info.get('locked_first'): continue
            if cc[0] != 'N1': continue
            if isinstance(pp, tuple) and pp[0] <= 4:
                to_remove.append(cc)
            if len(to_remove) >= max(2, int(len(solution.first_position) * percentage)):
                break
        for container in to_remove:
            if container in solution.first_position: del solution.first_position[container]
            if container in solution.second_position: del solution.second_position[container]
            if container in solution.arrival_time: del solution.arrival_time[container]
            if container in solution.departure_time: del solution.departure_time[container]
            if container in solution.second_arrival_time: del solution.second_arrival_time[container]
            if container in solution.second_departure_time: del solution.second_departure_time[container]

    def _coordinated_restart_destroy(self, solution, percentage=0.3):
        """
        Gurobi 风格全局重建的 destroy 端：
        移除所有 N1/N2 的 first_position + second_position，
        移除所有 M1/M2 的 second_position，
        保留 M1/M2 的 locked first_position。
        
        配合 coordinated_restart_repair 使用。
        """
        # 收集所有要移除的容器（N1/N2全部，M1/M2的second）
        to_remove_first = []
        to_remove_second = []
        
        for c in list(solution.first_position.keys()):
            ctype = c[0]
            info = solution.container_type_map.get(c, {})
            if ctype in ('N1', 'N2'):
                to_remove_first.append(c)
        
        for c in list(solution.second_position.keys()):
            ctype = c[0]
            if ctype in ('M1', 'M2'):
                to_remove_second.append(c)
        
        # 移除 N1/N2 的 first_position
        for c in to_remove_first:
            if c in solution.first_position:
                del solution.first_position[c]
            if c in solution.arrival_time:
                del solution.arrival_time[c]
            if c in solution.departure_time:
                del solution.departure_time[c]
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]
        
        # 移除 M1/M2 的 second_position
        for c in to_remove_second:
            if c in solution.second_position:
                del solution.second_position[c]
            if c in solution.second_arrival_time:
                del solution.second_arrival_time[c]
            if c in solution.second_departure_time:
                del solution.second_departure_time[c]

    def _topa_destroy(self, solution, percentage=0.15):
        """
        TOPA (Time-Optimal Position Allocation) Destroy算子
        按"时间公式偏差"评分，优先销毁实际离开时间与公式期望差距最大的N型集装箱。
        M1/M2 locked_first不销毁。
        """
        C = 2; v = 6.0
        scored = []
        for c, fp in list(solution.first_position.items()):
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            ctype = info.get('type', c[0]) if isinstance(info, dict) else c[0]
            if ctype not in ('N1', 'N2'):
                continue
            if not isinstance(fp, tuple) or len(fp) < 3:
                continue
            # 计算公式期望的离开时间
            orig_id = info.get('original_id', c[1]) if isinstance(info, dict) else c[1]
            l_key = 'Limp_n' if ctype == 'N1' else 'Lexp_n'
            L = float(getattr(self, 'data', {}).get(l_key, {}).get(orig_id, 100))
            dst = 'train' if ctype == 'N1' else 'ship'
            # 内联距离计算，避免循环导入
            d = 50.0
            if dst == 'train':
                if fp[0] <= 4:
                    d = float(getattr(self, 'data', {}).get('Dp_to_train', {}).get((fp[0], fp[1]), 50.0))
                else:
                    d = float(getattr(self, 'data', {}).get('Dr_to_train', {}).get((fp[0]-4, fp[1]), 50.0))
            else:
                if fp[0] <= 4:
                    d = float(getattr(self, 'data', {}).get('Dp_to_ship', {}).get((fp[0], fp[1]), 50.0))
                else:
                    d = float(getattr(self, 'data', {}).get('Dr_to_ship', {}).get((fp[0]-4, fp[1]), 50.0))
            expected_dep = int(L) - 2
            actual_dep = float(solution.departure_time.get(c, 0))
            dev = abs(float(actual_dep) - float(expected_dep))
            scored.append((c, dev))
        scored.sort(key=lambda x: x[1], reverse=True)
        num = max(1, min(int(len(solution.first_position) * percentage), len(scored)))
        to_remove = [c for c, _ in scored[:num]]
        for c in to_remove:
            if c in solution.first_position:
                del solution.first_position[c]
            solution.arrival_time.pop(c, None)
            solution.departure_time.pop(c, None)
            solution.second_position.pop(c, None)
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

    def _sfa_destroy(self, solution, percentage=0.12):
        """
        SFA (Stack Fitness Awareness) Destroy算子
        计算每栈的"堆叠适应度" = departure(tier1) - min_arrival(tier2)。
        低适应度栈的容器优先被销毁（这些栈是堆叠冲突的根源）。
        """
        stacks = {}
        for c, fp in solution.first_position.items():
            if not isinstance(fp, tuple) or len(fp) < 3:
                continue
            key = (fp[0], fp[1])
            stacks.setdefault(key, {}).setdefault(fp[2], []).append(c)
        for c, sp in solution.second_position.items():
            if not isinstance(sp, tuple) or len(sp) < 3:
                continue
            key = (sp[0], sp[1])
            stacks.setdefault(key, {}).setdefault(sp[2], []).append(c)
        # 计算每栈适应度
        fitness = {}
        for key, tiers in stacks.items():
            if 1 not in tiers or 2 not in tiers or not tiers[1] or not tiers[2]:
                fitness[key] = -999  # 极度不健康
                continue
            t1_deps = [solution.departure_time.get(c, 0) for c in tiers[1]] + \
                      [solution.second_departure_time.get(c, 0) for c in tiers[1] if c in solution.second_departure_time]
            t2_arrs = [solution.arrival_time.get(c, 0) for c in tiers[2]] + \
                      [solution.second_arrival_time.get(c, 0) for c in tiers[2] if c in solution.second_arrival_time]
            max_t1_dep = max(t1_deps) if t1_deps else 0
            min_t2_arr = min(t2_arrs) if t2_arrs else 0
            fitness[key] = max_t1_dep - min_t2_arr
        scored = []
        for c, fp in list(solution.first_position.items()):
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            if not isinstance(fp, tuple) or len(fp) < 3:
                continue
            key = (fp[0], fp[1])
            fit = fitness.get(key, 0)
            scored.append((c, fit))
        scored.sort(key=lambda x: x[1])  # 低适应度优先
        num = max(1, min(int(len(solution.first_position) * percentage), len(scored)))
        to_remove = [c for c, _ in scored[:num]]
        for c in to_remove:
            if c in solution.first_position:
                del solution.first_position[c]
            solution.arrival_time.pop(c, None)
            solution.departure_time.pop(c, None)
            solution.second_position.pop(c, None)
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

    def _mdd_destroy(self, solution, percentage=0.12):
        """
        MDD (Minimum Departure Disruption) Destroy算子
        优先销毁departure较晚的N型集装箱（晚离开的容器时间窗长，robustness更高，
        调整后更容易找到合法新位置）。
        """
        scored = []
        for c, fp in list(solution.first_position.items()):
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            ctype = info.get('type', c[0]) if isinstance(info, dict) else c[0]
            if ctype not in ('N1', 'N2'):
                continue
            dep = float(solution.departure_time.get(c, 0))
            scored.append((c, dep))
        scored.sort(key=lambda x: x[1], reverse=True)  # 晚离开优先
        num = max(1, min(int(len(solution.first_position) * percentage), len(scored)))
        to_remove = [c for c, _ in scored[:num]]
        for c in to_remove:
            if c in solution.first_position:
                del solution.first_position[c]
            solution.arrival_time.pop(c, None)
            solution.departure_time.pop(c, None)
            solution.second_position.pop(c, None)
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

    def _n1_rail_quota_destroy(self, solution, percentage=0.35):
        """
        N1铁路配额强制Destroy — REPRO算子

        当N1 rail/port < 1.0时，大幅清空港口N1和阻塞铁路的容器，
        为repair端的配额感知重建腾出空间。

        策略:
        1. 统计N1 rail/port比例
        2. 如果比例<1:
           a. 删除所有港口N1 (first_position)
           b. 清除M型second_position (释放铁路给N1)
           c. 删除部分铁路N1 (两两交换腾出更优位置)
        3. 如果比例>=1: 回退到ratio_swap行为
        """
        # 统计N1比例
        n1_rail = sum(1 for c, p in solution.first_position.items()
                      if c[0] == 'N1' and isinstance(p, tuple) and p[0] > 4)
        n1_port = sum(1 for c, p in solution.first_position.items()
                      if c[0] == 'N1' and isinstance(p, tuple) and p[0] <= 4)

        if n1_rail >= n1_port and n1_port > 0:
            # 比例已满足，回退ratio_swap
            return self._ratio_swap_destroy(solution, percentage)

        to_remove_first = []
        to_remove_second = []

        # 1. 删除所有港口N1 (最大比例: 需要翻转的所有港口N1)
        for c, p in list(solution.first_position.items()):
            if c[0] != 'N1':
                continue
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            if isinstance(p, tuple) and p[0] <= 4:
                to_remove_first.append(c)

        # 2. 清除M型second_position (释放铁路, 重新分配)
        for c in list(solution.second_position.keys()):
            ctype = c[0]
            if ctype in ('M1', 'M2'):
                to_remove_second.append(c)

        # 3. 删除部分铁路N1 (为港口N1腾出铁路上的更好位置)
        #    选择departure较晚的铁路N1优先删除
        rail_n1 = []
        for c, p in list(solution.first_position.items()):
            if c[0] != 'N1':
                continue
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            if isinstance(p, tuple) and p[0] > 4:
                dep = solution.departure_time.get(c, 0)
                rail_n1.append((c, dep))
        rail_n1.sort(key=lambda x: x[1], reverse=True)
        # 删除约1/3的铁路N1
        rail_remove_count = max(2, int(len(rail_n1) * 0.33))
        for c, _ in rail_n1[:rail_remove_count]:
            if c not in to_remove_first:
                to_remove_first.append(c)

        # 执行first_position删除
        for c in to_remove_first:
            if c in solution.first_position:
                del solution.first_position[c]
            solution.arrival_time.pop(c, None)
            solution.departure_time.pop(c, None)
            solution.second_position.pop(c, None)
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

        # 执行second_position删除
        for c in to_remove_second:
            if c in solution.second_position:
                del solution.second_position[c]
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

    def _joint_second_destroy(self, solution, percentage=0.25):
        """
        联合第二箱位预留Destroy — 配合joint_second_reservation_repair

        清除所有N1/N2的first_position，以及所有M的second_position，
        为联合重建腾出空间。
        """
        to_remove_first = []
        to_remove_second = []

        for c in list(solution.first_position.keys()):
            ctype = c[0]
            info = solution.container_type_map.get(c, {})
            if info.get('locked_first'):
                continue
            if ctype in ('N1', 'N2'):
                to_remove_first.append(c)

        for c in list(solution.second_position.keys()):
            to_remove_second.append(c)

        for c in to_remove_first:
            if c in solution.first_position:
                del solution.first_position[c]
            solution.arrival_time.pop(c, None)
            solution.departure_time.pop(c, None)
            solution.second_position.pop(c, None)
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)

        for c in to_remove_second:
            if c in solution.second_position:
                del solution.second_position[c]
            solution.second_arrival_time.pop(c, None)
            solution.second_departure_time.pop(c, None)
