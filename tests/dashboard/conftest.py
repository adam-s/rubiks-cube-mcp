"""Shared dashboard test fixtures.

The dashboard's `RunRegistry` is a process-singleton (instantiated at
module load in `dashboard.api`). Without a per-test reset, a run handle
registered in one test leaks into the next; failures become
order-dependent (`pytest -x` vs full suite produce different outcomes).
This autouse fixture clears the registry around every dashboard test so
isolation is uniform across the directory.
"""

from __future__ import annotations

import pytest
from dashboard import api as api_mod


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()
