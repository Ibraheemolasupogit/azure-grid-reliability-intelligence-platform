"""Probabilistic forecast scoring without optional dependencies (E04A §9)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
)


def pinball_loss(actual_mw: float, quantile_mw: float, tau: float) -> float:
    """Pinball loss at probability level τ for one observation."""

    if not math.isfinite(tau) or not 0.0 < tau < 1.0:
        raise ValueError("tau must be a finite probability strictly between 0 and 1.")
    if not math.isfinite(actual_mw) or not math.isfinite(quantile_mw):
        raise ValueError("Pinball inputs must be finite.")
    error = actual_mw - quantile_mw
    return error * tau if actual_mw >= quantile_mw else -error * (1.0 - tau)


def mean_pinball(
    actuals: Sequence[float],
    quantiles: Sequence[float],
    tau: float,
) -> float:
    if len(actuals) != len(quantiles) or not actuals:
        raise ValueError("actuals and quantiles must align and be non-empty.")
    total = math.fsum(pinball_loss(a, q, tau) for a, q in zip(actuals, quantiles, strict=True))
    return total / len(actuals)


def empirical_coverage_rate(
    actuals: Sequence[float],
    lowers: Sequence[float],
    uppers: Sequence[float],
) -> float:
    if len({len(actuals), len(lowers), len(uppers)}) != 1 or not actuals:
        raise ValueError("Coverage sequences must align and be non-empty.")
    pairs = zip(actuals, lowers, uppers, strict=True)
    covered = sum(1.0 for a, lower, upper in pairs if lower <= a <= upper)
    return covered / len(actuals)


def mean_interval_width(
    lowers: Sequence[float],
    uppers: Sequence[float],
) -> float:
    if len(lowers) != len(uppers) or not lowers:
        raise ValueError("Interval bounds must align and be non-empty.")
    widths = (upper - lower for lower, upper in zip(lowers, uppers, strict=True))
    return math.fsum(widths) / len(lowers)


def winkler_score(
    actual_mw: float,
    lower_mw: float,
    upper_mw: float,
    *,
    nominal_level: float = 0.80,
) -> float:
    """Winkler score for a central interval (lower is better)."""

    if nominal_level not in APPROVED_CENTRAL_INTERVAL_LEVELS:
        raise ValueError(f"Unsupported interval level {nominal_level}.")
    alpha = 1.0 - nominal_level
    width = upper_mw - lower_mw
    penalty = 0.0
    if actual_mw < lower_mw:
        penalty = (2.0 / alpha) * (lower_mw - actual_mw)
    elif actual_mw > upper_mw:
        penalty = (2.0 / alpha) * (actual_mw - upper_mw)
    return width + penalty


def mean_winkler(
    actuals: Sequence[float],
    lowers: Sequence[float],
    uppers: Sequence[float],
    *,
    nominal_level: float = 0.80,
) -> float:
    if len({len(actuals), len(lowers), len(uppers)}) != 1 or not actuals:
        raise ValueError("Winkler sequences must align and be non-empty.")
    total = math.fsum(
        winkler_score(a, lower, upper, nominal_level=nominal_level)
        for a, lower, upper in zip(actuals, lowers, uppers, strict=True)
    )
    return total / len(actuals)


@dataclass(frozen=True)
class ProbabilisticMetricBundle:
    pinball_by_tau: dict[float, float]
    coverage_by_level: dict[float, float]
    mean_width_by_level: dict[float, float]
    mean_winkler_80: float
