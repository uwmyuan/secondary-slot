"""Stub for torch.distributions."""


class Categorical:
    def __init__(self, *a, **k):
        self.logits = a[0] if a else k.get("logits")

    def sample(self, *a, **k):
        return 0

    def log_prob(self, *a, **k):
        return 0.0

    def entropy(self):
        return 0.0
