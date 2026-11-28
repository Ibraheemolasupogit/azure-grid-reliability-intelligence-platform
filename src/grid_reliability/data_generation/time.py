"""Time-range helpers for synthetic datasets."""

from __future__ import annotations

from datetime import datetime, timedelta

from grid_reliability.energy.timebase import iter_utc


def iter_timestamps(start: datetime, end: datetime, interval_minutes: int) -> list[datetime]:
    """Return timestamps from start up to but not including end.

    Steps are taken in elapsed (UTC) time and expressed in the zone of ``start``, so a
    clock change neither repeats nor skips an instant.
    """
    return [
        instant.astimezone(start.tzinfo)
        for instant in iter_utc(start, end, timedelta(minutes=interval_minutes))
    ]


def iso_timestamp(value: datetime) -> str:
    """Return second-precision ISO timestamps for deterministic files."""
    return value.replace(microsecond=0).isoformat()
