"""Streaming validation of an energy dataset directory against its contracts.

Rows are read once and are not retained, apart from compact lookups. Time-series files
must be ordered by series and then time, which makes duplicate, gap and ordering errors
detectable without holding a series in memory.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from grid_reliability.energy.contracts import EnergyContract
from grid_reliability.energy.physics import is_dark_throughout, peak_concurrent
from grid_reliability.energy.timebase import (
    INTERVAL,
    is_interval_start,
    iter_utc,
    parse_utc,
    periods_in_day,
    settlement_period,
)

# Gross demand above this multiple of firm capacity is treated as implausible. Demand
# between firm capacity and this limit is a legitimate constraint case.
DEMAND_CAPACITY_LIMIT = 1.3
TOLERANCE_MW = 0.001
MAX_EXAMPLES = 5
Row = dict[str, Any]


@dataclass
class Issues:
    counts: Counter[str] = field(default_factory=Counter)
    examples: dict[str, list[str]] = field(default_factory=dict)

    def add(self, code: str, dataset: str, detail: str) -> None:
        key = f"{dataset}:{code}"
        self.counts[key] += 1
        examples = self.examples.setdefault(key, [])
        if len(examples) < MAX_EXAMPLES:
            examples.append(detail)

    @property
    def codes(self) -> set[str]:
        return {key.split(":", 1)[1] for key in self.counts}


@dataclass
class ValidationOutcome:
    issues: Issues
    row_counts: dict[str, int]
    summary: dict[str, Any]

    @property
    def passed(self) -> bool:
        return not self.issues.counts


def read_rows(path: Path, contract: EnergyContract, issues: Issues) -> Iterator[Row]:
    """Yield rows that satisfy the field contract; report and skip the rest."""

    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        if header != contract.field_names:
            issues.add("HEADER_MISMATCH", contract.dataset, f"header={header}")
            return
        specs = contract.fields
        # Timestamps repeat heavily; parsing each distinct text once is much faster.
        timestamps: dict[str, Any] = {}
        for number, values in enumerate(reader, start=2):
            if len(values) != len(specs):
                issues.add("COLUMN_COUNT", contract.dataset, f"line {number}")
                continue
            row: Row = {}
            for spec, text in zip(specs, values, strict=True):
                try:
                    if spec.type == "timestamp" and text:
                        if text not in timestamps:
                            timestamps[text] = spec.parse(text)
                        row[spec.name] = timestamps[text]
                    else:
                        row[spec.name] = spec.parse(text)
                except ValueError as exc:
                    code = "MISSING_VALUE" if text == "" else "FIELD_INVALID"
                    issues.add(code, contract.dataset, f"line {number} {spec.name}: {exc}")
                    break
            else:
                yield row


class _Series:
    """Detect duplicate, missing and out-of-order half-hours within each series."""

    def __init__(self, dataset: str, issues: Issues) -> None:
        self.dataset = dataset
        self.issues = issues
        self.bounds: dict[tuple[Any, ...], tuple[datetime, datetime]] = {}
        self._open: tuple[Any, ...] | None = None

    def add(self, key: tuple[Any, ...], start: datetime) -> None:
        if key != self._open:
            if key in self.bounds:
                self.issues.add("SERIES_NOT_CONTIGUOUS", self.dataset, f"{key} reappears")
            self._open = key
            self.bounds.setdefault(key, (start, start))
            return
        first, previous = self.bounds[key]
        if start <= previous:
            self.issues.add("DUPLICATE_OR_UNORDERED_INTERVAL", self.dataset, f"{key} {start}")
        elif start - previous != INTERVAL:
            self.issues.add("MISSING_INTERVAL", self.dataset, f"{key} after {previous}")
        self.bounds[key] = (first, max(previous, start))

    def require(self, expected: set[tuple[Any, ...]], first: datetime, end: datetime) -> None:
        self.require_each({key: (first, end) for key in expected})

    def require_each(self, expected: Mapping[tuple[Any, ...], tuple[datetime, datetime]]) -> None:
        for key in sorted(set(expected) - set(self.bounds), key=str):
            self.issues.add("SERIES_MISSING", self.dataset, str(key))
        for key in sorted(set(self.bounds) - set(expected), key=str):
            self.issues.add("SERIES_UNEXPECTED", self.dataset, str(key))
        for key, (first, end) in expected.items():
            if key in self.bounds and self.bounds[key] != (first, end - INTERVAL):
                self.issues.add("SERIES_INCOMPLETE", self.dataset, f"{key} {self.bounds[key]}")


class DatasetValidator:
    def __init__(
        self,
        root: Path,
        contracts: Mapping[str, EnergyContract],
        manifest: Mapping[str, Any],
        source_ids: set[str],
    ) -> None:
        self.root = root
        self.contracts = contracts
        self.manifest = manifest
        self.source_ids = source_ids
        self.issues = Issues()
        self.row_counts: Counter[str] = Counter()
        self.start = parse_utc(manifest["range"]["start_utc"])
        self.end = parse_utc(manifest["range"]["end_utc"])
        self._settlement: dict[datetime, tuple[date, int] | None] = {}

    def run(self) -> ValidationOutcome:
        self._check_manifest()
        if self.issues.counts:
            return ValidationOutcome(self.issues, {}, {})
        self._topology()
        self._assets()
        self._populations()
        self._interruptions()
        self._demand()
        self._generation()
        self._weather_actuals()
        self._weather_forecasts()
        self._scenarios()
        for dataset, entry in self.manifest["datasets"].items():
            if self.row_counts[dataset] != entry["record_count"] and not self.issues.counts:
                self.issues.add("RECORD_COUNT_MISMATCH", dataset, str(self.row_counts[dataset]))
        return ValidationOutcome(
            self.issues, dict(sorted(self.row_counts.items())), self._summary()
        )

    def _check_manifest(self) -> None:
        declared = self.manifest["datasets"]
        for name, contract in self.contracts.items():
            entry = declared.get(name)
            if entry is None or not (self.root / entry["filename"]).is_file():
                self.issues.add("DATASET_MISSING", name, "not in manifest or not on disk")
                continue
            if entry["contract_version"] != contract.version:
                self.issues.add("CONTRACT_VERSION_MISMATCH", name, entry["contract_version"])
            if entry["units"] != contract.units:
                self.issues.add("UNITS_MISMATCH", name, str(entry["units"]))

    def _rows(self, dataset: str) -> Iterator[Row]:
        contract = self.contracts[dataset]
        path = self.root / self.manifest["datasets"][dataset]["filename"]
        for row in read_rows(path, contract, self.issues):
            self.row_counts[dataset] += 1
            if row["source_id"] not in self.source_ids:
                self.issues.add("UNREGISTERED_SOURCE", dataset, str(row["source_id"]))
            allowed = contract.origins_by_level.get(row.get("geography_level", ""))
            if contract.origins_by_level and row["data_origin"] not in (allowed or ()):
                self.issues.add(
                    "ORIGIN_NOT_ALLOWED_AT_LEVEL",
                    dataset,
                    f"{row['data_origin']} at {row.get('geography_level')}",
                )
            yield row

    def _unique(self, dataset: str, rows: Iterator[Row]) -> Iterator[Row]:
        seen: set[tuple[Any, ...]] = set()
        for row in rows:
            key = tuple(row[name] for name in self.contracts[dataset].primary_key)
            if key in seen:
                self.issues.add("DUPLICATE_PRIMARY_KEY", dataset, str(key))
                continue
            seen.add(key)
            yield row

    def _check_interval(self, dataset: str, row: Row) -> bool:
        start = row["interval_start_utc"]
        if start not in self._settlement:
            self._settlement[start] = settlement_period(start) if is_interval_start(start) else None
        expected = self._settlement[start]
        if expected is None:
            self.issues.add("INTERVAL_NOT_ALIGNED", dataset, str(start))
            return False
        if row["interval_end_utc"] != start + INTERVAL:
            self.issues.add("INTERVAL_LENGTH", dataset, str(start))
        if (row["settlement_date"], row["settlement_period"]) != expected:
            self.issues.add("SETTLEMENT_PERIOD_MISMATCH", dataset, f"{start} {expected}")
        if row["available_at_utc"] < row["interval_end_utc"]:
            self.issues.add("ACTUAL_AVAILABLE_BEFORE_IT_HAPPENED", dataset, str(start))
        return True

    # Reference data ----------------------------------------------------------

    def _topology(self) -> None:
        rows = self._unique("network_topology", self._rows("network_topology"))
        self.nodes = {row["node_id"]: row for row in rows}
        parent_type = {"substation": "region", "feeder": "substation"}
        children: dict[str, float] = defaultdict(float)
        for node_id, node in self.nodes.items():
            kind = node["node_type"]
            if kind == "region":
                if node["parent_node_id"] or node["region_id"] != node_id:
                    self.issues.add("HIERARCHY_INVALID", "network_topology", node_id)
                if node["latitude_deg"] is None or node["longitude_deg"] is None:
                    self.issues.add("MISSING_VALUE", "network_topology", f"{node_id} coordinates")
                continue
            parent = self.nodes.get(node["parent_node_id"])
            if (
                parent is None
                or parent["node_type"] != parent_type[kind]
                or parent["region_id"] != node["region_id"]
            ):
                self.issues.add("HIERARCHY_INVALID", "network_topology", node_id)
                continue
            if node["firm_capacity_mw"] is None:
                self.issues.add("MISSING_VALUE", "network_topology", f"{node_id} capacity")
            elif kind == "feeder":
                children[node["parent_node_id"]] += node["firm_capacity_mw"]
        for node_id, node in self.nodes.items():
            if node["node_type"] == "substation" and node["firm_capacity_mw"] is not None:
                if node_id not in children:
                    self.issues.add("HIERARCHY_INVALID", "network_topology", f"{node_id} empty")
                elif node["firm_capacity_mw"] > children[node_id] + TOLERANCE_MW:
                    self.issues.add("CAPACITY_INCONSISTENT", "network_topology", node_id)
        self.feeders = {k: v for k, v in self.nodes.items() if v["node_type"] == "feeder"}
        self.regions = {k: v for k, v in self.nodes.items() if v["node_type"] == "region"}

    def _assets(self) -> None:
        self.installed: dict[tuple[str, str], float] = defaultdict(float)
        for row in self._unique("assets", self._rows("assets")):
            if row["node_id"] not in self.nodes:
                self.issues.add("FOREIGN_KEY_NOT_FOUND", "assets", row["node_id"])
            technology = {"solar_fleet": "solar", "wind_fleet": "wind"}.get(row["asset_type"])
            if technology:
                if row["rating_unit"] != "MW":
                    self.issues.add("UNITS_MISMATCH", "assets", row["asset_id"])
                self.installed[(row["node_id"], technology)] += row["rating_value"]

    def _populations(self) -> None:
        self.customers: Counter[str] = Counter()
        segments: set[tuple[str, str]] = set()
        for row in self._unique("customer_populations", self._rows("customer_populations")):
            if row["feeder_id"] not in self.feeders:
                self.issues.add("FOREIGN_KEY_NOT_FOUND", "customer_populations", row["feeder_id"])
            # Version 1.0.0 datasets hold one population per segment for the whole range.
            key = (row["feeder_id"], row["segment"])
            if key in segments:
                self.issues.add("OVERLAPPING_POPULATION", "customer_populations", str(key))
            segments.add(key)
            if row["effective_from_utc"] > self.start or (
                row["effective_to_utc"] is not None and row["effective_to_utc"] < self.end
            ):
                self.issues.add("POPULATION_NOT_EFFECTIVE", "customer_populations", str(key))
            self.customers[row["feeder_id"]] += row["customer_count"]
        for feeder in sorted(set(self.feeders) - set(self.customers)):
            self.issues.add("POPULATION_MISSING", "customer_populations", feeder)

    def _interruptions(self) -> None:
        events: dict[str, list[tuple[datetime, datetime, int]]] = defaultdict(list)
        self.interruption_summary: Counter[str] = Counter()
        for row in self._unique("interruptions", self._rows("interruptions")):
            feeder = self.feeders.get(row["feeder_id"])
            if feeder is None:
                self.issues.add("FOREIGN_KEY_NOT_FOUND", "interruptions", row["feeder_id"])
                continue
            if (row["substation_id"], row["region_id"]) != (
                feeder["parent_node_id"],
                feeder["region_id"],
            ):
                self.issues.add("HIERARCHY_INVALID", "interruptions", row["interruption_id"])
            if row["end_utc"] <= row["start_utc"]:
                self.issues.add("CHRONOLOGY_INVALID", "interruptions", row["interruption_id"])
                continue
            if row["start_utc"] < self.start or row["end_utc"] > self.end:
                self.issues.add("OUTSIDE_DATASET_RANGE", "interruptions", row["interruption_id"])
            if (
                row["reported_at_utc"] < row["start_utc"]
                or row["available_at_utc"] < row["end_utc"]
            ):
                self.issues.add(
                    "ACTUAL_AVAILABLE_BEFORE_IT_HAPPENED", "interruptions", row["interruption_id"]
                )
            if row["planned"] != (row["cause"] == "planned_maintenance"):
                self.issues.add("DERIVED_VALUE_MISMATCH", "interruptions", row["interruption_id"])
            if row["customers_interrupted"] > self.customers[row["feeder_id"]]:
                self.issues.add(
                    "CUSTOMERS_EXCEED_POPULATION", "interruptions", row["interruption_id"]
                )
            events[row["feeder_id"]].append(
                (row["start_utc"], row["end_utc"], row["customers_interrupted"])
            )
            self.interruption_summary[f"cause:{row['cause']}"] += 1
            self.interruption_summary[f"year:{row['start_utc'].year}"] += 1
        self.off_supply: dict[str, dict[datetime, float]] = {}
        for feeder_id, items in events.items():
            if peak_concurrent(items) > self.customers[feeder_id]:
                self.issues.add(
                    "CONCURRENT_CUSTOMERS_EXCEED_POPULATION", "interruptions", feeder_id
                )
            ordered = sorted(items)
            self.interruption_summary["overlapping_pairs"] += sum(
                1 for i, a in enumerate(ordered) for b in ordered[i + 1 :] if b[0] < a[1]
            )
            shares: dict[datetime, float] = defaultdict(float)
            for start, end, customers in items:
                begin = start - timedelta(
                    minutes=start.minute % 30, seconds=start.second, microseconds=start.microsecond
                )
                while begin < end:
                    overlap = (min(end, begin + INTERVAL) - max(start, begin)) / INTERVAL
                    shares[begin] += overlap * customers / max(1, self.customers[feeder_id])
                    begin += INTERVAL
            self.off_supply[feeder_id] = shares

    # Time series -------------------------------------------------------------

    def _demand(self) -> None:
        series = _Series("demand", self.issues)
        self.demand_values: dict[tuple[str, datetime], float] = {}
        self.above_firm = 0
        self.peak_ratio = 0.0
        self.short_days: set[date] = set()
        self.long_days: set[date] = set()
        for row in self._rows("demand"):
            if not self._check_interval("demand", row):
                continue
            key, start, value = row["geography_id"], row["interval_start_utc"], row["demand_mw"]
            series.add((key,), start)
            feeder = self.feeders.get(key)
            if row["geography_level"] != "feeder" or feeder is None:
                self.issues.add("FOREIGN_KEY_NOT_FOUND", "demand", f"{key} is not a feeder")
                continue
            capacity = feeder["firm_capacity_mw"]
            supplied = max(0.0, 1 - self.off_supply.get(key, {}).get(start, 0.0))
            if value > capacity * DEMAND_CAPACITY_LIMIT * supplied + TOLERANCE_MW:
                self.issues.add("DEMAND_EXCEEDS_PHYSICAL_LIMIT", "demand", f"{key} {start} {value}")
            self.above_firm += value > capacity
            self.peak_ratio = max(self.peak_ratio, value / capacity)
            self.demand_values[(key, start)] = value
            day = row["settlement_date"]
            periods = periods_in_day(day)
            if periods == 46:
                self.short_days.add(day)
            elif periods == 50:
                self.long_days.add(day)
        series.require({(key,) for key in self.feeders}, self.start, self.end)

    def _generation(self) -> None:
        series = _Series("renewable_generation", self.issues)
        net: dict[tuple[str, datetime], float] = {}
        for row in self._rows("renewable_generation"):
            if not self._check_interval("renewable_generation", row):
                continue
            node, technology = row["geography_id"], row["technology"]
            start, value = row["interval_start_utc"], row["generation_mw"]
            series.add((node, technology), start)
            installed = self.installed.get((node, technology))
            if installed is None or abs(installed - row["installed_capacity_mw"]) > TOLERANCE_MW:
                self.issues.add("CAPACITY_INCONSISTENT", "renewable_generation", node)
            if value > row["installed_capacity_mw"] + TOLERANCE_MW:
                self.issues.add("GENERATION_EXCEEDS_CAPACITY", "renewable_generation", node)
            if technology == "solar" and value > 0:
                feeder = self.feeders.get(node)
                region = self.regions.get(feeder["region_id"]) if feeder else None
                if region and is_dark_throughout(
                    start, INTERVAL, region["latitude_deg"], region["longitude_deg"]
                ):
                    self.issues.add("SOLAR_AT_NIGHT", "renewable_generation", f"{node} {start}")
            if (node, start) in self.demand_values:
                net[(node, start)] = (
                    net.get((node, start), self.demand_values[(node, start)]) - value
                )
        self.export_intervals = sum(1 for value in net.values() if value < 0)
        series.require(set(self.installed), self.start, self.end)

    def _weather_actuals(self) -> None:
        series = _Series("weather_actuals", self.issues)
        for row in self._rows("weather_actuals"):
            if not self._check_interval("weather_actuals", row):
                continue
            region = self.regions.get(row["region_id"])
            if region is None:
                self.issues.add("FOREIGN_KEY_NOT_FOUND", "weather_actuals", row["region_id"])
                continue
            start = row["interval_start_utc"]
            series.add((row["region_id"],), start)
            if row["solar_irradiance_wm2"] > 0 and is_dark_throughout(
                start, INTERVAL, region["latitude_deg"], region["longitude_deg"]
            ):
                self.issues.add("SOLAR_AT_NIGHT", "weather_actuals", str(start))
        series.require({(key,) for key in self.regions}, self.start, self.end)

    def _weather_forecasts(self) -> None:
        series = _Series("weather_forecasts", self.issues)
        horizon = timedelta(days=self.manifest["forecast_horizon_days"])
        for row in self._rows("weather_forecasts"):
            issued, valid = row["issued_at_utc"], row["valid_start_utc"]
            series.add((row["region_id"], issued), valid)
            if not is_interval_start(valid):
                self.issues.add("INTERVAL_NOT_ALIGNED", "weather_forecasts", str(valid))
            if row["available_at_utc"] < issued or valid < issued:
                self.issues.add("FORECAST_CHRONOLOGY", "weather_forecasts", f"{issued} {valid}")
            if row["lead_minutes"] != (valid - issued) // timedelta(minutes=1):
                self.issues.add("DERIVED_VALUE_MISMATCH", "weather_forecasts", f"{issued} {valid}")
        # One vintage per region per day, wherever the whole horizon fits in the range.
        series.require_each(
            {
                (region, issued): (issued, issued + horizon)
                for region in self.regions
                for issued in iter_utc(self.start, self.end, timedelta(days=1))
                if issued + horizon <= self.end
            }
        )

    def _scenarios(self) -> None:
        self.scenario_years: dict[str, set[int]] = defaultdict(set)
        for row in self._unique("scenario_calendar", self._rows("scenario_calendar")):
            if not self.start <= row["start_utc"] < row["end_utc"] <= self.end:
                self.issues.add("CHRONOLOGY_INVALID", "scenario_calendar", row["scenario_id"])
            self.scenario_years[row["scenario_type"]].add(row["start_utc"].year)

    def _summary(self) -> dict[str, Any]:
        causes = {
            key.split(":", 1)[1]: value
            for key, value in sorted(self.interruption_summary.items())
            if key.startswith("cause:")
        }
        return {
            "span_days": (self.end - self.start).days,
            "regions": len(self.regions),
            "feeders": len(self.feeders),
            "customers": sum(self.customers.values()),
            "settlement_days_with_46_periods": len(self.short_days),
            "settlement_days_with_50_periods": len(self.long_days),
            "interruptions": sum(causes.values()),
            "interruptions_by_cause": causes,
            "interruptions_by_year": {
                key.split(":", 1)[1]: value
                for key, value in sorted(self.interruption_summary.items())
                if key.startswith("year:")
            },
            "overlapping_interruption_pairs": self.interruption_summary["overlapping_pairs"],
            "scenario_years_by_type": {
                key: sorted(value) for key, value in sorted(self.scenario_years.items())
            },
            "feeder_intervals_above_firm_capacity": self.above_firm,
            "maximum_demand_to_firm_capacity": round(self.peak_ratio, 4),
            "feeder_intervals_with_net_export": self.export_intervals,
        }


def benchmark_sufficiency(summary: Mapping[str, Any]) -> dict[str, bool]:
    """Minimum variety for a benchmark. Passing is necessary, not proof of adequacy."""

    scenarios = summary["scenario_years_by_type"]
    required = ("cold_snap", "heatwave", "storm", "wind_drought", "clear_spring")
    causes = summary["interruptions_by_cause"]
    return {
        "at_least_two_years": summary["span_days"] >= 730,
        "clock_changes_both_directions_twice": min(
            summary["settlement_days_with_46_periods"], summary["settlement_days_with_50_periods"]
        )
        >= 2,
        "every_scenario_type_in_two_years": all(len(scenarios.get(k, [])) >= 2 for k in required),
        "interruption_causes_all_present": len(causes) == 4,
        "at_least_fifty_interruptions": summary["interruptions"] >= 50,
        "overlapping_interruptions_present": summary["overlapping_interruption_pairs"] > 0,
        "net_export_cases_present": summary["feeder_intervals_with_net_export"] > 0,
    }
