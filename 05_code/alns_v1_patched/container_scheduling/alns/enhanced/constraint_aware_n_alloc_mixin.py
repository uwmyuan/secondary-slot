"""
Constraint-Aware N Allocator MixIn - REPRO of Deep Architecture Refactoring

Replaces greedy N allocation with active constraint checking.
Key change: Check M second time windows, lower tier coverage, and position conflicts
BEFORE allocating, not after (passive repair).

V3: Allocate tier-2+ FIRST (with lower coverage check),
then allocate remaining to tier-1.
"""

from typing import Dict, List, Tuple, Optional, Set, Any
from collections import defaultdict


class ConstraintAwareNAllocMixin:
    """
    Constraint-aware N container allocator.
    Replaces greedy allocation in _gurobi_style_rebuild_all().
    
    V3: Allocate tier-2+ FIRST (to Balance tier usage).
    
    Usage:
        alns = EnhancedALNS(data, C=2.0, v=6.0)
        success = alns._allocate_n_constraint_aware(solution)
    """

    def _allocate_n_constraint_aware(self, solution) -> bool:
        """
        Main entry point: constraint-aware N allocation.
        V3: Allocate tier-2+ first.
        """
        print("  [约束感知分配 V3] 开始（先分配tier-2+）...")

        # Step 1: Build time window graph
        time_windows = self._build_time_window_graph(solution)
        print(f"  时间窗口图构建完成: {sum(len(v) for v in time_windows.values())} 个容器")

        # Step 2: Online allocation (tier-2+ first)
        assigned = self._allocate_online_v3(solution, time_windows)

        # Step 3: Recalculate times
        if assigned > 0:
            self._recalculate_n_times(solution)
            print(f"  时间重算完成")

        print(f"  [约束感知分配 V3] 完成: 分配 {assigned} 个容器")
        return assigned > 0

    def _allocate_online_v3(self, solution, time_windows: Dict) -> int:
        """
        Online allocation V3: Allocate tier-2+ FIRST.

        Strategy:
        1. First pass: try to allocate to tier-2+ (with lower coverage)
        2. Second pass: allocate remaining to tier-1 (always safe)

        Returns:
            Number of containers allocated
        """

        # Get unassigned N containers
        all_containers = set()
        for ctype in ['N1', 'N2']:
            for oid in self.data.get(ctype, []):
                all_containers.add((ctype, int(oid)))

        assigned = set(solution.first_position.keys())
        unassigned = [c for c in all_containers if c not in assigned]

        print(f"  在线分配 V3: {len(unassigned)} 个未分配N容器")

        assigned_count = 0

            # ===== Pass 1: Allocate to tier-2+ FIRST =====
        print(f"    通行1: 分配tier-2+...")
        still_unassigned = []
        pass1_stats = {'total': 0, 'skipped_tier1': 0, 'occupied_by_m': 0, 
                       'time_window': 0, 'time_conflict': 0, 'no_lower_coverage': 0, 
                       'no_valid_pos': 0, 'assigned': 0}

        for container in unassigned:
            pass1_stats['total'] += 1
            ctype = container[0]
            oid = solution.container_type_map.get(container, {}).get('original_id', container[1])

            # Compute time window
            earliest, latest = self._get_time_window(ctype, oid)

            # Source and destination
            src = 'ship' if ctype == 'N1' else 'train'
            dst = 'train' if ctype == 'N1' else 'ship'

            # Compute distances
            # Try tier-2+ positions FIRST
            best_pos = None
            best_score = float('inf')

            target_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]

            for yi in target_yards:
                try:
                    max_tier = max(
                        self.data.get('K1', {}).get(yi, 1),
                        self.data.get('K2', {}).get(yi, 1)
                    ) if ctype == 'N1' else self.data.get('K2', {}).get(yi, 1)
                except:
                    max_tier = 2

                for yj in range(1, max_tier + 1):
                    for yk in self._get_ks(yi):
                        if yk == 1:
                            pass1_stats['skipped_tier1'] += 1
                            continue  # Skip tier-1 in pass 1

                        pos = (yi, yj, yk)

                        # Check 1: Position occupied by M?
                        if self._is_pos_occupied_by_m(solution, pos, time_windows):
                            pass1_stats['occupied_by_m'] += 1
                            continue

                        # Check 2: Time window satisfiable? New formula: arr = int(A)+1, dep = int(L)-2
                        arr_time = float(int(earliest) + 1)
                        dep_time = float(int(latest) - 2)

                        if dep_time < arr_time + 1:
                            pass1_stats['time_window'] += 1
                            continue

                        # Check 3: Time conflict?
                        if self._check_time_conflict(time_windows, pos, arr_time, dep_time + 1):
                            pass1_stats['time_conflict'] += 1
                            continue

                        # Check 4: Lower tier coverage?
                        lower_pos = (yi, yj, yk - 1)
                        if not self._check_lower_coverage(time_windows, lower_pos, arr_time, dep_time + 1):
                            pass1_stats['no_lower_coverage'] += 1
                            continue

                        # Score: distance + tier preference
                        d_src = self._get_distance(src, pos)
                        d_dst = self._get_distance(pos, dst)
                        score = d_src + d_dst

                        if score < best_score:
                            best_score = score
                            best_pos = pos

            if best_pos:
                # Allocate
                if self._assign_n_container(solution, container, best_pos, time_windows):
                    assigned_count += 1
                    pass1_stats['assigned'] += 1
            else:
                pass1_stats['no_valid_pos'] += 1
                still_unassigned.append(container)

        print(f"    通行1完成: {assigned_count} 个tier-2+分配")
        print(f"    统计: {pass1_stats}")

        # ===== Pass 2: Allocate remaining to tier-1 =====
        print(f"    通行2: 分配tier-1...")
        pass2_assigned = 0

        for container in still_unassigned:
            ctype = container[0]
            oid = solution.container_type_map.get(container, {}).get('original_id', container[1])

            earliest, latest = self._get_time_window(ctype, oid)

            src = 'ship' if ctype == 'N1' else 'train'
            dst = 'train' if ctype == 'N1' else 'ship'

            best_pos = None
            best_score = float('inf')

            target_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]

            for yi in target_yards:
                try:
                    max_tier = max(
                        self.data.get('K1', {}).get(yi, 1),
                        self.data.get('K2', {}).get(yi, 1)
                    ) if ctype == 'N1' else self.data.get('K2', {}).get(yi, 1)
                except:
                    max_tier = 2

                for yj in range(1, max_tier + 1):
                    for yk in [1]:  # Tier-1 ONLY
                        pos = (yi, yj, yk)

                        # Check 1: Position occupied by M?
                        if self._is_pos_occupied_by_m(solution, pos, time_windows):
                            continue

                        # Check 2: Time window satisfiable? New formula: arr = int(A)+1, dep = int(L)-2
                        arr_time = float(int(earliest) + 1)
                        dep_time = float(int(latest) - 2)

                        if dep_time < arr_time + 1:
                            continue

                        # Check 3: Time conflict?
                        if self._check_time_conflict(time_windows, pos, arr_time, dep_time + 1):
                            continue

                        # Score: distance
                        d_src = self._get_distance(src, pos)
                        d_dst = self._get_distance(pos, dst)
                        score = d_src + d_dst
                        score = d_src + d_dst

                        if score < best_score:
                            best_score = score
                            best_pos = pos

            if best_pos:
                if self._assign_n_container(solution, container, best_pos, time_windows):
                    assigned_count += 1
                    pass2_assigned += 1

        print(f"    通行2完成: {pass2_assigned} 个tier-1分配")

        return assigned_count

    def _assign_n_container(self, solution, container: Tuple, pos: Tuple, time_windows: Dict) -> bool:
        """
        Assign N container to position, update solution and time window graph.
        """
        try:
            # Assign first position
            solution.first_position[container] = pos

            # Set time
            self._set_n_time_simple(solution, container,
                                    container[0], container[1], pos,
                                    self._get_time_window(container[0], container[1])[0],
                                    self._get_time_window(container[0], container[1])[1])

            # Update time window graph
            arr = solution.arrival_time.get(container, 0)
            dep = solution.departure_time.get(container, 1000)
            self._update_time_window_graph(time_windows, pos, arr, dep, container, 'N_first')

            return True
        except Exception as e:
            print(f"    分配 {container} 到 {pos} 失败: {e}")
            return False

    def _set_n_time_simple(self, solution, container: Tuple, ctype: str, oid: int, pos: Tuple, earliest: float, latest: float):
        """Set N container time simply. New formula: arr = int(A) + 1, dep = int(L) - 2"""
        arr = float(int(earliest) + 1)
        dep = float(int(latest) - 2)

        solution.arrival_time[container] = arr
        solution.departure_time[container] = dep

    def _recalculate_n_times(self, solution):
        """Recalculate all N container times. New formula: arr = int(A)+1, dep = int(L)-2"""
        for c, pos in solution.first_position.items():
            if c[0] not in ('N1', 'N2'):
                continue

            ctype = c[0]
            oid = c[1]
            earliest, latest = self._get_time_window(ctype, oid)

            arr = float(int(earliest) + 1)
            dep = float(int(latest) - 2)

            solution.arrival_time[c] = arr
            solution.departure_time[c] = dep

    def _get_time_window(self, ctype: str, oid: int) -> Tuple[float, float]:
        """Get time window [earliest, latest] for container."""
        if hasattr(self, 'data'):
            # Try to get from container_type_map
            for k, v in solution.container_type_map.items():
                if k == (ctype, int(oid)):
                    return v.get('earliest', 0.0), v.get('latest', 1000.0)
            # Try to get from data
            key = f'{ctype}_{oid}'
            if 'time_windows' in self.data and key in self.data['time_windows']:
                return tuple(self.data['time_windows'][key])
        return 0.0, 1000.0
