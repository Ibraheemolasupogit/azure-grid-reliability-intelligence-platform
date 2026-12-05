"""E04B.3 block conformal prediction, pools and dependence diagnostics."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.pointintime import ActualSeries, Observation
from grid_reliability.energy.forecasting.probabilistic import (
    CONFORMAL_BLOCK_ORIGINS,
    E04B6_PINBALL_TOLERANCE_FACTOR,
    E04B6_SELECTION_PINBALL_TAUS,
    E04B6_WINKLER_NOMINAL_LEVEL,
    MIN_CALIBRATION_SAMPLES,
    CalibrationPoolStatus,
    ConformalBlockAssignmentError,
    ConformalBlockCatalogError,
    ConformalQuantileStatus,
    DependenceFlag,
    ForecastProvenance,
    ForecastSeries,
    OriginForecastError,
    ResidualExtractionError,
    RetrospectivePartition,
    absolute_conformity_score,
    assign_non_overlapping_blocks,
    block_catalogs_equivalent,
    block_dependence_diagnostic,
    build_block_catalog_from_errors,
    build_conformal_intervals,
    build_prefix_block_catalog,
    calendar_lag_autocorrelation,
    chronologically_before,
    collect_origin_errors,
    conformal_half_width,
    conformal_quantile_rank,
    contributor_eligible_for_block_pool,
    eligible_calibration_errors,
    extract_origin_forecast_error,
    lag_autocorrelation,
    matches_merged_stratum,
    origin_index_lag_autocorrelation,
    post_process_interval_set,
    purged_conformal_score_pool,
    validate_interval_set,
)
from grid_reliability.energy.forecasting.probabilistic.strata import (
    MergedStratumKey,
    stratum_key_for_target,
)
from grid_reliability.energy.forecasting.splits import DEVELOPMENT_START, ForecastOrigin, Horizon
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
RECEIVER = ForecastOrigin(date(2024, 7, 15))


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
    provenance: ForecastProvenance = ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,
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
        provenance=provenance,
        receiving_calibration_cutoff_at=receiver.issued_at,
    )


def _error_batch(
    first_day: date,
    count: int,
    *,
    receiver: ForecastOrigin = RECEIVER,
) -> tuple[OriginForecastError, ...]:
    return tuple(
        _error(first_day + timedelta(days=index), receiver=receiver, actual=100.0 + index)
        for index in range(count)
    )


def _finest_may_day_ahead() -> object:
    contributor = ForecastOrigin(date(2024, 5, 1))
    return stratum_key_for_target(
        series=ForecastSeries.DEMAND,
        region_id=REGION,
        origin=contributor,
        target_start=contributor.targets(Horizon.DAY_AHEAD)[0],
        horizon=Horizon.DAY_AHEAD,
    )


def _target_at(origin: ForecastOrigin, step: int = 0) -> object:
    from grid_reliability.energy.forecasting.probabilistic import require_probabilistic_target

    return require_probabilistic_target(
        origin,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.DEMAND,
        origin.targets(Horizon.DAY_AHEAD)[step],
        origin.issued_at,
    )


def test_absolute_conformity_score_uses_out_of_sample_residual() -> None:
    row = _error(date(2024, 6, 1), actual=110.0, forecast=100.0)
    assert absolute_conformity_score(row) == pytest.approx(10.0)
    assert row.residual_mw == pytest.approx(10.0)


def test_conformal_quantile_rank_finite_sample() -> None:
    assert conformal_quantile_rank(0, 0.80).status is ConformalQuantileStatus.INSUFFICIENT_SCORES
    rank = conformal_quantile_rank(30, 0.80)
    assert rank.status is ConformalQuantileStatus.OK
    assert rank.rank == 25  # ceil(31 * 0.8)
    unattainable = conformal_quantile_rank(1, 0.90)
    assert unattainable.status is ConformalQuantileStatus.UNATTAINABLE_RANK
    assert unattainable.rank == 2


def test_conformal_half_width_order_statistic() -> None:
    scores = tuple(float(value) for value in range(1, 6))
    result = conformal_half_width(scores, 0.50)
    assert result.half_width_mw == pytest.approx(3.0)  # ceil(6*0.5)=3 -> third score


def test_block_assignment_non_overlapping_and_incomplete_tail() -> None:
    origins = tuple(ForecastOrigin(date(2024, 1, 1) + timedelta(days=index)) for index in range(20))
    catalog = assign_non_overlapping_blocks(origins)
    assert len(catalog.blocks) == 2
    assert catalog.blocks[0].listed_full is True
    assert catalog.blocks[0].calendar_consecutive is True
    assert catalog.blocks[0].complete is True
    assert catalog.blocks[0].size == CONFORMAL_BLOCK_ORIGINS
    assert catalog.blocks[1].listed_full is False
    assert catalog.blocks[1].complete is False
    assert catalog.blocks[1].size == 6


def test_block_assignment_rejects_duplicate_origins() -> None:
    origin = ForecastOrigin(date(2024, 3, 1))
    with pytest.raises(ConformalBlockAssignmentError, match="Duplicate"):
        assign_non_overlapping_blocks((origin, origin))


def test_block_assignment_allows_calendar_gaps() -> None:
    origins = (
        ForecastOrigin(date(2024, 1, 1)),
        ForecastOrigin(date(2024, 1, 10)),
    )
    catalog = assign_non_overlapping_blocks(origins)
    assert catalog.blocks[0].calendar_gap_days == 8


def test_listed_full_block_with_gaps_is_not_pool_complete() -> None:
    origins = tuple(
        ForecastOrigin(date(2024, 1, 1) + timedelta(days=2 * index)) for index in range(14)
    )
    block = assign_non_overlapping_blocks(origins).blocks[0]
    assert block.listed_full is True
    assert block.calendar_consecutive is False
    assert block.complete is False


def test_contributor_eligibility_previous_complete_block_only() -> None:
    span = 3 * CONFORMAL_BLOCK_ORIGINS
    origins = tuple(
        ForecastOrigin(date(2024, 5, 1) + timedelta(days=index)) for index in range(span)
    )
    catalog = assign_non_overlapping_blocks(origins)
    scoring = origins[2 * CONFORMAL_BLOCK_ORIGINS]
    prev_block = origins[CONFORMAL_BLOCK_ORIGINS]
    distant = origins[0]
    kwargs = {"scoring": scoring, "catalog": catalog}
    assert contributor_eligible_for_block_pool(contributor=prev_block, **kwargs)
    assert contributor_eligible_for_block_pool(contributor=distant, **kwargs)


def test_conformal_pool_respects_purge_and_starvation() -> None:
    receiver = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 5, receiver=receiver)
    pool = purged_conformal_score_pool(errors, receiver, Horizon.DAY_AHEAD, _finest_may_day_ahead())
    assert pool.status is CalibrationPoolStatus.CALIBRATION_STARVED
    assert pool.calibration_score_count == 5
    assert pool.distinct_contributor_origin_count <= pool.calibration_score_count


def test_conformal_pool_meets_minimum_with_prior_block() -> None:
    scoring = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    pool = purged_conformal_score_pool(
        errors,
        scoring,
        Horizon.DAY_AHEAD,
        _finest_may_day_ahead(),
    )
    assert pool.calibration_score_count >= MIN_CALIBRATION_SAMPLES
    assert pool.distinct_contributor_origin_count > 0
    assert pool.distinct_contributing_block_count > 0
    assert pool.distinct_contributor_origin_count <= pool.calibration_score_count
    assert pool.status in {CalibrationPoolStatus.OK, CalibrationPoolStatus.MERGED}
    assert all(score >= 0.0 for score in pool.conformity_scores)


def test_build_conformal_intervals_symmetric_and_valid() -> None:
    scoring = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    target = _target_at(scoring)
    result = build_conformal_intervals(
        scoring_origin=scoring,
        target=target,
        location_mw=100.0,
        calibration_errors=errors,
    )
    assert result.failure is None
    assert result.intervals is not None
    validate_interval_set(result.intervals)
    central = next(item for item in result.intervals.intervals if item.nominal_level == 0.50)
    assert central.lower_mw < result.intervals.point_forecast_mw < central.upper_mw
    assert result.intervals.point_forecast_mw - central.lower_mw == pytest.approx(
        central.upper_mw - result.intervals.point_forecast_mw
    )


def test_in_sample_score_cannot_enter_pool() -> None:
    row = _error(date(2024, 6, 1))
    tainted = OriginForecastError(
        row.contributor_origin,
        row.target,
        row.actual_mw,
        row.forecast_mw,
        ForecastProvenance.IN_SAMPLE_FITTED,
    )
    with pytest.raises(ResidualExtractionError):
        collect_origin_errors([tainted], scoring_origin=RECEIVER)


def test_cross_partition_leakage_blocked_for_conformal() -> None:
    selection_receiver = ForecastOrigin(date(2024, 3, 10))
    calibration_error = _error(date(2024, 6, 5), receiver=RECEIVER)
    pool = purged_conformal_score_pool(
        (calibration_error,),
        selection_receiver,
        Horizon.DAY_AHEAD,
        _finest_may_day_ahead(),
        contributor_partition=RetrospectivePartition.SELECTION,
    )
    assert pool.effective_pool_size == 0


def test_post_process_applied_to_conformal_intervals() -> None:
    scoring = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    target = _target_at(scoring)
    result = build_conformal_intervals(
        scoring_origin=scoring,
        target=target,
        location_mw=200.0,
        calibration_errors=errors,
    )
    assert result.intervals is not None
    processed, _report = post_process_interval_set(
        result.intervals,
        location_mw=200.0,
        series=ForecastSeries.DEMAND,
    )
    validate_interval_set(processed)


def test_lag_autocorrelation_boundary_semantics() -> None:
    assert lag_autocorrelation([1.0, 2.0, 3.0], 1) == pytest.approx(1.0)
    assert lag_autocorrelation([1.0], 1) is None
    assert lag_autocorrelation([1.0, 1.0, 1.0], 1) is None


def test_duplicate_residual_identities_rejected_for_conformal() -> None:
    row = _error(date(2024, 6, 3))
    with pytest.raises(ResidualExtractionError, match="Duplicate"):
        collect_origin_errors([row, row], scoring_origin=RECEIVER)


def test_dependence_diagnostic_flags_conformal_block_dependence() -> None:
    key = MergedStratumKey(ForecastSeries.DEMAND, None, None, None)
    receiver = RECEIVER
    errors: list[OriginForecastError] = []
    for index in range(16):
        day = date(2024, 5, 1) + timedelta(days=index)
        actual = 100.0 + (20.0 if index % 2 == 0 else 0.0)
        errors.append(_error(day, receiver=receiver, actual=actual, forecast=100.0))
    catalog = build_block_catalog_from_errors(errors, additional_origins=(receiver,))
    diagnostic = block_dependence_diagnostic(
        errors=errors,
        effective_key=key,
        block_catalog=catalog,
    )
    assert DependenceFlag.CONFORMAL_BLOCK_DEPENDENCE in diagnostic.flags


def test_dependence_diagnostic_flags_high_lag1() -> None:
    key = MergedStratumKey(ForecastSeries.DEMAND, REGION, 1, 5)
    receiver = RECEIVER
    errors: list[OriginForecastError] = []
    for index in range(16):
        day = date(2024, 5, 1) + timedelta(days=index)
        forecast = 100.0
        actual = 100.0 + (index % 2) * 20.0
        errors.append(_error(day, receiver=receiver, actual=actual, forecast=forecast))
    catalog = build_block_catalog_from_errors(errors)
    diagnostic = block_dependence_diagnostic(
        errors=errors,
        effective_key=key,
        block_catalog=catalog,
    )
    assert diagnostic.flagged or DependenceFlag.INSUFFICIENT_OBSERVATIONS in diagnostic.flags


def test_dependence_diagnostic_insufficient_observations() -> None:
    key = MergedStratumKey(ForecastSeries.DEMAND, REGION, 1, 5)
    catalog = assign_non_overlapping_blocks(())
    diagnostic = block_dependence_diagnostic(errors=(), effective_key=key, block_catalog=catalog)
    assert DependenceFlag.INSUFFICIENT_OBSERVATIONS in diagnostic.flags


def test_e04b6_selection_constants_documented() -> None:
    assert E04B6_SELECTION_PINBALL_TAUS == (0.1, 0.5, 0.9)
    assert pytest.approx(1.02) == E04B6_PINBALL_TOLERANCE_FACTOR
    assert E04B6_WINKLER_NOMINAL_LEVEL == 0.80


def test_prefix_block_catalog_ignores_future_contributors() -> None:
    scoring = RECEIVER
    prefix_errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    future_receiver = ForecastOrigin(date(2024, 9, 1))
    extended = prefix_errors + _error_batch(date(2024, 8, 1), 15, receiver=future_receiver)
    assert build_prefix_block_catalog(prefix_errors, scoring) == build_prefix_block_catalog(
        extended, scoring
    )


def test_prefix_invariance_of_intervals_and_pool() -> None:
    scoring = RECEIVER
    prefix_errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    future_receiver = ForecastOrigin(date(2024, 9, 1))
    extended = prefix_errors + _error_batch(date(2024, 8, 1), 20, receiver=future_receiver)
    target = _target_at(scoring)
    first = build_conformal_intervals(
        scoring_origin=scoring,
        target=target,
        location_mw=100.0,
        calibration_errors=prefix_errors,
    )
    second = build_conformal_intervals(
        scoring_origin=scoring,
        target=target,
        location_mw=100.0,
        calibration_errors=extended,
    )
    assert first.failure == second.failure
    assert first.pool.calibration_score_count == second.pool.calibration_score_count
    assert first.intervals is not None and second.intervals is not None
    assert first.intervals.intervals == second.intervals.intervals


def test_same_block_contributors_still_require_strict_purge_rules() -> None:
    scoring = ForecastOrigin(date(2024, 9, 20))
    errors = _error_batch(date(2024, 9, 1), 18, receiver=scoring)
    eligible = eligible_calibration_errors(errors, scoring, Horizon.DAY_AHEAD)
    assert len(eligible) == 18
    assert all(chronologically_before(error.contributor_origin, scoring) for error in eligible)
    cutoff = errors[0].target.publication_cutoff
    assert all(error.target.publication_cutoff == cutoff for error in eligible)


def test_gappy_prior_block_does_not_supply_scores() -> None:
    scoring = RECEIVER
    gappy = tuple(
        _error(date(2024, 3, 1) + timedelta(days=2 * index), receiver=scoring, actual=100.0)
        for index in range(14)
    )
    recent = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    pool = purged_conformal_score_pool(
        gappy + recent,
        scoring,
        Horizon.DAY_AHEAD,
        _finest_may_day_ahead(),
    )
    assert (
        assign_non_overlapping_blocks(tuple(error.contributor_origin for error in gappy))
        .blocks[0]
        .complete
        is False
    )
    assert pool.calibration_score_count >= MIN_CALIBRATION_SAMPLES
    assert pool.distinct_contributor_origin_count == pool.calibration_score_count
    assert min(
        error.contributor_origin.day
        for error in eligible_calibration_errors(gappy + recent, scoring, Horizon.DAY_AHEAD)
        if matches_merged_stratum(
            error,
            MergedStratumKey(
                ForecastSeries.DEMAND,
                REGION,
                1,
                5,
            ),
        )
    ) >= date(2024, 5, 1)


@pytest.mark.parametrize(
    ("n_scores", "level", "expected_rank", "expected_status"),
    [
        (4, 0.50, 3, ConformalQuantileStatus.OK),
        (2, 0.50, 2, ConformalQuantileStatus.OK),
        (1, 0.90, 2, ConformalQuantileStatus.UNATTAINABLE_RANK),
        (3, 0.90, 4, ConformalQuantileStatus.UNATTAINABLE_RANK),
    ],
)
def test_conformal_quantile_rank_hand_calculated(
    n_scores: int,
    level: float,
    expected_rank: int,
    expected_status: ConformalQuantileStatus,
) -> None:
    rank = conformal_quantile_rank(n_scores, level)
    assert rank.status is expected_status
    assert rank.rank == expected_rank


def test_conformal_half_width_tied_scores_use_order_statistic() -> None:
    tied = (1.0, 2.0, 2.0, 4.0)
    result = conformal_half_width(tied, 0.50)
    assert result.half_width_mw == pytest.approx(2.0)


def test_calendar_lag7_requires_two_exact_seven_day_pairs() -> None:
    from grid_reliability.energy.forecasting.probabilistic.conformal import OriginScoreSummary

    packed = tuple(
        OriginScoreSummary(
            ForecastOrigin(date(2024, 1, 1) + timedelta(days=index)),
            0,
            float(index),
            1 if index else None,
        )
        for index in range(16)
    )
    assert calendar_lag_autocorrelation(packed, 7) is not None
    gappy = tuple(
        OriginScoreSummary(
            ForecastOrigin(date(2024, 1, 1) + timedelta(days=2 * index)),
            0,
            float(index),
            2 if index else None,
        )
        for index in range(10)
    )
    assert origin_index_lag_autocorrelation(gappy, 7) is not None
    assert calendar_lag_autocorrelation(gappy, 7) is None


def test_mean_shift_zero_variance_flags_zero_variance_not_dependence() -> None:
    key = MergedStratumKey(ForecastSeries.DEMAND, None, None, None)
    scoring = RECEIVER
    errors = tuple(
        _error(
            date(2024, 5, 1) + timedelta(days=index),
            receiver=scoring,
            actual=100.0,
            forecast=100.0,
        )
        for index in range(16)
    )
    catalog = build_prefix_block_catalog(errors, scoring)
    diagnostic = block_dependence_diagnostic(
        errors=errors, effective_key=key, block_catalog=catalog
    )
    assert DependenceFlag.ZERO_VARIANCE in diagnostic.flags
    assert DependenceFlag.CONFORMAL_BLOCK_DEPENDENCE not in diagnostic.flags


def test_non_prefix_catalog_rejected_for_pool_and_intervals() -> None:
    scoring = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    future_receiver = ForecastOrigin(date(2024, 9, 1))
    extended = errors + _error_batch(date(2024, 8, 1), 10, receiver=future_receiver)
    bad = build_block_catalog_from_errors(extended, additional_origins=(scoring,))
    prefix = build_prefix_block_catalog(errors, scoring)
    assert not block_catalogs_equivalent(bad, prefix)
    with pytest.raises(ConformalBlockCatalogError, match="prefix-safe"):
        purged_conformal_score_pool(
            errors,
            scoring,
            Horizon.DAY_AHEAD,
            _finest_may_day_ahead(),
            block_catalog=bad,
        )
    target = _target_at(scoring)
    with pytest.raises(ConformalBlockCatalogError, match="prefix-safe"):
        build_conformal_intervals(
            scoring_origin=scoring,
            target=target,
            location_mw=100.0,
            calibration_errors=errors,
            block_catalog=bad,
        )


def test_matching_prefix_catalog_explicitly_accepted() -> None:
    scoring = RECEIVER
    errors = _error_batch(date(2024, 5, 1), 31, receiver=scoring)
    prefix = build_prefix_block_catalog(errors, scoring)
    pool = purged_conformal_score_pool(
        errors,
        scoring,
        Horizon.DAY_AHEAD,
        _finest_may_day_ahead(),
        block_catalog=prefix,
    )
    assert pool.calibration_score_count >= MIN_CALIBRATION_SAMPLES


def test_calendar_lag_differs_from_index_lag_on_gappy_origins() -> None:
    from grid_reliability.energy.forecasting.probabilistic.conformal import OriginScoreSummary

    packed = tuple(
        OriginScoreSummary(
            ForecastOrigin(date(2024, 1, 1) + timedelta(days=2 * index)),
            0,
            float(index),
            2 if index else None,
        )
        for index in range(8)
    )
    index_lag1 = origin_index_lag_autocorrelation(packed, 1)
    calendar_lag1 = calendar_lag_autocorrelation(packed, 1)
    assert index_lag1 == pytest.approx(1.0)
    assert calendar_lag1 is None


def test_core_probabilistic_conformal_import_without_numpy() -> None:
    import grid_reliability.energy.forecasting.probabilistic as probabilistic

    assert probabilistic.CONFORMAL_BLOCK_ORIGINS == 14
    assert probabilistic.build_conformal_intervals is not None
