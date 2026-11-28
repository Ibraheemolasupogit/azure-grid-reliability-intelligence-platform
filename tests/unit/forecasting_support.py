"""Small invented data for E03B tests: three regions, early 2023."""

from __future__ import annotations

import math
import os
import random
from datetime import date, datetime, time, timedelta

import pytest

from grid_reliability.energy.forecasting.benchmark import TARGETS, DevelopmentData, SeriesKey
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    WeatherForecast,
    WeatherForecasts,
)
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    FIRST_TRAINING_ORIGIN,
    Fold,
    ForecastOrigin,
)
from grid_reliability.energy.timebase import INTERVAL

REGIONS = ("R1", "R2", "R3")
FIRST_VALIDATION = date(2023, 3, 1)
DAYS = 95


def require_forecasting_libraries() -> None:
    """Skip without the optional extra, except where CI demands that it is present."""

    for name in ("numpy", "sklearn", "joblib", "threadpoolctl"):
        if os.environ.get("GRID_REQUIRE_FORECASTING") == "1":
            __import__(name)
        else:
            pytest.importorskip(name)


def tiny_folds(count: int = 12, origins: int = 2) -> tuple[Fold, ...]:
    return tuple(
        Fold(
            f"tiny-{n:02d}",
            tuple(
                ForecastOrigin(FIRST_VALIDATION + timedelta(days=n * origins + i))
                for i in range(origins)
            ),
        )
        for n in range(count)
    )


def _weather(region: int, instant: datetime) -> tuple[float, float, float]:
    day = (instant - DEVELOPMENT_START) / timedelta(days=1)
    daylight = max(0.0, math.sin(math.tau * (instant.hour + instant.minute / 60 - 6) / 24))
    return (
        8 + 4 * math.sin(day / 5 + region) + 3 * daylight,
        6 + 3 * math.sin(day / 2.3 + region),
        600 * daylight * (0.7 + 0.3 * math.sin(day / 1.7)),
    )


def tiny_data(days: int = DAYS) -> DevelopmentData:
    rng = random.Random(7)
    starts = [DEVELOPMENT_START + i * INTERVAL for i in range(days * 48)]
    actuals = {}
    for r, region in enumerate(REGIONS):
        for target in TARGETS:
            rows = []
            for start in starts:
                temperature, wind, irradiance = _weather(r, start)
                value = {
                    "demand": 20 + r - 0.4 * temperature + 4 * math.sin(math.tau * start.hour / 24),
                    "solar": irradiance / 200,
                    "wind": min(5.0, max(0.0, wind - 3)),
                }[target] + rng.random()
                if target == "solar" and irradiance == 0:
                    value = 0.0
                rows.append(Observation(start, value, start + INTERVAL + timedelta(hours=24)))
            actuals[SeriesKey(target, region)] = ActualSeries(rows)
    forecasts = {}
    for r, region in enumerate(REGIONS):
        records = []
        for offset in range((days - FIRST_TRAINING_ORIGIN.timetuple().tm_yday) + 1):
            day = FIRST_TRAINING_ORIGIN + timedelta(days=offset)
            issued = datetime.combine(day, time(tzinfo=DEVELOPMENT_START.tzinfo))
            for step in range(9 * 48):
                valid = issued + step * INTERVAL
                temperature, wind, irradiance = _weather(r, valid)
                records.append(
                    WeatherForecast(
                        issued,
                        issued + timedelta(hours=5),
                        valid,
                        temperature + rng.random(),
                        wind + rng.random(),
                        irradiance,
                    )
                )
        forecasts[region] = WeatherForecasts(records)
    capacity = {SeriesKey(t, r): 8.0 for r in REGIONS for t in ("solar", "wind")}
    return DevelopmentData(
        actuals,
        forecasts,
        capacity,
        {region: (51.0 + i, -1.0 - i) for i, region in enumerate(REGIONS)},
        {region: 40.0 for region in REGIONS},
    )
