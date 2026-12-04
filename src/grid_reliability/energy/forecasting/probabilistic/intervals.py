"""Empirical residual quantiles and central prediction intervals (E04A §7.1)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    PredictionInterval,
    PredictionIntervalSet,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.probabilistic.schema import validate_interval_set

MEDIAN_RESIDUAL_QUANTILE = 0.50


class IntervalConstructionError(ValueError):
    """Raised when empirical intervals cannot be formed."""


def empirical_quantile(sorted_values: Sequence[float], probability: float) -> float:
    """Linear interpolation on the empirical CDF (deterministic)."""

    if not 0.0 <= probability <= 1.0:
        raise ValueError("probability must lie in [0, 1].")
    if not sorted_values:
        raise IntervalConstructionError("Cannot take a quantile of an empty sample.")
    for value in sorted_values:
        if not math.isfinite(value):
            raise IntervalConstructionError("Residual sample must be finite.")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = probability * (len(sorted_values) - 1)
    lower_index = math.floor(position)
    upper_index = math.ceil(position)
    if lower_index == upper_index:
        return float(sorted_values[lower_index])
    weight = position - lower_index
    low = sorted_values[lower_index]
    high = sorted_values[upper_index]
    return float(low + weight * (high - low))


def central_interval_endpoints(
    location_mw: float,
    residual_sample: Sequence[float],
    nominal_level: float,
) -> tuple[float, float]:
    """Central empirical interval: separate residual quantiles (asymmetric around location)."""

    if nominal_level not in APPROVED_CENTRAL_INTERVAL_LEVELS:
        raise ValueError(f"Unsupported nominal level {nominal_level}.")
    if not math.isfinite(location_mw):
        raise IntervalConstructionError("Location forecast must be finite.")
    ordered = tuple(sorted(residual_sample))
    tail = (1.0 - nominal_level) / 2.0
    lower_offset = empirical_quantile(ordered, tail)
    upper_offset = empirical_quantile(ordered, 1.0 - tail)
    return location_mw + lower_offset, location_mw + upper_offset


def predictive_median_from_residuals(
    point_forecast_mw: float,
    residual_sample: Sequence[float],
) -> float:
    """Marginal median: point forecast plus the empirical median residual."""

    ordered = tuple(sorted(residual_sample))
    return point_forecast_mw + empirical_quantile(ordered, MEDIAN_RESIDUAL_QUANTILE)


@dataclass(frozen=True)
class ResidualLocationDiagnostic:
    """Explicit bias of the point forecast relative to residual-based intervals."""

    point_forecast_mw: float
    predictive_median_mw: float
    median_residual_mw: float
    point_below_central_fifty: bool
    point_above_central_fifty: bool
    mean_residual_mw: float


def residual_location_diagnostic(
    point_forecast_mw: float,
    residual_sample: Sequence[float],
    interval_set: PredictionIntervalSet,
) -> ResidualLocationDiagnostic:
    """Summarise systematic residual bias without altering intervals or the point forecast."""

    ordered = tuple(sorted(residual_sample))
    if not ordered:
        raise IntervalConstructionError("Residual sample is empty.")
    median_residual = empirical_quantile(ordered, MEDIAN_RESIDUAL_QUANTILE)
    predictive_median = point_forecast_mw + median_residual
    central = next(item for item in interval_set.intervals if item.nominal_level == 0.50)
    return ResidualLocationDiagnostic(
        point_forecast_mw,
        predictive_median,
        median_residual,
        point_forecast_mw < central.lower_mw,
        point_forecast_mw > central.upper_mw,
        math.fsum(ordered) / len(ordered),
    )


def residual_based_interval_set(
    target: ProbabilisticTarget,
    location_mw: float,
    residual_sample: Sequence[float],
) -> PredictionIntervalSet:
    """Build central 50/80/90 intervals from a calibration pool."""

    predictive_median = predictive_median_from_residuals(location_mw, residual_sample)
    intervals: list[PredictionInterval] = []
    for level in APPROVED_CENTRAL_INTERVAL_LEVELS:
        lower_mw, upper_mw = central_interval_endpoints(location_mw, residual_sample, level)
        intervals.append(PredictionInterval(level, lower_mw, upper_mw))
    interval_set = PredictionIntervalSet(target, tuple(intervals), location_mw, predictive_median)
    validate_interval_set(interval_set)
    return interval_set


def residual_quantiles_for_pinball(
    residual_sample: Sequence[float],
    levels: Sequence[float],
) -> tuple[float, ...]:
    """Map a residual pool to marginal quantile offsets at ``location + q(τ)``."""

    ordered = tuple(sorted(residual_sample))
    return tuple(empirical_quantile(ordered, level) for level in levels)
