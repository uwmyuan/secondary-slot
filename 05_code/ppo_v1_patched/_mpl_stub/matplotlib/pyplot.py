"""Minimal matplotlib.pyplot stub (no-op) for offline verification."""


class _Axes:
    def plot(self, *a, **k):
        return []

    def set_ylabel(self, *a, **k):
        pass

    def set_xlabel(self, *a, **k):
        pass

    def set_title(self, *a, **k):
        pass

    def set_ylim(self, *a, **k):
        pass

    def set_xlim(self, *a, **k):
        pass

    def legend(self, *a, **k):
        pass

    def axvline(self, *a, **k):
        pass


class _Figure:
    pass


def subplots(*a, **k):
    nrows = k.get("nrows", 1)
    ncols = k.get("ncols", 1)
    if nrows > 1 or ncols > 1:
        return _Figure(), (_Axes(), _Axes())
    return _Figure(), _Axes()


def figure(*a, **k):
    return _Figure()


def plot(*a, **k):
    return []


def savefig(*a, **k):
    pass


def close(*a, **k):
    pass


def tight_layout(*a, **k):
    pass


def show(*a, **k):
    pass
