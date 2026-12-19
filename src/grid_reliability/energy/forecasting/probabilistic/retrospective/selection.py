"""Predeclared method and QR penalty selection on partition **D** (E04A §7.2, §7.5)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.conformal import (
    E04B6_PINBALL_TOLERANCE_FACTOR,
    E04B6_SELECTION_PINBALL_TAUS,
    E04B6_WINKLER_NOMINAL_LEVEL,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
)


class MethodSelectionError(ValueError):
    """Partition-D metrics were missing, non-finite, or incomplete."""


class FrozenUncertaintyMethod(StrEnum):
    RBI = "residual_based_intervals"
    CONFORMAL = "block_conformal"
    QR_CHALLENGER = "ridge_quantile_regression_challenger"


@dataclass(frozen=True)
class MethodMetricSlice:
    mean_pinball_by_tau: dict[float, float]
    mean_winkler_80: float


@dataclass(frozen=True)
class MethodSelectionOutcome:
    frozen_method: FrozenUncertaintyMethod
    conformal_eligible: bool
    negative_conformal_disclosure: dict[str, object] | None
    selection_partition: str = "D"
    pinball_tolerance_factor: float = E04B6_PINBALL_TOLERANCE_FACTOR
    winkler_nominal_level: float = E04B6_WINKLER_NOMINAL_LEVEL


def require_selection_metrics(slice_: MethodMetricSlice, *, label: str) -> None:
    """Fail closed before method freeze when D slices are not comparable."""

    for tau in E04B6_SELECTION_PINBALL_TAUS:
        if tau not in slice_.mean_pinball_by_tau:
            raise MethodSelectionError(
                f"{label} pinball incomplete: missing τ={tau} "
                f"(required {E04B6_SELECTION_PINBALL_TAUS})."
            )
        value = slice_.mean_pinball_by_tau[tau]
        if not math.isfinite(value):
            raise MethodSelectionError(f"{label} pinball at τ={tau} is non-finite.")
    if not math.isfinite(slice_.mean_winkler_80):
        raise MethodSelectionError(f"{label} 80% Winkler is missing or non-finite.")


def select_frozen_uncertainty_method(
    rbi: MethodMetricSlice,
    conformal: MethodMetricSlice,
) -> MethodSelectionOutcome:
    """Apply D-E04-02: conformal only within RBI +2% pinball and not worse 80% Winkler."""

    require_selection_metrics(rbi, label="RBI")
    require_selection_metrics(conformal, label="conformal")

    pinball_ok = all(
        conformal.mean_pinball_by_tau[tau]
        <= rbi.mean_pinball_by_tau[tau] * E04B6_PINBALL_TOLERANCE_FACTOR
        for tau in E04B6_SELECTION_PINBALL_TAUS
    )
    winkler_ok = conformal.mean_winkler_80 <= rbi.mean_winkler_80
    eligible = pinball_ok and winkler_ok
    if eligible:
        return MethodSelectionOutcome(
            FrozenUncertaintyMethod.CONFORMAL,
            True,
            None,
        )
    disclosure = {
        "conformal_rejected": True,
        "pinball_within_tolerance": pinball_ok,
        "winkler_not_worse_than_rbi": winkler_ok,
        "rbi_pinball": {str(k): v for k, v in rbi.mean_pinball_by_tau.items()},
        "conformal_pinball": {str(k): v for k, v in conformal.mean_pinball_by_tau.items()},
        "rbi_winkler_80": rbi.mean_winkler_80,
        "conformal_winkler_80": conformal.mean_winkler_80,
    }
    return MethodSelectionOutcome(
        FrozenUncertaintyMethod.RBI,
        False,
        disclosure,
    )


def select_qr_penalties_per_tau(
    penalty_pinballs: Mapping[tuple[float, float], float],
) -> dict[float, float]:
    """Pick one penalty per τ with lowest partition-D mean pinball (ties → lowest penalty)."""

    chosen: dict[float, float] = {}
    for tau in APPROVED_QUANTILE_LEVELS:
        candidates = [
            (penalty, penalty_pinballs[(tau, penalty)])
            for penalty in QRIDGE_PENALTIES
            if (tau, penalty) in penalty_pinballs
            and math.isfinite(penalty_pinballs[(tau, penalty)])
        ]
        if not candidates:
            continue
        best_score = min(score for _, score in candidates)
        best_penalties = sorted(p for p, s in candidates if s == best_score)
        chosen[tau] = best_penalties[0]
    return chosen
