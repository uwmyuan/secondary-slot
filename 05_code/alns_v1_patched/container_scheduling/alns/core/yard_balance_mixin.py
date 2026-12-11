"""
核心堆场均衡和比例修复MixIn

包含方法：
- _yard_key() - 箱区划分
- _compute_yard_workload() - 箱区作业量计算
- _diff6() - 极差计算
- _force_balance_to_tolerance() - 箱区均衡修复
- _improve_import_ratio() - 进口比例修复
- _improve_export_coast_ratio() - 出口J1coast比例修复
- _get_tier1_coverage_departure() - 获取tier-1覆盖离开时间
- _find_valid_positions() - 有效位置查找
"""
from typing import Dict, List, Tuple, Optional, Any
import random


class YardBalanceMixin:
    """堆场均衡和比例修复MixIn"""
    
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
    
    def _compute_yard_workload(self, solution: Any) -> Dict[str, int]:
        """计算各箱区作业量，包括 N1/N2 的 first_position 和 M1/M2/N1/N2 的 second_position"""
        wl = {f"P-{i}": 0 for i in range(1, 5)}
        wl["R-1"], wl["R-2"] = 0, 0
        # N1/N2 的 first_position
        for c, p in solution.first_position.items():
            if c[0] in ('N1', 'N2'):
                yk = self._yard_key(p)
                wl[yk] = wl.get(yk, 0) + 1
        # 所有 second_position（包括 M1/M2/N1/N2）
        for c, p in solution.second_position.items():
            yk = self._yard_key(p)
            wl[yk] = wl.get(yk, 0) + 1
        return wl
    
    def _diff6(self, w): return max(w.values()) - min(w.values()) if w else 0
    
    def _force_balance_to_tolerance(self, solution: Any) -> bool:
        """修复箱区作业量均衡，确保各箱区作业量差值≤yard_balance_tolerance（约束29）"""
        changed = False

        def _z2y(z):
            if z.startswith('P-'):
                return [int(z.split('-')[1])]
            elif z == 'R-1':
                return [5, 6]
            else:
                return [7, 8]

        for iteration in range(50):
            wl = self._compute_yard_workload(solution)
            if self._diff6(wl) <= self.yard_balance_tolerance:
                break

            max_z, min_z = max(wl, key=wl.get), min(wl, key=wl.get)
            max_val, min_val = wl[max_z], wl[min_z]

            if max_val - min_val <= 1:
                break

            syids, dyids = _z2y(max_z), _z2y(min_z)
            moved = False
            fbd = set(list(solution.first_position.values()) + list(solution.second_position.values()))

            # 收集最大箱区的集装箱
            candidates = []
            for c in list(solution.first_position.keys()):
                if solution.container_type_map.get(c, {}).get('locked_first', False):
                    continue
                ct = c[0]
                if ct not in ('N1', 'N2'):
                    continue
                p = solution.first_position[c]
                if self._yard_key(p) != max_z:
                    continue
                if ct == 'N1':
                    target_yards = [y for y in dyids if y > 4]
                elif ct == 'N2':
                    target_yards = [y for y in dyids if y <= 4]
                else:
                    continue
                if target_yards:
                    candidates.append((c, ct, target_yards))
            
            random.shuffle(candidates)
            
            for c, ct, target_yards in candidates:
                av = self._find_valid_positions(solution, target_yards, fbd, ct)
                if av:
                    solution.first_position[c] = av[0]
                    # 约束(3): N1/M1 初始在铁路，不能有第二箱位
                    # 约束(6): N2/M2 初始在港口，不能有第二箱位
                    # 当N型集装箱被移动到新位置时，如果second_position会违反约束，则删除
                    if c in solution.second_position and ct not in ('M1',):
                        # N1被移到铁路: 必须删除second (约束3)
                        # N2被移到港口: 必须删除second (约束6)
                        del solution.second_position[c]
                    changed = moved = True
                    break

            if not moved:
                # 尝试移动second_position到最小箱区
                second_candidates = []
                for c in list(solution.second_position.keys()):
                    if c[0] not in ('N1', 'N2', 'M1', 'M2'):
                        continue
                    sp = solution.second_position[c]
                    if self._yard_key(sp) != max_z:
                        continue
                    ct = c[0]
                    if ct in ('N1', 'M1'):
                        target_yards_s = [y for y in dyids if y > 4]
                    elif ct in ('N2', 'M2'):
                        target_yards_s = [y for y in dyids if y <= 4]
                    else:
                        continue
                    if target_yards_s:
                        second_candidates.append((c, ct, target_yards_s))
                
                random.shuffle(second_candidates)
                for c, ct, target_yards_s in second_candidates:
                    old_sp = solution.second_position[c]
                    av = self._find_valid_positions(solution, target_yards_s, fbd, ct)
                    if av:
                        solution.second_position[c] = av[0]
                        # 重新计算second时间
                        fp = solution.first_position.get(c)
                        if fp and isinstance(fp, tuple):
                            d_mid = self._get_distance(fp, av[0])
                            dst = 'train' if ct in ('N1', 'M1') else 'ship'
                            d_dst = self._get_distance(av[0], dst)
                            oid = solution.container_type_map.get(c, {}).get('original_id', c[1])
                            l_key = 'Limp_n' if ct == 'N1' else ('Limp_m' if ct == 'M1' else ('Lexp_n' if ct == 'N2' else 'Lexp_m'))
                            L = float(self.data.get(l_key, {}).get(oid, 100.0))
                            first_dep = solution.departure_time.get(c, 0)
                            sarr = int(first_dep) + 1
                            sdep = int(L) - 2
                            if sdep > sarr:
                                solution.second_arrival_time[c] = float(int(sarr))
                                solution.second_departure_time[c] = float(int(sdep))
                                changed = True
                                moved = True
                                break
                if not moved:
                    break

        return changed
    
    def _improve_import_ratio(self, solution: Any) -> bool:
        """
        改善进口集装箱(N1)比例约束：铁路堆场数量 / 港口堆场数量 ≥ λ1 (=1)
        【2026-06-11】改进：
        1. 即使N1有second_position也强制移到铁路（删除second_position）
        2. 当铁路堆场无可用位置时，先移走N2腾出空间
        """
        changed = False
        lambda1 = 1.0  # 铁路/港口 ≥ 1

        for _ in range(20):
            rc = sum(1 for c, p in solution.first_position.items() if c[0] == 'N1' and p[0] > 4)  # 铁路
            pc = sum(1 for c, p in solution.first_position.items() if c[0] == 'N1' and p[0] <= 4)  # 港口

            # 检查比例是否满足
            if pc == 0:
                ratio = float('inf')  # 全在铁路，满足
            else:
                ratio = rc / pc

            if ratio >= lambda1: break

            moved = False
            # 优先移动没有second_position的N1，其次移动有second_position的N1
            candidates = [(c, p) for c, p in list(solution.first_position.items())
                          if c[0] == 'N1' and p[0] <= 4]
            # 排序：没有second_position的优先
            candidates.sort(key=lambda x: x[0] in solution.second_position)

            for c, p in candidates:
                fbd = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                # 铁路堆场: i=5-8
                av = self._find_valid_positions(solution, [5, 6, 7, 8], fbd, 'N1')
                if av:
                    solution.first_position[c] = av[0]
                    # 约束(4): 铁路堆场的N1不能有second_position
                    if c in solution.second_position:
                        del solution.second_position[c]
                    if c in solution.second_arrival_time:
                        del solution.second_arrival_time[c]
                    if c in solution.second_departure_time:
                        del solution.second_departure_time[c]
                    changed = moved = True
                    break
                else:
                    # 铁路堆场无可用位置：尝试将N2从铁路移到港口，腾出空间
                    swap_done = False
                    for c2, cal in list(solution.first_position.items()):
                        if c2[0] == 'N2' and cal[0] > 4:
                            # 找港口堆场可用位置给N2
                            fbd2 = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                            fbd2.discard(cal)  # N2当前位置会空出
                            av2 = self._find_valid_positions(solution, [1, 2, 3, 4], fbd2, 'N2')
                            if av2:
                                solution.first_position[c2] = av2[0]
                                # 约束(6): 港口堆场的N2不能有second_position
                                if c2 in solution.second_position:
                                    del solution.second_position[c2]
                                if c2 in solution.second_arrival_time:
                                    del solution.second_arrival_time[c2]
                                if c2 in solution.second_departure_time:
                                    del solution.second_departure_time[c2]
                                swap_done = True
                                break
                    if swap_done:
                        # 重新尝试分配N1到铁路
                        fbd = set(list(solution.first_position.values()) + list(solution.second_position.values()))
                        av = self._find_valid_positions(solution, [5, 6, 7, 8], fbd, 'N1')
                        if av:
                            solution.first_position[c] = av[0]
                            if c in solution.second_position:
                                del solution.second_position[c]
                            if c in solution.second_arrival_time:
                                del solution.second_arrival_time[c]
                            if c in solution.second_departure_time:
                                del solution.second_departure_time[c]
                            changed = moved = True
                            break
            if not moved: break
        return changed
    
    def _improve_export_coast_ratio(self, solution: Any) -> bool:
        """
        改善出口集装箱(N2)J1coast比例约束：J1coast数量 / 总数 ≥ λ2 (=1)
        """
        changed = False
        lambda2 = 0.5  # J1coast ≥ 50% (约束要求比例≥0.5)
        
        for _ in range(40):
            port_export = [(c, p) for c, p in solution.first_position.items() if c[0] in ('M2', 'N2') and p[0] <= 4]
            coast_export = [c for c, p in port_export if self._is_coast_position(p)]
            
            if not port_export: break
            
            # 计算J1coast比例
            coast_count = len(coast_export)
            other_count = len(port_export) - coast_count
            
            if coast_count >= other_count: break  # λ2 = 1: coast >= other
            
            # 将非J1coast的N2移到J1coast
            candidates = [c for c, p in port_export if c[0] == 'N2' and not self._is_coast_position(p)]
            if not candidates: break
            
            tgt = candidates[0]
            fbd = set(list(solution.first_position.values()) + list(solution.second_position.values()))
            moved = False
            
            # 港口堆场J1coast: i=1-4, j=1-2, k=1-max_tier
            for dy in [1, 2, 3, 4]:
                for dj in [1, 2]:  # J1coast
                    for dk in self._get_ks(dy):  # 所有层
                        p = (dy, dj, dk)
                        if p not in fbd:
                            # 非tier-1位置，检查同栈tier-1是否有箱
                            if dk != 1:
                                tier1_has_box = False
                                for c2, cal in solution.first_position.items():
                                    if cal == (dy, dj, 1):
                                        tier1_has_box = True
                                        break
                                if not tier1_has_box:
                                    continue  # tier-1 无箱，不能分配上层
                            solution.first_position[tgt] = p
                            # 初始在港口，不能有第二箱位
                            if tgt in solution.second_position: del solution.second_position[tgt]
                            changed = moved = True
                            break
                    if moved: break
                if moved: break
            if not moved: break
        return changed
    
    def _get_tier1_coverage_departure(self, solution: Any, t1p) -> float:
        for cc, pp in solution.first_position.items():
            if pp == t1p: return solution.departure_time.get(cc)
        for cc, pp in solution.second_position.items():
            if pp == t1p: return solution.second_departure_time.get(cc)
        return None
    
    def _find_valid_positions(self, solution: Any, yards, forbidden, ctype, oid=None):
        results = []
        for dy in yards:
            js = [1,2,3,4] if dy <= 4 else [1,2]
            for j in js:
                inst = (dy, j, 1); 
                if inst not in forbidden: results.append(inst)
        if results: return results
        for dy in yards:
            js = [1,2,3,4] if dy <= 4 else [1,2]
            for j in js:
                cal = (dy, j, 2); 
                if cal in forbidden: continue
                if self._get_tier1_coverage_departure(solution, (dy, j, 1)) is not None: results.append(cal)
        return results
