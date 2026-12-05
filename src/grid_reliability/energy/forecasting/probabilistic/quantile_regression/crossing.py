"""Quantile crossing detection on the approved τ grid."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.isotonic import (
    isotonic_correct_quantiles,
)


@dataclass(frozen=True)
class QuantileCrossingReport:
    crossing_count: int
    corrected_quantiles_mw: tuple[float, ...]


def count_quantile_crossings(quantiles_mw: Sequence[float]) -> int:
    """Number of strict decreases between consecutive τ values."""

    if len(quantiles_mw) != len(APPROVED_QUANTILE_LEVELS):
        raise ValueError("quantiles must align with APPROVED_QUANTILE_LEVELS.")
    crossings = 0
    previous = float("-inf")
    for value in quantiles_mw:
        if value < previous:
            crossings += 1
        previous = value
    return crossings


def detect_and_correct_crossings(quantiles_mw: Sequence[float]) -> QuantileCrossingReport:
    """Detect crossings and apply isotonic rearrangement."""

    count = count_quantile_crossings(quantiles_mw)
    corrected = isotonic_correct_quantiles(quantiles_mw)
    return QuantileCrossingReport(count, corrected)
