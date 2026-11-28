"""Point-forecast error definitions with explicit undefined values.

Errors are ``forecast - actual``, so a positive bias means over-forecasting. A ratio with
a zero denominator is ``None`` with a reason: no epsilon is added and nothing is skipped.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# Half-hours in a week: one MASE scale per series, shared by both horizons.
MASE_SEASON = 336
# Denominators at or below this (MW) are treated as zero; it absorbs float summing noise.
ZERO_MW = 1e-9


@dataclass(frozen=True)
class PointErrors:
    count: int
    mae: float
    rmse: float
    bias: float


@dataclass(frozen=True)
class Ratio:
    value: float | None
    reason: str | None = None


def point_errors(actual: Sequence[float], forecast: Sequence[float]) -> PointErrors:
    """Every actual needs a finite forecast; pairs are never dropped."""

    if len(actual) != len(forecast):
        raise ValueError("actual and forecast must have the same length.")
    if not actual:
        raise ValueError("Errors are undefined without any observations.")
    _require_finite(actual)
    _require_finite(forecast)
    errors = [predicted - observed for observed, predicted in zip(actual, forecast, strict=True)]
    count = len(errors)
    return PointErrors(
        count,
        math.fsum(abs(e) for e in errors) / count,
        math.sqrt(math.fsum(e * e for e in errors) / count),
        math.fsum(errors) / count,
    )


def seasonal_naive_scale(training: Sequence[float], season: int = MASE_SEASON) -> Ratio:
    """MASE denominator: in-sample mean absolute seasonal difference.

    ``training`` must be contiguous and contain only values published by the fit cutoff.
    """

    if season < 1:
        raise ValueError("season must be positive.")
    _require_finite(training)
    if len(training) <= season:
        return Ratio(None, "TRAINING_SHORTER_THAN_SEASON")
    differences = [abs(b - a) for a, b in zip(training, training[season:], strict=False)]
    scale = math.fsum(differences) / len(differences)
    if scale <= ZERO_MW:
        return Ratio(None, "ZERO_SCALE")
    return Ratio(scale)


def ratio(numerator: float, denominator: float | None) -> Ratio:
    """MASE, relative MAE and normalised errors."""

    if denominator is None:
        return Ratio(None, "UNDEFINED_DENOMINATOR")
    _require_finite((numerator, denominator))
    if denominator < 0:
        raise ValueError("A denominator cannot be negative.")
    if denominator <= ZERO_MW:
        return Ratio(None, "ZERO_DENOMINATOR")
    return Ratio(numerator / denominator)


def mean_of_defined(values: Sequence[Ratio]) -> Ratio:
    """Unweighted mean across series; undefined if any member is undefined.

    Averaging only the defined members would change which series a summary describes.
    """

    if not values:
        return Ratio(None, "NO_VALUES")
    defined = [item.value for item in values if item.value is not None]
    if len(defined) != len(values):
        return Ratio(None, f"UNDEFINED_MEMBERS:{len(values) - len(defined)}")
    return Ratio(math.fsum(defined) / len(defined))


def _require_finite(values: Sequence[float]) -> None:
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Values must be finite.")
