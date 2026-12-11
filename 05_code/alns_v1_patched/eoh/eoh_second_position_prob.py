"""
EoH problem definition: evolve a "second-position joint assignment" heuristic.

This is the single biggest lever for closing the ALNS<->Gurobi gap (see
MODIFICATION_PLAN_20260720.md, Phase 1 / Section 6). Gurobi decides all 22
second positions synchronously so every tier-2 container gets tier-1 coverage;
ALNS does it post-hoc and runs out of coverage. EoH evolves a heuristic that
assigns M1/M2 second positions to minimise C24 gaps.

Run with:  python eoh_second_position_prob.py   (builds + offline dry-run, no LLM)
           python run_eoh.py                     (needs a reachable LLM endpoint)
"""
import copy
import importlib.util
import os

# --- wire to the project's real objects (edit paths if layout differs) ---
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

def _load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# Lazy imports so a missing project file does not break `import` of this module.
def _get_project():
    data = _load_module("data_loader", "data_loader.py")
    return data

TEMPLATE = '''
def assign_second_positions(sol, data):
    """Given first-position solution `sol`, return a patched `sol` that assigns
    M1/M2 second positions to cover C24 vertical-stacking gaps.

    Hard rules to respect (do NOT invent new ones):
      - C4: N1 at rail first position  -> NO second position
      - C6: N2 at port first position  -> NO second position
      - C21: a position cannot be occupied by two containers at the same time
      - C23: no two operations in the same stack at the same instant
      - C24 (delayed model): for a tier>=2 container, the merged lower effective
             occupancy [arr_l+1, dep_l+1) must fully contain the upper
             effective occupancy [arr+1, dep+1).

    Available: sol.first_pos / sol.arr / sol.dep / sol.second_pos,
               data.M1, data.M2, yard topology.
    Return the (modified) sol object.
    """
    # >>> evolution start point (LLM explores/mutates this body) <<<
    for c in list(getattr(data, "M1", [])) + list(getattr(data, "M2", [])):
        if getattr(c, "second_pos", None) is None:
            # heuristic placeholder: try to place a second position in the same
            # stack that covers an upper tier-2 gap without breaking C21/C23
            pass
    return sol
'''


class SecondPosProblem:
    """EoH BaseProblem-compatible interface (duck-typed; no hard import needed)."""

    def __init__(self):
        self.template_program = TEMPLATE
        self.task_description = (
            "Evolve a heuristic that assigns M1/M2 second positions to minimize "
            "C24 vertical-stacking gaps while respecting C4/C6/C21/C23."
        )

    # ---- helpers (replace with project's real ConstraintChecker if available) ----
    @staticmethod
    def count_c24_gaps(sol, data):
        """Count C24 gaps using the +1 delayed occupancy model."""
        # Placeholder: count tier-2 containers whose lower merged coverage does
        # not contain their own [arr+1, dep+1). Wire to constraints.py /
        # main.py:_detect_c24_gaps for the authoritative count.
        gaps = 0
        for c in _iter_containers(sol):
            if getattr(c, "tier", 1) >= 2 and getattr(c, "lower_cover_ok", False) is False:
                gaps += 1
        return gaps

    @staticmethod
    def compute_F(sol, data):
        """Yard balance diff Fmax - Fmin (tolerance 2)."""
        # Wire to constraints.py:check_yard_balance_constraint for the real value.
        return max(0, getattr(sol, "F", 0))

    @staticmethod
    def compute_D(sol, data):
        """Total transport distance D."""
        return float(getattr(sol, "D", 0.0))

    def evaluate_program(self, program_str, callable_func):
        """Lower fitness is better. Return None to reject."""
        try:
            data = _get_project()
            sol = data.load_sample_solution() if hasattr(data, "load_sample_solution") \
                  else getattr(data, "SAMPLE_SOL", None)
            if sol is None:
                # cannot evaluate without a real sample -> treat as neutral
                return 0.0
            sol2 = copy.deepcopy(sol)
            sol2 = callable_func(sol2, data)
            gaps = self.count_c24_gaps(sol2, data)
            F = self.compute_F(sol2, data)
            D = self.compute_D(sol2, data)
            return float(1000 * gaps + 100 * max(0, F - 2) + 0.01 * D)
        except Exception:
            return None


def _iter_containers(sol):
    for attr in ("containers", "all_containers", "boxes"):
        val = getattr(sol, attr, None)
        if val:
            return val
    return []


if __name__ == "__main__":
    # Offline dry-run: build the problem, confirm template compiles & evaluates.
    prob = SecondPosProblem()
    namespace = {}
    exec(prob.template_program, namespace)
    fn = namespace.get("assign_second_positions")
    fit = prob.evaluate_program(prob.template_program, fn)
    print("[dry-run] template imported OK; fitness =", fit)
    print("[dry-run] NOTE: wire _get_project()/_iter_containers()/count_c24_gaps() "
          "to the real Solution/DataLoader before running EoH with an LLM endpoint.")
