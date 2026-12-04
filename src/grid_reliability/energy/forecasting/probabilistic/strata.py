"""Residual pool strata: month x lead-day x series x region (E04A section 7.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from grid_reliability.energy.forecasting.probabilistic.contracts import ForecastSeries
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon


def lead_day(origin: ForecastOrigin, target_start: datetime, horizon: Horizon) -> int:
    """1-based lead day within the horizon window (day-ahead always 1)."""

    step = origin.lead_step(target_start)
    if horizon is Horizon.DAY_AHEAD:
        return 1
    return (step - 1) // 48 + 1


_LONDON = ZoneInfo("Europe/London")


def calendar_month(target_start: datetime) -> int:
    """Calendar month in Europe/London (matches climatology strata)."""

    return target_start.astimezone(_LONDON).month


@dataclass(frozen=True, order=True)
class ResidualStratumKey:
    """Finest residual stratum before starvation merges."""

    series: ForecastSeries
    region_id: str
    lead_day: int
    month: int


@dataclass(frozen=True, order=True)
class MergedStratumKey:
    """Coarser pools after dropping month and/or lead-day dimensions."""

    series: ForecastSeries
    region_id: str | None
    lead_day: int | None
    month: int | None

    @classmethod
    def finest(cls, key: ResidualStratumKey) -> MergedStratumKey:
        return cls(key.series, key.region_id, key.lead_day, key.month)

    def merge_level(self) -> int:
        """0 = finest; larger means more coarsening."""

        level = 0
        if self.month is None:
            level += 1
        if self.lead_day is None:
            level += 1
        if self.region_id is None:
            level += 1
        return level


def stratum_key_for_target(
    *,
    series: ForecastSeries,
    region_id: str,
    origin: ForecastOrigin,
    target_start: datetime,
    horizon: Horizon,
) -> ResidualStratumKey:
    return ResidualStratumKey(
        series,
        region_id,
        lead_day(origin, target_start, horizon),
        calendar_month(target_start),
    )


def starvation_merge_sequence(finest: ResidualStratumKey) -> tuple[MergedStratumKey, ...]:
    """Progressive coarsening when residual count is below the calibration minimum."""

    base = finest.series
    region = finest.region_id
    lead = finest.lead_day
    month = finest.month
    return (
        MergedStratumKey(base, region, lead, month),
        MergedStratumKey(base, region, lead, None),
        MergedStratumKey(base, region, None, None),
        MergedStratumKey(base, None, None, None),
    )
