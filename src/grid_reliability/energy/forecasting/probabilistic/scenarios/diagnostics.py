"""Scenario convergence and dependence diagnostics (E04A §8.2, §8.4)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.intervals import empirical_quantile
from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    CROSS_REGION_SPEARMAN_THRESHOLD,
    LEAD_COHERENCE_ACF_GAP_THRESHOLD,
    SCENARIO_BATCH_COUNT,
    SCENARIO_BATCH_SIZE,
    SCENARIO_BATCH_STABILITY_THRESHOLD,
    SPEARMAN_DIAGNOSTIC_THRESHOLD,
    SYSTEM_AGGREGATE_SPREAD_RATIO_HIGH,
    SYSTEM_AGGREGATE_SPREAD_RATIO_LOW,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    ScenarioStability,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.copula import (
    CopulaCorrelationMatrix,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.generation import (
    OriginScenarioBatch,
    ScenarioDraw,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.ranks import (
    frobenius_norm,
    spearman_correlation,
    spearman_correlation_matrix,
)
from grid_reliability.energy.forecasting.probabilistic.temporal import FORECASTING_REGION_IDS


@dataclass(frozen=True)
class BatchStabilityDiagnostic:
    region_id: str
    batch_quantiles_90: tuple[float, ...]
    range_batches: float
    median_batches: float
    ratio: float
    stability: ScenarioStability

    @property
    def stable(self) -> bool:
        return self.stability is ScenarioStability.SCENARIO_STABLE


@dataclass(frozen=True)
class SpearmanDistanceDiagnostic:
    region_id: str
    lead_day: int
    calibration_spearman: tuple[tuple[float, ...], ...]
    scenario_spearman: tuple[tuple[float, ...], ...]
    frobenius_distance: float
    within_threshold: bool


@dataclass(frozen=True)
class DependenceValidationReport:
    """§8.4 controlled-evaluation checks (report-only until E04C-B)."""

    cross_region_frobenius_gap: float
    cross_region_within_threshold: bool
    lead_coherence_mean_abs_gap: float
    lead_coherence_flagged: bool
    system_aggregate_spread_ratio: float
    system_aggregate_within_bounds: bool

    @property
    def passed(self) -> bool:
        return (
            self.cross_region_within_threshold
            and not self.lead_coherence_flagged
            and self.system_aggregate_within_bounds
        )


def scenario_batch_stability(
    batch: OriginScenarioBatch,
    *,
    region_id: str,
    batch_count: int = SCENARIO_BATCH_COUNT,
    batch_size: int = SCENARIO_BATCH_SIZE,
    threshold: float = SCENARIO_BATCH_STABILITY_THRESHOLD,
) -> BatchStabilityDiagnostic:
    """E04A §8.2 batch stability on net-demand 90th percentiles."""

    if batch_count * batch_size != len(batch.scenarios):
        return BatchStabilityDiagnostic(
            region_id,
            (),
            float("nan"),
            float("nan"),
            float("nan"),
            ScenarioStability.INSUFFICIENT_BATCHES,
        )
    batch_quantiles: list[float] = []
    for batch_index in range(batch_count):
        start = batch_index * batch_size
        end = start + batch_size
        values = [
            draw.steps[-1].by_region[region_id].components.net_demand_mw
            for draw in batch.scenarios[start:end]
        ]
        batch_quantiles.append(empirical_quantile(tuple(sorted(values)), 0.90))
    if not batch_quantiles:
        return BatchStabilityDiagnostic(
            region_id,
            (),
            float("nan"),
            float("nan"),
            float("nan"),
            ScenarioStability.INSUFFICIENT_BATCHES,
        )
    low = min(batch_quantiles)
    high = max(batch_quantiles)
    median = empirical_quantile(tuple(sorted(batch_quantiles)), 0.50)
    range_batches = high - low
    ratio = range_batches / median if abs(median) > 1e-9 else range_batches
    stability = (
        ScenarioStability.SCENARIO_STABLE
        if ratio <= threshold
        else ScenarioStability.SCENARIO_UNSTABLE
    )
    return BatchStabilityDiagnostic(
        region_id,
        tuple(batch_quantiles),
        range_batches,
        median,
        ratio,
        stability,
    )


def scenario_implied_spearman(
    draws: Sequence[ScenarioDraw],
    *,
    region_id: str,
    lead_day: int,
) -> tuple[tuple[float, ...], ...]:
    samples: list[tuple[float, float, float]] = []
    for draw in draws:
        for step in draw.steps:
            if step.lead_day != lead_day:
                continue
            scenario = step.by_region[region_id]
            components = scenario.components
            samples.append((components.demand_mw, components.solar_mw, components.wind_mw))
    if len(samples) < 2:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    return spearman_correlation_matrix(samples)


def spearman_distance_diagnostic(
    *,
    region_id: str,
    lead_day: int,
    calibration_matrix: CopulaCorrelationMatrix,
    scenario_draws: Sequence[ScenarioDraw],
    threshold: float = SPEARMAN_DIAGNOSTIC_THRESHOLD,
) -> SpearmanDistanceDiagnostic:
    scenario_spearman = scenario_implied_spearman(
        scenario_draws,
        region_id=region_id,
        lead_day=lead_day,
    )
    distance = frobenius_norm(calibration_matrix.spearman, scenario_spearman)
    return SpearmanDistanceDiagnostic(
        region_id,
        lead_day,
        calibration_matrix.spearman,
        scenario_spearman,
        distance,
        distance < threshold,
    )


def dependence_validation_report(
    *,
    batch: OriginScenarioBatch,
    calibration_net_means_by_region: Mapping[str, Sequence[float]],
    actual_net_series_by_region: Mapping[str, Sequence[float]],
) -> DependenceValidationReport:
    """§8.4 checks; default export still carries ``dependence_validation_passed=false``."""

    scenario_means = _scenario_net_means(batch)
    cross_gap = _cross_region_spearman_gap(
        scenario_means,
        {key: tuple(values) for key, values in calibration_net_means_by_region.items()},
    )
    acf_gap = _lead_coherence_gap(batch, actual_net_series_by_region)
    scenario_demand_spread = _total_demand_spread(batch)
    scenario_component_spread = _component_sum_spread(batch)
    ratio = (
        scenario_demand_spread / scenario_component_spread
        if abs(scenario_component_spread) > 1e-9
        else float("nan")
    )
    return DependenceValidationReport(
        cross_gap,
        cross_gap < CROSS_REGION_SPEARMAN_THRESHOLD,
        acf_gap,
        acf_gap > LEAD_COHERENCE_ACF_GAP_THRESHOLD,
        ratio,
        SYSTEM_AGGREGATE_SPREAD_RATIO_LOW <= ratio <= SYSTEM_AGGREGATE_SPREAD_RATIO_HIGH,
    )


def _scenario_net_means(batch: OriginScenarioBatch) -> dict[str, tuple[float, ...]]:
    result: dict[str, list[float]] = {region: [] for region in FORECASTING_REGION_IDS}
    for draw in batch.scenarios:
        for region in FORECASTING_REGION_IDS:
            values = [step.by_region[region].components.net_demand_mw for step in draw.steps]
            result[region].append(sum(values) / len(values))
    return {key: tuple(values) for key, values in result.items()}


def _cross_region_spearman_gap(
    scenario_means: Mapping[str, Sequence[float]],
    calibration_means: Mapping[str, Sequence[float]],
) -> float:
    regions = sorted(FORECASTING_REGION_IDS)
    size = len(regions)
    scenario_matrix = [[0.0] * size for _ in range(size)]
    calibration_matrix = [[0.0] * size for _ in range(size)]
    for i, left in enumerate(regions):
        for j, right in enumerate(regions):
            if i == j:
                scenario_matrix[i][j] = calibration_matrix[i][j] = 1.0
            elif j > i:
                scenario_matrix[i][j] = spearman_correlation(
                    scenario_means[left],
                    scenario_means[right],
                )
                calibration_matrix[i][j] = spearman_correlation(
                    calibration_means[left],
                    calibration_means[right],
                )
            else:
                scenario_matrix[i][j] = scenario_matrix[j][i]
                calibration_matrix[i][j] = calibration_matrix[j][i]
    return frobenius_norm(scenario_matrix, calibration_matrix)


def _lead_coherence_gap(
    batch: OriginScenarioBatch,
    actual_net_by_region: Mapping[str, Sequence[float]],
) -> float:
    if not batch.scenarios:
        return float("nan")
    step_count = len(batch.scenarios[0].steps)
    gaps: list[float] = []
    for region in FORECASTING_REGION_IDS:
        median_path = []
        for step_index in range(step_count):
            ordered = sorted(
                draw.steps[step_index].by_region[region].components.net_demand_mw
                for draw in batch.scenarios
            )
            median_path.append(empirical_quantile(tuple(ordered), 0.50))
        actuals = actual_net_by_region.get(region, ())
        if len(actuals) < 2 or len(median_path) < 2:
            continue
        for lag in range(1, min(49, len(median_path), len(actuals))):
            gaps.append(abs(_acf(median_path, lag) - _acf(actuals, lag)))
    return sum(gaps) / len(gaps) if gaps else float("nan")


def _acf(series: Sequence[float], lag: int) -> float:
    if lag <= 0 or lag >= len(series):
        return 0.0
    left = series[:-lag]
    right = series[lag:]
    return spearman_correlation(left, right)


def _total_demand_spread(batch: OriginScenarioBatch) -> float:
    demands: list[float] = []
    for draw in batch.scenarios:
        for step in draw.steps:
            for region in FORECASTING_REGION_IDS:
                demands.append(step.by_region[region].components.demand_mw)
    if not demands:
        return float("nan")
    ordered = sorted(demands)
    return empirical_quantile(ordered, 0.90) - empirical_quantile(ordered, 0.10)


def _component_sum_spread(batch: OriginScenarioBatch) -> float:
    totals: list[float] = []
    for draw in batch.scenarios:
        for step in draw.steps:
            net_sum = sum(
                step.by_region[region].components.net_demand_mw for region in FORECASTING_REGION_IDS
            )
            totals.append(net_sum)
    if not totals:
        return float("nan")
    ordered = sorted(totals)
    return empirical_quantile(ordered, 0.90) - empirical_quantile(ordered, 0.10)
