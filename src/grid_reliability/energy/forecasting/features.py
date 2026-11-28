"""Raw forecast features, built only through :class:`PointInTimeView`.

One row describes one origin and one target. Rows depend on nothing but what the view
returns, the calendar, solar geometry and static coordinates, so they do not depend on any
fold. Everything estimated from data (normalisers, scaling) happens later, per fold.

Calendar and solar geometry are written here from standard definitions; generator modules
are not imported.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.pointintime import Observation, PointInTimeView
from grid_reliability.energy.forecasting.splits import Horizon
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL

FloatArray = NDArray[np.float64]

CALENDAR_COLUMNS = (
    "lead_days",
    "local_slot",
    "local_weekday",
    "rest_day",
    "clock_change",
    "sin_year",
    "cos_year",
    "sin_half_year",
    "cos_half_year",
)
# Columns in MW. Models divide them by a regional normaliser.
LOAD_COLUMNS = (
    "lag_daily",
    "lag_weekly",
    "latest",
    "same_slot_mean_7",
    "mean_last_24h",
    "mean_last_7d",
)
AGE_COLUMNS = ("lag_daily_age_days", "lag_weekly_age_days")
WEATHER_COLUMNS = (
    "temperature",
    "temperature_mean_24h",
    "temperature_mean_48h",
    "wind_speed",
    "irradiance",
)
GEOMETRY_COLUMNS = ("sin_solar_elevation",)
COLUMNS = CALENDAR_COLUMNS + LOAD_COLUMNS + AGE_COLUMNS + WEATHER_COLUMNS + GEOMETRY_COLUMNS
INDEX = {name: position for position, name in enumerate(COLUMNS)}

_LONDON = ZoneInfo("Europe/London")
_FIXED_HOLIDAYS = frozenset({(1, 1), (12, 25), (12, 26)})
_DAY = timedelta(days=1)


def is_rest_day(day: date) -> bool:
    return day.weekday() >= 5 or (day.month, day.day) in _FIXED_HOLIDAYS


def sin_solar_elevation(instant: datetime, latitude: float, longitude: float) -> float:
    """Textbook approximation: sinusoidal declination, no equation of time."""

    day_of_year = instant.timetuple().tm_yday
    declination = math.radians(-23.44) * math.cos(math.tau * (day_of_year + 10) / 365)
    solar_hour = instant.hour + instant.minute / 60 + longitude / 15
    hour_angle = math.radians(15 * (solar_hour - 12))
    phi = math.radians(latitude)
    return math.sin(phi) * math.sin(declination) + math.cos(phi) * math.cos(declination) * math.cos(
        hour_angle
    )


def calendar_features(target: datetime, origin_time: datetime) -> list[float]:
    local = target.astimezone(_LONDON)
    year_angle = math.tau * (target.timetuple().tm_yday - 1) / 365.25
    week_before = (target - timedelta(days=7)).astimezone(_LONDON)
    return [
        (target - origin_time) / _DAY,
        float(local.hour * 2 + local.minute // 30),
        float(local.weekday()),
        float(is_rest_day(local.date())),
        float(local.utcoffset() != week_before.utcoffset()),
        math.sin(year_angle),
        math.cos(year_angle),
        math.sin(2 * year_angle),
        math.cos(2 * year_angle),
    ]


def _published(view: PointInTimeView, start: datetime) -> Observation:
    found = view.actual(start)
    if found is None:
        raise TemporalIntegrityError(f"Expected a published value for {start}.")
    return found


def _trailing_mean(view: PointInTimeView, end: datetime, count: int) -> float:
    return math.fsum(_published(view, end - i * INTERVAL).value_mw for i in range(count)) / count


def origin_features(
    view: PointInTimeView, coordinates: tuple[float, float], horizon: Horizon
) -> FloatArray:
    """``(horizon steps, columns)`` for one origin. There is no imputation."""

    origin = view.origin
    targets = origin.targets(horizon)
    latest = view.latest_actual()
    mean_day = _trailing_mean(view, latest.start, 48)
    mean_week = _trailing_mean(view, latest.start, 336)

    # Forecast values from the vintage start to the last target. Trailing windows are
    # truncated at the vintage start: nothing from another vintage is spliced in.
    first = origin.vintage_issued_at
    count = (targets[-1] - first) // INTERVAL + 1
    records = view.weather([first + i * INTERVAL for i in range(count)])
    temperature = np.array([r.temperature_c for r in records])
    cumulative = np.concatenate(([0.0], np.cumsum(temperature)))

    rows = np.empty((len(targets), len(COLUMNS)))
    for step, target in enumerate(targets):
        daily = view.seasonal_actual(target, 1)
        weekly = view.seasonal_actual(target, 7)
        same_slot = [_published(view, daily.start - k * _DAY).value_mw for k in range(7)]
        position = (target - first) // INTERVAL
        trailing = [
            (cumulative[position + 1] - cumulative[max(0, position + 1 - width)])
            / (position + 1 - max(0, position + 1 - width))
            for width in (48, 96)
        ]
        record = records[position]
        rows[step] = [
            *calendar_features(target, origin.issued_at),
            daily.value_mw,
            weekly.value_mw,
            latest.value_mw,
            math.fsum(same_slot) / 7,
            mean_day,
            mean_week,
            (target - daily.start) / _DAY,
            (target - weekly.start) / _DAY,
            record.temperature_c,
            trailing[0],
            trailing[1],
            record.wind_speed_mps,
            record.solar_irradiance_wm2,
            sin_solar_elevation(target + INTERVAL / 2, *coordinates),
        ]
    return rows


def daylight_mask(targets: Sequence[datetime], coordinates: tuple[float, float]) -> list[bool]:
    """Sun above the horizon at the start, middle or end. Geometry only, never actuals."""

    return [
        any(
            sin_solar_elevation(t + offset, *coordinates) > 0
            for offset in (timedelta(0), INTERVAL / 2, INTERVAL)
        )
        for t in targets
    ]
