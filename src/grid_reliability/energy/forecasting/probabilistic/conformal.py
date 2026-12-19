"""Block time-series conformal prediction (E04A §7.2, §2.4).

Statistical conventions (E04B.3 — not distribution-free under temporal dependence):

* **Conformity score:** ``|y - ŷ|`` on origin-valid, out-of-sample forecast errors only
  (:mod:`residuals`).
* **Score pooling:** For scoring origin ``o``, pool absolute scores from purged contributors
  ``c < o`` in the scoring block, plus all purged contributors from every **earlier
  calendar-consecutive** block (14 daily origins, no internal gaps).
* **Block catalog:** Prefix-invariant assignment uses only contributors with ``day < o.day``
  plus ``o`` (future catalogue rows do not move earlier blocks).
* **Pool reporting:** ``calibration_score_count`` (scores), ``distinct_contributor_origin_count``,
  and ``distinct_contributing_block_count`` are reported separately; score count is **not** an
  independent effective sample size under dependence.
  Strata merge tree matches RBI
  (month → lead-day → region, within series). Minimum 30 scores or
  :data:`calibration.CALIBRATION_STARVED`.
* **Finite-sample quantile:** For central nominal level ``β`` (50%, 80%, 90%), let ``n`` be the
  pooled score count. Rank ``k = ceil((n + 1) * β)``. When ``1 <= k <= n``, half-width is the
  ``k``-th order statistic of sorted scores; intervals are ``ŷ ±`` half-width. When ``k < 1``
  or ``k > n``, the rank is **unattainable** and intervals cannot be calibrated at that level.
  ``β`` is the central mass ``(1 - alpha)`` from design §7.2, **not** a split-conformal
  miscoverage adjusted for temporal dependence.
* **E04B.6 selection (not evaluated here):** conformal is frozen for E04C only if on partition
  **D** mean pinball at τ ∈ {0.1, 0.5, 0.9} is within **RBI + 2%** and 80% Winkler is not worse
  than RBI; otherwise RBI remains primary with a disclosed negative conformal result.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.calibration import (
    CalibrationPoolResult,
    CalibrationPoolStatus,
    eligible_calibration_errors,
    matches_merged_stratum,
    pool_allows_calibrated_intervals,
    purged_residual_pool,
)
from grid_reliability.energy.forecasting.probabilistic.conformal_blocks import (
    ConformalBlockCatalog,
    ConformalBlockCatalogError,
    assign_non_overlapping_blocks,
    contributor_eligible_for_block_pool,
    origin_calendar_lag_days,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    PredictionInterval,
    PredictionIntervalSet,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import RetrospectivePartition
from grid_reliability.energy.forecasting.probabilistic.intervals import (
    IntervalConstructionError,
    predictive_median_from_residuals,
)
from grid_reliability.energy.forecasting.probabilistic.residuals import OriginForecastError
from grid_reliability.energy.forecasting.probabilistic.schema import validate_interval_set
from grid_reliability.energy.forecasting.probabilistic.strata import (
    MergedStratumKey,
    ResidualStratumKey,
    stratum_key_for_target,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

E04B6_SELECTION_PINBALL_TAUS: tuple[float, ...] = (0.1, 0.5, 0.9)
E04B6_PINBALL_TOLERANCE_FACTOR = 1.02
E04B6_WINKLER_NOMINAL_LEVEL = 0.80

CONFORMAL_LAG1_DEPENDENCE_THRESHOLD = 0.5
CONFORMAL_MEAN_SHIFT_SIGMA_MULTIPLE = 2.0


class ConformalQuantileStatus(StrEnum):
    OK = "OK"
    INSUFFICIENT_SCORES = "INSUFFICIENT_SCORES"
    UNATTAINABLE_RANK = "UNATTAINABLE_RANK"


class DependenceFlag(StrEnum):
    CONFORMAL_BLOCK_DEPENDENCE = "CONFORMAL_BLOCK_DEPENDENCE"
    INSUFFICIENT_OBSERVATIONS = "INSUFFICIENT_OBSERVATIONS"
    ZERO_VARIANCE = "ZERO_VARIANCE"


def absolute_conformity_score(error: OriginForecastError) -> float:
    """Absolute out-of-sample residual conformity score."""

    return abs(error.residual_mw)


@dataclass(frozen=True)
class ConformalQuantileRank:
    """Finite-sample conformal order-statistic rank."""

    nominal_level: float
    n_scores: int
    rank: int | None
    status: ConformalQuantileStatus


def conformal_quantile_rank(n_scores: int, nominal_level: float) -> ConformalQuantileRank:
    """Rank for central level ``β`` with ``k = ceil((n+1)β)`` on ``n`` pooled scores."""

    if nominal_level not in APPROVED_CENTRAL_INTERVAL_LEVELS:
        raise ValueError(f"Unsupported nominal level {nominal_level}.")
    if n_scores <= 0:
        return ConformalQuantileRank(
            nominal_level, n_scores, None, ConformalQuantileStatus.INSUFFICIENT_SCORES
        )
    rank = math.ceil((n_scores + 1) * nominal_level)
    if rank < 1 or rank > n_scores:
        return ConformalQuantileRank(
            nominal_level, n_scores, rank, ConformalQuantileStatus.UNATTAINABLE_RANK
        )
    return ConformalQuantileRank(nominal_level, n_scores, rank, ConformalQuantileStatus.OK)


@dataclass(frozen=True)
class ConformalQuantileValue:
    half_width_mw: float | None
    rank: ConformalQuantileRank


def conformal_half_width(
    sorted_scores: Sequence[float],
    nominal_level: float,
) -> ConformalQuantileValue:
    """Half-width from finite-sample conformal rank on ascending absolute scores."""

    rank_info = conformal_quantile_rank(len(sorted_scores), nominal_level)
    if rank_info.status is not ConformalQuantileStatus.OK or rank_info.rank is None:
        return ConformalQuantileValue(None, rank_info)
    for score in sorted_scores:
        if not math.isfinite(score):
            raise IntervalConstructionError("Conformity scores must be finite.")
    index = rank_info.rank - 1
    return ConformalQuantileValue(float(sorted_scores[index]), rank_info)


def conformal_interval_set(
    target: ProbabilisticTarget,
    location_mw: float,
    conformity_scores: Sequence[float],
    signed_residuals: Sequence[float],
) -> PredictionIntervalSet:
    """Central 50/80/90 intervals symmetric around the point location."""

    if not math.isfinite(location_mw):
        raise IntervalConstructionError("Location forecast must be finite.")
    ordered_scores = tuple(sorted(conformity_scores))
    intervals: list[PredictionInterval] = []
    for level in APPROVED_CENTRAL_INTERVAL_LEVELS:
        width_result = conformal_half_width(ordered_scores, level)
        if width_result.half_width_mw is None:
            raise IntervalConstructionError(
                f"Cannot form conformal interval at {level}: {width_result.rank.status}."
            )
        half = width_result.half_width_mw
        intervals.append(PredictionInterval(level, location_mw - half, location_mw + half))
    predictive_median = predictive_median_from_residuals(location_mw, signed_residuals)
    interval_set = PredictionIntervalSet(target, tuple(intervals), location_mw, predictive_median)
    validate_interval_set(interval_set)
    return interval_set


@dataclass(frozen=True)
class ConformalPoolResult:
    """Purged block-conformal calibration pool."""

    conformity_scores: tuple[float, ...]
    signed_residuals: tuple[float, ...]
    status: CalibrationPoolStatus
    merge_level: int
    finest_stratum: ResidualStratumKey
    effective_key: MergedStratumKey
    candidate_origins: int
    purged_origins: int
    raw_count: int
    calibration_score_count: int
    distinct_contributor_origin_count: int
    distinct_contributing_block_count: int
    block_index: int | None

    @property
    def effective_pool_size(self) -> int:
        """Alias for minimum-sample gate (**score** count, not independent origins)."""

        return self.calibration_score_count

    def __post_init__(self) -> None:
        if self.calibration_score_count != len(self.conformity_scores):
            raise ValueError("calibration_score_count must match conformity_scores length.")
        if len(self.signed_residuals) != len(self.conformity_scores):
            raise ValueError("signed_residuals must align with conformity_scores.")


def _block_filtered_errors(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    catalog: ConformalBlockCatalog,
) -> tuple[OriginForecastError, ...]:
    return tuple(
        error
        for error in errors
        if contributor_eligible_for_block_pool(
            contributor=error.contributor_origin,
            scoring=scoring_origin,
            catalog=catalog,
        )
    )


def block_catalogs_equivalent(
    left: ConformalBlockCatalog,
    right: ConformalBlockCatalog,
) -> bool:
    """True when two catalogs assign identical blocks (including empty)."""

    return left.origin_to_block == right.origin_to_block and left.blocks == right.blocks


def require_calibration_block_catalog(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    supplied: ConformalBlockCatalog | None,
) -> ConformalBlockCatalog:
    """Return the canonical prefix catalog; reject non-prefix-safe ``supplied`` catalogs."""

    canonical = build_prefix_block_catalog(errors, scoring_origin)
    if supplied is None:
        return canonical
    if not block_catalogs_equivalent(supplied, canonical):
        raise ConformalBlockCatalogError(
            "Block catalog is not prefix-safe for the scoring origin; use "
            "build_prefix_block_catalog or omit the catalog. Full-catalog assignment is "
            "for offline diagnostics via build_block_catalog_from_errors only."
        )
    return canonical


def purged_conformal_score_pool(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    finest: ResidualStratumKey,
    *,
    block_catalog: ConformalBlockCatalog | None = None,
    enforce_conservative_week_gap: bool = False,
    contributor_partition: RetrospectivePartition | None = None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> ConformalPoolResult:
    """Block-filtered, purged absolute-score pool with RBI starvation rules."""

    catalog = require_calibration_block_catalog(errors, scoring_origin, block_catalog)
    filtered = _block_filtered_errors(errors, scoring_origin, catalog)
    base = purged_residual_pool(
        filtered,
        scoring_origin,
        horizon,
        finest,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
        contributor_partition=contributor_partition,
        exclude_contributor_partitions=exclude_contributor_partitions,
    )
    signed = base.residuals
    scores = tuple(abs(value) for value in signed)
    block_index = catalog.block_for(scoring_origin)
    eligible = eligible_calibration_errors(
        filtered,
        scoring_origin,
        horizon,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
        contributor_partition=contributor_partition,
        exclude_contributor_partitions=exclude_contributor_partitions,
    )
    pool_rows = tuple(
        error for error in eligible if matches_merged_stratum(error, base.effective_key)
    )
    contributor_days = {error.contributor_origin.day for error in pool_rows}
    block_ids = {
        catalog.block_for(error.contributor_origin)
        for error in pool_rows
        if catalog.block_for(error.contributor_origin) is not None
    }
    return ConformalPoolResult(
        scores,
        signed,
        base.status,
        base.merge_level,
        base.finest_stratum,
        base.effective_key,
        base.candidate_origins,
        base.purged_origins,
        base.raw_count,
        len(scores),
        len(contributor_days),
        len(block_ids),
        block_index,
    )


@dataclass(frozen=True)
class ConformalResult:
    intervals: PredictionIntervalSet | None
    pool: ConformalPoolResult
    failure: str | None


def build_conformal_intervals(
    *,
    scoring_origin: ForecastOrigin,
    target: ProbabilisticTarget,
    location_mw: float,
    calibration_errors: tuple[OriginForecastError, ...],
    block_catalog: ConformalBlockCatalog | None = None,
    horizon: Horizon | None = None,
    enforce_conservative_week_gap: bool = False,
    contributor_partition: RetrospectivePartition | None = None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> ConformalResult:
    """Form block-conformal intervals for one target.

    When ``block_catalog`` is omitted, the canonical prefix catalog is built internally.
    Explicit catalogs must match that prefix layout exactly or
    :class:`~conformal_blocks.ConformalBlockCatalogError` is raised.
    """

    catalog = require_calibration_block_catalog(calibration_errors, scoring_origin, block_catalog)
    hor = horizon or target.horizon
    finest = stratum_key_for_target(
        series=target.series,
        region_id=target.region_id,
        origin=target.origin,
        target_start=target.target_start,
        horizon=hor,
    )
    pool = purged_conformal_score_pool(
        calibration_errors,
        scoring_origin,
        hor,
        finest,
        block_catalog=catalog,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
        contributor_partition=contributor_partition,
        exclude_contributor_partitions=exclude_contributor_partitions,
    )
    synthetic = CalibrationPoolResult(
        pool.signed_residuals,
        pool.status,
        pool.merge_level,
        pool.finest_stratum,
        pool.effective_key,
        pool.candidate_origins,
        pool.purged_origins,
        pool.raw_count,
        pool.effective_pool_size,
        pool.merge_level,
        (),
    )
    if not pool_allows_calibrated_intervals(synthetic):
        failure = pool.status.value if pool.effective_pool_size else "EMPTY_CONFORMITY_POOL"
        return ConformalResult(None, pool, failure)
    try:
        intervals = conformal_interval_set(
            target, location_mw, pool.conformity_scores, pool.signed_residuals
        )
    except IntervalConstructionError as exc:
        return ConformalResult(None, pool, str(exc))
    return ConformalResult(intervals, pool, None)


@dataclass(frozen=True)
class OriginScoreSummary:
    """One scalar score per origin for dependence diagnostics."""

    origin: ForecastOrigin
    block_index: int
    score_mw: float
    calendar_gap_days_to_previous: int | None


def summarise_origin_scores(
    errors: Sequence[OriginForecastError],
    effective_key: MergedStratumKey,
    block_catalog: ConformalBlockCatalog,
) -> tuple[OriginScoreSummary, ...]:
    """Mean absolute conformity per contributor origin for one stratum key."""

    buckets: dict[date, list[float]] = {}
    for error in errors:
        if not matches_merged_stratum(error, effective_key):
            continue
        day = error.contributor_origin.day
        buckets.setdefault(day, []).append(absolute_conformity_score(error))
    summaries: list[OriginScoreSummary] = []
    previous_day: date | None = None
    for day in sorted(buckets):
        values = buckets[day]
        origin = ForecastOrigin(day)
        block_index = block_catalog.block_for(origin)
        if block_index is None:
            continue
        gap = None if previous_day is None else origin_calendar_lag_days(previous_day, day)
        summaries.append(
            OriginScoreSummary(
                origin,
                block_index,
                math.fsum(values) / len(values),
                gap,
            )
        )
        previous_day = day
    return tuple(summaries)


def _pearson_correlation(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    cov = var_left = var_right = 0.0
    for l_val, r_val in zip(left, right, strict=True):
        dl = l_val - mean_left
        dr = r_val - mean_right
        cov += dl * dr
        var_left += dl * dl
        var_right += dr * dr
    if var_left <= 0.0 or var_right <= 0.0:
        return None
    return cov / math.sqrt(var_left * var_right)


def lag_autocorrelation(series: Sequence[float], lag: int) -> float | None:
    """Pearson correlation between ``series[t]`` and ``series[t-lag]`` by origin index."""

    if lag < 1 or len(series) <= lag:
        return None
    tail = series[lag:]
    head = series[:-lag]
    return _pearson_correlation(list(head), list(tail))


def origin_index_lag_autocorrelation(
    summaries: Sequence[OriginScoreSummary],
    lag: int,
) -> float | None:
    """Index-lag correlation on sorted origin-day scores (diagnostic comparison only)."""

    series = [item.score_mw for item in summaries]
    return lag_autocorrelation(series, lag)


def calendar_lag_score_pairs(
    summaries: Sequence[OriginScoreSummary],
    calendar_lag_days: int,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Score pairs where the later origin is exactly ``calendar_lag_days`` after the earlier."""

    if calendar_lag_days < 1:
        return (), ()
    scores_by_day = {item.origin.day: item.score_mw for item in summaries}
    earlier_scores: list[float] = []
    later_scores: list[float] = []
    for item in summaries:
        earlier_day = item.origin.day - timedelta(days=calendar_lag_days)
        if earlier_day not in scores_by_day:
            continue
        earlier_scores.append(scores_by_day[earlier_day])
        later_scores.append(item.score_mw)
    return tuple(earlier_scores), tuple(later_scores)


def calendar_lag_autocorrelation(
    summaries: Sequence[OriginScoreSummary],
    calendar_lag_days: int,
) -> float | None:
    """Pearson correlation at exact calendar lag (E04A §2.4 dependence diagnostics)."""

    earlier, later = calendar_lag_score_pairs(summaries, calendar_lag_days)
    return _pearson_correlation(earlier, later)


@dataclass(frozen=True)
class BlockDependenceDiagnostic:
    effective_key: MergedStratumKey
    origin_score_count: int
    lag1_correlation: float | None
    lag7_correlation: float | None
    standardised_mean_shift: float | None
    within_block_sigma_mw: float | None
    flags: tuple[DependenceFlag, ...]

    @property
    def flagged(self) -> bool:
        return DependenceFlag.CONFORMAL_BLOCK_DEPENDENCE in self.flags


def _standardised_block_mean_shift(
    summaries: Sequence[OriginScoreSummary],
    catalog: ConformalBlockCatalog,
) -> tuple[float | None, float | None]:
    if not catalog.blocks:
        return None, None
    block_means: list[float] = []
    within_deviations: list[float] = []
    scores_by_block: dict[int, list[float]] = {}
    for item in summaries:
        block_index = catalog.block_for(item.origin)
        if block_index is None:
            continue
        scores_by_block.setdefault(block_index, []).append(item.score_mw)
    for block_index in sorted(scores_by_block):
        values = scores_by_block[block_index]
        mean_val = math.fsum(values) / len(values)
        block_means.append(mean_val)
        within_deviations.extend(value - mean_val for value in values)
    if len(block_means) < 2:
        return None, None
    if not within_deviations:
        return None, None
    mean_within = math.fsum(within_deviations) / len(within_deviations)
    variance = math.fsum((value - mean_within) ** 2 for value in within_deviations) / len(
        within_deviations
    )
    if variance <= 0.0:
        return None, 0.0
    sigma = math.sqrt(variance)
    shift = abs(block_means[-1] - block_means[-2])
    return shift / sigma, sigma


def block_dependence_diagnostic(
    *,
    errors: Sequence[OriginForecastError],
    effective_key: MergedStratumKey,
    block_catalog: ConformalBlockCatalog,
) -> BlockDependenceDiagnostic:
    """Between-block dependence checks per E04A §2.4 (retrospective diagnostic)."""

    summaries = summarise_origin_scores(errors, effective_key, block_catalog)
    flags: list[DependenceFlag] = []
    lag1 = calendar_lag_autocorrelation(summaries, 1)
    lag7 = calendar_lag_autocorrelation(summaries, 7)
    lag1_pairs, _ = calendar_lag_score_pairs(summaries, 1)
    lag7_pairs, _ = calendar_lag_score_pairs(summaries, 7)
    shift_ratio, sigma = _standardised_block_mean_shift(summaries, block_catalog)

    if len(lag1_pairs) < 2:
        flags.append(DependenceFlag.INSUFFICIENT_OBSERVATIONS)
    if len(lag7_pairs) < 2:
        flags.append(DependenceFlag.INSUFFICIENT_OBSERVATIONS)
    if lag1 is None and len(lag1_pairs) >= 2:
        flags.append(DependenceFlag.ZERO_VARIANCE)
    if lag7 is None and len(lag7_pairs) >= 2:
        flags.append(DependenceFlag.ZERO_VARIANCE)
    dependence_lag1 = lag1 is not None and abs(lag1) > CONFORMAL_LAG1_DEPENDENCE_THRESHOLD
    dependence_shift = (
        shift_ratio is not None
        and sigma is not None
        and sigma > 0.0
        and shift_ratio > CONFORMAL_MEAN_SHIFT_SIGMA_MULTIPLE
    )
    if dependence_lag1 or dependence_shift:
        flags.append(DependenceFlag.CONFORMAL_BLOCK_DEPENDENCE)

    return BlockDependenceDiagnostic(
        effective_key,
        len(summaries),
        lag1,
        lag7,
        shift_ratio,
        sigma,
        tuple(flags),
    )


def build_prefix_block_catalog(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
) -> ConformalBlockCatalog:
    """Prefix-invariant block assignment for ``scoring_origin``.

    Uses only contributors with ``day < scoring_origin.day`` plus ``scoring_origin``.
    """

    universe = {
        error.contributor_origin
        for error in errors
        if error.contributor_origin.day < scoring_origin.day
    }
    universe.add(scoring_origin)
    ordered = sorted(universe, key=lambda item: item.day)
    return assign_non_overlapping_blocks(ordered)


def build_block_catalog_from_errors(
    errors: Sequence[OriginForecastError],
    *,
    additional_origins: Sequence[ForecastOrigin] = (),
) -> ConformalBlockCatalog:
    """Offline diagnostic block layout over all listed origins (**not** prefix-safe).

    Do **not** pass the result to :func:`purged_conformal_score_pool` or
    :func:`build_conformal_intervals`; those entry points require the prefix catalog from
    :func:`build_prefix_block_catalog` or ``None``.
    """

    universe = {error.contributor_origin for error in errors}
    universe.update(additional_origins)
    origins = sorted(universe, key=lambda item: item.day)
    return assign_non_overlapping_blocks(origins)
