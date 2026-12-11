# -*- coding: utf-8 -*-
"""Bootstrap: stub `torch` so ppo.py (which defines YardEnvPPO) can import without
the real torch package. Only YardEnvPPO (pure data/env) is used by _local_search,
so the stub only needs nn.Module to exist at class-definition time."""
import sys, types

torch = types.ModuleType("torch")
class _Module:
    pass
torch.nn = types.ModuleType("torch.nn")
torch.nn.Module = _Module
torch.nn.functional = types.ModuleType("torch.nn.functional")
torch.distributions = types.ModuleType("torch.distributions")
torch.distributions.Categorical = object
torch.optim = types.ModuleType("torch.optim")
sys.modules["torch"] = torch
sys.modules["torch.nn"] = torch.nn
sys.modules["torch.nn.functional"] = torch.nn.functional
sys.modules["torch.distributions"] = torch.distributions
sys.modules["torch.optim"] = torch.optim

import _local_search
if __name__ == "__main__":
    _local_search.main()
