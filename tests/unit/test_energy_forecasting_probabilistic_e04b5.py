"""E04B.5 Gaussian copula scenario generation."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.pointintime import ActualSeries, Observation
from grid_reliability.energy.forecasting.probabilistic import (
    APPROVED_QUANTILE_LEVELS,
    DEFAULT_SCENARIO_DOWNSTREAM,
    JOINT_TRAJECTORY_NOT_MODELED,
    SCENARIO_COUNT,
    SCENARIO_DRAW_SEED,
    STOCHASTIC_OPT_NOT_APPROVED,
    ForecastProvenance,
    ForecastSeries,
    OriginForecastError,
    StepMarginalQuantiles,
    apply_scenario_physical_constraints,
    estimate_copula_dependence,
    extract_origin_forecast_error,
    generate_origin_scenarios,
    inverse_marginal_quantile,
    is_positive_semidefinite,
    net_demand_mw,
    scenario_batch_stability,
    spearman_distance_diagnostic,
    validate_and_repair_correlation,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    SPEARMAN_DIAGNOSTIC_THRESHOLD,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    PsdcorrectionMethod,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.ranks import (
    spearman_correlation_matrix,
)
from grid_reliability.energy.forecasting.splits import DEVELOPMENT_START, ForecastOrigin, Horizon
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
RECEIVER = ForecastOrigin(date(2024, 10, 31))


def _series(values: list[float], *, start: datetime | None = None) -> ActualSeries:
    start = start or DEVELOPMENT_START
    observations = [
        Observation(
            start + index * INTERVAL,
            value,
            start + index * INTERVAL + timedelta(hours=24),
        )
        for index, value in enumerate(values)
    ]
    return ActualSeries(observations)


def _error(
    origin_day: date,
    *,
    receiver: ForecastOrigin = RECEIVER,
    step: int = 0,
    horizon: Horizon = Horizon.DAY_AHEAD,
    actual: float = 100.0,
    forecast: float = 115.0,
    series: ForecastSeries = ForecastSeries.DEMAND,
) -> OriginForecastError:
    origin = ForecastOrigin(origin_day)
    target_start = origin.targets(horizon)[step]
    length = (target_start - DEVELOPMENT_START) // INTERVAL + 1
    values = [40.0] * length
    values[-1] = actual
    return extract_origin_forecast_error(
        contributor_origin=origin,
        horizon=horizon,
        region_id=REGION,
        series=series,
        target_start=target_start,
        actual_series=_series(values, start=DEVELOPMENT_START),
        forecast_mw=forecast,
        provenance=ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,
        receiving_calibration_cutoff_at=receiver.issued_at,
    )


def _marginals_for_origin(
    origin: ForecastOrigin,
    horizon: Horizon,
) -> tuple[StepMarginalQuantiles, ...]:
    quantiles = tuple(10.0 + index for index in range(len(APPROVED_QUANTILE_LEVELS)))
    return tuple(
        StepMarginalQuantiles(
            target_start=target,
            demand_quantiles_mw=quantiles,
            solar_quantiles_mw=quantiles,
            wind_quantiles_mw=quantiles,
        )
        for target in origin.targets(horizon)
    )


def _aligned_calibration_errors() -> list[OriginForecastError]:
    errors: list[OriginForecastError] = []
    for day in (date(2024, 6, 3), date(2024, 6, 4), date(2024, 6, 5), date(2024, 6, 6)):
        errors.append(_error(day, actual=100.0, forecast=90.0, series=ForecastSeries.DEMAND))
        errors.append(_error(day, actual=20.0, forecast=18.0, series=ForecastSeries.SOLAR))
        errors.append(_error(day, actual=30.0, forecast=28.0, series=ForecastSeries.WIND))
    return errors


def test_inverse_marginal_interpolation_and_tails() -> None:
    levels = APPROVED_QUANTILE_LEVELS
    values = tuple(float(index) for index in range(len(levels)))
    interior = inverse_marginal_quantile(values, 0.50)
    assert interior == pytest.approx(3.0)
    low_tail = inverse_marginal_quantile(values, 0.01)
    high_tail = inverse_marginal_quantile(values, 0.99)
    assert low_tail < values[0]
    assert high_tail > values[-1]


def test_psd_repair_documents_eigenvalue_clip() -> None:
    invalid = ((1.0, 0.95, 0.95), (0.95, 1.0, 0.95), (0.95, 0.95, 1.0))
    assert not is_positive_semidefinite(invalid)
    repaired = validate_and_repair_correlation(invalid, sample_size=50)
    assert repaired.psd_correction is PsdcorrectionMethod.EIGENVALUE_CLIP
    assert is_positive_semidefinite(repaired.correlation)
    assert all(abs(row[index] - 1.0) < 1e-6 for index, row in enumerate(repaired.correlation))


def test_spearman_estimation_uses_calibration_partition_only() -> None:
    calibration_day = date(2024, 6, 3)
    selection_day = date(2024, 3, 4)
    errors: list[OriginForecastError] = []
    for day in (calibration_day, selection_day):
        for series, actual, forecast in (
            (ForecastSeries.DEMAND, 100.0, 90.0),
            (ForecastSeries.SOLAR, 20.0, 18.0),
            (ForecastSeries.WIND, 30.0, 28.0),
        ):
            errors.append(
                _error(
                    day,
                    receiver=RECEIVER,
                    actual=actual,
                    forecast=forecast,
                    series=series,
                )
            )
    model = estimate_copula_dependence(
        errors,
        scoring_origin=RECEIVER,
        horizon=Horizon.DAY_AHEAD,
    )
    assert model.regions[REGION].by_lead_day[1].aligned_observations == 1


def test_scenario_generation_reproducible_with_seed() -> None:
    origin = ForecastOrigin(date(2024, 7, 1))
    dependence = estimate_copula_dependence(
        _aligned_calibration_errors(),
        scoring_origin=RECEIVER,
        horizon=Horizon.DAY_AHEAD,
    )
    marginals = _marginals_for_origin(origin, Horizon.DAY_AHEAD)
    first = generate_origin_scenarios(
        origin,
        Horizon.DAY_AHEAD,
        dependence=dependence,
        step_marginals=marginals,
        seed=SCENARIO_DRAW_SEED,
    )
    second = generate_origin_scenarios(
        origin,
        Horizon.DAY_AHEAD,
        dependence=dependence,
        step_marginals=marginals,
        seed=SCENARIO_DRAW_SEED,
    )
    first_value = first.scenarios[0].steps[0].by_region[REGION].components.demand_mw
    second_value = second.scenarios[0].steps[0].by_region[REGION].components.demand_mw
    assert first_value == second_value


def test_scenario_net_demand_arithmetic_and_bounds() -> None:
    constrained = apply_scenario_physical_constraints(
        -5.0,
        120.0,
        -1.0,
        sin_solar_elevation_mid=1.0,
        solar_capacity_mw=100.0,
        wind_capacity_mw=50.0,
    )
    components = constrained.components
    assert components.demand_mw == 0.0
    assert components.solar_mw == 100.0
    assert components.wind_mw == 0.0
    assert components.net_demand_mw == net_demand_mw(
        components.demand_mw,
        components.solar_mw,
        components.wind_mw,
    )


def test_downstream_contract_defaults() -> None:
    manifest = DEFAULT_SCENARIO_DOWNSTREAM.to_manifest()
    assert manifest["joint_trajectory_label"] == JOINT_TRAJECTORY_NOT_MODELED
    assert manifest["dependence_validation_passed"] is False
    assert manifest["stochastic_optimisation_label"] == STOCHASTIC_OPT_NOT_APPROVED


def test_batch_stability_and_spearman_diagnostics() -> None:
    origin = ForecastOrigin(date(2024, 7, 1))
    dependence = estimate_copula_dependence(
        _aligned_calibration_errors(),
        scoring_origin=RECEIVER,
        horizon=Horizon.DAY_AHEAD,
    )
    batch = generate_origin_scenarios(
        origin,
        Horizon.DAY_AHEAD,
        dependence=dependence,
        step_marginals=_marginals_for_origin(origin, Horizon.DAY_AHEAD),
    )
    assert len(batch.scenarios) == SCENARIO_COUNT
    stability = scenario_batch_stability(batch, region_id=REGION)
    assert stability.batch_quantiles_90
    matrix = dependence.matrix_for(REGION, 1)
    diagnostic = spearman_distance_diagnostic(
        region_id=REGION,
        lead_day=1,
        calibration_matrix=matrix,
        scenario_draws=batch.scenarios,
        threshold=SPEARMAN_DIAGNOSTIC_THRESHOLD,
    )
    assert diagnostic.frobenius_distance >= 0.0


def test_night_solar_zero_in_scenario_constraints() -> None:
    constrained = apply_scenario_physical_constraints(
        50.0,
        25.0,
        10.0,
        sin_solar_elevation_mid=0.0,
    )
    assert constrained.components.solar_mw == 0.0


def test_non_psd_matrix_repaired_to_valid_cholesky() -> None:
    invalid = ((1.0, 0.99, 0.99), (0.99, 1.0, 0.99), (0.99, 0.99, 1.0))
    repaired = validate_and_repair_correlation(invalid, sample_size=10)
    _ = repaired.cholesky_factor()


def test_spearman_matrix_symmetry() -> None:
    samples = [(1.0, 2.0, 3.0), (2.0, 3.0, 4.0), (3.0, 4.0, 5.0), (4.0, 5.0, 6.0)]
    matrix = spearman_correlation_matrix(samples)
    assert matrix[0][1] == pytest.approx(matrix[1][0])
