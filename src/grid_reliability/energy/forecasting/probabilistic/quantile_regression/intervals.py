"""Central prediction intervals from marginal quantiles (E04A §7.3)."""

from __future__ import annotations

from collections.abc import Sequence

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    APPROVED_QUANTILE_LEVELS,
    PredictionInterval,
    PredictionIntervalSet,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.probabilistic.schema import validate_interval_set


def _quantile_at(levels: Sequence[float], values: Sequence[float], tau: float) -> float:
    if abs(levels[0] - tau) < 1e-12:
        return float(values[0])
    for left_tau, left_val, right_tau, right_val in zip(
        levels, values, levels[1:], values[1:], strict=False
    ):
        if left_tau <= tau <= right_tau:
            if right_tau == left_tau:
                return float(left_val)
            weight = (tau - left_tau) / (right_tau - left_tau)
            return float(left_val + weight * (right_val - left_val))
    raise ValueError(f"tau {tau} outside quantile grid.")


_CENTRAL_TAU_BOUNDS: dict[float, tuple[float, float]] = {
    0.50: (0.25, 0.75),
    0.80: (0.10, 0.90),
    0.90: (0.05, 0.95),
}


def central_intervals_from_quantiles(
    target: ProbabilisticTarget,
    quantiles_mw: Sequence[float],
    *,
    point_forecast_mw: float | None = None,
) -> PredictionIntervalSet:
    """Build nested 50/80/90% intervals from the seven approved marginal quantiles."""

    if len(quantiles_mw) != len(APPROVED_QUANTILE_LEVELS):
        raise ValueError("quantiles_mw must match APPROVED_QUANTILE_LEVELS.")
    levels = APPROVED_QUANTILE_LEVELS
    predictive_median = _quantile_at(levels, quantiles_mw, 0.50)
    point = (
        float(point_forecast_mw)
        if point_forecast_mw is not None
        else _quantile_at(levels, quantiles_mw, 0.50)
    )
    intervals: list[PredictionInterval] = []
    for nominal in APPROVED_CENTRAL_INTERVAL_LEVELS:
        low_tau, high_tau = _CENTRAL_TAU_BOUNDS[nominal]
        intervals.append(
            PredictionInterval(
                nominal,
                _quantile_at(levels, quantiles_mw, low_tau),
                _quantile_at(levels, quantiles_mw, high_tau),
            )
        )
    interval_set = PredictionIntervalSet(target, tuple(intervals), point, predictive_median)
    validate_interval_set(interval_set)
    return interval_set
