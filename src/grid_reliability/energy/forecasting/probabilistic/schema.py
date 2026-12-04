"""Schema validation for probabilistic forecast payloads (finite values, order, bounds)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    APPROVED_QUANTILE_LEVELS,
    ForecastSeries,
    PredictionInterval,
    PredictionIntervalSet,
    QuantileForecast,
)

TAIL_TOLERANCE_PP = 1e-9
CENTRAL_FIFTY_LEVEL = 0.50


class ProbabilisticSchemaError(ValueError):
    """Raised when a probabilistic payload fails structural or physical checks."""


def validate_finite(values: Sequence[float], *, context: str) -> None:
    for index, value in enumerate(values):
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ProbabilisticSchemaError(f"{context}[{index}] is not a finite number: {value!r}.")


def validate_quantile_monotone(
    levels: Sequence[float],
    quantiles_mw: Sequence[float],
    *,
    context: str = "quantiles",
) -> None:
    validate_finite(quantiles_mw, context=context)
    if len(levels) != len(quantiles_mw):
        raise ProbabilisticSchemaError(f"{context} length does not match the level grid.")
    previous = float("-inf")
    for level, value in zip(levels, quantiles_mw, strict=True):
        if not math.isfinite(level) or level <= 0.0 or level >= 1.0:
            raise ProbabilisticSchemaError(f"Invalid probability level {level}.")
        if value < previous:
            raise ProbabilisticSchemaError(
                f"{context} are not non-decreasing across levels (crossing at τ={level})."
            )
        previous = value


def validate_interval_endpoints(
    nominal_level: float,
    lower_mw: float,
    upper_mw: float,
) -> None:
    """Finite ordered endpoints only; does not relate bounds to the point forecast."""

    validate_finite((lower_mw, upper_mw), context="interval")
    if nominal_level not in APPROVED_CENTRAL_INTERVAL_LEVELS:
        raise ProbabilisticSchemaError(f"Unsupported interval level {nominal_level}.")
    if lower_mw > upper_mw + TAIL_TOLERANCE_PP:
        raise ProbabilisticSchemaError(
            f"Central {nominal_level:.0%} interval is not ordered: "
            f"lower={lower_mw}, upper={upper_mw}."
        )
    if upper_mw - lower_mw < 0.0:
        raise ProbabilisticSchemaError("Interval width is negative.")


def validate_central_interval(
    nominal_level: float,
    lower_mw: float,
    median_mw: float,
    upper_mw: float,
) -> None:
    """Backward-compatible wrapper: ``median_mw`` must lie inside the band."""

    validate_interval_endpoints(nominal_level, lower_mw, upper_mw)
    if lower_mw > median_mw + TAIL_TOLERANCE_PP or median_mw > upper_mw + TAIL_TOLERANCE_PP:
        raise ProbabilisticSchemaError(
            f"Central {nominal_level:.0%} interval does not contain median {median_mw}."
        )


def validate_interval_set(interval_set: PredictionIntervalSet) -> None:
    """Nest intervals, keep predictive median inside 50%; point forecast may lie outside."""

    validate_finite(
        (interval_set.point_forecast_mw, interval_set.predictive_median_mw),
        context="forecasts",
    )
    by_level = {item.nominal_level: item for item in interval_set.intervals}
    for item in interval_set.intervals:
        validate_interval_endpoints(item.nominal_level, item.lower_mw, item.upper_mw)
    central = by_level[CENTRAL_FIFTY_LEVEL]
    median = interval_set.predictive_median_mw
    below = central.lower_mw > median + TAIL_TOLERANCE_PP
    above = median > central.upper_mw + TAIL_TOLERANCE_PP
    if below or above:
        raise ProbabilisticSchemaError(
            f"Predictive median {median} lies outside the central {CENTRAL_FIFTY_LEVEL:.0%} "
            f"interval [{central.lower_mw}, {central.upper_mw}]."
        )
    for narrower, wider in pairwise(APPROVED_CENTRAL_INTERVAL_LEVELS):
        inner = by_level[narrower]
        outer = by_level[wider]
        if outer.lower_mw > inner.lower_mw + TAIL_TOLERANCE_PP:
            raise ProbabilisticSchemaError(
                f"Central interval lower bounds do not nest: {wider:.0%} lower "
                f"({outer.lower_mw}) is above {narrower:.0%} lower ({inner.lower_mw})."
            )
        if outer.upper_mw < inner.upper_mw - TAIL_TOLERANCE_PP:
            raise ProbabilisticSchemaError(
                f"Central interval upper bounds do not nest: {wider:.0%} upper "
                f"({outer.upper_mw}) is below {narrower:.0%} upper ({inner.upper_mw})."
            )
        inner_width = inner.upper_mw - inner.lower_mw
        outer_width = outer.upper_mw - outer.lower_mw
        if inner_width > outer_width + TAIL_TOLERANCE_PP:
            raise ProbabilisticSchemaError(
                f"Interval width for {narrower:.0%} exceeds width for {wider:.0%}."
            )


def validate_physical_bounds(
    series: ForecastSeries,
    value_mw: float,
    *,
    installed_capacity_mw: float | None = None,
) -> None:
    validate_finite((value_mw,), context=series.value)
    if series is ForecastSeries.DEMAND and value_mw < 0.0:
        raise ProbabilisticSchemaError("Demand forecasts must be non-negative MW.")
    if series in (ForecastSeries.SOLAR, ForecastSeries.WIND):
        if value_mw < 0.0:
            raise ProbabilisticSchemaError(f"{series.value} forecasts must be non-negative MW.")
        cap = installed_capacity_mw
        if cap is not None and value_mw > cap + TAIL_TOLERANCE_PP:
            raise ProbabilisticSchemaError(
                f"{series.value} exceeds installed capacity ({installed_capacity_mw} MW)."
            )
    if series is ForecastSeries.NET_DEMAND and installed_capacity_mw is not None:
        raise ProbabilisticSchemaError(
            "installed_capacity_mw applies to component renewables only."
        )


def validate_quantile_forecast(
    forecast: QuantileForecast,
    *,
    installed_capacity_mw: float | None = None,
) -> None:
    if len(forecast.quantiles_mw) != len(APPROVED_QUANTILE_LEVELS):
        raise ProbabilisticSchemaError(
            f"Expected {len(APPROVED_QUANTILE_LEVELS)} quantiles on APPROVED_QUANTILE_LEVELS."
        )
    validate_quantile_monotone(
        APPROVED_QUANTILE_LEVELS, forecast.quantiles_mw, context=forecast.target.series.value
    )
    for value in forecast.quantiles_mw:
        validate_physical_bounds(
            forecast.target.series, value, installed_capacity_mw=installed_capacity_mw
        )


def validate_interval_row(
    interval: PredictionInterval,
    *,
    series: ForecastSeries,
    installed_capacity_mw: float | None = None,
) -> None:
    validate_finite((interval.lower_mw, interval.upper_mw), context="interval endpoints")
    validate_physical_bounds(series, interval.lower_mw, installed_capacity_mw=installed_capacity_mw)
    validate_physical_bounds(series, interval.upper_mw, installed_capacity_mw=installed_capacity_mw)
    if interval.lower_mw > interval.upper_mw:
        raise ProbabilisticSchemaError("Interval lower bound exceeds upper bound.")
