"""Adversarial checks for E04B.5 scenario generation."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.pointintime import ActualSeries, Observation
from grid_reliability.energy.forecasting.probabilistic import (
    ForecastProvenance,
    ForecastSeries,
    ResidualExtractionError,
    extract_origin_forecast_error,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.copula import (
    CopulaMatrixError,
    validate_and_repair_correlation,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.marginals import (
    MarginalSamplingError,
    inverse_marginal_quantile,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.streaming import (
    ScenarioMemoryBudgetError,
    assert_origin_within_memory_budget,
)
from grid_reliability.energy.forecasting.splits import DEVELOPMENT_START, ForecastOrigin, Horizon
from grid_reliability.energy.forecasting.supervisor_budget import MEMORY_LIMIT_BYTES
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
RECEIVER = ForecastOrigin(date(2024, 10, 31))


def _series(values: list[float]) -> ActualSeries:
    observations = [
        Observation(
            DEVELOPMENT_START + index * INTERVAL,
            value,
            DEVELOPMENT_START + index * INTERVAL + timedelta(hours=24),
        )
        for index, value in enumerate(values)
    ]
    return ActualSeries(observations)


def test_future_contributor_cannot_estimate_dependence() -> None:
    origin = ForecastOrigin(date(2024, 11, 2))
    target_start = origin.targets(Horizon.DAY_AHEAD)[0]
    length = (target_start - DEVELOPMENT_START) // INTERVAL + 1
    with pytest.raises(ResidualExtractionError):
        extract_origin_forecast_error(
            contributor_origin=origin,
            horizon=Horizon.DAY_AHEAD,
            region_id=REGION,
            series=ForecastSeries.DEMAND,
            target_start=target_start,
            actual_series=_series([1.0] * length),
            forecast_mw=1.0,
            provenance=ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,
            receiving_calibration_cutoff_at=RECEIVER.issued_at,
        )


def test_inverse_marginal_rejects_out_of_range_probability() -> None:
    values = tuple(float(index) for index in range(7))
    with pytest.raises(MarginalSamplingError):
        inverse_marginal_quantile(values, -0.01)
    with pytest.raises(MarginalSamplingError):
        inverse_marginal_quantile(values, 1.01)


def test_copula_rejects_non_three_by_three() -> None:
    with pytest.raises(CopulaMatrixError):
        validate_and_repair_correlation(((1.0, 0.2), (0.2, 1.0)), sample_size=1)


def test_memory_budget_blocks_impossible_origin_payload() -> None:
    with pytest.raises(ScenarioMemoryBudgetError):
        assert_origin_within_memory_budget(
            horizon_steps=10_000_000,
            scenario_count=200,
            region_count=3,
            hard_limit_bytes=MEMORY_LIMIT_BYTES,
        )


def test_in_sample_residuals_excluded_from_dependence_pool() -> None:
    origin = ForecastOrigin(date(2024, 6, 1))
    target_start = origin.targets(Horizon.DAY_AHEAD)[0]
    length = (target_start - DEVELOPMENT_START) // INTERVAL + 1
    with pytest.raises(ResidualExtractionError):
        extract_origin_forecast_error(
            contributor_origin=origin,
            horizon=Horizon.DAY_AHEAD,
            region_id=REGION,
            series=ForecastSeries.DEMAND,
            target_start=target_start,
            actual_series=_series([1.0] * length),
            forecast_mw=1.0,
            provenance=ForecastProvenance.IN_SAMPLE_FITTED,
            receiving_calibration_cutoff_at=RECEIVER.issued_at,
        )
