"""Small physical relationships shared by generation and validation."""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime, timedelta


def sine_solar_elevation(instant_utc: datetime, latitude_deg: float, longitude_deg: float) -> float:
    """Approximate sine of solar elevation; adequate for day and night, not for yield."""

    day = instant_utc.timetuple().tm_yday
    declination = math.radians(-23.44) * math.cos(math.tau * (day + 10) / 365)
    hours = instant_utc.hour + instant_utc.minute / 60 + longitude_deg / 15
    hour_angle = math.radians((hours - 12) * 15)
    latitude = math.radians(latitude_deg)
    return math.sin(latitude) * math.sin(declination) + math.cos(latitude) * math.cos(
        declination
    ) * math.cos(hour_angle)


def is_dark_throughout(
    start_utc: datetime, duration: timedelta, latitude_deg: float, longitude_deg: float
) -> bool:
    return all(
        sine_solar_elevation(start_utc + duration * part, latitude_deg, longitude_deg) <= 0
        for part in (0.0, 0.5, 1.0)
    )


def peak_concurrent(events: Iterable[tuple[datetime, datetime, int]]) -> int:
    """Largest number of customers off supply at once. Intervals are half-open."""

    changes: list[tuple[datetime, int]] = []
    for start, end, customers in events:
        changes += [(start, customers), (end, -customers)]
    running = peak = 0
    # At equal instants restorations (negative) sort before new interruptions.
    for _, change in sorted(changes):
        running += change
        peak = max(peak, running)
    return peak


def customers_still_on_supply(
    accepted: Iterable[tuple[datetime, datetime, int]],
    start: datetime,
    end: datetime,
    population: int,
) -> int:
    """Customers never off supply from ``accepted`` events at any instant of a window."""

    clipped = [
        (max(first, start), min(last, end), customers)
        for first, last, customers in accepted
        if first < end and start < last
    ]
    return population - peak_concurrent(clipped)
