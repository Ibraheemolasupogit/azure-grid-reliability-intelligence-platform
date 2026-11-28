"""Load the 2023-2024 part of the validated synthetic benchmark.

Only the four datasets below are opened. A time-series row is dropped on its interval
timestamp alone, before any of its measured values is parsed.

Checksum verification and the earlier quality validation necessarily read whole files,
including 2025. Neither result is returned to the caller.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    WeatherForecast,
    WeatherForecasts,
)
from grid_reliability.energy.forecasting.splits import (
    BENCHMARK_END,
    DEVELOPMENT_START,
    RESERVED_START,
)
from grid_reliability.energy.pipeline import load_validated_manifest
from grid_reliability.energy.provenance import ProvenanceError
from grid_reliability.energy.synthetic import GENERATOR_VERSION
from grid_reliability.energy.timebase import INTERVAL, format_utc, parse_utc

# weather_actuals, interruptions and scenario_calendar are deliberately absent.
FORECASTING_DATASETS = (
    "network_topology",
    "demand",
    "renewable_generation",
    "weather_forecasts",
)
# The benchmark is pinned. It must not be regenerated to change forecasting results.
BENCHMARK_SEED = 20260201
BENCHMARK_GENERATOR_VERSION = "1.0.0"
TARGETS = ("demand", "solar", "wind")


@dataclass(frozen=True, order=True)
class SeriesKey:
    target: str
    region_id: str


@dataclass(frozen=True)
class DevelopmentData:
    actuals: dict[SeriesKey, ActualSeries]
    weather: dict[str, WeatherForecasts]
    # Renewable series only: regional installed capacity in MW.
    installed_capacity_mw: dict[SeriesKey, float]
    # Static topology: region (latitude, longitude) and summed feeder firm capacity in MW.
    region_coordinates: dict[str, tuple[float, float]] = field(default_factory=dict)
    firm_capacity_mw: dict[str, float] = field(default_factory=dict)


def require_pinned_benchmark(root: Path) -> dict[str, str]:
    """Refuse anything but the validated benchmark; return the dataset checksums."""

    manifest = load_validated_manifest(root, require_purpose="analytical_benchmark")
    generator = {step.get("generator_version") for step in manifest["lineage"]}
    expected_range = {
        "start_utc": format_utc(DEVELOPMENT_START),
        "end_utc": format_utc(BENCHMARK_END),
    }
    if (
        manifest["random_seed"] != BENCHMARK_SEED
        or manifest["range"] != expected_range
        or generator != {BENCHMARK_GENERATOR_VERSION}
        or GENERATOR_VERSION != BENCHMARK_GENERATOR_VERSION
    ):
        raise ProvenanceError("Dataset is not the pinned forecasting benchmark.")
    return {name: manifest["datasets"][name]["sha256"] for name in FORECASTING_DATASETS}


def development_rows(path: Path, time_field: str) -> Iterator[dict[str, str]]:
    """Rows whose interval starts before the reserved year."""

    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if parse_utc(row[time_field]) < RESERVED_START:
                yield row


def load_development_data(root: Path) -> DevelopmentData:
    require_pinned_benchmark(root)
    return read_development_data(root)


def read_development_data(root: Path) -> DevelopmentData:
    """Aggregate feeders to regions. Use :func:`load_development_data` for real work."""

    feeder_region: dict[str, str] = {}
    coordinates: dict[str, tuple[float, float]] = {}
    firm: dict[str, float] = defaultdict(float)
    with (root / "network_topology.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["node_type"] == "feeder":
                feeder_region[row["node_id"]] = row["region_id"]
                if row.get("firm_capacity_mw"):
                    firm[row["region_id"]] += float(row["firm_capacity_mw"])
            elif row["node_type"] == "region":
                coordinates[row["node_id"]] = (
                    float(row["latitude_deg"]),
                    float(row["longitude_deg"]),
                )
    actuals, capacity = _regional_actuals(root, feeder_region)
    forecasts: dict[str, list[WeatherForecast]] = defaultdict(list)
    for row in development_rows(root / "weather_forecasts.csv", "valid_start_utc"):
        forecasts[row["region_id"]].append(
            WeatherForecast(
                parse_utc(row["issued_at_utc"]),
                parse_utc(row["available_at_utc"]),
                parse_utc(row["valid_start_utc"]),
                float(row["temperature_c"]),
                float(row["wind_speed_mps"]),
                float(row["solar_irradiance_wm2"]),
            )
        )
    return DevelopmentData(
        actuals,
        {key: WeatherForecasts(value) for key, value in forecasts.items()},
        capacity,
        coordinates,
        dict(firm),
    )


def _regional_actuals(
    root: Path, feeder_region: dict[str, str]
) -> tuple[dict[SeriesKey, ActualSeries], dict[SeriesKey, float]]:
    """Sum feeders per region and half-hour, refusing any partial sum."""

    members: dict[SeriesKey, set[str]] = defaultdict(set)
    seen: dict[tuple[SeriesKey, str], set[str]] = defaultdict(set)
    totals: dict[tuple[SeriesKey, str], float] = defaultdict(float)
    available: dict[tuple[SeriesKey, str], str] = {}
    feeder_capacity: dict[SeriesKey, dict[str, float]] = defaultdict(dict)
    for feeder, region in feeder_region.items():
        members[SeriesKey("demand", region)].add(feeder)
    for filename, value_field in (
        ("demand.csv", "demand_mw"),
        ("renewable_generation.csv", "generation_mw"),
    ):
        for row in development_rows(root / filename, "interval_start_utc"):
            feeder = row["geography_id"]
            if row["geography_level"] != "feeder" or feeder not in feeder_region:
                raise ProvenanceError(f"Unexpected geography: {feeder}.")
            key = SeriesKey(row.get("technology", "demand"), feeder_region[feeder])
            point = (key, row["interval_start_utc"])
            if feeder in seen[point]:
                raise ProvenanceError(f"Duplicate feeder interval: {feeder} {point[1]}.")
            seen[point].add(feeder)
            totals[point] += float(row[value_field])
            # Canonical UTC text sorts chronologically. A sum is known only when all are.
            available[point] = max(available.get(point, ""), row["available_at_utc"])
            if key.target != "demand":
                members[key].add(feeder)
                installed = float(row["installed_capacity_mw"])
                if feeder_capacity[key].setdefault(feeder, installed) != installed:
                    raise ProvenanceError(f"Installed capacity changes for {feeder}.")
    observations: dict[SeriesKey, list[Observation]] = defaultdict(list)
    for point, total in totals.items():
        key, text = point
        if seen[point] != members[key]:
            raise ProvenanceError(f"Incomplete regional sum: {key} {text}.")
        start = parse_utc(text)
        observations[key].append(Observation(start, total, parse_utc(available[point])))
    series = {key: ActualSeries(items) for key, items in sorted(observations.items())}
    if set(series) != set(members):
        raise ProvenanceError("A regional series has no observations.")
    ends = {item.last_start + INTERVAL for item in series.values()}
    if len(ends) != 1:
        raise ProvenanceError("Regional series end at different times.")
    return series, {key: sum(value.values()) for key, value in feeder_capacity.items()}
