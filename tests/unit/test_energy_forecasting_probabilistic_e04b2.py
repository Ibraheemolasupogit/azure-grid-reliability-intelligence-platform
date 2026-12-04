"""E04B.2 residual-based intervals, calibration pools and adversarial verification."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    PointInTimeView,
)
from grid_reliability.energy.forecasting.probabilistic import (
    APPROVED_QUANTILE_LEVELS,
    MIN_CALIBRATION_SAMPLES,
    CalibrationPoolStatus,
    ForecastProvenance,
    ForecastSeries,
    IntervalBaselineKind,
    OriginForecastError,
    ResidualExtractionError,
    RetrospectivePartition,
    build_rbi_intervals,
    central_interval_endpoints,
    climatology_forecast,
    collect_origin_errors,
    empirical_quantile,
    extract_origin_forecast_error,
    interval_baseline_point,
    mean_pinball,
    mean_winkler,
    pinball_loss,
    pool_allows_calibrated_intervals,
    post_process_interval_set,
    predictive_median_from_residuals,
    preprocess_coverage_diagnostics,
    purged_residual_pool,
    receiving_calibration_cutoff,
    require_origin_valid_error,
    residual_based_interval_set,
    residual_location_diagnostic,
    validate_interval_set,
    winkler_score,
)
from grid_reliability.energy.forecasting.probabilistic.strata import stratum_key_for_target
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    ForecastOrigin,
    Horizon,
)
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
CAPACITY = 120.0
_LONDON = ZoneInfo("Europe/London")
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


def _may_errors(
    count: int, *, receiver: ForecastOrigin = RECEIVER
) -> tuple[OriginForecastError, ...]:
    return tuple(
        _error(date(2024, 5, day), receiver=receiver, actual=100.0 + day, forecast=115.0)
        for day in range(1, count + 1)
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


@pytest.mark.parametrize(
    ("count", "expected_status", "allows_intervals"),
    [
        (0, CalibrationPoolStatus.INSUFFICIENT_CALIBRATION_DATA, False),
        (1, CalibrationPoolStatus.CALIBRATION_STARVED, False),
        (29, CalibrationPoolStatus.CALIBRATION_STARVED, False),
        (30, CalibrationPoolStatus.OK, True),  # OK or MERGED
        (31, CalibrationPoolStatus.OK, True),
    ],
)
def test_calibration_pool_sample_thresholds(
    count: int, expected_status: CalibrationPoolStatus, allows_intervals: bool
) -> None:
    receiver = RECEIVER
    finest = _finest_may_day_ahead()
    pool = purged_residual_pool(_may_errors(count), receiver, Horizon.DAY_AHEAD, finest)
    if count >= MIN_CALIBRATION_SAMPLES:
        assert pool.status in {CalibrationPoolStatus.OK, CalibrationPoolStatus.MERGED}
    else:
        assert pool.status is expected_status
    if count == 31:
        assert pool.effective_pool_size >= MIN_CALIBRATION_SAMPLES
    else:
        assert pool.effective_pool_size == count
    assert pool.fallback_level == pool.merge_level
    if count:
        assert pool.residual_provenance == (ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,)
    else:
        assert pool.residual_provenance == ()
    assert pool_allows_calibrated_intervals(pool) is allows_intervals
    target = _target_at(receiver)
    result = build_rbi_intervals(
        scoring_origin=receiver,
        target=target,
        location_mw=100.0,
        calibration_errors=_may_errors(count),
    )
    if allows_intervals:
        assert result.intervals is not None
        assert result.failure is None
    else:
        assert result.intervals is None
        assert result.failure is not None


def test_merge_fallback_exhaustion_then_starved() -> None:
    receiver = RECEIVER
    sparse = _may_errors(5)
    pool = purged_residual_pool(sparse, receiver, Horizon.DAY_AHEAD, _finest_may_day_ahead())
    assert pool.status is CalibrationPoolStatus.CALIBRATION_STARVED
    assert pool.effective_pool_size == 5
    assert pool.fallback_level == 3


def test_in_sample_fitted_residual_is_rejected() -> None:
    row = _error(date(2024, 6, 1))
    tainted = OriginForecastError(
        row.contributor_origin,
        row.target,
        row.actual_mw,
        row.forecast_mw,
        ForecastProvenance.IN_SAMPLE_FITTED,
    )
    with pytest.raises(ResidualExtractionError, match="In-sample fitted"):
        require_origin_valid_error(tainted, scoring_origin=RECEIVER)


def test_duplicate_residual_identities_are_rejected() -> None:
    row = _error(date(2024, 6, 3))
    with pytest.raises(ResidualExtractionError, match="Duplicate"):
        collect_origin_errors([row, row], scoring_origin=RECEIVER)


def test_future_contributor_rejected_at_validation() -> None:
    row = _error(date(2024, 6, 1), receiver=RECEIVER)
    future_receiver = ForecastOrigin(date(2024, 6, 1))
    with pytest.raises(ResidualExtractionError, match="not before scoring"):
        require_origin_valid_error(row, scoring_origin=future_receiver)


def test_wrong_receiving_cutoff_excluded_from_pool() -> None:
    row = _error(date(2024, 6, 2), receiver=RECEIVER)
    other_receiver = ForecastOrigin(date(2024, 8, 1))
    finest = _finest_may_day_ahead()
    pool = purged_residual_pool((row,), other_receiver, Horizon.DAY_AHEAD, finest)
    assert pool.effective_pool_size == 0


def test_cross_partition_leakage_blocked() -> None:
    selection_receiver = ForecastOrigin(date(2024, 3, 10))
    calibration_error = _error(date(2024, 6, 5), receiver=RECEIVER)
    finest = _finest_may_day_ahead()
    pool = purged_residual_pool(
        (calibration_error,),
        selection_receiver,
        Horizon.DAY_AHEAD,
        finest,
        contributor_partition=RetrospectivePartition.SELECTION,
    )
    assert pool.effective_pool_size == 0


def test_empirical_intervals_asymmetric_around_location() -> None:
    sample = (-10.0, -5.0, -1.0, 0.0, 2.0)
    location = 100.0
    lower, upper = central_interval_endpoints(location, sample, 0.80)
    assert upper - location != location - lower


@pytest.mark.parametrize(
    ("residuals", "point", "expect_below", "expect_above"),
    [
        ((1.0, 2.0, 3.0, 4.0, 5.0), 100.0, True, False),
        ((-5.0, -4.0, -3.0, -2.0, -1.0), 100.0, False, True),
        ((-4.0, -1.0, 0.0, 1.0, 4.0), 50.0, False, False),
        ((-6.0, -4.0, -2.0, -1.0, 0.0), 100.0, False, True),
        ((-8.0, -2.0, 1.0, 6.0, 12.0), 40.0, False, False),
    ],
)
def test_point_forecast_may_lie_outside_calibrated_intervals(
    residuals: tuple[float, ...],
    point: float,
    expect_below: bool,
    expect_above: bool,
) -> None:
    target = _target_at(ForecastOrigin(date(2024, 4, 10)))
    interval_set = residual_based_interval_set(target, point, residuals)
    assert interval_set.point_forecast_mw == point
    assert interval_set.predictive_median_mw == pytest.approx(
        predictive_median_from_residuals(point, residuals)
    )
    diagnostic = residual_location_diagnostic(point, residuals, interval_set)
    assert diagnostic.point_below_central_fifty is expect_below
    assert diagnostic.point_above_central_fifty is expect_above
    central = next(item for item in interval_set.intervals if item.nominal_level == 0.50)
    assert central.lower_mw <= interval_set.predictive_median_mw <= central.upper_mw
    validate_interval_set(interval_set)


def test_predictive_median_matches_central_fifty_interval() -> None:
    sample = (-3.0, -1.0, 0.0, 2.0, 4.0)
    point = 200.0
    target = _target_at(ForecastOrigin(date(2024, 4, 11)))
    interval_set = residual_based_interval_set(target, point, sample)
    median = interval_set.predictive_median_mw
    assert median == pytest.approx(point + 0.0)
    fifty = next(item for item in interval_set.intervals if item.nominal_level == 0.50)
    assert fifty.lower_mw < median < fifty.upper_mw


def test_horizon_overlap_purge_drops_adjacent_week_ahead_residuals() -> None:
    receiver = ForecastOrigin(date(2024, 6, 5))
    left = date(2024, 6, 1)
    right = date(2024, 6, 2)
    errors = (
        _error(left, receiver=receiver, horizon=Horizon.WEEK_AHEAD, actual=50.0, forecast=48.0),
        _error(right, receiver=receiver, horizon=Horizon.WEEK_AHEAD, actual=51.0, forecast=49.0),
    )
    finest = stratum_key_for_target(
        series=ForecastSeries.DEMAND,
        region_id=REGION,
        origin=receiver,
        target_start=receiver.targets(Horizon.WEEK_AHEAD)[0],
        horizon=Horizon.WEEK_AHEAD,
    )
    pool = purged_residual_pool(errors, receiver, Horizon.WEEK_AHEAD, finest)
    assert pool.purged_origins >= 1
    assert pool.effective_pool_size <= 1


def test_night_solar_zero_and_coverage_shift_flag() -> None:
    target = _target_at(ForecastOrigin(date(2024, 6, 1)), 0)
    before = residual_based_interval_set(target, 5.0, (-1.0, 1.0, 2.0))
    after, report = post_process_interval_set(
        before,
        location_mw=5.0,
        series=ForecastSeries.SOLAR,
        sin_solar_elevation_mid=-0.1,
        installed_capacity_mw=CAPACITY,
    )
    assert report.night_solar_points == 1
    diagnostics = preprocess_coverage_diagnostics(
        actuals=[0.0, 5.0],
        sets_before=[before, before],
        sets_after=[after, before],
    )
    assert any(item.reason == "PREPROCESS_COVERAGE_SHIFT" for item in diagnostics if item.flagged)


def test_pinball_and_winkler_hand_calculated() -> None:
    assert pinball_loss(10.0, 8.0, 0.5) == pytest.approx(1.0)
    assert pinball_loss(10.0, 12.0, 0.5) == pytest.approx(1.0)
    assert pinball_loss(10.0, 8.0, 0.1) == pytest.approx(0.2)
    assert mean_pinball([10.0], [9.0], 0.1) == pytest.approx(0.1)
    assert winkler_score(10.0, 8.0, 12.0, nominal_level=0.80) == pytest.approx(4.0)
    assert mean_winkler([10.0], [8.0], [12.0], nominal_level=0.80) == pytest.approx(4.0)
    below = winkler_score(5.0, 8.0, 12.0, nominal_level=0.80)
    assert below > 4.0


def test_climatology_uses_london_month_and_slot_across_dst() -> None:
    origin = ForecastOrigin(date(2024, 3, 28))
    target = datetime(2024, 3, 29, 12, 0, tzinfo=UTC)
    local_target = target.astimezone(_LONDON)
    month = local_target.month
    slot = local_target.hour * 2 + local_target.minute // 30
    length = (target - DEVELOPMENT_START) // INTERVAL + 1
    values = [1.0] * length
    planted: list[float] = []
    cursor = DEVELOPMENT_START
    while cursor < target:
        local = cursor.astimezone(_LONDON)
        if local.month == month and local.hour * 2 + local.minute // 30 == slot:
            idx = (cursor - DEVELOPMENT_START) // INTERVAL
            planted.append(10.0 + float(len(planted)))
            values[idx] = planted[-1]
        cursor += INTERVAL
    assert len(planted) >= 3
    series = _series(values)
    view = PointInTimeView(origin, series, [])
    observed: list[float] = []
    cursor = DEVELOPMENT_START
    while cursor < target:
        seen = view.actual(cursor)
        if seen is not None:
            local = cursor.astimezone(_LONDON)
            if local.month == month and local.hour * 2 + local.minute // 30 == slot:
                observed.append(seen.value_mw)
        cursor += INTERVAL
    assert len(observed) >= 3
    forecast = climatology_forecast(view, target)
    assert forecast == pytest.approx(sum(observed) / len(observed))


def test_interval_baseline_respects_origin_cutoff() -> None:
    origin = ForecastOrigin(date(2024, 2, 10))
    target = origin.targets(Horizon.DAY_AHEAD)[3]
    length = (target - DEVELOPMENT_START) // INTERVAL + 1
    series = _series([float(20 + index) for index in range(length)])
    view = PointInTimeView(origin, series, [])
    point = interval_baseline_point(IntervalBaselineKind.PERSISTENCE, view, target)
    assert point == view.latest_actual().value_mw


def test_receiving_cutoff_matches_scoring_origin_issue() -> None:
    receiver = ForecastOrigin(date(2024, 7, 1))
    row = _error(date(2024, 6, 10), receiver=receiver)
    assert row.target.publication_cutoff == receiving_calibration_cutoff(receiver)


def test_publication_cutoff_must_match_receiver_at_scoring() -> None:
    row = _error(date(2024, 6, 1), receiver=RECEIVER)
    with pytest.raises(ResidualExtractionError, match="receiving forecast calibration"):
        require_origin_valid_error(row, scoring_origin=ForecastOrigin(date(2024, 8, 1)))


def test_quantile_offsets_are_monotone() -> None:
    sample = tuple(float(value) for value in range(-3, 4))
    offsets = tuple(empirical_quantile(sample, level) for level in APPROVED_QUANTILE_LEVELS)
    assert all(left <= right for left, right in pairwise(offsets))


def test_core_probabilistic_import_without_numpy() -> None:
    import grid_reliability.energy.forecasting.probabilistic as probabilistic
    import grid_reliability.energy.forecasting.supervisor_budget as budget

    assert probabilistic.MIN_CALIBRATION_SAMPLES == 30
    assert budget.MEMORY_LIMIT_BYTES > budget.MEMORY_TARGET_BYTES
