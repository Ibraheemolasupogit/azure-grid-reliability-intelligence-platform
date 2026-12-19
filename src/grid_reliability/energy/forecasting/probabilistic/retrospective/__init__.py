"""Leakage-safe retrospective probabilistic benchmark (E04B.6).

Checkpoint, receipt, selection, and high-demand helpers are importable without forecasting
extras. Orchestration lives in :mod:`runner` (NumPy / SciPy / sklearn).
"""

from __future__ import annotations

from typing import Any

from grid_reliability.energy.forecasting.probabilistic.retrospective.checkpoint import (
    CheckpointState,
    load_checkpoint,
    write_checkpoint,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.high_demand import (
    HIGH_DEMAND_QUANTILE,
    high_demand_threshold_mw,
    is_high_demand_point,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.receipt import (
    RECEIPT_NAME,
    RECEIPT_SCHEMA,
    build_retrospective_receipt,
    verify_retrospective_receipt,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.selection import (
    FrozenUncertaintyMethod,
    MethodSelectionOutcome,
    select_frozen_uncertainty_method,
    select_qr_penalties_per_tau,
)

__all__ = [
    "HIGH_DEMAND_QUANTILE",
    "RECEIPT_NAME",
    "RECEIPT_SCHEMA",
    "CheckpointState",
    "FrozenUncertaintyMethod",
    "MethodSelectionOutcome",
    "RetrospectiveRunConfig",
    "RetrospectiveRunSummary",
    "build_retrospective_receipt",
    "high_demand_threshold_mw",
    "is_high_demand_point",
    "load_checkpoint",
    "run_retrospective_benchmark",
    "select_frozen_uncertainty_method",
    "select_qr_penalties_per_tau",
    "verify_retrospective_receipt",
    "write_checkpoint",
]

_LAZY_RUNNER_EXPORTS = frozenset(
    {
        "RetrospectiveRunConfig",
        "RetrospectiveRunSummary",
        "run_retrospective_benchmark",
    }
)


def __getattr__(name: str) -> Any:
    if name == "runner":
        import importlib

        return importlib.import_module(
            "grid_reliability.energy.forecasting.probabilistic.retrospective.runner"
        )
    if name in _LAZY_RUNNER_EXPORTS:
        from grid_reliability.energy.forecasting.probabilistic.retrospective import (
            runner as _runner,
        )

        return getattr(_runner, name)
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    return sorted({*globals().keys(), *__all__, "runner"})
