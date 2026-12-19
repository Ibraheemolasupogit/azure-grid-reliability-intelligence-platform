"""Training-defined high-demand strata (E04A §6.5)."""

from __future__ import annotations

import math
from datetime import datetime

from grid_reliability.energy.forecasting.pointintime import ActualSeries

HIGH_DEMAND_QUANTILE = 0.90
HIGH_DEMAND_REPORT_TAUS: tuple[float, ...] = (0.75, 0.90, 0.95)


def high_demand_threshold_mw(
    demand_series: ActualSeries,
    *,
    publication_cutoff: datetime,
) -> float:
    """Per-region demand threshold from history published by ``publication_cutoff`` only."""

    cutoff = publication_cutoff
    history = demand_series.history_known_at(cutoff)
    if not history:
        raise ValueError("Demand history is empty at cutoff.")
    sorted_hist = sorted(history)
    index = max(0, math.ceil(HIGH_DEMAND_QUANTILE * len(sorted_hist)) - 1)
    return sorted_hist[index]


def is_high_demand_point(*, actual_demand_mw: float, threshold_mw: float) -> bool:
    """Whether a realised demand exceeds the origin training threshold."""

    return actual_demand_mw > threshold_mw
