"""Reserved-year inputs for frozen models. Reachable only with a holdout grant.

Point-in-time rules are inherited unchanged: at each origin only actuals already published
and that day's weather vintage are visible. Isolation from fitting is structural:

* fitting loads data through the development loader, which refuses 2025;
* these containers refuse to produce training history, so no statistic can come from them;
* training labels still refuse 2025 origins;
* the arrays built here carry no labels, take every statistic from the frozen fit, and hold
  no scoring value until :func:`with_scoring` is called after the prediction checks.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.forecasting.baselines import BASELINES, baseline_forecast
from grid_reliability.energy.forecasting.benchmark import FORECASTING_DATASETS, SeriesKey
from grid_reliability.energy.forecasting.features import COLUMNS, FloatArray, origin_features
from grid_reliability.energy.forecasting.holdout_access import HoldoutAccessError, require_grant
from grid_reliability.energy.forecasting.holdout_ledger import benchmark_key
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    PointInTimeView,
    WeatherForecast,
    WeatherForecasts,
)
from grid_reliability.energy.forecasting.prepare import (
    STEPS,
    AuditingView,
    Lineage,
    TechnologyData,
)
from grid_reliability.energy.forecasting.splits import (
    BENCHMARK_END,
    DEVELOPMENT_START,
    ForecastOrigin,
    Horizon,
    final_test_origins,
)
from grid_reliability.energy.provenance import ProvenanceError
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL, is_interval_start, parse_utc, require_aware


def _within_benchmark(start: datetime) -> None:
    instant = require_aware(start)
    if not DEVELOPMENT_START <= instant < BENCHMARK_END:
        raise TemporalIntegrityError(f"Interval {instant} is outside the benchmark.")


class HoldoutActualSeries(ActualSeries):
    """A gap-free series that may reach into 2025. Not usable for fitting."""

    def __init__(self, observations: Iterable[Observation], grant: object) -> None:
        require_grant(grant)
        versions: dict[datetime, list[Observation]] = {}
        for item in observations:
            _within_benchmark(item.start)
            if not is_interval_start(item.start):
                raise TemporalIntegrityError(f"Not a half-hour interval start: {item.start}.")
            if require_aware(item.available_at) < item.start + INTERVAL:
                raise TemporalIntegrityError(
                    f"Value for {item.start} is available before it happens."
                )
            known = versions.setdefault(item.start, [])
            if any(other.available_at == item.available_at for other in known):
                raise TemporalIntegrityError(f"Two versions of {item.start} share an availability.")
            known.append(item)
        self._starts = sorted(versions)
        if (
            not self._starts
            or self._starts[0] != DEVELOPMENT_START
            or any(later - earlier != INTERVAL for earlier, later in pairwise(self._starts))
        ):
            raise TemporalIntegrityError("Series must run from the benchmark start without gaps.")
        self._versions = {
            start: tuple(sorted(items, key=lambda item: item.available_at))
            for start, items in versions.items()
        }

    def history_known_at(self, cutoff: datetime) -> list[float]:
        raise HoldoutAccessError("Holdout series cannot supply fitting statistics.")

    def scoring_actual(self, start: datetime) -> float:
        _within_benchmark(start)
        found = self._versions.get(require_aware(start))
        if found is None:
            raise TemporalIntegrityError(f"No actual for {start}.")
        return found[-1].value_mw


class HoldoutWeatherForecasts(WeatherForecasts):
    def __init__(self, records: Iterable[WeatherForecast], grant: object) -> None:
        require_grant(grant)
        self._records = {}
        for record in records:
            _within_benchmark(record.valid_start)
            if not record.issued_at <= record.available_at:
                raise TemporalIntegrityError("A forecast is available before it is issued.")
            if record.valid_start < record.issued_at:
                raise TemporalIntegrityError("A forecast is valid before it is issued.")
            key = (record.issued_at, record.valid_start)
            if key in self._records:
                raise TemporalIntegrityError(f"Duplicate weather forecast: {key}.")
            self._records[key] = record


class HoldoutView(PointInTimeView):
    """The development view's read rules, for a registered 2025 evaluation origin."""

    def __init__(
        self, origin: ForecastOrigin, actuals: ActualSeries, weather: WeatherForecasts
    ) -> None:
        if not isinstance(actuals, HoldoutActualSeries) or not isinstance(
            weather, HoldoutWeatherForecasts
        ):
            raise HoldoutAccessError("A holdout view reads holdout containers only.")
        if origin not in final_test_origins():
            raise HoldoutAccessError(f"{origin.day} is not a registered evaluation origin.")
        self.origin = origin
        self._actuals = actuals
        self._weather = weather


class AuditingHoldoutView(AuditingView, HoldoutView):
    """Adds the independent availability audit. ``AuditingView.__init__`` delegates to
    :class:`HoldoutView`, which comes before the development view in the method order."""


@dataclass(frozen=True)
class HoldoutData:
    actuals: dict[SeriesKey, HoldoutActualSeries]
    weather: dict[str, HoldoutWeatherForecasts]
    installed_capacity_mw: dict[SeriesKey, float]
    region_coordinates: dict[str, tuple[float, float]]
    firm_capacity_mw: dict[str, float]


def _rows(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)


def read_holdout_data(root: Path, grant: object, origins: Sequence[ForecastOrigin]) -> HoldoutData:
    """Load actuals and only the weather vintages the evaluation origins may use.

    Aggregation repeats the development loader's rules; a test requires both to agree on
    2023-2024. The development loader is left unchanged on purpose.
    """

    granted = require_grant(grant)
    checksums = {name: sha256_file(root / f"{name}.csv") for name in FORECASTING_DATASETS}
    if benchmark_key(checksums) != granted.benchmark_key:
        # The attempt was recorded against another benchmark.
        raise HoldoutAccessError("This grant was not issued for these dataset files.")
    feeder_region: dict[str, str] = {}
    coordinates: dict[str, tuple[float, float]] = {}
    firm: dict[str, float] = defaultdict(float)
    for row in _rows(root / "network_topology.csv"):
        if row["node_type"] == "feeder":
            feeder_region[row["node_id"]] = row["region_id"]
            if row.get("firm_capacity_mw"):
                firm[row["region_id"]] += float(row["firm_capacity_mw"])
        elif row["node_type"] == "region":
            coordinates[row["node_id"]] = (
                float(row["latitude_deg"]),
                float(row["longitude_deg"]),
            )

    members: dict[SeriesKey, set[str]] = defaultdict(set)
    seen: dict[tuple[SeriesKey, str], set[str]] = defaultdict(set)
    totals: dict[tuple[SeriesKey, str], float] = defaultdict(float)
    available: dict[tuple[SeriesKey, str], str] = {}
    capacity: dict[SeriesKey, dict[str, float]] = defaultdict(dict)
    for feeder, region in feeder_region.items():
        members[SeriesKey("demand", region)].add(feeder)
    for filename, value_field in (
        ("demand.csv", "demand_mw"),
        ("renewable_generation.csv", "generation_mw"),
    ):
        for row in _rows(root / filename):
            if parse_utc(row["interval_start_utc"]) >= BENCHMARK_END:
                raise ProvenanceError("An interval lies beyond the benchmark range.")
            feeder = row["geography_id"]
            if row["geography_level"] != "feeder" or feeder not in feeder_region:
                raise ProvenanceError(f"Unexpected geography: {feeder}.")
            key = SeriesKey(row.get("technology", "demand"), feeder_region[feeder])
            point = (key, row["interval_start_utc"])
            if feeder in seen[point]:
                raise ProvenanceError(f"Duplicate feeder interval: {feeder} {point[1]}.")
            seen[point].add(feeder)
            totals[point] += float(row[value_field])
            available[point] = max(available.get(point, ""), row["available_at_utc"])
            if key.target != "demand":
                members[key].add(feeder)
                installed = float(row["installed_capacity_mw"])
                if capacity[key].setdefault(feeder, installed) != installed:
                    raise ProvenanceError(f"Installed capacity changes for {feeder}.")
    observations: dict[SeriesKey, list[Observation]] = defaultdict(list)
    for point, total in totals.items():
        key, text = point
        if seen[point] != members[key]:
            raise ProvenanceError(f"Incomplete regional sum: {key} {text}.")
        observations[key].append(Observation(parse_utc(text), total, parse_utc(available[point])))
    del seen, totals, available
    series = {k: HoldoutActualSeries(v, grant) for k, v in sorted(observations.items())}
    del observations
    if set(series) != set(members):
        raise ProvenanceError("A regional series has no observations.")
    if len({item.last_start for item in series.values()}) != 1:
        raise ProvenanceError("Regional series end at different times.")

    vintages = {origin.vintage_issued_at for origin in origins}
    forecasts: dict[str, list[WeatherForecast]] = defaultdict(list)
    for row in _rows(root / "weather_forecasts.csv"):
        issued = parse_utc(row["issued_at_utc"])
        if issued not in vintages:
            continue
        forecasts[row["region_id"]].append(
            WeatherForecast(
                issued,
                parse_utc(row["available_at_utc"]),
                parse_utc(row["valid_start_utc"]),
                float(row["temperature_c"]),
                float(row["wind_speed_mps"]),
                float(row["solar_irradiance_wm2"]),
            )
        )
    return HoldoutData(
        series,
        {region: HoldoutWeatherForecasts(v, grant) for region, v in forecasts.items()},
        {key: sum(value.values()) for key, value in capacity.items()},
        coordinates,
        dict(firm),
    )


def build_inputs(
    data: HoldoutData,
    technology: str,
    origins: Sequence[ForecastOrigin],
    statistics: Mapping[str, object],
) -> TechnologyData:
    """Features and baselines per origin, with every fitted statistic taken as frozen."""

    regions = tuple(sorted(k.region_id for k in data.actuals if k.target == technology))
    frozen: dict[str, Any] = dict(statistics)
    if list(regions) != frozen["regions"]:
        raise ProvenanceError("Regions differ from the frozen fit.")
    shape = (len(regions), len(origins), STEPS)
    features = np.empty((*shape, len(COLUMNS)))
    baselines = np.empty((len(BASELINES), *shape))
    capacity = np.full(len(regions), np.nan)
    lineage = Lineage()
    for r, region in enumerate(regions):
        key = SeriesKey(technology, region)
        series = data.actuals[key]
        if technology != "demand":
            capacity[r] = data.installed_capacity_mw[key]
            if capacity[r] != frozen["capacity_mw"][r]:
                raise ProvenanceError(f"Installed capacity differs from the frozen fit: {key}.")
        for o, origin in enumerate(origins):
            view = AuditingHoldoutView(origin, series, data.weather[region], lineage=lineage)
            features[r, o] = origin_features(
                view, data.region_coordinates[region], Horizon.WEEK_AHEAD
            )
            targets = origin.targets(Horizon.WEEK_AHEAD)
            for b, name in enumerate(BASELINES):
                baselines[b, r, o] = baseline_forecast(name, view, targets)

    def one_fold(name: str) -> FloatArray:
        return np.array([frozen[name]], dtype=float)

    return TechnologyData(
        technology=technology,
        regions=regions,
        fold_names=("2025-frozen-fit",),
        origin_days=np.array([o.day.toordinal() for o in origins], dtype=np.int64),
        features=features,
        labels=np.full((1, *shape), np.nan),
        baselines=baselines,
        scoring=np.full(shape, np.nan),
        normalisers=one_fold("normalisers"),
        mase_scales=one_fold("mase_scales"),
        peak_thresholds=one_fold("peak_thresholds"),
        capacity_mw=capacity,
        firm_capacity_mw=np.array([data.firm_capacity_mw.get(r, np.nan) for r in regions]),
        coordinates=np.array([data.region_coordinates[r] for r in regions]),
        lineage=lineage,
    )


def with_scoring(inputs: TechnologyData, data: HoldoutData) -> TechnologyData:
    """Attach outcomes. Call only after every prediction check has passed."""

    scoring = np.full(inputs.scoring.shape, np.nan)
    for r, region in enumerate(inputs.regions):
        series = data.actuals[SeriesKey(inputs.technology, region)]
        for o, origin in enumerate(inputs.origins()):
            for s, target in enumerate(origin.targets(Horizon.WEEK_AHEAD)):
                scoring[r, o, s] = series.scoring_actual(target)
    return replace(inputs, scoring=scoring)
