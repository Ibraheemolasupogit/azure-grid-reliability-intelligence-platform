"""Seeded, physically coherent synthetic energy data for a fictional GB network.

Every value is invented. Parameters are plausibility assumptions, not calibrated to any
utility. Each random stream is seeded from the dataset seed and a stream name, so adding
a stream does not change the values of existing ones.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from typing import Any

from grid_reliability.energy.config import REGION_IDS, EnergyDataConfig
from grid_reliability.energy.physics import customers_still_on_supply, sine_solar_elevation
from grid_reliability.energy.timebase import (
    INTERVAL,
    LONDON,
    format_utc,
    iter_utc,
    settlement_period,
)

GENERATOR_VERSION = "1.0.0"
SOURCE_ID = "synthetic-energy-generator"
SCHEMA_VERSION = "1.0.0"
GEOGRAPHY_SCOPE = "GB_FICTIONAL_SIMULATED"
# Representative, deliberately coarse coordinates for fictional regions.
REGION_COORDINATES = {
    "GRID-NORTH": (55.0, -2.5),
    "GRID-SOUTH": (51.0, -1.0),
    "GRID-EAST": (52.5, 0.5),
    "GRID-WEST": (51.8, -4.0),
    "GRID-CENTRAL": (52.8, -1.5),
}
SEGMENT_CUSTOMERS = {
    "residential": (900, 2200),
    "commercial": (50, 180),
    "industrial": (2, 9),
    "public-service": (5, 20),
}
# Assumed annual-average demand per customer, in kW.
SEGMENT_MEAN_KW = {
    "residential": 0.45,
    "commercial": 3.0,
    "industrial": 30.0,
    "public-service": 7.0,
}
SCENARIOS = (
    # type, month, earliest day, latest day, duration in hours
    ("cold_snap", 1, 8, 24, 120),
    ("wind_drought", 2, 3, 18, 168),
    ("storm", 3, 3, 24, 36),
    ("clear_spring", 5, 3, 24, 96),
    ("heatwave", 7, 3, 24, 120),
    ("storm", 11, 3, 24, 36),
)
Row = dict[str, Any]


def stream(seed: int, *parts: object) -> random.Random:
    payload = "|".join(str(part) for part in (seed, *parts)).encode("utf-8")
    return random.Random(int.from_bytes(hashlib.sha256(payload).digest()[:8], "big"))


def _autoregressive(rng: random.Random, count: int, persistence: float) -> list[float]:
    """A unit-variance AR(1) series."""

    scale = math.sqrt(1 - persistence**2)
    value = rng.gauss(0, 1)
    series = []
    for _ in range(count):
        series.append(value)
        value = persistence * value + scale * rng.gauss(0, 1)
    return series


@dataclass(frozen=True)
class FeederSpec:
    feeder_id: str
    substation_id: str
    region_id: str
    customers: dict[str, int]
    firm_capacity_mw: float
    solar_mw: float
    wind_mw: float

    @property
    def total_customers(self) -> int:
        return sum(self.customers.values())


@dataclass(frozen=True)
class Interval:
    start: datetime
    start_text: str
    end_text: str
    available_text: str
    settlement_date: str
    settlement_period: int
    local_hour: float
    rest_day: bool

    def columns(self) -> Row:
        return {
            "interval_start_utc": self.start_text,
            "interval_end_utc": self.end_text,
            "settlement_date": self.settlement_date,
            "settlement_period": self.settlement_period,
        }


def _is_holiday(day: date) -> bool:
    """Fixed-date holidays only: a declared simplification of the UK calendar."""

    return (day.month, day.day) in {(1, 1), (12, 25), (12, 26)}


def _bump(hour: float, centre: float, width: float) -> float:
    distance = min(abs(hour - centre), 24 - abs(hour - centre))
    return math.exp(-0.5 * (distance / width) ** 2)


def segment_shape(segment: str, hour: float, rest_day: bool) -> float:
    """Half-hourly demand relative to the segment's annual average."""

    if segment == "residential":
        morning = _bump(hour, 10.0 if rest_day else 7.75, 2.0 if rest_day else 1.3)
        return 0.55 + 0.6 * morning + 1.1 * _bump(hour, 18.25, 2.2) + 0.3 * _bump(hour, 13.0, 4.0)
    if segment == "industrial":
        return (0.65 if rest_day else 0.9) + (0.15 if rest_day else 0.35) * _bump(hour, 12.0, 5.0)
    working = 0.35 if rest_day else 1.3
    return 0.5 + working * _bump(hour, 13.0, 4.0)


def temperature_response(segment: str, smoothed_temperature_c: float) -> float:
    heating, cooling = {"residential": (0.028, 0.008), "industrial": (0.004, 0.002)}.get(
        segment, (0.018, 0.015)
    )
    return (
        1
        + heating * max(0.0, 15.5 - smoothed_temperature_c)
        + cooling * max(0.0, smoothed_temperature_c - 20.0)
    )


def wind_power_fraction(wind_10m_mps: float) -> float:
    """Simplified turbine power curve at an assumed hub-height speed."""

    hub = wind_10m_mps * 1.45
    if hub < 3 or hub >= 25:
        return 0.0
    return min(1.0, float((hub**3 - 27) / (12.5**3 - 27)))


class SyntheticEnergyData:
    """Lazily generated datasets that share one network, weather and event history."""

    def __init__(self, config: EnergyDataConfig) -> None:
        self.config = config
        self.regions = REGION_IDS[: config.number_of_regions]
        delay = timedelta(minutes=config.actual_publication_delay_minutes)
        self.intervals = [
            self._interval(start, delay) for start in iter_utc(config.start_utc, config.end_utc)
        ]

    @staticmethod
    def _interval(start: datetime, delay: timedelta) -> Interval:
        local = start.astimezone(LONDON)
        day, period = settlement_period(start)
        return Interval(
            start=start,
            start_text=format_utc(start),
            end_text=format_utc(start + INTERVAL),
            available_text=format_utc(start + INTERVAL + delay),
            settlement_date=day.isoformat(),
            settlement_period=period,
            local_hour=local.hour + local.minute / 60,
            rest_day=local.weekday() >= 5 or _is_holiday(local.date()),
        )

    @staticmethod
    def _provenance(origin: str = "SYNTHETIC") -> Row:
        return {"data_origin": origin, "source_id": SOURCE_ID, "schema_version": SCHEMA_VERSION}

    # Network -----------------------------------------------------------------

    @cached_property
    def feeders(self) -> list[FeederSpec]:
        result = []
        for region in self.regions:
            slug = region.removeprefix("GRID-")
            for substation in range(1, self.config.substations_per_region + 1):
                substation_id = f"SUB-{slug}-{substation:03d}"
                for index in range(1, self.config.feeders_per_substation + 1):
                    feeder_id = f"FDR-{slug}-{substation:03d}-{index:02d}"
                    rng = stream(self.config.random_seed, "feeder", feeder_id)
                    customers = {s: rng.randint(*r) for s, r in SEGMENT_CUSTOMERS.items()}
                    peak_mw = (
                        max(
                            sum(
                                count * SEGMENT_MEAN_KW[s] * segment_shape(s, half / 2, False)
                                for s, count in customers.items()
                            )
                            for half in range(48)
                        )
                        / 1000
                    )
                    solar = round(rng.uniform(0.2, 0.9) * peak_mw, 3)
                    wind = round(rng.uniform(0.3, 1.2) * peak_mw, 3) if index == 1 else 0.0
                    result.append(
                        FeederSpec(
                            feeder_id,
                            substation_id,
                            region,
                            customers,
                            # Headroom above a nominal peak. Tight enough that cold
                            # weather takes some feeders above firm capacity.
                            round(peak_mw * rng.uniform(1.22, 1.65), 3),
                            solar,
                            wind,
                        )
                    )
        return result

    def network_topology(self) -> Iterator[Row]:
        base = {
            "geography_scope": GEOGRAPHY_SCOPE,
            "valid_from_utc": format_utc(self.config.start_utc),
        }
        for region in self.regions:
            latitude, longitude = REGION_COORDINATES[region]
            yield {
                **base,
                "node_id": region,
                "node_type": "region",
                "parent_node_id": None,
                "region_id": region,
                "firm_capacity_mw": None,
                "nominal_voltage_kv": None,
                "latitude_deg": latitude,
                "longitude_deg": longitude,
                **self._provenance(),
            }
        substations: dict[str, list[FeederSpec]] = {}
        for feeder in self.feeders:
            substations.setdefault(feeder.substation_id, []).append(feeder)
        nodes = [
            (
                key,
                "substation",
                group[0].region_id,
                group[0].region_id,
                round(sum(f.firm_capacity_mw for f in group) * 0.92, 3),
                33.0,
            )
            for key, group in substations.items()
        ] + [
            (f.feeder_id, "feeder", f.substation_id, f.region_id, f.firm_capacity_mw, 11.0)
            for f in self.feeders
        ]
        for node_id, node_type, parent, region, capacity, voltage in nodes:
            yield {
                **base,
                "node_id": node_id,
                "node_type": node_type,
                "parent_node_id": parent,
                "region_id": region,
                "firm_capacity_mw": capacity,
                "nominal_voltage_kv": voltage,
                "latitude_deg": None,
                "longitude_deg": None,
                **self._provenance(),
            }

    def assets(self) -> Iterator[Row]:
        for feeder in self.feeders:
            rng = stream(self.config.random_seed, "assets", feeder.feeder_id)
            for asset_type, suffix, rating, unit in (
                ("feeder_circuit", "CCT", round(feeder.firm_capacity_mw / 0.95, 3), "MVA"),
                ("transformer", "TX", round(feeder.firm_capacity_mw * 1.2, 3), "MVA"),
                ("solar_fleet", "PV", feeder.solar_mw, "MW"),
                ("wind_fleet", "WND", feeder.wind_mw, "MW"),
            ):
                if rating <= 0:
                    continue
                commissioned = self.config.start_utc.date() - timedelta(days=rng.randint(200, 9000))
                yield {
                    "asset_id": f"EAST-{suffix}-{feeder.feeder_id}",
                    "node_id": feeder.feeder_id,
                    "asset_type": asset_type,
                    "rating_value": rating,
                    "rating_unit": unit,
                    "commissioned_date": commissioned.isoformat(),
                    **self._provenance(),
                }

    def customer_populations(self) -> Iterator[Row]:
        for feeder in self.feeders:
            for segment, count in feeder.customers.items():
                yield {
                    "population_id": f"POP-{feeder.feeder_id}-{segment}",
                    "feeder_id": feeder.feeder_id,
                    "segment": segment,
                    "customer_count": count,
                    "effective_from_utc": format_utc(self.config.start_utc),
                    "effective_to_utc": None,
                    **self._provenance(),
                }

    # Scenarios and weather ---------------------------------------------------

    @cached_property
    def scenarios(self) -> list[tuple[str, str, datetime, datetime]]:
        result = []
        for year in range(self.config.start_utc.year, self.config.end_utc.year + 1):
            for position, (kind, month, first, last, hours) in enumerate(SCENARIOS):
                rng = stream(self.config.random_seed, "scenario", year, position)
                start = self.config.start_utc.replace(year=year, month=month, day=1) + timedelta(
                    days=rng.randint(first, last) - 1
                )
                end = start + timedelta(hours=hours)
                if self.config.start_utc <= start and end <= self.config.end_utc:
                    result.append((f"SCN-{year}-{position}-{kind}", kind, start, end))
        return result

    def scenario_calendar(self) -> Iterator[Row]:
        for scenario_id, kind, start, end in self.scenarios:
            yield {
                "scenario_id": scenario_id,
                "scenario_type": kind,
                "start_utc": format_utc(start),
                "end_utc": format_utc(end),
                **self._provenance(),
            }

    @cached_property
    def _active_scenario(self) -> list[tuple[str, float]]:
        """Scenario name and ramped intensity (0 to 1) for every interval."""

        result = [("", 0.0)] * len(self.intervals)
        for _, kind, start, end in self.scenarios:
            first = (start - self.config.start_utc) // INTERVAL
            length = (end - start) // INTERVAL
            for offset in range(length):
                ramp = min(1.0, (offset + 1) / 24, (length - offset) / 24)
                result[first + offset] = (kind, ramp)
        return result

    @cached_property
    def weather(self) -> dict[str, list[tuple[float, float, float]]]:
        """Temperature (degC), 10 m wind (m/s) and horizontal irradiance (W/m2)."""

        count, seed = len(self.intervals), self.config.random_seed
        national = {
            name: _autoregressive(stream(seed, "weather", name), count, persistence)
            for name, persistence in (("temp", 0.995), ("wind", 0.985), ("cloud", 0.97))
        }
        result = {}
        for position, region in enumerate(self.regions):
            local = {
                name: _autoregressive(stream(seed, "weather", name, region), count, 0.97)
                for name in ("temp", "wind", "cloud")
            }
            latitude, longitude = REGION_COORDINATES[region]
            values = []
            for index, interval in enumerate(self.intervals):
                day = interval.start.timetuple().tm_yday
                summer = math.cos(math.tau * (day - 205) / 365)
                hour = interval.start.hour + interval.start.minute / 60
                kind, ramp = self._active_scenario[index]
                temperature = (
                    10.5
                    + 6.5 * summer
                    - 0.45 * (latitude - 52.5)
                    + (2.8 + 1.4 * summer) * math.cos(math.tau * (hour - 15) / 24)
                    + 2.4 * national["temp"][index]
                    + 0.7 * local["temp"][index]
                    + ramp * {"cold_snap": -8.0, "heatwave": 8.0}.get(kind, 0.0)
                )
                wind = (
                    4.8
                    - 1.1 * summer
                    + 0.25 * position
                    + 1.7 * national["wind"][index]
                    + 0.7 * local["wind"][index]
                    + ramp * (9.0 if kind == "storm" else 0.0)
                )
                if kind == "wind_drought":
                    wind *= 1 - 0.75 * ramp
                wind = min(35.0, max(0.2, wind))
                cloud = 1 / (
                    1
                    + math.exp(
                        -(0.6 + 1.4 * national["cloud"][index] + 0.6 * local["cloud"][index])
                    )
                )
                target = {"storm": 0.98, "heatwave": 0.15, "clear_spring": 0.1}.get(kind)
                if target is not None:
                    cloud += ramp * (target - cloud)
                elevation = sine_solar_elevation(interval.start + INTERVAL / 2, latitude, longitude)
                irradiance = 990 * max(0.0, elevation) ** 1.15 * (1 - 0.72 * cloud**3)
                values.append((round(temperature, 2), round(wind, 2), round(irradiance, 1)))
            result[region] = values
        return result

    def weather_actuals(self) -> Iterator[Row]:
        for region in self.regions:
            for interval, (temperature, wind, irradiance) in zip(
                self.intervals, self.weather[region], strict=True
            ):
                yield {
                    "region_id": region,
                    **interval.columns(),
                    "temperature_c": temperature,
                    "wind_speed_mps": wind,
                    "solar_irradiance_wm2": irradiance,
                    "available_at_utc": interval.available_text,
                    **self._provenance(),
                }

    def weather_forecasts(self) -> Iterator[Row]:
        """Daily 00:00 UTC vintages whose error grows with lead time.

        The generator perturbs the weather that later occurs. That is how the simulated
        forecast gets its skill; it says nothing about the skill of a real forecast.
        """

        steps = self.config.forecast_horizon_days * 48
        delay = timedelta(minutes=self.config.forecast_availability_delay_minutes)
        texts = [item.start_text for item in self.intervals]
        for region in self.regions:
            truth = self.weather[region]
            for first in range(0, len(self.intervals) - steps + 1, 48):
                issued = self.intervals[first].start
                rng = stream(self.config.random_seed, "forecast", region, texts[first])
                errors = [_autoregressive(rng, steps, 0.97) for _ in range(3)]
                available = format_utc(issued + delay)
                for step in range(steps):
                    temperature, wind, irradiance = truth[first + step]
                    lead_days = step / 48
                    scale = 1 + (0.12 + 0.03 * lead_days) * errors[2][step]
                    yield {
                        "region_id": region,
                        "issued_at_utc": texts[first],
                        "available_at_utc": available,
                        "valid_start_utc": texts[first + step],
                        "lead_minutes": step * 30,
                        "temperature_c": round(
                            temperature + (0.5 + 0.3 * lead_days) * errors[0][step], 2
                        ),
                        "wind_speed_mps": round(
                            max(0.0, wind * (1 + (0.1 + 0.035 * lead_days) * errors[1][step])), 2
                        ),
                        "solar_irradiance_wm2": round(min(1050.0, max(0.0, irradiance * scale)), 1),
                        "vintage_basis": "SYNTHETIC_VINTAGE",
                        **self._provenance(),
                    }

    # Interruptions, demand and generation ------------------------------------

    @cached_property
    def interruption_events(self) -> list[tuple[FeederSpec, datetime, datetime, int, str]]:
        """Events that never take more customers off supply than a feeder serves."""

        days = (self.config.end_utc - self.config.start_utc).days
        daily = self.config.interruptions_per_feeder_year / 365
        storm_days = {
            (start + timedelta(hours=offset)).date()
            for _, kind, start, end in self.scenarios
            if kind == "storm"
            for offset in range(0, int((end - start) / timedelta(hours=1)), 6)
        }
        result = []
        for feeder in self.feeders:
            candidates = self._candidate_interruptions(feeder, days, daily, storm_days)
            accepted: list[tuple[datetime, datetime, int]] = []
            for start, end, fraction, cause in sorted(candidates):
                end = min(end, self.config.end_utc)
                available = customers_still_on_supply(accepted, start, end, feeder.total_customers)
                customers = min(available, max(1, round(fraction * feeder.total_customers)))
                if customers < 1 or end <= start:
                    continue
                accepted.append((start, end, customers))
                result.append((feeder, start, end, customers, cause))
        return result

    def interruptions(self) -> Iterator[Row]:
        for number, (feeder, start, end, customers, cause) in enumerate(
            self.interruption_events, 1
        ):
            yield {
                "interruption_id": f"INT-{feeder.feeder_id}-{number:05d}",
                "region_id": feeder.region_id,
                "substation_id": feeder.substation_id,
                "feeder_id": feeder.feeder_id,
                "start_utc": format_utc(start),
                "end_utc": format_utc(end),
                "customers_interrupted": customers,
                "planned": cause == "planned_maintenance",
                "cause": cause,
                "reported_at_utc": format_utc(start + timedelta(minutes=5)),
                # The complete record, including restoration, is known only afterwards.
                "available_at_utc": format_utc(end + timedelta(minutes=60)),
                **self._provenance("SIMULATED_OUTCOME"),
            }

    def _candidate_interruptions(
        self, feeder: FeederSpec, days: int, daily: float, storm_days: set[date]
    ) -> list[tuple[datetime, datetime, float, str]]:
        """Drawn events as (start, end, share of feeder, cause), before physical bounds."""

        rng = stream(self.config.random_seed, "interruptions", feeder.feeder_id)
        candidates = []
        for day in range(days):
            midnight = self.config.start_utc + timedelta(days=day)
            causes = []
            if rng.random() < daily:
                causes.append(
                    rng.choices(
                        ("equipment_failure", "third_party_damage", "planned_maintenance"),
                        weights=(45, 25, 30),
                    )[0]
                )
            if midnight.date() in storm_days and rng.random() < min(0.9, daily * 25):
                causes += ["severe_weather"] * rng.choice((1, 1, 2))
            for cause in causes:
                start = midnight + timedelta(minutes=rng.randrange(1440))
                minutes = max(3, min(1440, int(rng.lognormvariate(math.log(75), 0.8))))
                # Mostly spurs and sections; occasionally the whole feeder.
                fraction = rng.choices(
                    (rng.uniform(0.005, 0.08), rng.uniform(0.1, 0.5), 1.0), weights=(65, 28, 7)
                )[0]
                candidates.append((start, start + timedelta(minutes=minutes), fraction, cause))
        return candidates

    @cached_property
    def supplied_fractions(self) -> dict[str, dict[int, float]]:
        """Time-weighted share of each feeder on supply, for affected intervals only."""

        lost: dict[str, dict[int, float]] = {}
        for feeder, start, end, customers, _ in self.interruption_events:
            index = (start - self.config.start_utc) // INTERVAL
            while index < len(self.intervals) and self.intervals[index].start < end:
                begin = self.intervals[index].start
                overlap = (min(end, begin + INTERVAL) - max(start, begin)) / INTERVAL
                per_feeder = lost.setdefault(feeder.feeder_id, {})
                share = overlap * customers / feeder.total_customers
                per_feeder[index] = per_feeder.get(index, 0.0) + share
                index += 1
        return {
            key: {index: max(0.0, 1 - value) for index, value in values.items()}
            for key, values in lost.items()
        }

    @cached_property
    def _smoothed_temperature(self) -> dict[str, list[float]]:
        """Exponentially weighted temperature, representing building thermal inertia."""

        result = {}
        for region in self.regions:
            level = self.weather[region][0][0]
            series = []
            for temperature, _, _ in self.weather[region]:
                level += (temperature - level) / 24
                series.append(level)
            result[region] = series
        return result

    def demand(self) -> Iterator[Row]:
        count, seed = len(self.intervals), self.config.random_seed
        regional = {
            r: _autoregressive(stream(seed, "demand", r), count, 0.97) for r in self.regions
        }
        for feeder in self.feeders:
            noise = _autoregressive(stream(seed, "demand", feeder.feeder_id), count, 0.85)
            supplied = self.supplied_fractions.get(feeder.feeder_id, {})
            temperatures = self._smoothed_temperature[feeder.region_id]
            for index, interval in enumerate(self.intervals):
                kilowatts = sum(
                    customers
                    * SEGMENT_MEAN_KW[segment]
                    * segment_shape(segment, interval.local_hour, interval.rest_day)
                    * temperature_response(segment, temperatures[index])
                    for segment, customers in feeder.customers.items()
                )
                variation = 1 + 0.025 * regional[feeder.region_id][index] + 0.02 * noise[index]
                megawatts = kilowatts / 1000 * 0.9 * variation * supplied.get(index, 1.0)
                yield {
                    "geography_level": "feeder",
                    "geography_id": feeder.feeder_id,
                    **interval.columns(),
                    "demand_mw": round(max(0.0, megawatts), 4),
                    "available_at_utc": interval.available_text,
                    **self._provenance(),
                }

    def renewable_generation(self) -> Iterator[Row]:
        for feeder in self.feeders:
            supplied = self.supplied_fractions.get(feeder.feeder_id, {})
            for technology, capacity in (("solar", feeder.solar_mw), ("wind", feeder.wind_mw)):
                if capacity <= 0:
                    continue
                for index, interval in enumerate(self.intervals):
                    _, wind, irradiance = self.weather[feeder.region_id][index]
                    fraction = (
                        min(1.0, irradiance / 1000 * 0.86)
                        if technology == "solar"
                        else wind_power_fraction(wind) * 0.92
                    )
                    yield {
                        "geography_level": "feeder",
                        "geography_id": feeder.feeder_id,
                        "technology": technology,
                        **interval.columns(),
                        # Embedded generation disconnects with the customers it sits behind.
                        "generation_mw": round(capacity * fraction * supplied.get(index, 1.0), 4),
                        "installed_capacity_mw": capacity,
                        "available_at_utc": interval.available_text,
                        **self._provenance(),
                    }
