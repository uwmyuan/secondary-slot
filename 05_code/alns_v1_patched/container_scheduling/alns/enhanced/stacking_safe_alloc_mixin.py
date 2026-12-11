"""
Stacking Safe Allocation MixIn - CAL of Deep Architecture Refactoring

Ensures tier-2+ containers have lower tier coverage.
Strategies (in priority order):
1. Time extension: extend lower container departure to cover upper
2. Move upper container to safe position
3. Fill vacant tier-1 with N container to provide coverage
"""

from typing import Dict, List, Tuple, Optional, Set


class StackingSafeAllocMixin:
    """
    Stacking safe allocation: ensure tier-2+ containers have lower tier coverage.
    
    Usage:
        alns = EnhancedALNS(data, C=2.0, v=6.0)
        fixed = alns._ensure_lower_coverage(solution)
    """

    def _ensure_lower_coverage(self, solution) -> int:
        """
        Ensure all tier-2+ N containers have lower tier coverage.
        
        Returns:
            Number of containers fixed
        """
        fixed = 0

        # Build current time window graph
        time_windows = self._build_time_window_graph(solution)

        # Check all tier-2+ N containers
        for c, pos in list(solution.first_position.items()):
            if c[0] not in ('N1', 'N2'):
                continue
            if pos[2] == 1:
                continue  # tier-1 doesn't need checking

            # Compute container time
            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, 1000) + 1

            lower_pos = (pos[0], pos[1], pos[2] - 1)

            if not self._check_lower_coverage(time_windows, lower_pos, arr, dep):
                # Try to fix
                fix_result = self._fix_single_lower_coverage(
                    solution, c, pos, lower_pos, arr, dep, time_windows
                )
                if fix_result:
                    fixed += 1

        print(f"  [_ensure_lower_coverage] 修复 {fixed} 个容器")
        return fixed

    def _fix_single_lower_coverage(self, solution, container: Tuple,
                                     pos: Tuple, lower_pos: Tuple,
                                     arr: float, dep: float,
                                     time_windows: Dict) -> bool:
        """
        Fix single container's lower tier coverage.
        
        Try strategies (in priority order):
        1. Extend lower container departure
        2. Move upper container to safe position
        3. Fill lower tier-1 with N container
        
        Returns:
            True if fixed successfully, False otherwise
        """

        # Strategy 1: Extend lower container departure
        if self._try_extend_lower_departure(solution, lower_pos, dep, time_windows):
            print(f"    修复 {container}: 延长下层 {lower_pos} departure")
            return True

        # Strategy 2: Move upper container to safe position
        new_pos = self._try_move_to_safe_position(solution, container, time_windows)
        if new_pos:
            print(f"    修复 {container}: 移动到 {new_pos}")
            # Update time windows
            if container in solution.first_position:
                old_pos = solution.first_position[container]
                # Remove old entry from time_windows
                if old_pos in time_windows:
                    time_windows[old_pos] = [
                        (a, d, c, t) for (a, d, c, t) in time_windows[old_pos]
                        if c != container
                    ]
            return True

        # Strategy 3: Fill lower tier-1
        if self._try_fill_lower_tier(solution, lower_pos, arr, dep, time_windows):
            print(f"    修复 {container}: 填充下层 {lower_pos}")
            return True

        return False

    def _try_extend_lower_departure(self, solution, lower_pos: Tuple,
                                       needed_dep: float, time_windows: Dict) -> bool:
        """
        Try to extend lower container's departure time to cover upper container.
        
        Args:
            lower_pos: lower tier position to extend
            needed_dep: needed departure time (upper_dep + 1)
            time_windows: current time window graph
            
        Returns:
            True if extended successfully
        """
        if lower_pos not in time_windows:
            return False

        # Find the container at lower position
        for (w_arr, w_dep, container, pos_type) in time_windows[lower_pos]:
            if w_dep >= needed_dep:
                continue  # Already covering

            # Try to extend this container's departure
            if container in solution.departure_time:
                # Check if extension is feasible (no constraint violation)
                current_dep = solution.departure_time[container]
                new_dep = needed_dep

                # Verify no time conflicts after extension
                has_conflict = False
                for (other_arr, other_dep, other_c, _) in time_windows[lower_pos]:
                    if other_c == container:
                        continue
                    # Check if new departure conflicts
                    if current_dep < other_arr < new_dep:
                        has_conflict = True
                        break

                if not has_conflict:
                    solution.departure_time[container] = new_dep
                    # Update time_windows
                    idx = next((i for i, (_, _, c, _) in enumerate(time_windows[lower_pos]) if c == container), None)
                    if idx is not None:
                        time_windows[lower_pos][idx] = (w_arr, new_dep, container, pos_type)
                    return True

        return False

    def _try_move_to_safe_position(self, solution, container: Tuple,
                                     time_windows: Dict) -> Optional[Tuple]:
        """
        Try to move upper container to a safe position (with lower coverage).
        
        Returns:
            New position if moved successfully, None otherwise
        """
        ctype = container[0]

        # Get container time window
        earliest, latest = self._get_time_window(ctype, container[1])

        # Get candidate positions
        target_yards = [5, 6, 7, 8] if ctype == 'N1' else [1, 2, 3, 4]

        best_pos = None
        best_score = float('inf')

        for yi in target_yards:
            try:
                max_tier = max(
                    self.data.get('K1', {}).get(yi, 1),
                    self.data.get('K2', {}).get(yi, 1)
                )
            except:
                max_tier = 2

            for yj in range(1, max_tier + 1):
                for yk in range(1, max_tier + 1):
                    pos = (yi, yj, yk)

                    # Skip if same as current
                    if solution.first_position.get(container) == pos:
                        continue

                    # Check if position is available (no conflict)
                    arr = solution.arrival_time.get(container, earliest)
                    dep = solution.departure_time.get(container, latest)

                    if self._check_time_conflict(time_windows, pos, arr, dep + 1):
                        continue

                    # Check lower coverage for tier-2+
                    if yk > 1:
                        lower_pos = (yi, yj, yk - 1)
                        if not self._check_lower_coverage(time_windows, lower_pos, arr, dep + 1):
                            continue

                    # Calculate distance score
                    src = 'ship' if ctype == 'N1' else 'train'
                    dst = 'train' if ctype == 'N1' else 'ship'
                    d_src = self._get_distance(src, pos)
                    d_dst = self._get_distance(pos, dst)
                    score = d_src + d_dst

                    if score < best_score:
                        best_score = score
                        best_pos = pos

        if best_pos:
            # Move container
            old_pos = solution.first_position.get(container)
            solution.first_position[container] = best_pos

            # Recalculate time
            self._set_n_time_simple(
                solution, container, ctype, container[1], best_pos, earliest, latest
            )

            return best_pos

        return None

    def _try_fill_lower_tier(self, solution, lower_pos: Tuple,
                                arr: float, dep: float,
                                time_windows: Dict) -> bool:
        """
        Try to fill lower tier-1 with an N container to provide coverage.
        
        Strategy: Find an unassigned N container and assign it to lower_pos.
        
        Returns:
            True if filled successfully
        """
        # Find unassigned N containers
        all_n = set()
        for ctype in ['N1', 'N2']:
            for oid in self.data.get(ctype, []):
                all_n.add((ctype, int(oid)))

        assigned = set(solution.first_position.keys())
        unassigned = [c for c in all_n if c not in assigned]

        # Find one that can fit at lower_pos
        for container in unassigned:
            ctype = container[0]
            oid = container[1]

            earliest, latest = self._get_time_window(ctype, oid)

            # Check time window at lower_pos
            src = 'ship' if ctype == 'N1' else 'train'
            dst = 'train' if ctype == 'N1' else 'ship'

            d_src = self._get_distance(src, lower_pos)
            d_dst = self._get_distance(lower_pos, dst)

            arr_time = int(earliest) + 1 if ctype in ('N1', 'N2') else 0
            dep_time = int(latest) - 2

            if dep_time <= arr_time:
                continue  # Time window not satisfiable

            # Check conflict
            if self._check_time_conflict(time_windows, lower_pos, arr_time, dep_time + 1):
                continue

            # Assign
            solution.first_position[container] = lower_pos
            self._set_n_time_simple(solution, container, ctype, oid, lower_pos, earliest, latest)

            # Update time windows
            self._update_time_window_graph(time_windows, lower_pos, arr_time, dep_time, container, 'N_first')

            return True

        return False

    def _find_undercovered_n(self, solution) -> List[Tuple]:
        """
        Find N containers with insufficient lower tier coverage.
        
        Returns:
            List of (container, pos, lower_pos) tuples sorted by urgency
        """
        undercovered = []

        time_windows = self._build_time_window_graph(solution)

        for c, pos in solution.first_position.items():
            if c[0] not in ('N1', 'N2'):
                continue
            if pos[2] == 1:
                continue

            arr = solution.arrival_time.get(c, 0)
            dep = solution.departure_time.get(c, 1000) + 1

            lower_pos = (pos[0], pos[1], pos[2] - 1)

            if not self._check_lower_coverage(time_windows, lower_pos, arr, dep):
                # Sort by departure time (earlier = more urgent)
                undercovered.append((c, pos, lower_pos))

        # Sort by departure time (earlier = more urgent)
        undercovered.sort(key=lambda x: solution.departure_time.get(x[0], 1000))

        return undercovered

    def _get_time_window(self, ctype: str, oid: int) -> Tuple[float, float]:
        """Get time window [earliest, latest] for container."""
        if hasattr(self, 'data'):
            key = f'{ctype}_{oid}'
            if key in self.data.get('time_windows', {}):
                return self.data['time_windows'][key]
            # Try to get from container data
            if 'containers' in self.data:
                for c in self.data['containers']:
                    if c.get('type') == ctype and c.get('original_id') == oid:
                        return c.get('earliest', 0.0), c.get('latest', 1000.0)
        return 0.0, 1000.0

    def _set_n_time_simple(self, solution, container: Tuple, ctype: str,
                          oid: int, pos: Tuple, earliest: float, latest: float):
        """Set N container time simply."""

        src = 'ship' if ctype == 'N1' else 'train'
        dst = 'train' if ctype == 'N1' else 'ship'

        d_src = self._get_distance(src, pos)
        d_dst = self._get_distance(pos, dst)

        arr = int(earliest) + 1 if ctype in ('N1', 'N2') else 0
        dep = int(latest) - 2

        solution.arrival_time[container] = arr
        solution.departure_time[container] = dep
