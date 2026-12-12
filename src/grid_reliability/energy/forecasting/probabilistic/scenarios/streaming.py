"""Per-origin scenario streaming under memory budget (E04A §12)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence

from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import SCENARIO_COUNT
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    DEFAULT_SCENARIO_DOWNSTREAM,
    ScenarioDownstreamContract,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.estimation import (
    CopulaDependenceModel,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.generation import (
    OriginScenarioBatch,
    StepMarginalQuantiles,
    generate_origin_scenarios,
    scenario_memory_estimate_bytes,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon
from grid_reliability.energy.forecasting.supervisor_budget import MEMORY_LIMIT_BYTES


class ScenarioMemoryBudgetError(MemoryError):
    """Raised when a single origin exceeds the hard supervisor limit."""


MarginalSupplier = Callable[[ForecastOrigin, Horizon], Sequence[StepMarginalQuantiles]]


def assert_origin_within_memory_budget(
    *,
    horizon_steps: int,
    scenario_count: int,
    region_count: int,
    hard_limit_bytes: int = MEMORY_LIMIT_BYTES,
) -> int:
    estimate = scenario_memory_estimate_bytes(
        scenario_count=scenario_count,
        region_count=region_count,
        horizon_steps=horizon_steps,
    )
    if estimate > hard_limit_bytes:
        raise ScenarioMemoryBudgetError(
            f"Origin payload estimate {estimate} bytes exceeds hard limit {hard_limit_bytes}."
        )
    return estimate


def stream_scenarios_by_origin(
    origins: Iterable[ForecastOrigin],
    horizon: Horizon,
    *,
    dependence: CopulaDependenceModel,
    marginal_supplier: MarginalSupplier,
    downstream: ScenarioDownstreamContract = DEFAULT_SCENARIO_DOWNSTREAM,
) -> Iterator[OriginScenarioBatch]:
    """Yield scenario batches one origin at a time (constant memory in ``origins``)."""

    for origin in origins:
        marginals = marginal_supplier(origin, horizon)
        horizon_steps = len(marginals)
        assert_origin_within_memory_budget(
            horizon_steps=horizon_steps,
            scenario_count=SCENARIO_COUNT,
            region_count=3,
        )
        yield generate_origin_scenarios(
            origin,
            horizon,
            dependence=dependence,
            step_marginals=marginals,
            downstream=downstream,
        )
