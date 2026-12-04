"""Typed marginal forecast contracts for E04 probabilistic outputs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

# E04A §7.3 — ridge quantile regression reporting grid (not extended in E04B.1).
APPROVED_QUANTILE_LEVELS: tuple[float, ...] = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)

# E04A §7.1 — residual baseline central intervals.
APPROVED_CENTRAL_INTERVAL_LEVELS: tuple[float, ...] = (0.50, 0.80, 0.90)


class ForecastSeries(StrEnum):
    """Marginal forecast tasks. Net demand is derived from the three components."""

    DEMAND = "demand"
    SOLAR = "solar"
    WIND = "wind"
    NET_DEMAND = "net_demand"


COMPONENT_SERIES: frozenset[ForecastSeries] = frozenset(
    {ForecastSeries.DEMAND, ForecastSeries.SOLAR, ForecastSeries.WIND}
)
DERIVED_NET_DEMAND = ForecastSeries.NET_DEMAND


def net_demand_mw(demand_mw: float, solar_mw: float, wind_mw: float) -> float:
    """Derived net demand at one target instant (MW)."""

    return demand_mw - solar_mw - wind_mw


@dataclass(frozen=True)
class ProbabilisticTarget:
    """One scored half-hour, tied to an origin, horizon, region and publication cutoff."""

    origin: ForecastOrigin
    horizon: Horizon
    region_id: str
    series: ForecastSeries
    target_start: datetime
    publication_cutoff: datetime


@dataclass(frozen=True)
class QuantileForecast:
    """Marginal quantiles on :data:`APPROVED_QUANTILE_LEVELS` for one target."""

    target: ProbabilisticTarget
    quantiles_mw: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.quantiles_mw) != len(APPROVED_QUANTILE_LEVELS):
            raise ValueError("quantiles_mw must align one-to-one with APPROVED_QUANTILE_LEVELS.")


@dataclass(frozen=True)
class PredictionInterval:
    """One central prediction interval at a nominal coverage level."""

    nominal_level: float
    lower_mw: float
    upper_mw: float


@dataclass(frozen=True)
class PredictionIntervalSet:
    """Central intervals on :data:`APPROVED_CENTRAL_INTERVAL_LEVELS` for one target."""

    target: ProbabilisticTarget
    intervals: tuple[PredictionInterval, ...]
    point_forecast_mw: float
    predictive_median_mw: float

    def __post_init__(self) -> None:
        if len(self.intervals) != len(APPROVED_CENTRAL_INTERVAL_LEVELS):
            raise ValueError(
                "intervals must include exactly one entry per APPROVED_CENTRAL_INTERVAL_LEVEL."
            )
        levels = tuple(item.nominal_level for item in self.intervals)
        if levels != APPROVED_CENTRAL_INTERVAL_LEVELS:
            raise ValueError("interval nominal levels must match APPROVED_CENTRAL_INTERVAL_LEVELS.")
