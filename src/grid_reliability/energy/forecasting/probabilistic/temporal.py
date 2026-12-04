"""Forecast origin, target, horizon and publication-cutoff checks for probabilistic rows."""

from __future__ import annotations

from datetime import datetime

from grid_reliability.energy.config import REGION_IDS as ALL_REGION_IDS
from grid_reliability.energy.forecasting.pointintime import ActualSeries, training_label
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    ForecastSeries,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.splits import (
    ForecastOrigin,
    Horizon,
    require_development_origin,
)
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import require_aware

# Matches configs/energy_data_benchmark.yaml number_of_regions: 3 (E04A geography).
FORECASTING_REGION_IDS = frozenset(ALL_REGION_IDS[:3])


class ProbabilisticTemporalError(TemporalIntegrityError):
    """Raised when a probabilistic row breaks point-in-time or horizon rules."""


def require_publication_cutoff(cutoff: datetime, origin: ForecastOrigin) -> datetime:
    """The fit cutoff must not precede feature availability at the origin."""

    limit = require_aware(cutoff)
    if limit < origin.issued_at:
        raise ProbabilisticTemporalError(
            f"publication_cutoff {limit} is before origin issue time {origin.issued_at}."
        )
    return limit


def require_probabilistic_target(
    origin: ForecastOrigin,
    horizon: Horizon,
    region_id: str,
    series: ForecastSeries,
    target_start: datetime,
    publication_cutoff: datetime,
) -> ProbabilisticTarget:
    """Build a target row only if origin, horizon window and cutoff are consistent."""

    require_development_origin(origin)
    require_publication_cutoff(publication_cutoff, origin)
    if region_id not in FORECASTING_REGION_IDS:
        raise ProbabilisticTemporalError(f"Unknown region_id: {region_id}.")
    instant = require_aware(target_start)
    window = origin.targets(horizon)
    if instant not in window:
        raise ProbabilisticTemporalError(
            f"{instant} is not in the {horizon.name} window for origin {origin.day}."
        )
    origin.lead_step(instant)
    return ProbabilisticTarget(
        origin, horizon, region_id, series, instant, require_aware(publication_cutoff)
    )


def require_label_at_cutoff(
    series: ActualSeries,
    target: ProbabilisticTarget,
) -> float:
    """Return a calibration label only when it was published by the row's cutoff."""

    if target.series is ForecastSeries.NET_DEMAND:
        raise ProbabilisticTemporalError("net_demand labels must be built from components.")
    value = training_label(series, target.origin, target.target_start, target.publication_cutoff)
    if value is None:
        raise ProbabilisticTemporalError(
            f"No {target.series.value} actual published for {target.target_start} "
            f"by {target.publication_cutoff}."
        )
    return value
