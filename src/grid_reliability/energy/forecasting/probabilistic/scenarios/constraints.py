"""Physical constraints on scenario component draws (E04A §6)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    ForecastSeries,
    net_demand_mw,
)
from grid_reliability.energy.forecasting.probabilistic.postprocess import ZERO_MW
from grid_reliability.energy.forecasting.probabilistic.schema import validate_physical_bounds


class ScenarioConstraintFlag(StrEnum):
    DEMAND_CLAMPED = "DEMAND_CLAMPED"
    SOLAR_CLAMPED = "SOLAR_CLAMPED"
    WIND_CLAMPED = "WIND_CLAMPED"
    NIGHT_SOLAR_ZEROED = "NIGHT_SOLAR_ZEROED"


@dataclass(frozen=True)
class ScenarioComponents:
    demand_mw: float
    solar_mw: float
    wind_mw: float

    @property
    def net_demand_mw(self) -> float:
        return net_demand_mw(self.demand_mw, self.solar_mw, self.wind_mw)


@dataclass(frozen=True)
class ConstrainedScenario:
    components: ScenarioComponents
    flags: tuple[ScenarioConstraintFlag, ...]


def apply_scenario_physical_constraints(
    demand_mw: float,
    solar_mw: float,
    wind_mw: float,
    *,
    sin_solar_elevation_mid: float | None = None,
    solar_capacity_mw: float | None = None,
    wind_capacity_mw: float | None = None,
) -> ConstrainedScenario:
    """Clip demand and renewables to feasible ranges; enforce night solar zero."""

    flags: list[ScenarioConstraintFlag] = []
    demand = demand_mw
    solar = solar_mw
    wind = wind_mw
    if sin_solar_elevation_mid is not None and sin_solar_elevation_mid <= 0.0:
        if abs(solar) > ZERO_MW:
            flags.append(ScenarioConstraintFlag.NIGHT_SOLAR_ZEROED)
        solar = 0.0
    if demand < 0.0:
        flags.append(ScenarioConstraintFlag.DEMAND_CLAMPED)
        demand = 0.0
    if solar < 0.0:
        flags.append(ScenarioConstraintFlag.SOLAR_CLAMPED)
        solar = 0.0
    if wind < 0.0:
        flags.append(ScenarioConstraintFlag.WIND_CLAMPED)
        wind = 0.0
    if solar_capacity_mw is not None and solar > solar_capacity_mw + ZERO_MW:
        flags.append(ScenarioConstraintFlag.SOLAR_CLAMPED)
        solar = solar_capacity_mw
    if wind_capacity_mw is not None and wind > wind_capacity_mw + ZERO_MW:
        flags.append(ScenarioConstraintFlag.WIND_CLAMPED)
        wind = wind_capacity_mw
    components = ScenarioComponents(demand, solar, wind)
    validate_physical_bounds(ForecastSeries.DEMAND, components.demand_mw)
    validate_physical_bounds(
        ForecastSeries.SOLAR,
        components.solar_mw,
        installed_capacity_mw=solar_capacity_mw,
    )
    validate_physical_bounds(
        ForecastSeries.WIND,
        components.wind_mw,
        installed_capacity_mw=wind_capacity_mw,
    )
    if not math.isfinite(components.net_demand_mw):
        raise ValueError("Scenario net demand must be finite.")
    return ConstrainedScenario(components, tuple(flags))
