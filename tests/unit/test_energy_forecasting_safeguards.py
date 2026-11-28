"""E03A temporal split and leakage safeguards, on small hand-built data."""

from __future__ import annotations

import ast
import csv
import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT

from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.forecasting import benchmark, splits
from grid_reliability.energy.forecasting.benchmark import (
    FORECASTING_DATASETS,
    SeriesKey,
    load_development_data,
    read_development_data,
)
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    PointInTimeView,
    WeatherForecast,
    WeatherForecasts,
    training_label,
)
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    RESERVED_START,
    ForecastOrigin,
    Horizon,
    ReservedDataError,
    development_folds,
    final_test_origins,
    frozen_diagnostic_fold,
    require_development_interval,
    require_development_origin,
)
from grid_reliability.energy.provenance import ProvenanceError
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL, format_utc

PUBLICATION_DELAY = timedelta(hours=24)
ORIGIN = ForecastOrigin(date(2023, 2, 15))


def _observations(days: int = 60) -> list[Observation]:
    """Each value is its own row number, so a lookup shows exactly which row it used."""

    return [
        Observation(start, float(i), start + INTERVAL + PUBLICATION_DELAY)
        for i in range(days * 48)
        for start in [DEVELOPMENT_START + i * INTERVAL]
    ]


def _vintage(day: date, value: float = 5.0, days: int = 9) -> list[WeatherForecast]:
    issued = datetime(day.year, day.month, day.day, tzinfo=UTC)
    return [
        WeatherForecast(issued, issued + timedelta(hours=5), issued + i * INTERVAL, value, 4, 0)
        for i in range(days * 48)
        if issued + i * INTERVAL < RESERVED_START
    ]


def _view(
    observations: list[Observation], weather: list[WeatherForecast], origin: ForecastOrigin = ORIGIN
) -> PointInTimeView:
    return PointInTimeView(origin, ActualSeries(observations), WeatherForecasts(weather))


def _feature_snapshot(view: PointInTimeView) -> list[object]:
    targets = view.origin.targets(Horizon.WEEK_AHEAD)
    return [
        view.latest_actual(),
        [view.seasonal_actual(t, period) for t in targets for period in (1, 7)],
        [view.actual(DEVELOPMENT_START + i * INTERVAL) for i in range(60 * 48)],
        view.weather(targets),
    ]


# Horizons and origins --------------------------------------------------------


@pytest.mark.parametrize(("horizon", "count"), [(Horizon.DAY_AHEAD, 48), (Horizon.WEEK_AHEAD, 336)])
def test_horizons_are_contiguous_half_hours_from_the_next_utc_midnight(
    horizon: Horizon, count: int
) -> None:
    targets = ORIGIN.targets(horizon)
    assert len(targets) == count
    assert targets[0] == datetime(2023, 2, 16, tzinfo=UTC)
    assert {b - a for a, b in pairwise(targets)} == {INTERVAL}
    assert targets[-1] + INTERVAL == ORIGIN.target_end(horizon)
    assert targets[0] - ORIGIN.issued_at == timedelta(hours=18)


@pytest.mark.parametrize("day", [date(2024, 3, 30), date(2024, 10, 26)])
def test_clock_changes_do_not_change_the_horizon_length(day: date) -> None:
    assert len(ForecastOrigin(day).targets(Horizon.DAY_AHEAD)) == 48
    assert len(ForecastOrigin(day).targets(Horizon.WEEK_AHEAD)) == 336


# Splits ----------------------------------------------------------------------


def test_folds_cover_2024_once_in_order_without_reaching_2025() -> None:
    folds = development_folds()
    assert [fold.name for fold in folds] == [f"2024-{m:02d}" for m in range(1, 13)]
    origins = [origin for fold in folds for origin in fold.validation]
    assert origins == sorted(set(origins))
    assert (origins[0].day, origins[-1].day) == (date(2024, 1, 1), date(2024, 12, 24))
    assert len(origins) == 359
    assert origins[-1].target_end(Horizon.WEEK_AHEAD) == RESERVED_START
    assert frozen_diagnostic_fold().validation == tuple(origins)


def test_training_expands_and_precedes_each_fit() -> None:
    previous = 0
    for fold in development_folds():
        assert fold.fit_cutoff == fold.validation[0].issued_at
        assert fold.training[0].day == date(2023, 1, 29)
        assert all(origin.issued_at < fold.fit_cutoff for origin in fold.training)
        assert len(fold.training) > previous
        previous = len(fold.training)


def test_final_origins_are_fixed_dates_covered_by_both_the_data_and_a_vintage() -> None:
    origins = final_test_origins()
    assert (origins[0].day, origins[-1].day, len(origins)) == (
        date(2024, 12, 31),
        date(2025, 12, 23),
        358,
    )
    assert origins[0].target_start == RESERVED_START
    assert origins[-1].target_end(Horizon.WEEK_AHEAD) <= splits.BENCHMARK_END
    assert not set(origins) & set(frozen_diagnostic_fold().validation)
    for origin in origins:
        with pytest.raises(ReservedDataError):
            require_development_origin(origin)


def test_the_interval_boundary_is_exact() -> None:
    last = RESERVED_START - INTERVAL
    assert require_development_interval(last) == last
    with pytest.raises(ReservedDataError):
        require_development_interval(RESERVED_START)
    with pytest.raises(ValueError, match="timezone"):
        require_development_interval(datetime(2024, 1, 1))


def test_containers_and_views_refuse_the_reserved_year() -> None:
    reserved = Observation(RESERVED_START, 1.0, RESERVED_START + timedelta(days=2))
    with pytest.raises(ReservedDataError):
        ActualSeries([reserved])
    # Issued in 2024, but the last valid times are in 2025.
    issued = datetime(2024, 12, 30, tzinfo=UTC)
    with pytest.raises(ReservedDataError):
        WeatherForecasts(
            [WeatherForecast(issued, issued + timedelta(hours=5), RESERVED_START, 1, 1, 0)]
        )
    with pytest.raises(ReservedDataError):
        _view(_observations(), [], ForecastOrigin(date(2024, 12, 25)))


# Point-in-time actuals -------------------------------------------------------


def test_latest_actual_respects_the_publication_delay() -> None:
    latest = _view(_observations(), []).latest_actual()
    # Origin 15 Feb 06:00; the newest published interval ended 24 hours earlier.
    assert latest.start == datetime(2023, 2, 14, 5, 30, tzinfo=UTC)
    assert latest.available_at == ORIGIN.issued_at


def test_a_value_published_exactly_at_the_origin_is_usable_and_the_next_is_not() -> None:
    view = _view(_observations(), [])
    boundary = ORIGIN.issued_at - PUBLICATION_DELAY - INTERVAL
    assert view.actual(boundary) is not None
    assert view.actual(boundary + INTERVAL) is None


@pytest.mark.parametrize(
    ("target", "period", "source"),
    [
        # Day ahead: early half-hours reach back two days, later ones three.
        (datetime(2023, 2, 16, 5, 30), 1, datetime(2023, 2, 14, 5, 30)),
        (datetime(2023, 2, 16, 6, 0), 1, datetime(2023, 2, 13, 6, 0)),
        (datetime(2023, 2, 16, 12, 0), 7, datetime(2023, 2, 9, 12, 0)),
        # Week ahead: one week back has not happened or is unpublished.
        (datetime(2023, 2, 22, 12, 0), 7, datetime(2023, 2, 8, 12, 0)),
        (datetime(2023, 2, 22, 23, 30), 1, datetime(2023, 2, 13, 23, 30)),
    ],
)
def test_seasonal_values_are_the_nearest_published_whole_periods(
    target: datetime, period: int, source: datetime
) -> None:
    found = _view(_observations(), []).seasonal_actual(target.replace(tzinfo=UTC), period)
    assert found.start == source.replace(tzinfo=UTC)
    assert found.value_mw == (found.start - DEVELOPMENT_START) // INTERVAL


def test_seasonal_lookup_rejects_other_periods_and_other_targets() -> None:
    view = _view(_observations(), [])
    with pytest.raises(ValueError, match="period_days"):
        view.seasonal_actual(ORIGIN.target_start, 2)
    with pytest.raises(TemporalIntegrityError, match="not a target"):
        view.seasonal_actual(ORIGIN.target_end(Horizon.WEEK_AHEAD), 1)


def test_gaps_early_availability_and_ambiguous_versions_are_refused() -> None:
    rows = _observations(2)
    with pytest.raises(TemporalIntegrityError, match="without gaps"):
        ActualSeries(rows[:10] + rows[11:])
    with pytest.raises(TemporalIntegrityError, match="without gaps"):
        ActualSeries(rows[1:])
    with pytest.raises(TemporalIntegrityError, match="before it happens"):
        ActualSeries([replace(rows[0], available_at=rows[0].start), *rows[1:]])
    with pytest.raises(TemporalIntegrityError, match="share an availability"):
        ActualSeries([*rows, replace(rows[3], value_mw=-1.0)])


def test_a_revision_published_after_the_origin_is_invisible() -> None:
    rows = _observations()
    start = datetime(2023, 2, 10, tzinfo=UTC)
    original = next(item for item in rows if item.start == start)
    late = Observation(start, 999999.0, ORIGIN.issued_at + INTERVAL)
    early = Observation(start, 777777.0, ORIGIN.issued_at - INTERVAL)
    assert _view([*rows, late], []).actual(start) == original
    assert _view([*rows, late, early], []).actual(start) == early
    assert ActualSeries([*rows, late]).scoring_actual(start) == late.value_mw


def test_changing_everything_unknown_at_the_origin_changes_no_input() -> None:
    """Perturb future values, add later revisions and add other weather vintages."""

    rows = _observations()
    weather = _vintage(ORIGIN.day)
    baseline = _feature_snapshot(_view(rows, weather))
    poisoned = [
        item if item.available_at <= ORIGIN.issued_at else replace(item, value_mw=1e9)
        for item in rows
    ]
    revisions = [
        Observation(item.start, -1e9, ORIGIN.issued_at + timedelta(days=1, minutes=1))
        for item in rows
        if item.start < ORIGIN.issued_at
    ]
    others = [
        record
        for offset in (-1, 1, 2)
        for record in _vintage(ORIGIN.day + timedelta(days=offset), value=40.0)
    ]
    assert poisoned != rows
    assert _feature_snapshot(_view(poisoned + revisions, weather + others)) == baseline
    # The snapshot is sensitive: changing something that was known does change it.
    known = [replace(rows[0], value_mw=-5.0), *rows[1:]]
    assert _feature_snapshot(_view(known, weather)) != baseline


def test_history_for_fitting_stops_at_the_first_unpublished_value() -> None:
    rows = _observations(10)
    cutoff = rows[100].available_at
    assert ActualSeries(rows).history_known_at(cutoff) == [float(i) for i in range(101)]


def test_training_labels_must_be_published_by_the_fit_cutoff() -> None:
    series = ActualSeries(_observations())
    origin = ForecastOrigin(date(2023, 2, 10))
    cutoff = ORIGIN.issued_at
    known = datetime(2023, 2, 14, 5, 30, tzinfo=UTC)
    assert training_label(series, origin, known, cutoff) is not None
    assert training_label(series, origin, known + INTERVAL, cutoff) is None
    with pytest.raises(TemporalIntegrityError, match="precede the fit cutoff"):
        training_label(series, ORIGIN, ORIGIN.target_start, cutoff)
    with pytest.raises(TemporalIntegrityError, match="not a target"):
        training_label(series, origin, DEVELOPMENT_START, cutoff)


# Weather ---------------------------------------------------------------------


def test_only_the_origin_vintage_is_used_with_no_fallback() -> None:
    older = _vintage(ORIGIN.day - timedelta(days=1), value=1.0)
    newer = _vintage(ORIGIN.day + timedelta(days=1), value=3.0)
    targets = ORIGIN.targets(Horizon.WEEK_AHEAD)
    with pytest.raises(TemporalIntegrityError, match="no forecast"):
        _view(_observations(), older + newer).weather(targets)
    used = _view(_observations(), older + _vintage(ORIGIN.day, 2.0) + newer).weather(targets)
    assert {record.temperature_c for record in used} == {2.0}
    assert {record.issued_at for record in used} == {ORIGIN.vintage_issued_at}


def test_a_late_vintage_is_refused() -> None:
    late = [
        replace(record, available_at=ORIGIN.issued_at + INTERVAL) for record in _vintage(ORIGIN.day)
    ]
    with pytest.raises(TemporalIntegrityError, match="not yet available"):
        _view(_observations(), late).weather(ORIGIN.targets(Horizon.DAY_AHEAD))


# Benchmark loading -----------------------------------------------------------


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _dataset(root: Path, *, feeders: tuple[str, ...] = ("F1", "F2")) -> Path:
    """Four 2023 half-hours, then 2025 rows whose measured values cannot be parsed."""

    root.mkdir(parents=True, exist_ok=True)
    nodes = [{"node_id": f, "node_type": "feeder", "region_id": "R"} for f in ("F1", "F2")]
    _write(root / "network_topology.csv", nodes)
    demand: list[dict[str, object]] = []
    generation: list[dict[str, object]] = []
    for position, feeder in enumerate(feeders, 1):
        for start in [DEVELOPMENT_START + i * INTERVAL for i in range(4)] + [RESERVED_START]:
            reserved = start >= RESERVED_START
            common = {
                "geography_level": "feeder",
                "geography_id": feeder,
                "interval_start_utc": format_utc(start),
                "available_at_utc": "RESERVED"
                if reserved
                else format_utc(start + INTERVAL + timedelta(hours=position)),
            }
            value = "RESERVED" if reserved else position
            demand.append({**common, "demand_mw": value})
            generation.append(
                {
                    **common,
                    "technology": "solar",
                    "generation_mw": value,
                    "installed_capacity_mw": "RESERVED" if reserved else 10 * position,
                }
            )
    _write(root / "demand.csv", demand)
    _write(root / "renewable_generation.csv", generation)
    _write(
        root / "weather_forecasts.csv",
        [
            {
                "region_id": "R",
                "issued_at_utc": "2024-12-31T00:00:00Z",
                "available_at_utc": "2024-12-31T05:00:00Z",
                "valid_start_utc": valid,
                "temperature_c": value,
                "wind_speed_mps": value,
                "solar_irradiance_wm2": value,
            }
            for valid, value in (
                ("2024-12-31T23:30:00Z", 1),
                ("2025-01-01T00:00:00Z", "RESERVED"),
            )
        ],
    )
    return root


def test_loading_drops_reserved_rows_before_parsing_their_values(tmp_path: Path) -> None:
    data = read_development_data(_dataset(tmp_path))
    demand, solar = SeriesKey("demand", "R"), SeriesKey("solar", "R")
    assert set(data.actuals) == {demand, solar}
    assert data.installed_capacity_mw == {solar: 30.0}
    for series in data.actuals.values():
        assert len(series) == 4
        assert series.last_start < RESERVED_START
        assert series.scoring_actual(DEVELOPMENT_START) == 3.0
    assert len(data.weather["R"]) == 1


def test_a_regional_sum_is_available_only_when_every_feeder_is(tmp_path: Path) -> None:
    series = read_development_data(_dataset(tmp_path)).actuals[SeriesKey("demand", "R")]
    first_complete = DEVELOPMENT_START + INTERVAL + timedelta(hours=2)
    assert series.known_at(DEVELOPMENT_START, first_complete - INTERVAL) is None
    assert series.known_at(DEVELOPMENT_START, first_complete) is not None


def test_partial_regional_sums_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ProvenanceError, match="Incomplete regional sum"):
        read_development_data(_dataset(tmp_path, feeders=("F1",)))


def test_only_declared_datasets_are_opened(tmp_path: Path) -> None:
    root = _dataset(tmp_path)
    # None of the other datasets exists, so reading any of them would fail.
    read_development_data(root)
    assert {path.stem for path in root.iterdir()} == set(FORECASTING_DATASETS)


def _manifest(root: Path, **changes: object) -> None:
    manifest = {
        "purpose": "analytical_benchmark",
        "random_seed": benchmark.BENCHMARK_SEED,
        "range": {"start_utc": "2023-01-01T00:00:00Z", "end_utc": "2026-01-01T00:00:00Z"},
        "lineage": [{"generator_version": benchmark.BENCHMARK_GENERATOR_VERSION}],
        "datasets": {
            path.stem: {"filename": path.name, "sha256": sha256_file(path)}
            for path in root.glob("*.csv")
        },
        **changes,
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    report = {"status": "PASSED", "manifest_sha256": sha256_file(root / "manifest.json")}
    (root / "quality_report.json").write_text(json.dumps(report), encoding="utf-8")


def test_the_pinned_validated_benchmark_loads(tmp_path: Path) -> None:
    root = _dataset(tmp_path)
    _manifest(root)
    assert len(load_development_data(root).actuals) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"purpose": "ci_fixture"},
        {"random_seed": 1},
        {"range": {"start_utc": "2023-01-01T00:00:00Z", "end_utc": "2027-01-01T00:00:00Z"}},
        {"lineage": [{"generator_version": "1.0.1"}]},
    ],
)
def test_any_other_dataset_is_refused(tmp_path: Path, changes: dict[str, object]) -> None:
    root = _dataset(tmp_path)
    _manifest(root, **changes)
    with pytest.raises(ProvenanceError):
        load_development_data(root)


def test_forecasting_code_does_not_reach_the_generator_internals_or_truth_datasets() -> None:
    """A static guard on imports and file names; it cannot detect every route."""

    package = REPOSITORY_ROOT / "src/grid_reliability/energy/forecasting"
    forbidden_text = ("weather_actuals.csv", "scenario_calendar.csv", "interruptions.csv")
    for path in package.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert not any(name in source for name in forbidden_text), path.name
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.endswith("energy.synthetic"):
                    assert [alias.name for alias in node.names] == ["GENERATOR_VERSION"]
                assert not node.module.endswith("energy.physics"), path.name
