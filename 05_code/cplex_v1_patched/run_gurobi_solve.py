#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Reusable Gurobi solve driver for the rail-water container-yard MIP.

Why this script exists
----------------------
The model files under exact/ are Pyomo AbstractModels. Only some variants
(model.py, modelbig.py) declare an active objective (minimize D + 20*F);
modelbig1.py has the objective commented out. This driver loads ANY of them,
guarantees the canonical objective (minimize total distance D + 20 * workload
range F), relaxes the per-variant D+20F upper-bound constraint (so we recover
the true global optimum rather than a capped one), and solves.

It NEVER overwrites existing results*.yml (history-preservation rule): output
is written to <dat>.gurobi_solve_tl<TL>.yml.

Usage
-----
  python run_gurobi_solve.py <model.py> <instance.dat> [TimeLimitSeconds]

Example
-------
  python run_gurobi_solve.py exact/model.py example_small2.dat 120
  python run_gurobi_solve.py exact/modelbig.py example_bigger2.dat 3600
"""
import sys, time, importlib.util, os
from pyomo.environ import SolverFactory, Objective, minimize, value

REPO = os.path.dirname(os.path.abspath(__file__))


def load_model(path):
    spec = importlib.util.spec_from_file_location("loaded_model", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.model


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    model_path = sys.argv[1]
    dat_path = sys.argv[2]
    tl = float(sys.argv[3]) if len(sys.argv) > 3 else 300.0

    model = load_model(model_path)

    # 1) Guarantee canonical objective: minimize D + 20*F
    if model.component("NewObj") is not None:
        model.del_component("NewObj")
    model.NewObj = Objective(expr=model.D + 20 * model.F, sense=minimize)

    # 2) Relax per-variant D+20F upper bound so we get the true optimum
    for cname in ("Funcctrl",):
        if model.component(cname) is not None:
            model.del_component(cname)

    # 3) Build instance
    inst = model.create_instance(dat_path)

    # 4) Solve
    opt = SolverFactory("gurobi")
    t0 = time.time()
    res = opt.solve(
        inst,
        tee=False,
        options={"TimeLimit": tl, "MIPGap": 0.0, "Threads": 0, "OutputFlag": 0},
    )
    wall = time.time() - t0

    # 5) Extract metrics
    def val(c, default=None):
        try:
            return value(getattr(inst, c))
        except Exception:
            return default

    D = val("D")
    F = val("F")
    Fmax = val("Fmax")
    Fmin = val("Fmin")
    obj = val("NewObj")

    print("=" * 60)
    print(f"model : {model_path}")
    print(f"dat   : {dat_path}")
    print(f"wall_time_s = {wall:.2f}   TimeLimit = {tl}")
    print(f"D = {D}")
    print(f"F = {F}   (Fmax={Fmax}, Fmin={Fmin})")
    print(f"D + 20*F = {obj}")
    print("=" * 60)

    out = f"{dat_path}.gurobi_solve_tl{int(tl)}.yml"
    with open(out, "w", encoding="utf-8") as f:
        f.write(
            f"model: {model_path}\n"
            f"dat: {dat_path}\n"
            f"wall_time_s: {wall:.2f}\n"
            f"D: {D}\n"
            f"F: {F}\n"
            f"Fmax: {Fmax}\n"
            f"Fmin: {Fmin}\n"
            f"Dplus20F: {obj}\n"
        )
    print("wrote", out)


if __name__ == "__main__":
    main()
