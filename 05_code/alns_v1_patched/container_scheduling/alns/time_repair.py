import random
import math
from .solution import Solution
from typing import Any, Tuple, List, Optional


class TimeRepairMixin:
    def _repair_time_calculation_violations(self, solution: Solution):
        """
        使用新模型公式修复时间计算约束（不依赖D/v/C）

        新模型公式:
        - N1/N2到达: A + 1
        - M1/M2到达: 0
        - 无第二箱位离开: L - 2
        - 有第二箱位:
          - 第一箱位离开: N类 >= A+2, M类 >= 1; 最大 <= L-4
          - 第二箱位到达: 第一箱位离开 + 1 (必须 <= L-3)
          - 第二箱位离开: L - 2
        """
        for container in list(solution.container_type_map.keys()):
            if container not in solution.first_position:
                continue
            ctype = container[0]
            oid = solution.container_type_map[container].get('original_id', container[1])

            # 1. 到达时刻
            if ctype in ('M1', 'M2'):
                solution.arrival_time[container] = 0
            else:
                A_key = 'Aimp' if ctype == 'N1' else 'Aexp'
                A = float(self.data.get(A_key, {}).get(oid, 0.0))
                solution.arrival_time[container] = int(A) + 1

            # 2. 获取 L (最晚离开时刻)
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(oid, 100.0))

            # 3. 离开时刻计算
            if container in solution.second_position:
                # 有第二箱位的情况
                A = float(self.data.get('Aimp' if ctype == 'N1' else 'Aexp', {}).get(oid, 0.0)) if ctype in ('N1', 'N2') else 0

                if ctype in ('M1', 'M2'):
                    min_dep = 1
                else:
                    min_dep = int(A) + 2

                max_dep = int(L) - 4  # 确保 2nd_arr = dep+1 <= L-3

                if min_dep > max_dep:
                    # 不可行：删除第二箱位
                    if container in solution.second_position:
                        del solution.second_position[container]
                    if container in solution.second_arrival_time:
                        del solution.second_arrival_time[container]
                    if container in solution.second_departure_time:
                        del solution.second_departure_time[container]
                    # 回退到无第二箱位
                    t_dep = int(L) - 2
                    if t_dep <= solution.arrival_time[container]:
                        t_dep = int(solution.arrival_time[container]) + 1
                    solution.departure_time[container] = t_dep
                else:
                    # 选择最早离开（为堆叠留更多空间）
                    t_dep = min_dep
                    t2_ar = t_dep + 1
                    t2_dep = int(L) - 2

                    solution.departure_time[container] = t_dep
                    solution.second_arrival_time[container] = t2_ar
                    solution.second_departure_time[container] = t2_dep
            else:
                # 无第二箱位: dep = L - 2
                t_dep = int(L) - 2
                # 确保离开时刻 > 到达时刻
                if t_dep <= solution.arrival_time[container]:
                    t_dep = int(solution.arrival_time[container]) + 1
                solution.departure_time[container] = t_dep

    def _cap_departure_for_stacking(self, solution: Solution):
        """
        修复堆叠约束，确保:
        1. 上层到达 >= 下层到达 + 1
        2. 上层离开 <= 下层离开 - 1
        3. 上下层不同时刻离开（Rule 23 互斥）
        所有时间值保持整数
        """
        stack_info = {}
        for c, p in solution.first_position.items():
            if p[0] <= 4:
                key = ('P', p[0], p[1])
            else:
                key = ('R', p[0] - 4, p[1])
            stack_info.setdefault(key, []).append({'c': c, 'tier': p[2], 'type': 'first'})
        for c, p in solution.second_position.items():
            if p[0] <= 4:
                key = ('P', p[0], p[1])
            else:
                key = ('R', p[0] - 4, p[1])
            stack_info.setdefault(key, []).append({'c': c, 'tier': p[2], 'type': 'second'})

        def get_val(rec, kp):
            k = ('arrival_time' if kp == 'arr' else 'departure_time')
            if rec['type'] == 'second':
                k = 'second_' + k
            return getattr(solution, k).get(rec['c'], 0.0)

        def set_val(rec, kp, val):
            k = ('arrival_time' if kp == 'arr' else 'departure_time')
            if rec['type'] == 'second':
                k = 'second_' + k
            getattr(solution, k)[rec['c']] = float(int(val))

        for key, items in stack_info.items():
            if len(items) <= 1:
                continue
            items.sort(key=lambda x: x['tier'])
            for _ in range(5):
                changed = False
                for i in range(len(items) - 1):
                    low, up = items[i], items[i + 1]
                    la, ld = get_val(low, 'arr'), get_val(low, 'dep')
                    ua, ud = get_val(up, 'arr'), get_val(up, 'dep')

                    is_up_m_container = up['c'][0] in ('M1', 'M2')
                    is_low_m_container = low['c'][0] in ('M1', 'M2')

                    # Rule 23: 同栈同刻互斥
                    if abs(ud - ld) < 0.5 and ud > 0.5:
                        if not is_up_m_container:
                            set_val(up, 'dep', ld - 1.0); changed = True
                        elif not is_low_m_container:
                            set_val(low, 'dep', ud - 1.0); changed = True
                        else:
                            set_val(up, 'dep', ld + 1.0); changed = True

                    if abs(ld - ua) < 0.5 and ld > 0.5:
                        if not is_up_m_container:
                            set_val(up, 'arr', ld + 2.0); changed = True
                        elif not is_low_m_container:
                            set_val(low, 'dep', ua - 2.0); changed = True
                        else:
                            set_val(up, 'arr', ld + 2.0); changed = True

                    if low['tier'] == up['tier']:
                        continue

                    # 上层到达必须 > 下层到达
                    if ua < la + 1.0 and not is_up_m_container:
                        set_val(up, 'arr', la + 2.0); changed = True

                    # 上层离开必须 < 下层离开
                    if ud > ld - 1.0:
                        new_ud = ld - 2.0
                        if new_ud > get_val(up, 'arr') + 1.0:
                            if not is_up_m_container:
                                set_val(up, 'dep', new_ud); changed = True
                        elif not is_low_m_container:
                            set_val(low, 'dep', get_val(up, 'dep') + 2.0); changed = True

                if not changed:
                    break

            # 修复垂直堆叠约束：下层覆盖上层
            tiers = sorted(set(it['tier'] for it in items))
            for up_tier in tiers:
                if up_tier == 1:
                    continue
                up_items = [it for it in items if it['tier'] == up_tier]
                lower_items = [it for it in items if it['tier'] < up_tier]
                for up in up_items:
                    up_arr = get_val(up, 'arr')
                    up_dep = get_val(up, 'dep')
                    is_up_m = up['c'][0] in ('M1', 'M2')
                    best_low = None
                    for low in lower_items:
                        low_arr = get_val(low, 'arr')
                        low_dep = get_val(low, 'dep')
                        if low_arr <= up_arr and low_dep >= up_dep:
                            best_low = None
                            break
                        if low_arr <= up_arr and low_dep >= up_arr:
                            if best_low is None or low_dep > get_val(best_low, 'dep'):
                                best_low = low
                    if best_low is not None:
                        is_low_m = best_low['c'][0] in ('M1', 'M2')
                        low_dep = get_val(best_low, 'dep')
                        if low_dep < up_dep and not is_low_m:
                            new_dep = up_dep
                            if new_dep > get_val(best_low, 'arr') + 1.0:
                                set_val(best_low, 'dep', new_dep); changed = True
                        elif low_dep < up_dep and not is_up_m:
                            new_up_dep = low_dep
                            if new_up_dep > up_arr + 1.0:
                                set_val(up, 'dep', new_up_dep); changed = True

            if not changed:
                break

        # 最终边界校验
        for c in list(solution.first_position.keys()):
            ctype = c[0]
            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
            l_key = 'Limp_n' if ctype == 'N1' else ('Limp_m' if ctype == 'M1' else ('Lexp_n' if ctype == 'N2' else 'Lexp_m'))
            L = float(self.data.get(l_key, {}).get(oid, 100.0))

            if c in solution.departure_time:
                old_dep = solution.departure_time[c]
                # 有第二箱位时dep ≤ L-4，否则dep ≤ L-2（公式dep=L-2）
                dep_upper = L - 4 if c in solution.second_position else L - 2
                if old_dep > dep_upper:
                    solution.departure_time[c] = float(int(dep_upper))
                    changed = True

            if c in solution.second_departure_time:
                old_sdep = solution.second_departure_time[c]
                if old_sdep > L - 1:
                    solution.second_departure_time[c] = float(int(L - 1))
                    changed = True

            if c in solution.second_arrival_time:
                old_sarr = solution.second_arrival_time[c]
                if old_sarr > L - 1:
                    solution.second_arrival_time[c] = float(int(L - 1))
                    changed = True

    def _repair_time_window_violations(self, solution: Solution):
        """修复时间窗约束违反"""
        changed = False

        for c in solution.container_type_map:
            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, 100)
            sarr = solution.second_arrival_time.get(c, 0)
            sdep = solution.second_departure_time.get(c, 100)

            earliest, latest = self._get_time_window(c[0], solution.container_type_map[c].get('original_id', c[1]))

            # 检查到达时间是否在时间窗内
            if arr < earliest - 0.5 or arr > latest - 1.0:
                new_arr = max(earliest, min(latest - 1.0, arr))
                if abs(new_arr - arr) > 0.1:
                    solution.arrival_time[c] = new_arr
                    changed = True

            # 检查离开时间是否在时间窗内
            if dep < earliest + 1.0 or dep > latest:
                new_dep = max(earliest + 1.0, min(latest, dep))
                if abs(new_dep - dep) > 0.1:
                    solution.departure_time[c] = new_dep
                    changed = True

            # 检查第二箱位的时间窗约束
            if c in solution.second_position:
                if sarr < earliest - 0.5 or sarr > latest - 1.0:
                    new_sarr = max(earliest, min(latest - 1.0, sarr))
                    if abs(new_sarr - sarr) > 0.1:
                        solution.second_arrival_time[c] = new_sarr
                        changed = True

                if sdep < earliest + 1.0 or sdep > latest:
                    new_sdep = max(earliest + 1.0, min(latest, sdep))
                    if abs(new_sdep - sdep) > 0.1:
                        solution.second_departure_time[c] = new_sdep
                        changed = True

        return changed
