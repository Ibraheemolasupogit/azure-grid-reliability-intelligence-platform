"""Deterministic Gaussian-copula scenario draws (E04A §8)."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from grid_reliability.energy.forecasting.probabilistic.contracts import ForecastSeries
from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    SCENARIO_COUNT,
    SCENARIO_DRAW_SEED,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.constraints import (
    ConstrainedScenario,
    apply_scenario_physical_constraints,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    DEFAULT_SCENARIO_DOWNSTREAM,
    ScenarioDownstreamContract,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.copula import (
    CopulaCorrelationMatrix,
    matrix_vector_multiply,
    standard_normal_cdf,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.estimation import (
    CopulaDependenceModel,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.marginals import (
    inverse_marginal_quantile,
)
from grid_reliability.energy.forecasting.probabilistic.strata import lead_day
from grid_reliability.energy.forecasting.probabilistic.temporal import FORECASTING_REGION_IDS
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon


@dataclass(frozen=True)
class StepMarginalQuantiles:
    target_start: datetime
    demand_quantiles_mw: tuple[float, ...]
    solar_quantiles_mw: tuple[float, ...]
    wind_quantiles_mw: tuple[float, ...]
    sin_solar_elevation_mid: float | None = None
    solar_capacity_mw: float | None = None
    wind_capacity_mw: float | None = None

    def quantiles_for(self, series: ForecastSeries) -> tuple[float, ...]:
        if series is ForecastSeries.DEMAND:
            return self.demand_quantiles_mw
        if series is ForecastSeries.SOLAR:
            return self.solar_quantiles_mw
        if series is ForecastSeries.WIND:
            return self.wind_quantiles_mw
        raise ValueError("Marginal quantiles exist for component series only.")


@dataclass(frozen=True)
class ScenarioStepDraw:
    target_start: datetime
    lead_day: int
    by_region: Mapping[str, ConstrainedScenario]


@dataclass(frozen=True)
class ScenarioDraw:
    index: int
    steps: tuple[ScenarioStepDraw, ...]


@dataclass(frozen=True)
class OriginScenarioBatch:
    origin: ForecastOrigin
    horizon: Horizon
    scenarios: tuple[ScenarioDraw, ...]
    downstream: ScenarioDownstreamContract


def scenario_rng(
    *,
    seed: int = SCENARIO_DRAW_SEED,
    origin: ForecastOrigin,
    region_id: str,
    lead: int,
    step_index: int,
    scenario_index: int,
) -> random.Random:
    """Deterministic stream id derived from the approved master seed."""

    material = (
        f"{seed}:{origin.day.isoformat()}:{region_id}:lead{lead}:"
        f"step{step_index}:scenario{scenario_index}"
    )
    return random.Random(material)


def draw_correlated_uniforms(
    matrix: CopulaCorrelationMatrix,
    rng: random.Random,
) -> tuple[float, float, float]:
    """Draw one copula sample (demand, solar, wind uniforms)."""

    cholesky = matrix.cholesky_factor()
    independent = tuple(rng.gauss(0.0, 1.0) for _ in range(3))
    correlated = matrix_vector_multiply(cholesky, independent)
    u_d = min(1.0 - 1e-12, max(1e-12, standard_normal_cdf(correlated[0])))
    u_s = min(1.0 - 1e-12, max(1e-12, standard_normal_cdf(correlated[1])))
    u_w = min(1.0 - 1e-12, max(1e-12, standard_normal_cdf(correlated[2])))
    return u_d, u_s, u_w


def generate_origin_scenarios(
    origin: ForecastOrigin,
    horizon: Horizon,
    *,
    dependence: CopulaDependenceModel,
    step_marginals: Sequence[StepMarginalQuantiles],
    scenario_count: int = SCENARIO_COUNT,
    seed: int = SCENARIO_DRAW_SEED,
    downstream: ScenarioDownstreamContract = DEFAULT_SCENARIO_DOWNSTREAM,
) -> OriginScenarioBatch:
    """Generate ``scenario_count`` joint paths for one forecast origin."""

    if dependence.horizon is not horizon:
        raise ValueError("Dependence model horizon mismatch.")
    targets = origin.targets(horizon)
    if len(step_marginals) != len(targets):
        raise ValueError("step_marginals must align with origin targets.")
    region_list = sorted(FORECASTING_REGION_IDS)
    trajectories: list[list[ScenarioStepDraw]] = [[] for _ in range(scenario_count)]
    for step_index, (target_start, marginals) in enumerate(
        zip(targets, step_marginals, strict=True)
    ):
        lead = lead_day(origin, target_start, horizon)
        for scenario_index in range(scenario_count):
            regional: dict[str, ConstrainedScenario] = {}
            for region_id in region_list:
                matrix = dependence.matrix_for(region_id, lead)
                uniforms = draw_correlated_uniforms(
                    matrix,
                    scenario_rng(
                        seed=seed,
                        origin=origin,
                        region_id=region_id,
                        lead=lead,
                        step_index=step_index,
                        scenario_index=scenario_index,
                    ),
                )
                demand = inverse_marginal_quantile(marginals.demand_quantiles_mw, uniforms[0])
                solar = inverse_marginal_quantile(marginals.solar_quantiles_mw, uniforms[1])
                wind = inverse_marginal_quantile(marginals.wind_quantiles_mw, uniforms[2])
                regional[region_id] = apply_scenario_physical_constraints(
                    demand,
                    solar,
                    wind,
                    sin_solar_elevation_mid=marginals.sin_solar_elevation_mid,
                    solar_capacity_mw=marginals.solar_capacity_mw,
                    wind_capacity_mw=marginals.wind_capacity_mw,
                )
            trajectories[scenario_index].append(
                ScenarioStepDraw(target_start, lead, dict(regional))
            )
    draws = tuple(ScenarioDraw(index, tuple(steps)) for index, steps in enumerate(trajectories))
    return OriginScenarioBatch(origin, horizon, draws, downstream)


def scenario_memory_estimate_bytes(
    *,
    scenario_count: int = SCENARIO_COUNT,
    region_count: int = len(FORECASTING_REGION_IDS),
    horizon_steps: int,
) -> int:
    """Rough float payload per origin (for streaming budget checks)."""

    floats_per_step = scenario_count * region_count * 4
    return horizon_steps * floats_per_step * 8
