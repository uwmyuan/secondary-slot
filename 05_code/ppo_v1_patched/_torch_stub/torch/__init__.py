"""Minimal torch stub for OFFLINE verification of ppo.py logic.

This is NOT a real torch. It only provides enough symbols so that `import torch`
(and the symbols referenced at module/class level in ppo.py) succeed without a
CUDA/training-capable environment. The verification path (_verify_from_env /
six_metrics / post_repair / enforce_integer_time_grid) is pure Python and never
actually executes torch tensor math, so stubs that return None/0 are sufficient.

WARNING: never use this stub for real training. It only exists to let us load a
pickled YardEnvPPO and exercise the integer-grid / repair logic on a Windows box
without torch installed.
"""
import math as _math

# dtype-ish attributes (used as e.g. dtype=torch.float32 in code paths we never run)
bool = "bool"
float32 = "float32"
long = "long"
int64 = "int64"
float64 = "float64"


def manual_seed(*a, **k):
    return None


def cuda_is_available():
    return False


def is_available():
    return False


def no_grad():
    class _Ctx:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    return _Ctx()


def zeros(*a, **k):
    return None


def zeros_like(*a, **k):
    return None


def ones(*a, **k):
    return None


def tensor(*a, **k):
    return None


def as_tensor(*a, **k):
    return None


def from_numpy(x):
    return x


def arange(*a, **k):
    return None


def randn(*a, **k):
    return None


def randperm(*a, **k):
    return None


def cat(*a, **k):
    return None


def stack(*a, **k):
    return None


def flatten(*a, **k):
    return None


def clamp(*a, **k):
    return None


def exp(*a, **k):
    return None


def log(*a, **k):
    return None


def max(*a, **k):
    return None


def min(*a, **k):
    return None


def mean(*a, **k):
    return None


def sum(*a, **k):
    return None


def softmax(*a, **k):
    return None


def save(*a, **k):
    pass


def load(*a, **k):
    pass


class Tensor:
    pass


class device:
    def __init__(self, *a, **k):
        pass


class dtype:
    pass
