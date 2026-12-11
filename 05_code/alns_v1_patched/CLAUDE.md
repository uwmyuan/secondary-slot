# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

ALNS-based optimization system for container port-rail intermodal scheduling. Assigns yard slot positions and operation times for four container types: N1 (import, to allocate), N2 (export, to allocate), M1 (stored import), M2 (stored export). Minimizes total transport distance while maximizing yard workload balance.

## Running the Solver

```bash
python main.py --data example6C.dat --iterations 100 --destroy_count 5
```

CLI arguments: `--data` (input .dat file), `--iterations` (ALNS iterations, default 500), `--no_gurobi` (disable Gurobi warm-start).

Results saved to `results/<timestamp>/` containing `alns_result.txt`, `formula_check.txt`, and `gantt.png`.

There are also PowerShell convenience scripts: `run_alns.ps1`, `run_smart.ps1`, `run_v2.ps1`, `run_v3.ps1`, etc.

## Architecture

### Mixin-Based ALNS Class Hierarchy

The solver uses a layered mixin architecture:

- **`ContainerSchedulingALNS`** (`container_scheduling/alns/algorithm.py`) — base class inheriting from ~12 core mixins in `container_scheduling/alns/core/`: `YardBalanceMixin`, `SecondPositionMixin`, `StackingRepairMixin`, `InitializationMixin`, `CleanupMixin`, `PositionRepairMixin`, `TimeRepairMixin`, `SelectionMixin`, `DestroyOpsMixin`, `RepairOpsMixin`, `GurobiInspiredRepairMixin`, `ConstraintValidatorsMixin`, `MetricsMixin`

- **`EnhancedALNS`** (`container_scheduling/alns/algorithm_enhanced.py`) — extends base with ~13 enhanced mixins in `container_scheduling/alns/enhanced/`: `StackingFixesMixin` (largest, 3491 lines), `MovementMixin`, `PositionFixesMixin`, `SecondPositionMixin`, `BalanceFixesMixin`, `TimeFixesMixin`, `DestroyOpsMixin`, `RepairOpsMixin`, `GurobiStyleMixin`, `TimeWindowGraphMixin`, `ConstraintAwareNAllocMixin`, `StackingSafeAllocMixin`, `ConflictResolutionMixin`, `ConstraintAwareOperatorsMixin`, `CscAllocatorMixin`

### Main Pipeline (main.py)

1. `DataLoader` parses .dat file
2. `EnhancedALNS` instance created
3. `SmartAllocator` generates initial feasible solution
4. `ConstraintChecker` validates initial solution
5. Gurobi-style global rebuild (clear N first positions, M second positions, reallocate)
6. Constraint-aware N allocation
7. Time repair → stacking safety repair → conflict resolution
8. Joint M1/M2 second position allocation
9. Iterative strict stacking repair loop (up to 20 rounds)
10. Post-processing: fill stacking gaps, operator-based constraint fixing
11. Final validation and report generation

### Key Data Structures

- **`Solution`** (`solution.py`): holds `first_position`, `second_position`, `arrival_time`, `departure_time`, `second_arrival_time`, `second_departure_time`, `container_type_map`, `transport_distance`
- Container IDs are tuples: `('N1', 1)`, `('M2', 3)`
- Positions are 3-tuples `(yard_id, stack, tier)` where yard_id 1-4 = port, 5+ = rail

### Constraint Categories (27 constraints)

- Position assignment (1-2): allocation and ratio (λ1, λ2)
- Second position (3-6): second slot rules
- Time windows (7-20): arrival/departure via `t_arr = A + C + d_src/v + C`, `t_dep = L - C - 1 - d_dst/v`
- Position state (21-27): vertical stacking, capacity, simultaneous operation exclusion, yard balance (Fmax - Fmin ≤ 1)

## Key Modules

| Module | Role |
|---|---|
| `main.py` (1687 lines) | Entry point, orchestrates full pipeline |
| `constraints.py` (1462 lines) | `ConstraintChecker` — validates all 27 constraints |
| `smart_allocator.py` (817 lines) | `SmartAllocator` — greedy initial solution |
| `solution.py` | `Solution` data class |
| `data_loader.py` | `DataLoader` — parses .dat files |
| `generate_gantt.py` | Gantt chart visualization |
| `container_scheduling/alns/operators/` | ALNS destroy/repair operators and adaptive selector |
| `operators/` | Standalone constraint-fix operators (stacking, yard balance, export ratio, position conflict, second position) |
| `utils/` | Reporting, stacking check, formula verification |
| `exact/model.py` | Gurobi exact solver for benchmarking (57K lines) |

## Conventions

- No formal test framework — ad-hoc test/debug scripts (`test_*.py`, `check_*.py`, `debug_*.py`, `verify_*.py`, `fix_*.py`)
- No dependency management (no requirements.txt, pyproject.toml) — uses conda environment with matplotlib and optional gurobipy
- Documentation and analysis files are primarily in Chinese
- Mixin pattern: each concern (stacking, balance, time, etc.) is a separate mixin class, composed via inheritance into the main algorithm classes