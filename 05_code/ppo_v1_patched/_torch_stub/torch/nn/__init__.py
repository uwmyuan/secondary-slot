"""Stub for torch.nn (only the symbols ppo.py references at class-def level)."""


class Module:
    def __init__(self, *a, **k):
        pass

    def parameters(self):
        return []

    def to(self, *a, **k):
        return self

    def train(self, *a, **k):
        pass

    def eval(self, *a, **k):
        pass

    def state_dict(self, *a, **k):
        return {}

    def load_state_dict(self, *a, **k):
        return None

    def __call__(self, *a, **k):
        return None


class Parameter:
    def __init__(self, *a, **k):
        pass


class Linear(Module):
    pass


class Sequential(Module):
    pass


class ModuleList(Module):
    pass


class ReLU(Module):
    pass


class Conv2d(Module):
    pass


class Flatten(Module):
    pass


class AdaptiveAvgPool2d(Module):
    pass


class ParameterList(Module):
    pass
