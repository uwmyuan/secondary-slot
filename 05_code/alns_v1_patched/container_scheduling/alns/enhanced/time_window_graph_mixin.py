"""
Time Window Graph MixIn - INST of Deep Architecture Refactoring

Implements active time-window tracking for constraint-aware N allocation.
Tracks all container time windows at each position to enable pre-allocation conflict detection.

Key insight: Checker uses t+1 model for stacking coverage, so all time window
checks must use dep + 1 as the effective departure for coverage calculations.
"""

from typing import Dict, List, Tuple, Optional, Set
from collections import defaultdict


class TimeWindowGraphMixin:
    """
    Time Window Graph: tracks all position time occupancy.
    
    Supports:
    - Query if a position is free during a given time interval
    - Query if lower-tier container covers upper-tier container's entire time window
    - Update position time windows (after assigning new container)
    - Find tier-1 time gaps for filling N containers
    
    Data structure:
        time_windows: { position: [ (arr_time, dep_time, container, pos_type), ... ] }
        where pos_type in {'M_first', 'M_second', 'N_first', 'N_second'}
    """

    def _build_time_window_graph(self, solution) -> Dict:
        """
        Build complete time window graph from current solution state.
        
        Includes:
        - M first positions (locked, fixed time)
        - M second positions (if allocated)
        - N first positions (already allocated)
        
        Returns:
            { position: [ (arr_time, dep_time, container, pos_type), ... ] }
            Note: dep_time already includes +1 buffer for coverage calculations
        """
        graph = defaultdict(list)

        # 1. M first positions (locked, fixed time windows)
        for c, pos in solution.first_position.items():
            if c[0] in ('M1', 'M2'):
                arr = solution.arrival_time.get(c, 0)
                dep = solution.departure_time.get(c, 1000)
                # Checker t+1 model: coverage needs dep + 1
                effective_dep = dep + 1
                graph[pos].append((arr, effective_dep, c, 'M_first'))

        # 2. M second positions (if allocated)
        for c, pos in solution.second_position.items():
            if c[0] in ('M1', 'M2'):
                arr = solution.second_arrival_time.get(c, 0)
                dep = solution.second_departure_time.get(c, 1000)
                effective_dep = dep + 1
                graph[pos].append((arr, effective_dep, c, 'M_second'))

        # 3. N first positions (already allocated)
        for c, pos in solution.first_position.items():
            if c[0] in ('N1', 'N2'):
                arr = solution.arrival_time.get(c, 0)
                dep = solution.departure_time.get(c, 1000)
                effective_dep = dep + 1
                graph[pos].append((arr, effective_dep, c, 'N_first'))

        # 4. N second positions (if allocated)
        for c, pos in solution.second_position.items():
            if c[0] in ('N1', 'N2'):
                arr = solution.second_arrival_time.get(c, 0)
                dep = solution.second_departure_time.get(c, 1000)
                effective_dep = dep + 1
                graph[pos].append((arr, effective_dep, c, 'N_second'))

        return dict(graph)

    def _check_time_conflict(self, graph: Dict, pos: Tuple, arr: float, dep: float) -> bool:
        """
        Check if time interval [arr, dep) conflicts with existing containers at position.
        
        Conflict if: arr < existing_dep AND existing_arr < dep
        (i.e., intervals overlap)
        
        Args:
            graph: time window graph from _build_time_window_graph()
            pos: position tuple (yi, yj, yk)
            arr: arrival time (no C+1 buffer, raw)
            dep: departure time (no C+1 buffer, raw)
            
        Returns:
            True if conflict exists, False otherwise
        """
        if pos not in graph:
            return False

        for (w_arr, w_dep, _, _) in graph[pos]:
            # Overlap check: arr < w_dep AND w_arr < dep
            if arr < w_dep and w_arr < dep:
                return True
        return False

    def _check_lower_coverage(self, graph: Dict, lower_pos: Tuple,
                              arr: float, dep: float,
                              allow_empty: bool = False) -> bool:
        """
        Check if LOWER tier position has a container covering UPPER tier's entire time window.

        【v37】Delay model: check merged effective occupancy [w_arr+1, w_dep+1) covers upper [arr+1, dep+1).
        Multiple lower occupants are merged before checking.

        Args:
            graph: time window graph
            lower_pos: lower tier position (yi, yj, yk-1)
            arr: upper container arrival
            dep: upper container departure
            allow_empty: if True, allow lower position to be empty (will fix later)
                          if False, require lower position to have coverage (strict)

        Returns:
            True if lower position has coverage
            False if lower position is empty OR has container but no coverage
        """
        if lower_pos not in graph:
            return allow_empty  # Default False = strict checking

        # 【v37】Merge all time windows and check combined coverage (delay model)
        intervals = [(w_arr + 1, w_dep + 1) for (w_arr, w_dep, _, _) in graph[lower_pos]]
        intervals.sort()
        merged = []
        for s, e in intervals:
            if merged and s <= merged[-1][1] + 0.01:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))

        upper_eff_start = arr + 1
        upper_eff_end = dep + 1
        return any(s <= upper_eff_start + 0.01 and e >= upper_eff_end - 0.01 for s, e in merged)

    def _verify_lower_coverage(self, graph: Dict, lower_pos: Tuple,
                                arr: float, dep: float) -> bool:
        """
        Verify lower tier coverage (wrapper for _check_lower_coverage).
        
        Used during allocation to double-check coverage after graph updates.
        """
        return self._check_lower_coverage(graph, lower_pos, arr, dep)

    def _update_time_window_graph(self, graph: Dict, pos: Tuple,
                                  arr: float, dep: float,
                                  container: Tuple, pos_type: str):
        """
        Update time window graph after assigning a new container.
        
        Args:
            graph: time window graph (mutable dict)
            pos: position assigned to
            arr: arrival time (raw, no buffer)
            dep: departure time (raw, no buffer)
            container: container key (type, id)
            pos_type: 'M_first', 'M_second', 'N_first', 'N_second'
        """
        effective_dep = dep + 1
        graph.setdefault(pos, []).append((arr, effective_dep, container, pos_type))

    def _get_tier1_gaps(self, graph: Dict, pos: Tuple,
                          start_t: float, end_t: float) -> List[Tuple[float, float]]:
        """
        Get time gaps at tier-1 position for filling N containers.
        
        Args:
            graph: time window graph
            pos: tier-1 position (yi, yj, 1)
            start_t: earliest possible arrival
            end_t: latest possible departure
            
        Returns:
            List of (gap_start, gap_end) tuples where position is free
        """
        if pos not in graph:
            return [(start_t, end_t)]  # Entire interval is free

        # Sort time windows, find gaps
        windows = sorted(graph[pos])
        gaps = []
        current = start_t

        for w_arr, w_dep, _, _ in windows:
            if w_arr > current:
                gaps.append((current, w_arr))
            current = max(current, w_dep)

        if current < end_t:
            gaps.append((current, end_t))

        return gaps

    def _is_pos_occupied_by_m(self, solution, pos: Tuple, graph: Optional[Dict] = None) -> bool:
        """
        Check if position is occupied by M container (first or second position).
        
        M containers have LOCKED time windows that cannot be moved.
        N containers should NOT be assigned to positions occupied by M.
        
        Args:
            solution: current solution object
            pos: position to check
            graph: optional pre-built graph (to avoid rebuilding)
            
        Returns:
            True if position is occupied by any M container
        """
        if graph is None:
            graph = self._build_time_window_graph(solution)

        if pos not in graph:
            return False

        for (_, _, container, pos_type) in graph[pos]:
            if container[0] in ('M1', 'M2'):
                return True
        return False

    def _get_container_time_window(self, solution, container: Tuple) -> Tuple[float, float]:
        """
        Get container's time window [arrival, departure) from solution.
        
        Returns:
            (arrival_time, departure_time) without C+1 buffer
        """
        arr = solution.arrival_time.get(container, 0)
        dep = solution.departure_time.get(container, 1000)
        return arr, dep

    def _get_container_second_time_window(self, solution, container: Tuple) -> Tuple[float, float]:
        """
        Get container's SECOND position time window [arrival, departure).
        """
        arr = solution.second_arrival_time.get(container, 0)
        dep = solution.second_departure_time.get(container, 1000)
        return arr, dep

    def _count_position_occupancy(self, graph: Dict, pos: Tuple,
                                   start_t: float, end_t: float) -> int:
        """
        Count how many containers occupy position during [start_t, end_t).
        
        Used for conflict detection and resolution priority.
        """
        if pos not in graph:
            return 0

        count = 0
        for (w_arr, w_dep, _, _) in graph[pos]:
            if start_t < w_dep and w_arr < end_t:
                count += 1
        return count

    def _find_least_conflicting_position(self, candidates: List[Tuple],
                                          container, solution, graph: Dict) -> Optional[Tuple]:
        """
        Select position with minimum conflicts with UNASSIGNED containers.
        
        Strategy: prefer positions that have fewer conflicts with remaining containers
        to allocate, reducing need for future repairs.
        
        Args:
            candidates: list of (pos, score, tier, safety) tuples
            container: current container being allocated
            solution: current solution
            graph: current time window graph
            
        Returns:
            Best position tuple, or None if no candidates
        """
        if not candidates:
            return None

        best_pos = None
        best_conflict_score = float('inf')

        for pos, score, tier, safety in candidates:
            if safety == 'unsafe':
                continue  # Skip unsafe positions

            # Count how many unassigned containers would conflict with this position
            # (Simplified: just use current graph conflicts)
            conflicting = self._count_position_occupancy(
                graph, pos, 0, 1000  # Check full timeline
            )

            # Lower is better
            conflict_score = conflicting * 1000 + score

            if conflict_score < best_conflict_score:
                best_conflict_score = conflict_score
                best_pos = pos

        return best_pos
