"""Timezone-aware time handling and Great Britain settlement periods.

Instants are stored and compared in UTC. ``Europe/London`` is used only to derive the
settlement date and period. Never do arithmetic on ``Europe/London`` datetimes: Python
applies it to the wall clock, which is wrong on clock-change days.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
INTERVAL_MINUTES = 30
INTERVAL = timedelta(minutes=INTERVAL_MINUTES)


def require_aware(value: datetime) -> datetime:
    """Return ``value`` in UTC, refusing a timestamp without an offset."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"Timestamp has no timezone offset: {value.isoformat()}")
    return value.astimezone(UTC)


def parse_utc(text: str) -> datetime:
    return require_aware(datetime.fromisoformat(text.replace("Z", "+00:00")))


def format_utc(value: datetime) -> str:
    return require_aware(value).isoformat(timespec="seconds").replace("+00:00", "Z")


def localise(wall_time: datetime, zone: ZoneInfo = LONDON) -> datetime:
    """Attach ``zone`` to a wall-clock time, refusing ambiguous or nonexistent times."""

    if wall_time.tzinfo is not None:
        raise ValueError("localise expects a wall-clock time without an offset.")
    candidates = [wall_time.replace(tzinfo=zone, fold=fold) for fold in (0, 1)]
    existing = [
        item for item in candidates if item.astimezone(UTC).astimezone(zone) == item.replace(fold=0)
    ]
    if not existing:
        raise ValueError(f"{wall_time.isoformat()} does not exist in {zone.key} (clock change).")
    if len({item.utcoffset() for item in candidates}) > 1:
        raise ValueError(f"{wall_time.isoformat()} is ambiguous in {zone.key}; give an offset.")
    return candidates[0]


def shift(value: datetime, delta: timedelta) -> datetime:
    """Move an aware timestamp by elapsed time, keeping its original zone."""

    if value.tzinfo is None:
        raise ValueError("shift requires an aware timestamp.")
    return (value.astimezone(UTC) + delta).astimezone(value.tzinfo)


def elapsed(start: datetime, end: datetime) -> timedelta:
    """Real elapsed time between two aware timestamps."""

    return require_aware(end) - require_aware(start)


def iter_utc(start: datetime, end: datetime, step: timedelta = INTERVAL) -> list[datetime]:
    """UTC instants from ``start`` up to but excluding ``end``."""

    current, stop = require_aware(start), require_aware(end)
    result: list[datetime] = []
    while current < stop:
        result.append(current)
        current += step
    return result


def is_interval_start(value: datetime) -> bool:
    instant = require_aware(value)
    return instant.minute % INTERVAL_MINUTES == 0 and not (instant.second or instant.microsecond)


def _local_midnight_utc(day: date) -> datetime:
    # UK clock changes happen at 01:00 UTC, so local midnight always exists exactly once.
    return datetime.combine(day, time(), tzinfo=LONDON).astimezone(UTC)


def periods_in_day(day: date) -> int:
    """46 on the spring clock change, 50 on the autumn one, otherwise 48."""

    length = _local_midnight_utc(day + timedelta(days=1)) - _local_midnight_utc(day)
    return length // INTERVAL


def settlement_period(interval_start: datetime) -> tuple[date, int]:
    """Settlement date (UK local) and 1-based period of a half-hour interval start."""

    if not is_interval_start(interval_start):
        raise ValueError(f"Not a half-hour interval start: {interval_start.isoformat()}")
    instant = require_aware(interval_start)
    day = instant.astimezone(LONDON).date()
    return day, (instant - _local_midnight_utc(day)) // INTERVAL + 1


def interval_start_for(day: date, period: int) -> datetime:
    if not 1 <= period <= periods_in_day(day):
        raise ValueError(f"{day} has {periods_in_day(day)} settlement periods; got {period}.")
    return _local_midnight_utc(day) + (period - 1) * INTERVAL
