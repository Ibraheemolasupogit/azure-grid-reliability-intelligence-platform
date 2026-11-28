"""Forecast origins, horizons, the reserved test year and rolling-origin folds.

Everything here is calendar arithmetic in UTC; no data is read. An interval belongs to the
year in which it happens, not the year in which its value is published.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import Enum

from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL, is_interval_start, require_aware

DEVELOPMENT_START = datetime(2023, 1, 1, tzinfo=UTC)
# First instant of the reserved test year; also the exclusive end of development data.
RESERVED_START = datetime(2025, 1, 1, tzinfo=UTC)
BENCHMARK_END = datetime(2026, 1, 1, tzinfo=UTC)

# One hour after the synthetic 00:00 UTC weather vintage is published at 05:00 UTC.
ORIGIN_TIME = time(6, 0, tzinfo=UTC)
# Leaves 28 days of history for lagged features before the first training origin.
FIRST_TRAINING_ORIGIN = date(2023, 1, 29)
FIRST_VALIDATION_ORIGIN = date(2024, 1, 1)


class ReservedDataError(TemporalIntegrityError):
    """Raised when development code touches the reserved test year."""


class Horizon(Enum):
    """Number of half-hours forecast, starting at 00:00 UTC on the day after the origin."""

    DAY_AHEAD = 48
    WEEK_AHEAD = 336


@dataclass(frozen=True, order=True)
class ForecastOrigin:
    """The daily 06:00 UTC decision time on ``day``."""

    day: date

    @property
    def issued_at(self) -> datetime:
        return datetime.combine(self.day, ORIGIN_TIME)

    @property
    def vintage_issued_at(self) -> datetime:
        """The only weather-forecast vintage this origin may use."""

        return datetime.combine(self.day, time(tzinfo=UTC))

    @property
    def target_start(self) -> datetime:
        return self.vintage_issued_at + timedelta(days=1)

    def target_end(self, horizon: Horizon) -> datetime:
        return self.target_start + horizon.value * INTERVAL

    def targets(self, horizon: Horizon) -> tuple[datetime, ...]:
        return tuple(self.target_start + step * INTERVAL for step in range(horizon.value))

    def lead_step(self, target: datetime) -> int:
        """1-based position of ``target`` in the week-ahead window."""

        instant = require_aware(target)
        if not is_interval_start(instant) or not (
            self.target_start <= instant < self.target_end(Horizon.WEEK_AHEAD)
        ):
            raise TemporalIntegrityError(f"{instant} is not a target of origin {self.day}.")
        return (instant - self.target_start) // INTERVAL + 1


def _days(first: date, last: date) -> Iterator[date]:
    for offset in range((last - first).days + 1):
        yield first + timedelta(days=offset)


# The last origin whose whole week-ahead window ends by the start of the reserved year.
LAST_DEVELOPMENT_ORIGIN = RESERVED_START.date() - timedelta(days=8)
# The day-ahead window of this origin begins on 1 January 2025.
FIRST_FINAL_ORIGIN = RESERVED_START.date() - timedelta(days=1)
# The benchmark issues a vintage only if its whole 9-day horizon fits before 2026.
LAST_FINAL_ORIGIN = BENCHMARK_END.date() - timedelta(days=9)


def require_development_interval(start: datetime) -> datetime:
    """Return ``start`` in UTC if its whole interval lies inside 2023-2024."""

    instant = require_aware(start)
    if instant + INTERVAL > RESERVED_START:
        raise ReservedDataError(f"Interval {instant} is in the reserved test period.")
    if instant < DEVELOPMENT_START:
        raise TemporalIntegrityError(f"Interval {instant} precedes the benchmark.")
    return instant


def require_development_origin(origin: ForecastOrigin) -> ForecastOrigin:
    """Both horizons share one origin set, so the week-ahead window decides eligibility."""

    if origin.day > LAST_DEVELOPMENT_ORIGIN:
        raise ReservedDataError(
            f"Origin {origin.day} has targets in the reserved test period; the last "
            f"development origin is {LAST_DEVELOPMENT_ORIGIN}."
        )
    if origin.day < DEVELOPMENT_START.date():
        raise TemporalIntegrityError(f"Origin {origin.day} precedes the benchmark.")
    return origin


@dataclass(frozen=True)
class Fold:
    """Fit once at ``fit_cutoff``, then forecast from every validation origin."""

    name: str
    validation: tuple[ForecastOrigin, ...]

    @property
    def fit_cutoff(self) -> datetime:
        return self.validation[0].issued_at

    @property
    def training(self) -> tuple[ForecastOrigin, ...]:
        """Expanding window. A target is usable only if published by ``fit_cutoff``."""

        last = self.validation[0].day - timedelta(days=1)
        return tuple(ForecastOrigin(day) for day in _days(FIRST_TRAINING_ORIGIN, last))


def development_folds() -> tuple[Fold, ...]:
    """Twelve monthly expanding-window folds with validation origins in 2024."""

    origins = [
        ForecastOrigin(day) for day in _days(FIRST_VALIDATION_ORIGIN, LAST_DEVELOPMENT_ORIGIN)
    ]
    return tuple(
        Fold(f"2024-{month:02d}", tuple(o for o in origins if o.day.month == month))
        for month in range(1, 13)
    )


def frozen_diagnostic_fold() -> Fold:
    """One fit for all of 2024, mirroring how the frozen method will face 2025."""

    return Fold("2024-frozen", tuple(o for fold in development_folds() for o in fold.validation))


def final_test_origins() -> tuple[ForecastOrigin, ...]:
    """The pre-registered 2025 origins, as dates only. No code here can load their data."""

    return tuple(ForecastOrigin(day) for day in _days(FIRST_FINAL_ORIGIN, LAST_FINAL_ORIGIN))
