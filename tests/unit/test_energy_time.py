"""Settlement periods, clock changes, point-in-time selection and safe joins."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

import pytest
from support import REPOSITORY_ROOT, copy_workspace, ingest

from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.data_generation.config import load_generation_config
from grid_reliability.data_generation.pipeline import build_dataset_bundle, generate_datasets
from grid_reliability.energy.temporal import TemporalIntegrityError, as_of, join_one
from grid_reliability.energy.timebase import (
    LONDON,
    format_utc,
    interval_start_for,
    iter_utc,
    localise,
    parse_utc,
    periods_in_day,
    settlement_period,
)
from grid_reliability.reliability.config import load_reliability_config
from grid_reliability.validation.field_rules import parse_timestamp

SPRING, AUTUMN = date(2026, 3, 29), date(2026, 10, 25)


@pytest.mark.parametrize(("day", "periods"), [(SPRING, 46), (AUTUMN, 50), (date(2026, 6, 1), 48)])
def test_periods_per_settlement_day(day: date, periods: int) -> None:
    assert periods_in_day(day) == periods
    starts = [interval_start_for(day, number) for number in range(1, periods + 1)]
    assert [settlement_period(start) for start in starts] == [
        (day, number) for number in range(1, periods + 1)
    ]
    assert len(set(starts)) == periods
    with pytest.raises(ValueError, match="settlement periods"):
        interval_start_for(day, periods + 1)


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        # In summer time the settlement day starts at 23:00 UTC on the previous day.
        ("2026-06-30T23:00:00Z", (date(2026, 7, 1), 1)),
        ("2026-06-30T22:30:00Z", (date(2026, 6, 30), 48)),
        # Spring: 00:30 UTC is period 2; the next half-hour is 02:00 local, period 3.
        ("2026-03-29T00:30:00Z", (SPRING, 2)),
        ("2026-03-29T01:00:00Z", (SPRING, 3)),
        # Autumn: both 01:00 local half-hours get their own period.
        ("2026-10-25T00:00:00Z", (AUTUMN, 3)),
        ("2026-10-25T01:00:00Z", (AUTUMN, 5)),
    ],
)
def test_known_settlement_period_mappings(utc: str, expected: tuple[date, int]) -> None:
    assert settlement_period(parse_utc(utc)) == expected


def test_a_year_of_half_hours_maps_one_to_one() -> None:
    instants = iter_utc(datetime(2026, 1, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC))
    keys = {settlement_period(instant) for instant in instants}
    assert len(instants) == len(keys) == 365 * 48
    for day, period in list(keys)[::997]:
        assert settlement_period(interval_start_for(day, period)) == (day, period)


def test_naive_ambiguous_and_nonexistent_times_are_refused() -> None:
    with pytest.raises(ValueError, match="no timezone"):
        parse_utc("2026-01-01T00:00:00")
    with pytest.raises(ValueError, match="does not exist"):
        localise(datetime(2026, 3, 29, 1, 30))
    with pytest.raises(ValueError, match="ambiguous"):
        localise(datetime(2026, 10, 25, 1, 30))
    assert format_utc(localise(datetime(2026, 7, 1, 12, 0))) == "2026-07-01T11:00:00Z"
    with pytest.raises(ValueError, match="half-hour"):
        settlement_period(parse_utc("2026-01-01T00:15:00Z"))


def test_ingestion_and_reliability_refuse_naive_timestamps() -> None:
    with pytest.raises(ValueError, match="timezone offset"):
        parse_timestamp("2026-01-01T00:00:00")
    with pytest.raises(ConfigurationError, match="timezone offset"):
        load_reliability_config(
            "configs/reliability_ci.yaml",
            project_root=REPOSITORY_ROOT,
            assessment_start="2026-01-01T00:00:00",
        )


@pytest.mark.parametrize("wall", ["2026-03-29T01:30:00", "2026-10-25T01:30:00"])
def test_generator_config_refuses_unusable_wall_times(wall: str) -> None:
    with pytest.raises(ConfigurationError, match=r"does not exist|ambiguous"):
        load_generation_config(
            "configs/synthetic_data_ci.yaml",
            project_root=REPOSITORY_ROOT,
            start=wall,
            end="2026-12-01T00:00:00",
        )


@pytest.mark.parametrize(
    ("start", "end", "hours"),
    [
        ("2026-03-28T00:00:00", "2026-03-31T00:00:00", 71),
        ("2026-10-24T00:00:00", "2026-10-27T00:00:00", 73),
    ],
)
def test_legacy_pipeline_is_correct_across_clock_changes(
    start: str, end: str, hours: int, tmp_path
) -> None:
    """D-19: wall-clock stepping used to duplicate and skip hours."""

    root = copy_workspace(tmp_path)
    config = load_generation_config(
        root / "configs/synthetic_data.yaml", project_root=root, start=start, end=end
    )
    bundle = build_dataset_bundle(config)
    instants = [
        datetime.fromisoformat(row["weather_timestamp"]).astimezone(UTC)
        for row in bundle.weather_data
        if row["grid_region"] == "GRID-NORTH"
    ]
    assert len(instants) == hours
    assert {b - a for a, b in pairwise(instants)} == {timedelta(hours=1)}
    for outage in bundle.outage_history:
        real = datetime.fromisoformat(outage["restoration_time"]).astimezone(UTC) - (
            datetime.fromisoformat(outage["outage_start"]).astimezone(UTC)
        )
        assert real == timedelta(minutes=outage["duration_minutes"])
    generate_datasets(config, project_root=root)
    assert ingest(root, profile="local").metrics.total_metrics().invalid_records == 0


def test_generator_config_range_ending_in_the_repeated_hour_is_ordered_by_elapsed_time() -> None:
    config = load_generation_config(
        "configs/synthetic_data_ci.yaml",
        project_root=REPOSITORY_ROOT,
        start="2026-10-25T01:30:00+01:00",
        end="2026-10-25T01:00:00+00:00",
    )
    assert config.start_timestamp.astimezone(LONDON).utcoffset() == timedelta(hours=1)


def _forecast(issued: str, available: str, value: float) -> dict[str, object]:
    return {
        "region_id": "R",
        "valid_start_utc": "2026-01-08T00:00:00Z",
        "issued_at_utc": issued,
        "available_at_utc": available,
        "temperature_c": value,
    }


def test_as_of_selects_only_what_was_known_at_the_decision_time() -> None:
    old = _forecast("2026-01-01T00:00:00Z", "2026-01-01T05:00:00Z", 1.0)
    newer = _forecast("2026-01-02T00:00:00Z", "2026-01-02T05:00:00Z", 2.0)
    arguments = {"key_fields": ("region_id", "valid_start_utc"), "version_field": "issued_at_utc"}
    key = ("R", "2026-01-08T00:00:00Z")

    def chosen(rows: list[dict[str, object]], when: str) -> object:
        selected = as_of(rows, parse_utc(when), **arguments)
        return selected[key]["temperature_c"] if key in selected else None

    assert chosen([old, newer], "2026-01-01T04:59:00Z") is None
    # Issued but not yet available.
    assert chosen([old, newer], "2026-01-02T04:00:00Z") == 1.0
    assert chosen([old, newer], "2026-01-02T05:00:00Z") == 2.0
    # Adding or changing anything published later cannot change an earlier view.
    future = _forecast("2026-01-03T00:00:00Z", "2026-01-03T05:00:00Z", 99.0)
    for rows in ([old, newer], [future, newer, old], [old, newer, {**future, "temperature_c": -5}]):
        assert chosen(rows, "2026-01-02T12:00:00Z") == 2.0
    with pytest.raises(TemporalIntegrityError, match="Conflicting"):
        chosen([old, {**old, "temperature_c": 7.0}], "2026-01-05T00:00:00Z")
    with pytest.raises(ValueError, match="no timezone"):
        as_of([old], datetime(2026, 1, 5), **arguments)


def test_as_of_does_not_leak_a_later_revision_of_an_earlier_interval() -> None:
    first = {
        "id": "x",
        "interval": "t",
        "available_at_utc": "2026-01-02T00:00:00Z",
        "value": 10,
    }
    revision = {**first, "available_at_utc": "2026-03-01T00:00:00Z", "value": 12}
    view = as_of([first, revision], parse_utc("2026-02-01T00:00:00Z"), key_fields=("id",))
    assert view[("x",)]["value"] == 10


def test_joins_refuse_to_duplicate_or_drop_intervals() -> None:
    left = [{"t": "1", "d": 5}, {"t": "2", "d": 6}]
    right = [{"t": "1", "w": 1}, {"t": "2", "w": 2}]
    assert [(a["d"], b["w"]) for a, b in join_one(left, right, on=("t",))] == [(5, 1), (6, 2)]
    with pytest.raises(TemporalIntegrityError, match="duplicate join key"):
        join_one(left, [*right, {"t": "1", "w": 3}], on=("t",))
    with pytest.raises(TemporalIntegrityError, match="No right row"):
        join_one(left, right[:1], on=("t",))
