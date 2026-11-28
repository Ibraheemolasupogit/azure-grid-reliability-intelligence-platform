"""Write an invented dataset for testing the frozen-evaluation workflow. Standard library only.

The numbers are arbitrary sinusoids and noise. They are **not** the synthetic benchmark,
do not use its generator and mean nothing; they only have the same file layout. The
manifest is marked ``invented_fixture``, which no benchmark consumer accepts.

Run without arguments to the origin options it writes a benchmark-sized fixture (the same
numbers of regions, feeders, half-hours and forecast vintages) for resource rehearsals:

    python scripts/write_invented_holdout_fixture.py --out DIR
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

START = datetime(2023, 1, 1, tzinfo=UTC)
HALF_HOUR = timedelta(minutes=30)
REGIONS = ("FIX-A", "FIX-B", "FIX-C")
WIND_FEEDERS_PER_REGION = 2
VINTAGE_HALF_HOURS = 9 * 48


def _text(instant: datetime) -> str:
    return instant.strftime("%Y-%m-%dT%H:%M:%SZ")


def _weather(region: int, instant: datetime) -> tuple[float, float, float]:
    day = (instant - START) / timedelta(days=1)
    hour = instant.hour + instant.minute / 60 + 0.25
    season = -math.cos(math.tau * (day + 10) / 365.25)
    # A rough sun height for about 53 degrees north: positive only in daylight.
    latitude = math.radians(52 + region)
    declination = math.radians(23.4) * season
    height = math.sin(latitude) * math.sin(declination) + math.cos(latitude) * math.cos(
        declination
    ) * math.cos(math.radians(15 * (hour - 12)))
    cloud = 0.7 + 0.3 * math.sin(day / 1.7 + region)
    return (
        10 + 7 * season + 3 * math.sin(day / 4.3 + region) + 2 * math.sin(math.tau * hour / 24),
        7 + 4 * math.sin(day / 2.3 + region) + math.sin(day * 3.1),
        900 * max(0.0, height) * cloud,
    )


def _write(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def seal(root: Path) -> None:
    """Record checksums in the manifest and quality report. Call again after any edit."""

    datasets = {
        path.stem: {
            "filename": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(root.glob("*.csv"))
    }
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps({"purpose": "invented_fixture", "datasets": datasets}, indent=1) + "\n",
        encoding="utf-8",
    )
    report = {
        "status": "PASSED",
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
    }
    (root / "quality_report.json").write_text(json.dumps(report) + "\n", encoding="utf-8")


def write_fixture(
    root: Path,
    *,
    origin_days: Sequence[date],
    end: datetime,
    feeders_per_region: int = 1,
    seed: int = 7,
) -> Path:
    """Actuals from 2023 to ``end`` and one forecast vintage per origin day."""

    root.mkdir(parents=True, exist_ok=True)
    nodes: list[list[object]] = []
    feeders: list[tuple[str, int, int]] = []
    for r, region in enumerate(REGIONS):
        nodes.append([region, "region", region, 52 + r, -1.0 - r, ""])
        for n in range(feeders_per_region):
            name = f"{region}-F{n}"
            nodes.append([name, "feeder", region, "", "", 60])
            feeders.append((name, r, n))
    header = ["node_id", "node_type", "region_id", "latitude_deg", "longitude_deg"]
    _write(root / "network_topology.csv", [*header, "firm_capacity_mw"], nodes)

    count = (end - START) // HALF_HOUR
    times = [START + i * HALF_HOUR for i in range(count)]
    stamps = [(_text(t), _text(t + HALF_HOUR + timedelta(hours=24))) for t in times]
    truth = [[_weather(r, t) for t in times] for r in range(len(REGIONS))]
    common = ["geography_level", "geography_id", "interval_start_utc", "available_at_utc"]

    def demand() -> Iterable[list[object]]:
        rng = random.Random(seed)
        for name, r, _ in feeders:
            for i, t in enumerate(times):
                temperature = truth[r][i][0]
                value = 8 - 0.15 * temperature + 2 * math.sin(math.tau * (t.hour - 9) / 24)
                value += 0.7 * (t.weekday() < 5) + 0.4 * rng.random()
                yield ["feeder", name, *stamps[i], f"{value:.4f}"]

    def generation() -> Iterable[list[object]]:
        rng = random.Random(seed + 1)
        for name, r, n in feeders:
            technologies = ["solar"]
            if n < min(WIND_FEEDERS_PER_REGION, feeders_per_region):
                technologies.append("wind")
            for technology in technologies:
                for i in range(count):
                    _, wind, irradiance = truth[r][i]
                    if technology == "solar":
                        value = 4 * irradiance / 1000 * (0.9 + 0.2 * rng.random())
                    else:
                        share = min(1.0, max(0.03, wind / 14))
                        value = 4 * share * (0.9 + 0.1 * rng.random())
                    yield ["feeder", name, technology, *stamps[i], f"{value:.4f}", 4]

    _write(root / "demand.csv", [*common, "demand_mw"], demand())
    columns = [common[0], common[1], "technology", *common[2:]]
    _write(
        root / "renewable_generation.csv",
        [*columns, "generation_mw", "installed_capacity_mw"],
        generation(),
    )

    def forecasts() -> Iterable[list[object]]:
        rng = random.Random(seed + 2)
        for r, region in enumerate(REGIONS):
            for day in sorted(origin_days):
                issued = datetime(day.year, day.month, day.day, tzinfo=UTC)
                for step in range(VINTAGE_HALF_HOURS):
                    valid = issued + step * HALF_HOUR
                    temperature, wind, irradiance = _weather(r, valid)
                    yield [
                        region,
                        _text(issued),
                        _text(issued + timedelta(hours=5)),
                        _text(valid),
                        f"{temperature + rng.gauss(0, 0.5):.3f}",
                        f"{max(0.0, wind + rng.gauss(0, 0.4)):.3f}",
                        f"{irradiance * (0.95 + 0.1 * rng.random()):.2f}",
                    ]

    _write(
        root / "weather_forecasts.csv",
        [
            "region_id",
            "issued_at_utc",
            "available_at_utc",
            "valid_start_utc",
            "temperature_c",
            "wind_speed_mps",
            "solar_irradiance_wm2",
        ],
        forecasts(),
    )
    seal(root)
    return root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a benchmark-sized invented fixture.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        parser.error("--out must be new or empty")
    end = datetime(2026, 1, 1, tzinfo=UTC)
    last = date(2025, 12, 23)
    days = [START.date() + timedelta(days=i) for i in range((last - START.date()).days + 1)]
    write_fixture(args.out, origin_days=days, end=end, feeders_per_region=4)
    print(f"invented fixture written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
