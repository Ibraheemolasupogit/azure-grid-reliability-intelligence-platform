"""Reporting-period convention: incidence by start, downtime by actual overlap.

Expected values are worked out by hand, or counted minute by minute independently of
the implementation. This is a local convention, not a regulatory method.
"""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from support import REPOSITORY_ROOT, copy_workspace, ingest

from grid_reliability.data_generation.config import load_generation_config
from grid_reliability.data_generation.pipeline import generate_datasets
from grid_reliability.reliability.aggregation import assessment_periods, calculate_results
from grid_reliability.reliability.config import ReliabilityConfig, load_reliability_config
from grid_reliability.reliability.data import count_outages_outside_assessment, load_inputs
from grid_reliability.reliability.models import ClassifiedOutage, ReliabilityResult
from grid_reliability.reliability.outage_classification import classify_outages
from grid_reliability.reliability.pipeline import _system_summary, run_reliability
from grid_reliability.reliability.plausibility import implausible_outage_ids
from grid_reliability.reliability.population import build_population

CUSTOMERS = 100


def _config(start: str, end: str, frequency: str = "full") -> ReliabilityConfig:
    return load_reliability_config(
        "configs/reliability_ci.yaml",
        project_root=REPOSITORY_ROOT,
        assessment_start=start,
        assessment_end=end,
        period_frequency=frequency,
    )


def _row(outage_id: str, start: str, end: str, customers: int) -> dict[str, Any]:
    elapsed = datetime.fromisoformat(end).astimezone(UTC) - datetime.fromisoformat(
        start
    ).astimezone(UTC)
    return {
        "outage_id": outage_id,
        "outage_type": "unplanned",
        "outage_start": start,
        "restoration_time": end,
        "duration_minutes": int(elapsed / timedelta(minutes=1)),
        "grid_region": "R",
        "substation_id": "S",
        "feeder_id": "F",
        "primary_asset_id": "X",
        "cause_category": "unknown",
        "customers_interrupted": customers,
        "estimated_load_lost_mw": 0.1,
        "planned_flag": False,
        "severe_weather_related": False,
    }


def _datasets() -> dict[str, list[dict[str, Any]]]:
    return {
        "asset_inventory": [
            {"asset_type": "feeder", "grid_region": "R", "substation_id": "S", "feeder_id": "F"}
        ],
        "customer_populations": [
            {
                "feeder_id": "F",
                "customer_segment": "residential",
                "customer_count": CUSTOMERS,
                "effective_from": "2020-01-01",
            }
        ],
    }


def _run(
    rows: list[dict[str, Any]], config: ReliabilityConfig
) -> tuple[list[ReliabilityResult], list[ClassifiedOutage]]:
    """Feeder results in period order, plus the classified events."""

    outages, _ = classify_outages(rows, config)
    flagged = implausible_outage_ids(outages, {"F": CUSTOMERS})
    results = calculate_results(
        build_population(_datasets(), config), outages, config, "p", implausible_outages=flagged
    )
    return results, outages


def _feeder(results: list[ReliabilityResult]) -> list[ReliabilityResult]:
    return [row for row in results if row.entity.entity_type.value == "feeder"]


def _measures(row: ReliabilityResult) -> tuple[Any, ...]:
    return (
        row.customer_interruptions,
        row.customer_interruption_minutes,
        row.saifi,
        row.saidi_minutes,
        row.caidi_minutes,
    )


def test_year_boundary_carry_out_and_carry_in() -> None:
    # 50 of 100 customers, 23:00 on 31 December to 02:00 on 1 January.
    rows = [_row("A", "2025-12-31T23:00:00+00:00", "2026-01-01T02:00:00+00:00", 50)]
    config = _config("2025-12-31T00:00:00Z", "2026-01-02T00:00:00Z", "daily")
    results, outages = _run(rows, config)
    old_year, new_year = _feeder(results)

    assert _measures(old_year) == (50, 3000.0, 0.5, 30.0, 60.0)
    assert (old_year.carried_in_outage_count, old_year.carried_out_outage_count) == (0, 1)
    assert old_year.asai == pytest.approx(1 - 30 / 1440)

    # No new interruption, two hours of carried-in downtime.
    assert _measures(new_year) == (0, 6000.0, 0.0, 60.0, None)
    assert (new_year.outage_count, new_year.carried_in_outage_count) == (0, 1)
    assert new_year.carried_in_customer_minutes == 6000.0
    assert new_year.asai == pytest.approx(1 - 60 / 1440)

    summary = _system_summary(results, outages, config.assessment_start)
    assert summary["population_denominator"] == CUSTOMERS  # not once per period
    assert (summary["total_outages"], summary["carried_in_outages"]) == (1, 0)
    assert summary["system_saifi"] == 0.5
    assert summary["system_saidi_minutes"] == 90.0
    assert summary["system_caidi_minutes"] == 180.0
    assert summary["system_asai"] == pytest.approx(1 - 90 / 2880)


def test_zero_new_interruptions_with_carried_in_downtime() -> None:
    rows = [_row("A", "2025-12-31T23:00:00+00:00", "2026-01-01T02:00:00+00:00", 50)]
    config = _config("2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z")
    results, outages = _run(rows, config)
    row = _feeder(results)[0]
    assert _measures(row) == (0, 6000.0, 0.0, 60.0, None)
    assert row.total_outage_duration_minutes == 120.0
    # Event statistics belong to the period where the event started.
    assert (row.mean_outage_duration_minutes, row.unplanned_outage_count) == (None, 0)
    # Carried-in downtime must not be described as an absence of outages.
    assert "INSUFFICIENT_OUTAGE_HISTORY" not in row.reason_codes
    assert "NO_UNPLANNED_OUTAGES" not in row.reason_codes
    summary = _system_summary(results, outages, config.assessment_start)
    assert (summary["total_outages"], summary["carried_in_outages"]) == (0, 1)
    assert (summary["system_saifi"], summary["system_caidi_minutes"]) == (0.0, None)
    assert summary["system_saidi_minutes"] == 60.0


@pytest.mark.parametrize(
    ("start", "end", "new", "minutes", "carried_in", "carried_out"),
    [
        # Window 10:00-12:00. Times are start and restoration of one 10-customer event.
        ("10:30", "11:00", 1, 30, 0, 0),  # wholly inside
        ("09:30", "10:15", 0, 15, 1, 0),  # overlaps the start
        ("11:45", "12:30", 1, 15, 0, 1),  # overlaps the end
        ("09:00", "13:00", 0, 120, 1, 1),  # spans the whole window
        ("10:00", "12:00", 1, 120, 0, 0),  # exactly the window
        ("09:00", "10:00", 0, 0, 0, 0),  # restored as the window opens
        ("12:00", "12:30", 0, 0, 0, 0),  # starts as the window closes
    ],
)
def test_partial_overlaps(
    start: str, end: str, new: int, minutes: int, carried_in: int, carried_out: int
) -> None:
    rows = [_row("A", f"2026-01-01T{start}:00+00:00", f"2026-01-01T{end}:00+00:00", 10)]
    results, _ = _run(rows, _config("2026-01-01T10:00:00Z", "2026-01-01T12:00:00Z"))
    row = _feeder(results)[0]
    assert row.customer_interruptions == 10 * new
    assert row.customer_interruption_minutes == 10 * minutes
    assert (row.carried_in_outage_count, row.carried_out_outage_count) == (carried_in, carried_out)
    assert row.asai == pytest.approx(1 - minutes * 10 / CUSTOMERS / 120)


def test_simultaneous_outages_across_a_boundary() -> None:
    rows = [
        _row("A", "2026-01-01T23:00:00+00:00", "2026-01-02T01:00:00+00:00", 40),
        _row("B", "2026-01-01T23:30:00+00:00", "2026-01-02T00:30:00+00:00", 60),
    ]
    results, _ = _run(rows, _config("2026-01-01T00:00:00Z", "2026-01-03T00:00:00Z", "daily"))
    first, second = _feeder(results)
    # Each side: A 40 x 60 minutes plus B 60 x 30 minutes.
    assert _measures(first) == (100, 4200.0, 1.0, 42.0, 42.0)
    assert _measures(second) == (0, 4200.0, 0.0, 42.0, None)
    for row in (first, second):
        # The union of outage windows is 60 minutes on each side, with one overlap.
        assert (row.merged_outage_minutes, row.overlap_count) == (60.0, 1)
        assert row.total_outage_duration_minutes == 90.0


def test_a_whole_feeder_off_for_several_periods_has_zero_availability() -> None:
    rows = [_row("A", "2026-01-01T12:00:00+00:00", "2026-01-02T12:00:00+00:00", CUSTOMERS)]
    config = _config("2026-01-01T12:00:00Z", "2026-01-02T12:00:00Z", "daily")
    results, _ = _run(rows, config)
    assert _feeder(results)[0].asai == 0.0
    # The same 24 hours split at midnight, within the supported 1440-minute maximum.
    halves = [
        _feeder(_run(rows, _config(a, b))[0])[0]
        for a, b in (
            ("2026-01-01T12:00:00Z", "2026-01-02T00:00:00Z"),
            ("2026-01-02T00:00:00Z", "2026-01-02T12:00:00Z"),
        )
    ]
    assert [(r.customer_interruptions, r.asai) for r in halves] == [(100, 0.0), (0, 0.0)]


def test_sustained_status_uses_full_duration_not_the_clipped_part() -> None:
    rows = [
        _row("SIX", "2026-01-01T23:57:00+00:00", "2026-01-02T00:03:00+00:00", 10),
        _row("FOUR", "2026-01-01T23:58:00+00:00", "2026-01-02T00:02:00+00:00", 10),
    ]
    results, _ = _run(rows, _config("2026-01-01T00:00:00Z", "2026-01-03T00:00:00Z", "daily"))
    first, second = _feeder(results)
    assert (first.customer_interruptions, first.customer_interruption_minutes) == (10, 30.0)
    assert (second.customer_interruptions, second.customer_interruption_minutes) == (0, 30.0)


@pytest.mark.parametrize(
    ("window", "event", "window_minutes", "event_minutes"),
    [
        # UK local day of the spring change: 23 hours. 00:30 GMT to 02:30 BST is 60 minutes.
        (
            ("2026-03-29T00:00:00+00:00", "2026-03-30T00:00:00+01:00"),
            ("2026-03-29T00:30:00+00:00", "2026-03-29T02:30:00+01:00"),
            1380,
            60,
        ),
        # Autumn: 25 hours. 00:30 BST to 02:30 GMT is 180 minutes.
        (
            ("2026-10-25T00:00:00+01:00", "2026-10-26T00:00:00+00:00"),
            ("2026-10-25T00:30:00+01:00", "2026-10-25T02:30:00+00:00"),
            1500,
            180,
        ),
        # The two 01:30 local times in autumn are an hour apart.
        (
            ("2026-10-25T00:00:00+01:00", "2026-10-26T00:00:00+00:00"),
            ("2026-10-25T01:30:00+01:00", "2026-10-25T01:30:00+00:00"),
            1500,
            60,
        ),
    ],
)
def test_clock_change_days_use_elapsed_time(
    window: tuple[str, str], event: tuple[str, str], window_minutes: int, event_minutes: int
) -> None:
    results, _ = _run([_row("A", *event, CUSTOMERS)], _config(*window))
    row = _feeder(results)[0]
    assert (row.period_end - row.period_start) == timedelta(minutes=window_minutes)
    assert row.saidi_minutes == event_minutes
    assert row.asai == pytest.approx(1 - event_minutes / window_minutes)


@pytest.mark.parametrize("change_day", ["2026-03-29", "2026-10-25"])
def test_an_outage_crossing_local_midnight_before_a_clock_change(change_day: str) -> None:
    """Two adjacent UK local days share the downtime without gain or loss."""

    midnight = {"2026-03-29": "2026-03-29T00:00:00+00:00"}.get(
        change_day, "2026-10-25T00:00:00+01:00"
    )
    boundary = datetime.fromisoformat(midnight).astimezone(UTC)
    rows = [
        _row(
            "A",
            (boundary - timedelta(minutes=45)).isoformat(),
            (boundary + timedelta(minutes=135)).isoformat(),
            20,
        )
    ]
    before = _config((boundary - timedelta(days=1)).isoformat(), boundary.isoformat())
    after = _config(boundary.isoformat(), (boundary + timedelta(days=1)).isoformat())
    first, second = (_feeder(_run(rows, config)[0])[0] for config in (before, after))
    assert (first.customer_interruptions, second.customer_interruptions) == (20, 0)
    assert (first.customer_interruption_minutes, second.customer_interruption_minutes) == (
        900.0,
        2700.0,
    )


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_periods_add_up_and_match_a_minute_by_minute_count(seed: int) -> None:
    rng = random.Random(seed)
    origin = datetime(2025, 12, 28, tzinfo=UTC)
    rows = []
    for number in range(40):
        start = origin + timedelta(minutes=rng.randrange(-720, 8 * 1440))
        end = start + timedelta(minutes=rng.randint(1, 1440))
        rows.append(_row(str(number), start.isoformat(), end.isoformat(), rng.randint(1, 2)))
    stop = origin + timedelta(days=8)
    daily = _config(origin.isoformat(), stop.isoformat(), "daily")
    full = _config(origin.isoformat(), stop.isoformat())
    daily_rows = _feeder(_run(rows, daily)[0])
    whole = _feeder(_run(rows, full)[0])[0]

    def parsed(row: dict[str, Any]) -> tuple[datetime, datetime]:
        return (
            datetime.fromisoformat(row["outage_start"]),
            datetime.fromisoformat(row["restoration_time"]),
        )

    sustained = [r for r in rows if r["duration_minutes"] >= 5]
    for result, (period_start, period_end) in zip(
        daily_rows, assessment_periods(daily), strict=True
    ):
        counted = 0
        minute = period_start
        while minute < period_end:
            counted += sum(
                r["customers_interrupted"]
                for r in sustained
                if parsed(r)[0] <= minute < parsed(r)[1]
            )
            minute += timedelta(minutes=1)
        assert result.customer_interruption_minutes == counted
        assert result.customer_interruptions == sum(
            r["customers_interrupted"]
            for r in sustained
            if period_start <= parsed(r)[0] < period_end
        )
    for name in ("customer_interruptions", "customer_interruption_minutes", "outage_count"):
        assert sum(getattr(row, name) for row in daily_rows) == getattr(whole, name)
    assert sum(row.saifi or 0 for row in daily_rows) == pytest.approx(whole.saifi)
    assert sum(row.saidi_minutes or 0 for row in daily_rows) == pytest.approx(whole.saidi_minutes)
    # Equal-length periods: window ASAI is the mean of period ASAI. CAIDI is not additive.
    assert sum(row.asai or 0 for row in daily_rows) / 8 == pytest.approx(whole.asai)


def test_loading_keeps_carried_in_outages_and_respects_half_open_edges(tmp_path: Path) -> None:
    def interim(outage_id: str, start: str, end: str) -> dict[str, Any]:
        return {
            **_row(outage_id, f"2026-01-{start}:00+00:00", f"2026-01-{end}:00+00:00", 1),
            "schema_version": "2.0.0",
            "_ingestion": {},
        }

    outages = [
        interim("CARRIED_IN", "01T23:00", "02T01:00"),
        interim("ENDS_AT_START", "01T23:00", "02T00:00"),
        interim("STARTS_AT_START", "02T00:00", "02T00:30"),
        interim("CARRIED_OUT", "02T23:30", "03T00:30"),
        interim("STARTS_AT_END", "03T00:00", "03T01:00"),
    ]
    placeholder = {"schema_version": "2.0.0", "_ingestion": {}}
    for name, rows in (
        ("outage_history", outages),
        ("asset_inventory", [placeholder]),
        ("customer_populations", [placeholder]),
    ):
        (tmp_path / f"{name}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
    config = _config("2026-01-02T00:00:00Z", "2026-01-03T00:00:00Z")
    datasets, _, _ = load_inputs(tmp_path, config)
    assert [row["outage_id"] for row in datasets["outage_history"]] == [
        "CARRIED_IN",
        "STARTS_AT_START",
        "CARRIED_OUT",
    ]
    assert count_outages_outside_assessment(tmp_path, config) == 2


def test_pipeline_daily_periods_reconcile_with_the_full_window(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    generate_datasets(
        load_generation_config(root / "configs/synthetic_data.yaml", project_root=root),
        project_root=root,
    )
    ingest(root, profile="local")

    def run(**overrides: str) -> tuple[Any, dict[str, Any]]:
        config = load_reliability_config(
            root / "configs/reliability.yaml", project_root=root, **overrides
        )
        result = run_reliability(config, project_root=root, run_id=str(len(overrides)))
        return result, json.loads(result.metrics_path.read_text(encoding="utf-8"))

    full, full_metrics = run()
    daily, _ = run(period_frequency="daily")
    for key in (
        "population_denominator",
        "total_outages",
        "customer_interruptions",
        "system_saifi",
        "system_saidi_minutes",
        "system_caidi_minutes",
        "system_asai",
    ):
        assert daily.system_summary[key] == pytest.approx(full.system_summary[key]), key
    assert full_metrics["outages_extending_beyond_assessment_end"] > 0

    second_day, metrics = run(
        assessment_start="2026-01-02T00:00:00Z", assessment_end="2026-01-03T00:00:00Z"
    )
    carried = metrics["outages_carried_into_assessment_start"]
    assert metrics["new_outage_count"] == second_day.system_summary["total_outages"]
    assert metrics["new_outage_count"] + carried == metrics["outage_records_included"]
    assert (
        metrics["planned_outage_count"] + metrics["unplanned_outage_count"]
        == (metrics["new_outage_count"])
    )
