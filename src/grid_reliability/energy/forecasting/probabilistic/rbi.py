"""Residual-based prediction intervals (RBI) orchestration (E04A section 7.1)."""

from __future__ import annotations

from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.calibration import (
    CalibrationPoolResult,
    pool_allows_calibrated_intervals,
    purged_residual_pool,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_QUANTILE_LEVELS,
    PredictionIntervalSet,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import RetrospectivePartition
from grid_reliability.energy.forecasting.probabilistic.intervals import (
    IntervalConstructionError,
    residual_based_interval_set,
    residual_quantiles_for_pinball,
)
from grid_reliability.energy.forecasting.probabilistic.residuals import OriginForecastError
from grid_reliability.energy.forecasting.probabilistic.strata import stratum_key_for_target
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon


@dataclass(frozen=True)
class RBIResult:
    intervals: PredictionIntervalSet | None
    pool: CalibrationPoolResult
    quantile_offsets: tuple[float, ...] | None
    failure: str | None


def build_rbi_intervals(
    *,
    scoring_origin: ForecastOrigin,
    target: ProbabilisticTarget,
    location_mw: float,
    calibration_errors: tuple[OriginForecastError, ...],
    horizon: Horizon | None = None,
    enforce_conservative_week_gap: bool = False,
    contributor_partition: RetrospectivePartition | None = None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> RBIResult:
    """Form empirical intervals for one target using purged calibration residuals."""

    hor = horizon or target.horizon
    finest = stratum_key_for_target(
        series=target.series,
        region_id=target.region_id,
        origin=target.origin,
        target_start=target.target_start,
        horizon=hor,
    )
    pool = purged_residual_pool(
        calibration_errors,
        scoring_origin,
        hor,
        finest,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
        contributor_partition=contributor_partition,
        exclude_contributor_partitions=exclude_contributor_partitions,
    )
    if not pool_allows_calibrated_intervals(pool):
        failure = pool.status.value if pool.effective_pool_size else "EMPTY_RESIDUAL_POOL"
        return RBIResult(None, pool, None, failure)
    try:
        intervals = residual_based_interval_set(target, location_mw, pool.residuals)
    except IntervalConstructionError as exc:
        return RBIResult(None, pool, None, str(exc))
    offsets = residual_quantiles_for_pinball(pool.residuals, APPROVED_QUANTILE_LEVELS)
    return RBIResult(intervals, pool, offsets, None)
