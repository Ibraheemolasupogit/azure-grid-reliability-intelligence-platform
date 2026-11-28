"""Reliability results checked against values worked out by hand.

Network: region R holds substation S1 (feeders F1: 100 customers, F2: 300) and S2
(feeder F3: 600). The assessment window is one day (1440 minutes).

Event  Feeder  Customers  Minutes   Customer-minutes
A      F1             40  00:00 +60             2400
B      F1             60  00:30 +90             5400   (overlaps A; 40 + 60 = 100)
C      F2            300  10:00 +30             9000
D      F3            150  12:00 +120           18000
E      F2             10  20:00 +3          momentary: below the 5-minute threshold
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from support import REPOSITORY_ROOT

from grid_reliability.reliability.aggregation import calculate_results
from grid_reliability.reliability.config import ReliabilityConfig, load_reliability_config
from grid_reliability.reliability.kpis import service_availability
from grid_reliability.reliability.models import ReliabilityError, ReliabilityResult
from grid_reliability.reliability.outage_classification import classify_outages
from grid_reliability.reliability.pipeline import _system_summary
from grid_reliability.reliability.plausibility import implausible_outage_ids
from grid_reliability.reliability.population import build_population, feeder_customer_counts

FEEDERS = {"F1": "S1", "F2": "S1", "F3": "S2"}
REGISTER = {
    "F1": {"residential": 90, "commercial": 10},
    "F2": {"residential": 300},
    "F3": {"residential": 600},
}
EVENTS = (
    ("A", "F1", 40, "00:00", 60),
    ("B", "F1", 60, "00:30", 90),
    ("C", "F2", 300, "10:00", 30),
    ("D", "F3", 150, "12:00", 120),
    ("E", "F2", 10, "20:00", 3),
)
# entity: population, interruptions, customer-minutes, SAIFI, SAIDI, CAIDI, ASAI
EXPECTED = {
    "F1": (100, 100, 7800, 1.0, 78.0, 78.0, 1 - 78 / 1440),
    "F2": (300, 300, 9000, 1.0, 30.0, 30.0, 1 - 30 / 1440),
    "F3": (600, 150, 18000, 0.25, 30.0, 120.0, 1 - 30 / 1440),
    "S1": (400, 400, 16800, 1.0, 42.0, 42.0, 1 - 42 / 1440),
    "S2": (600, 150, 18000, 0.25, 30.0, 120.0, 1 - 30 / 1440),
    "R": (1000, 550, 34800, 0.55, 34.8, 34800 / 550, 1 - 34.8 / 1440),
}


def _config(**overrides: str) -> ReliabilityConfig:
    return load_reliability_config(
        "configs/reliability_ci.yaml", project_root=REPOSITORY_ROOT, **overrides
    )


def _datasets(
    register: dict[str, dict[str, int]] | None = None,
    meters: list[tuple[str, str, str]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    return {
        "asset_inventory": [
            {"asset_type": "feeder", "grid_region": "R", "substation_id": sub, "feeder_id": feeder}
            for feeder, sub in FEEDERS.items()
        ],
        "customer_populations": [
            {
                "feeder_id": feeder,
                "customer_segment": segment,
                "customer_count": count,
                "effective_from": "2026-01-01",
            }
            for feeder, segments in (register or REGISTER).items()
            for segment, count in segments.items()
        ],
        "smart_meter_events": [
            {"meter_id": meter, "feeder_id": feeder, "customer_segment": segment}
            for meter, feeder, segment in (meters or [])
        ],
    }


def _row(event: tuple[str, str, int, str, int]) -> dict[str, Any]:
    outage_id, feeder, customers, clock, minutes = event
    start = datetime.fromisoformat(f"2026-01-01T{clock}:00+00:00").astimezone(UTC)
    return {
        "outage_id": outage_id,
        "outage_type": "unplanned",
        "outage_start": start.isoformat(),
        "restoration_time": (start + timedelta(minutes=minutes)).isoformat(),
        "duration_minutes": minutes,
        "grid_region": "R",
        "substation_id": FEEDERS[feeder],
        "feeder_id": feeder,
        "primary_asset_id": "X",
        "cause_category": "unknown",
        "customers_interrupted": customers,
        "estimated_load_lost_mw": 0.1,
        "planned_flag": False,
        "severe_weather_related": False,
    }


def _results(
    events: tuple[tuple[str, str, int, str, int], ...] = EVENTS,
    datasets: dict[str, list[dict[str, Any]]] | None = None,
    config: ReliabilityConfig | None = None,
) -> tuple[dict[str, ReliabilityResult], frozenset[str]]:
    config = config or _config()
    datasets = datasets or _datasets()
    outages, _ = classify_outages([_row(event) for event in events], config)
    flagged = implausible_outage_ids(outages, feeder_customer_counts(datasets, config))
    results = calculate_results(
        build_population(datasets, config), outages, config, "hand", implausible_outages=flagged
    )
    return {row.entity.entity_id: row for row in results}, flagged


@pytest.mark.parametrize("entity", sorted(EXPECTED))
def test_every_level_matches_hand_calculated_values(entity: str) -> None:
    results, flagged = _results()
    assert flagged == frozenset()
    row = results[entity]
    population, interruptions, minutes, saifi, saidi, caidi, asai = EXPECTED[entity]
    assert row.population_denominator == population
    assert row.customer_interruptions == interruptions
    assert row.customer_interruption_minutes == minutes
    assert (row.saifi, row.saidi_minutes) == pytest.approx((saifi, saidi))
    assert row.caidi_minutes == pytest.approx(caidi)
    assert row.asai == pytest.approx(asai)
    assert row.asui == pytest.approx(1 - asai)


def test_system_values_use_the_same_asai_definition_as_entities() -> None:
    config = _config()
    results, _ = _results(config=config)
    outages, _ = classify_outages([_row(event) for event in EVENTS], config)
    summary = _system_summary(list(results.values()), outages, config.assessment_start)
    assert summary["population_denominator"] == 1000
    assert summary["system_saifi"] == pytest.approx(0.55)
    assert summary["system_asai"] == pytest.approx(results["R"].asai)


def test_overlap_beyond_the_population_withholds_every_affected_level() -> None:
    events = (EVENTS[0], ("B", "F1", 61, "00:30", 90), *EVENTS[2:])
    results, flagged = _results(events)
    assert flagged == {"A", "B"}
    for entity in ("F1", "S1", "R"):
        row = results[entity]
        assert (row.saifi, row.saidi_minutes, row.asai, row.reliability_score) == (None,) * 4
        assert "IMPLAUSIBLE_CUSTOMER_COUNT" in row.reason_codes
    assert results["F3"].saifi == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("events", "flagged"),
    [
        # Back to back: restoration and the next interruption share an instant.
        ((("A", "F1", 100, "00:00", 60), ("B", "F1", 100, "01:00", 60)), set()),
        # Two later events each overlap the long one but not each other: peak is 80.
        (
            (
                ("A", "F1", 40, "00:00", 120),
                ("B", "F1", 40, "00:30", 30),
                ("C", "F1", 40, "01:30", 15),
            ),
            set(),
        ),
        # No pair exceeds 100 customers, but all three at once do.
        (
            (
                ("A", "F1", 40, "00:00", 120),
                ("B", "F1", 40, "00:30", 60),
                ("C", "F1", 40, "00:45", 15),
            ),
            {"A", "B", "C"},
        ),
        # Repeat interruptions are legitimate, so SAIFI may exceed one.
        ((("A", "F1", 100, "01:00", 30), ("B", "F1", 100, "03:00", 30)), set()),
    ],
)
def test_concurrent_interruption_bounds(
    events: tuple[tuple[str, str, int, str, int], ...], flagged: set[str]
) -> None:
    results, observed = _results(events)
    assert observed == flagged
    if not flagged and len(events) == 2:
        assert results["F1"].saifi == 2


def test_a_missing_feeder_population_is_not_silently_dropped_from_totals() -> None:
    results, _ = _results(
        events=(EVENTS[3],),
        datasets=_datasets({k: v for k, v in REGISTER.items() if k != "F2"}),
    )
    for entity in ("F2", "S1", "R"):
        assert results[entity].saifi is None
        assert "INCOMPLETE_CUSTOMER_POPULATION" in results[entity].reason_codes
    assert results["S2"].saifi == pytest.approx(0.25)


def test_one_segment_not_yet_effective_makes_the_whole_feeder_incomplete() -> None:
    datasets = _datasets()
    datasets["customer_populations"][1]["effective_from"] = "2027-01-01"  # F1 commercial
    results, _ = _results(events=(EVENTS[3],), datasets=datasets)
    assert results["F1"].population_denominator == 0
    assert results["R"].saifi is None


def test_more_meters_than_registered_customers_is_inconsistent() -> None:
    meters = [(f"M{n}", "F1", "commercial") for n in range(11)]  # register has 10
    results, _ = _results(events=(EVENTS[3],), datasets=_datasets(meters=meters))
    assert results["F1"].saifi is None
    assert results["F3"].saifi == pytest.approx(0.25)


def test_meters_never_change_the_denominator() -> None:
    meters = [("M1", "F1", "residential")]
    results, _ = _results(datasets=_datasets(meters=meters))
    assert results["F1"].population_denominator == 100


def test_duplicate_population_rows_are_refused() -> None:
    datasets = _datasets()
    datasets["customer_populations"].append(dict(datasets["customer_populations"][0]))
    with pytest.raises(ReliabilityError, match="Duplicate customer population"):
        build_population(datasets, _config())


def test_downtime_after_the_period_end_is_not_counted_in_it() -> None:
    config = _config(assessment_end="2026-01-01T01:00:00Z")
    results, flagged = _results((("A", "F1", 100, "00:30", 120),), config=config)
    assert flagged == frozenset()
    row = results["F1"]
    # The whole feeder is off for the last 30 of 60 minutes.
    assert (row.saidi_minutes, row.asai) == (30.0, 0.5)
    assert (row.saifi, row.carried_out_outage_count) == (1.0, 1)


def test_asai_is_undefined_rather_than_clamped_if_saidi_exceeds_the_period() -> None:
    """Only reachable with impossible inputs, which are also withheld by the gate."""

    assert service_availability(60.0000001, 60) is None
    assert service_availability(61, 60) is None
    assert service_availability(60 + 1e-12, 60) == 0.0
    assert service_availability(None, 60) is None
