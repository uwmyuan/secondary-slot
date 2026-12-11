#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reusable CPLEX solve driver for the rail-water container-yard MIP.

This is the CPLEX replacement for run_gurobi_solve.py. The mathematical model
is unchanged: the active objective is canonical minimize D + 20*F and the old
per-variant upper bound (Funcctrl) is removed exactly as in the Gurobi driver.

Solver interface
----------------
CPLEX Studio 12.6.1 is invoked through Pyomo's executable-shell interface
``SolverFactory("cplex")``. There is no Python ``cplex`` binding for Python
3.12 here, so the direct/persistent interfaces are unavailable.

Option spelling matters: Pyomo translates a generic ``time_limit`` option into
``set time limit <t>``, which CPLEX 12.6.1 rejects. This driver uses the
CPLEX-native spelling ``timelimit``, producing ``set timelimit <t>``.

No-overwrite rule: output is written to
``<dat>.cplex_solve_tl<TL>.yml`` and an existing file is refused.

Usage
-----
  python run_cplex_solve.py <model.py> <instance.dat> [TimeLimitSeconds]
"""
import os
import sys
import time
import importlib.util
from pyomo.environ import SolverFactory, Objective, Constraint, minimize, value

REPO = os.path.dirname(os.path.abspath(__file__))
CPLEX_BIN = r"C:\Program Files\IBM\ILOG\CPLEX_Studio1261\cplex\bin\x64_win64"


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

    if CPLEX_BIN not in os.environ.get("PATH", ""):
        os.environ["PATH"] = CPLEX_BIN + os.pathsep + os.environ.get("PATH", "")

    opt = SolverFactory("cplex")
    if not opt.available(False):
        raise SystemExit("CPLEX_UNAVAILABLE: check PATH and CPLEX Studio installation")

    model = load_model(model_path)

    # PATCH 2026-12-04: in these AbstractModels, the second assignment to the
    # name NewObj is a CONSTRAINT that links D to the sum of all container
    # distances. The old driver deleted it and replaced it with an objective,
    # which let D collapse to 0. Preserve the constraint and use a distinct
    # objective name. No constraint is added or removed.
    comp = model.component("NewObj")
    if comp is not None and comp.ctype is not Constraint:
        model.del_component("NewObj")
    model.CanonicalObj = Objective(expr=model.D + 20 * model.F, sense=minimize)
    for cname in ("Funcctrl",):
        if model.component(cname) is not None:
            model.del_component(cname)

    inst = model.create_instance(dat_path)

    tee = os.environ.get("CPLEX_TEE", "0") == "1"
    # PATCH 2026-12-03: CPLEX's internal limit must be shorter than the runner's
    # external wall-clock budget, otherwise the subprocess is killed before
    # CPLEX can flush its log and write the solution file.
    fraction = float(os.environ.get("CPLEX_SOLVER_TIME_FRACTION", "0.9"))
    solver_tl = max(1.0, tl * fraction)
    # CPLEX 12.6.1 CLI has no 'set mip emphasis'; auto threads are controlled
    # by CPLEX_THREADS, with 0 meaning CPLEX chooses all available threads.
    threads = os.environ.get("CPLEX_THREADS", "1")
    options = {"timelimit": solver_tl, "mipgap": 0.0, "threads": threads}
    t0 = time.time()
    res = opt.solve(inst, tee=tee, options=options)
    wall = time.time() - t0

    def val(c, default=None):
        try:
            return value(getattr(inst, c))
        except Exception:
            return default

    D = val("D")
    F = val("F")
    Fmax = val("Fmax")
    Fmin = val("Fmin")
    obj = val("CanonicalObj")
    term = str(res.solver.termination_condition)
    status = str(res.solver.status)

    out = f"{dat_path}.cplex_solve_tl{int(tl)}.yml"
    if os.path.exists(out):
        raise FileExistsError(f"REFUSED_EXISTING: {out}")

    print("=" * 60)
    print(f"solver : CPLEX 12.6.1 via Pyomo cplex shell")
    print(f"model  : {model_path}")
    print(f"dat    : {dat_path}")
    print(f"wall_time_s = {wall:.2f}   external_budget = {tl}   solver_timelimit = {solver_tl}")
    print(f"termination_condition = {term}   status = {status}")
    print(f"D = {D}")
    print(f"F = {F}   (Fmax={Fmax}, Fmin={Fmin})")
    print(f"D + 20*F = {obj}")
    print("=" * 60)

    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            f"solver: CPLEX 12.6.1 (Pyomo cplex shell)\n"
            f"model: {model_path}\n"
            f"dat: {dat_path}\n"
            f"wall_time_s: {wall:.2f}\n"
            f"external_budget_s: {tl}\n"
            f"solver_timelimit_s: {solver_tl}\n"
            f"mipgap: 0.0\n"
            f"threads: {threads}\n"
            f"termination_condition: {term}\n"
            f"solver_status: {status}\n"
            f"D: {D}\n"
            f"F: {F}\n"
            f"Fmax: {Fmax}\n"
            f"Fmin: {Fmin}\n"
            f"Dplus20F: {obj}\n"
        )
    print("wrote", out)


if __name__ == "__main__":
    main()
