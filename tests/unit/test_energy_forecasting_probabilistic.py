"""E04B.1 probabilistic contracts, purging and leakage safeguards."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting import supervisor_budget
from grid_reliability.energy.forecasting.pointintime import ActualSeries, Observation
from grid_reliability.energy.forecasting.probabilistic import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    APPROVED_QUANTILE_LEVELS,
    E04_EVAL_BENCHMARK_SEED,
    E04_EVAL_DATA_SEGMENT,
    MEMORY_LIMIT_BYTES,
    MEMORY_TARGET_BYTES,
    EvalCorpusAccessError,
    EvaluationGrant,
    EvidenceClass,
    ForecastSeries,
    GenerationGrant,
    PredictionInterval,
    PredictionIntervalSet,
    ProbabilisticSchemaError,
    ProbabilisticTarget,
    ProbabilisticTemporalError,
    QuantileForecast,
    RetrospectivePartition,
    assert_e04b_readable_path,
    classify_origin,
    day_ahead_targets_overlap,
    forbid_reserved_year_interval,
    net_demand_mw,
    origin_pair_requires_purge,
    partition_origins,
    purged_calibration_origins,
    require_e04c_eval_grant,
    require_label_at_cutoff,
    require_probabilistic_target,
    require_publication_cutoff,
    validate_central_interval,
    validate_finite,
    validate_interval_set,
    validate_physical_bounds,
    validate_quantile_forecast,
    validate_quantile_monotone,
    week_ahead_targets_overlap,
)
from grid_reliability.energy.forecasting.probabilistic.access import (
    AUTHORISATION_SCHEMA_EVALUATION,
    require_e04c_generation_grant,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    CALIBRATION_ORIGIN_END,
    CALIBRATION_ORIGIN_START,
    SELECTION_ORIGIN_END,
    SELECTION_ORIGIN_START,
    assert_e04b_origins,
    assert_retrospective_evidence,
)
from grid_reliability.energy.forecasting.probabilistic.purging import (
    WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS,
)
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    LAST_DEVELOPMENT_ORIGIN,
    RESERVED_START,
    ForecastOrigin,
    Horizon,
    ReservedDataError,
    final_test_origins,
)
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
ORIGIN = ForecastOrigin(date(2024, 3, 15))
CUTOFF = ORIGIN.issued_at


def _target(horizon: Horizon = Horizon.DAY_AHEAD, day_offset: int = 0) -> datetime:
    return ORIGIN.targets(horizon)[day_offset]


def _prob_target(**kwargs: object) -> ProbabilisticTarget:
    return require_probabilistic_target(
        kwargs.get("origin", ORIGIN),
        kwargs.get("horizon", Horizon.DAY_AHEAD),
        kwargs.get("region_id", REGION),
        kwargs.get("series", ForecastSeries.DEMAND),
        kwargs.get("target_start", _target()),
        kwargs.get("publication_cutoff", CUTOFF),
    )


def _replace_target(target: ProbabilisticTarget, **changes: object) -> ProbabilisticTarget:
    return ProbabilisticTarget(
        changes.get("origin", target.origin),
        changes.get("horizon", target.horizon),
        changes.get("region_id", target.region_id),
        changes.get("series", target.series),
        changes.get("target_start", target.target_start),
        changes.get("publication_cutoff", target.publication_cutoff),
    )


def _observations(count: int) -> list[Observation]:
    return [
        Observation(start, float(i), start + INTERVAL + timedelta(hours=24))
        for i in range(count)
        for start in [DEVELOPMENT_START + i * INTERVAL]
    ]


# Contracts ---------------------------------------------------------------------


def test_approved_quantile_and_interval_grids_match_e04a() -> None:
    assert APPROVED_QUANTILE_LEVELS == (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
    assert APPROVED_CENTRAL_INTERVAL_LEVELS == (0.50, 0.80, 0.90)
    assert net_demand_mw(100.0, 20.0, 15.0) == 65.0


def test_quantile_forecast_requires_full_grid() -> None:
    target = _prob_target()
    with pytest.raises(ValueError, match="APPROVED_QUANTILE_LEVELS"):
        QuantileForecast(target, (1.0,) * 6)


# Evidence partitions -----------------------------------------------------------


def test_partition_calendar_windows_and_labels() -> None:
    selection = partition_origins(RetrospectivePartition.SELECTION)
    calibration = partition_origins(RetrospectivePartition.CALIBRATION)
    assert selection[0].day == SELECTION_ORIGIN_START
    assert selection[-1].day == SELECTION_ORIGIN_END
    assert calibration[0].day == CALIBRATION_ORIGIN_START
    assert calibration[-1].day == CALIBRATION_ORIGIN_END
    assert classify_origin(selection[10]) is EvidenceClass.RETROSPECTIVE_SELECTION
    assert classify_origin(calibration[0]) is EvidenceClass.RETROSPECTIVE_CALIBRATION
    assert classify_origin(ForecastOrigin(date(2024, 12, 1))) is EvidenceClass.RETROSPECTIVE


def test_e04b_rejects_controlled_evaluation_labels() -> None:
    with pytest.raises(ValueError, match="controlled"):
        assert_retrospective_evidence(EvidenceClass.CONTROLLED_EVALUATION, context="unit test")
    assert_e04b_origins(partition_origins(RetrospectivePartition.CALIBRATION))


# Temporal validation -----------------------------------------------------------


def test_probabilistic_target_rejects_reserved_origin() -> None:
    reserved = final_test_origins()[0]
    with pytest.raises(ReservedDataError):
        require_probabilistic_target(
            reserved,
            Horizon.DAY_AHEAD,
            REGION,
            ForecastSeries.DEMAND,
            reserved.target_start,
            reserved.issued_at,
        )


def test_probabilistic_target_rejects_wrong_horizon_instant() -> None:
    outside = ORIGIN.target_end(Horizon.DAY_AHEAD)
    with pytest.raises(ProbabilisticTemporalError, match="not in"):
        require_probabilistic_target(
            ORIGIN,
            Horizon.DAY_AHEAD,
            REGION,
            ForecastSeries.DEMAND,
            outside,
            CUTOFF,
        )


def test_publication_cutoff_cannot_precede_origin_issue() -> None:
    with pytest.raises(ProbabilisticTemporalError, match="before origin"):
        require_probabilistic_target(
            ORIGIN,
            Horizon.DAY_AHEAD,
            REGION,
            ForecastSeries.DEMAND,
            _target(),
            ORIGIN.issued_at - timedelta(seconds=1),
        )


def test_label_at_cutoff_uses_training_label_rules() -> None:
    days = (ORIGIN.day - DEVELOPMENT_START.date()).days + 30
    series = ActualSeries(_observations(days * 48))
    published_cutoff = ORIGIN.issued_at + timedelta(days=3)
    target = _replace_target(_prob_target(), publication_cutoff=published_cutoff)
    value = require_label_at_cutoff(series, target)
    assert value is not None
    with pytest.raises(ProbabilisticTemporalError, match="No demand"):
        unpublished = _replace_target(
            target,
            publication_cutoff=ORIGIN.issued_at + timedelta(hours=1),
            target_start=_target(),
        )
        require_label_at_cutoff(series, unpublished)


# Purging -----------------------------------------------------------------------


def test_adjacent_origins_day_ahead_windows_are_disjoint() -> None:
    left = ForecastOrigin(date(2024, 1, 10))
    right = ForecastOrigin(date(2024, 1, 11))
    assert not day_ahead_targets_overlap(left, right)


def test_week_ahead_windows_overlap_for_nearby_origins() -> None:
    left = ForecastOrigin(date(2024, 1, 10))
    right = ForecastOrigin(date(2024, 1, 11))
    assert week_ahead_targets_overlap(left, right)
    assert origin_pair_requires_purge(left, right, Horizon.WEEK_AHEAD)


def test_purging_keeps_disjoint_week_ahead_contributors() -> None:
    scoring = ForecastOrigin(date(2024, 2, 1))
    near = ForecastOrigin(date(2024, 1, 31))
    far = ForecastOrigin(date(2024, 1, 1))
    pool = (far, near)
    purged = purged_calibration_origins(pool, scoring, Horizon.WEEK_AHEAD)
    assert near not in purged
    assert far in purged


def test_conservative_week_gap_purges_recent_origins() -> None:
    scoring = ForecastOrigin(date(2024, 3, 15))
    contributor = ForecastOrigin(date(2024, 3, 10))
    gap = (scoring.day - contributor.day).days
    assert gap <= WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS
    assert origin_pair_requires_purge(
        contributor, scoring, Horizon.WEEK_AHEAD, enforce_conservative_week_gap=True
    )


# Schema validation -------------------------------------------------------------


def test_finite_quantile_order_and_interval_consistency() -> None:
    validate_finite([1.0, 2.0], context="x")
    with pytest.raises(ProbabilisticSchemaError, match="finite"):
        validate_finite([float("nan")], context="x")
    levels = (0.1, 0.5, 0.9)
    validate_quantile_monotone(levels, (1.0, 2.0, 3.0))
    with pytest.raises(ProbabilisticSchemaError, match="non-decreasing"):
        validate_quantile_monotone(levels, (3.0, 2.0, 4.0))
    validate_central_interval(0.8, 1.0, 2.0, 3.0)
    with pytest.raises(ProbabilisticSchemaError, match="ordered"):
        validate_central_interval(0.8, 3.0, 2.0, 1.0)


def test_physical_bounds_for_components_and_capacity() -> None:
    validate_physical_bounds(ForecastSeries.DEMAND, 10.0)
    with pytest.raises(ProbabilisticSchemaError, match="non-negative"):
        validate_physical_bounds(ForecastSeries.SOLAR, -0.1)
    validate_physical_bounds(ForecastSeries.WIND, 5.0, installed_capacity_mw=10.0)
    with pytest.raises(ProbabilisticSchemaError, match="installed capacity"):
        validate_physical_bounds(ForecastSeries.WIND, 11.0, installed_capacity_mw=10.0)
    validate_physical_bounds(ForecastSeries.NET_DEMAND, -50.0)


def test_validate_quantile_forecast_and_interval_set() -> None:
    target = _prob_target(series=ForecastSeries.SOLAR)
    quantiles = (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0)
    forecast = QuantileForecast(target, quantiles)
    validate_quantile_forecast(forecast, installed_capacity_mw=10.0)
    intervals = tuple(
        PredictionInterval(level, low, high)
        for level, low, high in zip(
            APPROVED_CENTRAL_INTERVAL_LEVELS,
            (2.5, 2.0, 1.5),
            (3.5, 4.0, 5.0),
            strict=True,
        )
    )
    interval_set = PredictionIntervalSet(target, intervals, 3.5, 3.0)
    validate_interval_set(interval_set)
    bad = PredictionIntervalSet(
        target,
        (
            PredictionInterval(0.50, 1.0, 5.0),
            PredictionInterval(0.80, 2.5, 3.5),
            PredictionInterval(0.90, 0.0, 6.0),
        ),
        3.5,
        3.0,
    )
    with pytest.raises(ProbabilisticSchemaError, match="nest"):
        validate_interval_set(bad)


# Access guards -----------------------------------------------------------------


def test_e04b_paths_and_reserved_year_fail_closed() -> None:
    with pytest.raises(EvalCorpusAccessError, match="E04B cannot read"):
        assert_e04b_readable_path(Path("data/energy/e04_eval/manifest.json"))
    with pytest.raises(ReservedDataError):
        forbid_reserved_year_interval(RESERVED_START)
    assert E04_EVAL_BENCHMARK_SEED == 20260402


def test_e04c_grants_require_matching_protocol_and_kind() -> None:
    stamp = datetime(2027, 1, 1, tzinfo=UTC)
    generation = GenerationGrant("proto", stamp)
    evaluation = EvaluationGrant("proto", stamp)
    assert require_e04c_generation_grant(generation, protocol_sha256="proto") == generation
    granted = require_e04c_eval_grant(evaluation, operation="read", protocol_sha256="proto")
    assert granted == evaluation
    with pytest.raises(EvalCorpusAccessError):
        require_e04c_eval_grant(generation, operation="read", protocol_sha256="proto")
    with pytest.raises(EvalCorpusAccessError):
        require_e04c_eval_grant(evaluation, operation="read", protocol_sha256="other")


def test_adversarial_bypass_of_development_only_origins() -> None:
    """Final-test origins must not pass development guards used by probabilistic rows."""

    for origin in final_test_origins()[:5]:
        with pytest.raises(ReservedDataError):
            require_probabilistic_target(
                origin,
                Horizon.WEEK_AHEAD,
                REGION,
                ForecastSeries.DEMAND,
                origin.targets(Horizon.WEEK_AHEAD)[0],
                origin.issued_at,
            )


def test_last_development_origin_stays_eligible() -> None:
    origin = ForecastOrigin(LAST_DEVELOPMENT_ORIGIN)
    target = require_probabilistic_target(
        origin,
        Horizon.WEEK_AHEAD,
        REGION,
        ForecastSeries.DEMAND,
        origin.targets(Horizon.WEEK_AHEAD)[-1],
        origin.issued_at,
    )
    assert target.origin.day == LAST_DEVELOPMENT_ORIGIN


# Adversarial verification (E04B.1 bounded) --------------------------------------


def test_publication_cutoff_accepts_origin_issue_time_exactly() -> None:
    assert require_publication_cutoff(ORIGIN.issued_at, ORIGIN) == ORIGIN.issued_at
    require_probabilistic_target(
        ORIGIN,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.DEMAND,
        _target(),
        ORIGIN.issued_at,
    )


def test_naive_datetimes_are_rejected_for_targets_and_cutoffs() -> None:
    naive = datetime(2024, 3, 16, 0, 0)
    with pytest.raises(ValueError, match="timezone"):
        require_probabilistic_target(
            ORIGIN,
            Horizon.DAY_AHEAD,
            REGION,
            ForecastSeries.DEMAND,
            naive,
            CUTOFF,
        )


def test_day_ahead_horizon_rejects_week_ahead_only_target() -> None:
    week_only = ORIGIN.targets(Horizon.WEEK_AHEAD)[-1]
    with pytest.raises(ProbabilisticTemporalError, match="not in"):
        require_probabilistic_target(
            ORIGIN,
            Horizon.DAY_AHEAD,
            REGION,
            ForecastSeries.DEMAND,
            week_only,
            CUTOFF,
        )


def test_partition_evidence_boundaries_on_calendar_edges() -> None:
    assert classify_origin(ForecastOrigin(date(2024, 5, 31))) is (
        EvidenceClass.RETROSPECTIVE_SELECTION
    )
    assert classify_origin(ForecastOrigin(date(2024, 6, 1))) is (
        EvidenceClass.RETROSPECTIVE_CALIBRATION
    )
    assert classify_origin(ForecastOrigin(date(2024, 10, 31))) is (
        EvidenceClass.RETROSPECTIVE_CALIBRATION
    )
    assert classify_origin(ForecastOrigin(date(2024, 11, 1))) is EvidenceClass.RETROSPECTIVE


def test_week_ahead_windows_adjacent_by_seven_days_are_disjoint() -> None:
    left = ForecastOrigin(date(2024, 1, 1))
    right = ForecastOrigin(date(2024, 1, 8))
    assert not week_ahead_targets_overlap(left, right)
    assert not origin_pair_requires_purge(left, right, Horizon.WEEK_AHEAD)


def test_interval_set_allows_point_forecast_outside_bands() -> None:
    target = _prob_target()
    intervals = (
        PredictionInterval(0.50, 110.0, 120.0),
        PredictionInterval(0.80, 105.0, 125.0),
        PredictionInterval(0.90, 100.0, 130.0),
    )
    interval_set = PredictionIntervalSet(target, intervals, 100.0, 115.0)
    validate_interval_set(interval_set)


def test_nested_interval_endpoints_not_only_widths() -> None:
    target = _prob_target(series=ForecastSeries.SOLAR)
    nested = PredictionIntervalSet(
        target,
        (
            PredictionInterval(0.50, 2.0, 4.0),
            PredictionInterval(0.80, 1.0, 3.0),
            PredictionInterval(0.90, 0.0, 5.0),
        ),
        3.0,
        3.0,
    )
    with pytest.raises(ProbabilisticSchemaError, match="upper bounds do not nest"):
        validate_interval_set(nested)


def test_quantile_grid_rejects_wrong_level_count() -> None:
    target = _prob_target()
    with pytest.raises(ValueError, match="APPROVED_QUANTILE_LEVELS"):
        QuantileForecast(target, (1.0, 2.0, 3.0, 4.0, 5.0, 6.0))


def test_net_demand_may_be_negative_gross_demand_may_not() -> None:
    validate_physical_bounds(ForecastSeries.NET_DEMAND, -1_000.0)
    with pytest.raises(ProbabilisticSchemaError, match="Demand"):
        validate_physical_bounds(ForecastSeries.DEMAND, -0.001)


def test_reserved_year_interval_boundary() -> None:
    last_dev = RESERVED_START - INTERVAL
    assert forbid_reserved_year_interval(last_dev) == last_dev
    with pytest.raises(ReservedDataError):
        forbid_reserved_year_interval(RESERVED_START)


def test_e04_eval_path_guard_relative_symlink_and_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    energy = tmp_path / "data" / "energy"
    corpus = energy / E04_EVAL_DATA_SEGMENT
    corpus.mkdir(parents=True)
    (corpus / "manifest.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(EvalCorpusAccessError):
        assert_e04b_readable_path(Path("data/energy/../energy/e04_eval/manifest.json"))
    case_path = energy / "E04_EVAL" / "manifest.json"
    case_path.parent.mkdir(parents=True, exist_ok=True)
    case_path.write_text("{}", encoding="utf-8")
    with pytest.raises(EvalCorpusAccessError):
        assert_e04b_readable_path(Path("data/energy/E04_EVAL/manifest.json"))
    link = tmp_path / "alias.csv"
    link.symlink_to(corpus / "manifest.json")
    with pytest.raises(EvalCorpusAccessError):
        assert_e04b_readable_path(link)
    safe = tmp_path / "data" / "energy" / "benchmark" / "demand.csv"
    safe.parent.mkdir(parents=True)
    safe.write_text("x", encoding="utf-8")
    assert assert_e04b_readable_path(Path("data/energy/benchmark/demand.csv")) == safe.resolve()


def test_renamed_directory_without_eval_segment_is_not_blocked(tmp_path: Path) -> None:
    """Corpus relocated to another folder name is not inferable from path alone (E04C-A loader)."""

    decoy = tmp_path / "data" / "energy" / "eval_corpus_20260402"
    decoy.mkdir(parents=True)
    assert assert_e04b_readable_path(decoy / "manifest.json") == (decoy / "manifest.json").resolve()


def test_memory_constants_are_shared_not_enforced_here() -> None:
    assert MEMORY_LIMIT_BYTES is supervisor_budget.MEMORY_LIMIT_BYTES
    assert MEMORY_TARGET_BYTES is supervisor_budget.MEMORY_TARGET_BYTES


def test_e04c_grant_types_are_stubs_without_on_disk_authorisation() -> None:
    assert AUTHORISATION_SCHEMA_EVALUATION.endswith("-1")
    with pytest.raises(EvalCorpusAccessError):
        require_e04c_eval_grant(object(), operation="read", protocol_sha256="x")
