import logging
import random
import numpy as np

from data_loader import load_model_and_data
from ga_solver import GASolver
from output_generator import generate_report


logging.basicConfig(level=logging.WARNING)
np.random.seed(42)
random.seed(42)

model_info = load_model_and_data("model.py", "example_small.txt")
ga = GASolver(
    model_info=model_info,
    pop_size=20,
    generations=10,
    pc=0.8,
    pm=0.05,
    penalty_base=1e4,
    log_interval=10,
)

best_chrom, best_obj, best_viol, is_feasible = ga.run()
report_path = generate_report(model_info, best_chrom, "test_report.txt")
print(report_path)
print(best_obj, best_viol, is_feasible)
