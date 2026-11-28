"""Development series and the only view through which a forecast origin may read them.

Both containers refuse reserved-year intervals when they are built. A feature builder must
take its inputs from :class:`PointInTimeView`; ``training_label`` and ``scoring_actual``
return targets and must never feed a feature.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise

from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    ForecastOrigin,
    require_development_interval,
    require_development_origin,
)
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL, is_interval_start, require_aware

SEASONAL_PERIOD_DAYS = (1, 7)


@dataclass(frozen=True)
class Observation:
    """One version of an actual half-hour value, in MW."""

    start: datetime
    value_mw: float
    available_at: datetime


class ActualSeries:
    """A gap-free half-hourly series from the benchmark start, possibly with revisions.

    Gaps are refused so that a seasonal lookup can only step back because a value was
    not yet published, never because it is silently missing.
    """

    def __init__(self, observations: Iterable[Observation]) -> None:
        versions: dict[datetime, list[Observation]] = {}
        for item in observations:
            start = require_development_interval(item.start)
            if not is_interval_start(start):
                raise TemporalIntegrityError(f"Not a half-hour interval start: {start}.")
            if require_aware(item.available_at) < start + INTERVAL:
                raise TemporalIntegrityError(f"Value for {start} is available before it happens.")
            known = versions.setdefault(start, [])
            if any(other.available_at == item.available_at for other in known):
                raise TemporalIntegrityError(f"Two versions of {start} share an availability.")
            known.append(item)
        if not versions:
            raise TemporalIntegrityError("An actual series cannot be empty.")
        self._starts = sorted(versions)
        if self._starts[0] != DEVELOPMENT_START or any(
            later - earlier != INTERVAL for earlier, later in pairwise(self._starts)
        ):
            raise TemporalIntegrityError("Series must run from the benchmark start without gaps.")
        self._versions = {
            start: tuple(sorted(items, key=lambda item: item.available_at))
            for start, items in versions.items()
        }

    def __len__(self) -> int:
        return len(self._starts)

    def observations(self) -> list[Observation]:
        """Every version, for leakage verification. Never a source of features."""

        return [item for start in self._starts for item in self._versions[start]]

    @property
    def last_start(self) -> datetime:
        return self._starts[-1]

    def known_at(self, start: datetime, cutoff: datetime) -> Observation | None:
        """The latest version of ``start`` published at or before ``cutoff``."""

        limit = require_aware(cutoff)
        for item in reversed(self._versions.get(require_aware(start), ())):
            if item.available_at <= limit:
                return item
        return None

    def latest_known_at(self, cutoff: datetime) -> Observation:
        """The most recent interval with any version published by ``cutoff``."""

        limit = require_aware(cutoff)
        newest = min((limit - DEVELOPMENT_START) // INTERVAL - 1, len(self._starts) - 1)
        for index in range(newest, -1, -1):
            found = self.known_at(self._starts[index], limit)
            if found is not None:
                return found
        raise TemporalIntegrityError(f"Nothing had been published by {limit}.")

    def history_known_at(self, cutoff: datetime) -> list[float]:
        """Contiguous values from the start up to the first one unknown at ``cutoff``."""

        values: list[float] = []
        for start in self._starts:
            found = self.known_at(start, cutoff)
            if found is None:
                break
            values.append(found.value_mw)
        return values

    def scoring_actual(self, start: datetime) -> float:
        """The final published value. For scoring only, never for features or fitting."""

        instant = require_development_interval(start)
        if instant not in self._versions:
            raise TemporalIntegrityError(f"No actual for {instant}.")
        return self._versions[instant][-1].value_mw


@dataclass(frozen=True, slots=True)
class WeatherForecast:
    issued_at: datetime
    available_at: datetime
    valid_start: datetime
    temperature_c: float
    wind_speed_mps: float
    solar_irradiance_wm2: float


class WeatherForecasts:
    """Forecast vintages for one region, keyed by issue time and valid time."""

    def __init__(self, records: Iterable[WeatherForecast]) -> None:
        self._records: dict[tuple[datetime, datetime], WeatherForecast] = {}
        for record in records:
            # A vintage issued in 2024 can reach into 2025. In this generator those values
            # are derived from 2025 weather, so the valid time is restricted too.
            require_development_interval(record.valid_start)
            if not record.issued_at <= record.available_at:
                raise TemporalIntegrityError("A forecast is available before it is issued.")
            if record.valid_start < record.issued_at:
                raise TemporalIntegrityError("A forecast is valid before it is issued.")
            key = (record.issued_at, record.valid_start)
            if key in self._records:
                raise TemporalIntegrityError(f"Duplicate weather forecast: {key}.")
            self._records[key] = record

    def __len__(self) -> int:
        return len(self._records)

    def records(self) -> list[WeatherForecast]:
        """Every vintage, for leakage verification. Never a source of features."""

        return list(self._records.values())

    def get(self, issued_at: datetime, valid_start: datetime) -> WeatherForecast | None:
        return self._records.get((issued_at, valid_start))


class PointInTimeView:
    """What was knowable about one series and its region at one development origin."""

    def __init__(
        self, origin: ForecastOrigin, actuals: ActualSeries, weather: WeatherForecasts
    ) -> None:
        self.origin = require_development_origin(origin)
        self._actuals = actuals
        self._weather = weather

    def actual(self, start: datetime) -> Observation | None:
        """The version of a past value known at the origin, or ``None`` if unpublished."""

        return self._actuals.known_at(start, self.origin.issued_at)

    def latest_actual(self) -> Observation:
        """Persistence input."""

        return self._actuals.latest_known_at(self.origin.issued_at)

    def seasonal_actual(self, target: datetime, period_days: int) -> Observation:
        """The nearest value a whole number of periods before ``target`` that was known.

        Periods are elapsed UTC time, never row positions or local wall-clock time.
        """

        if period_days not in SEASONAL_PERIOD_DAYS:
            raise ValueError("period_days must be 1 or 7.")
        self.origin.lead_step(target)
        period = timedelta(days=period_days)
        candidate = require_aware(target) - period
        while candidate >= DEVELOPMENT_START:
            found = self.actual(candidate)
            if found is not None:
                return found
            candidate -= period
        raise TemporalIntegrityError(f"No published seasonal value precedes {target}.")

    def weather(self, valid_starts: Sequence[datetime]) -> list[WeatherForecast]:
        """Values from this origin's vintage. No older, newer or observed substitute."""

        issued = self.origin.vintage_issued_at
        result = []
        for valid in valid_starts:
            record = self._weather.get(issued, require_aware(valid))
            if record is None:
                raise TemporalIntegrityError(f"Vintage {issued} has no forecast for {valid}.")
            if record.available_at > self.origin.issued_at:
                raise TemporalIntegrityError(f"Vintage {issued} was not yet available.")
            result.append(record)
        return result


def training_label(
    series: ActualSeries, origin: ForecastOrigin, target: datetime, fit_cutoff: datetime
) -> float | None:
    """The target for one training example, or ``None`` if unpublished at the fit cutoff."""

    require_development_origin(origin)
    if origin.issued_at >= require_aware(fit_cutoff):
        raise TemporalIntegrityError("A training origin must precede the fit cutoff.")
    origin.lead_step(target)
    found = series.known_at(target, fit_cutoff)
    return None if found is None else found.value_mw
