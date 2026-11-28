"""Point-in-time selection and joins that cannot silently duplicate or leak."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from grid_reliability.energy.timebase import parse_utc, require_aware

Row = Mapping[str, Any]


class TemporalIntegrityError(ValueError):
    """Raised when a selection or join would duplicate intervals or use unknown data."""


def as_of(
    rows: Iterable[Row],
    decision_time: datetime,
    *,
    key_fields: Sequence[str],
    version_field: str = "available_at_utc",
) -> dict[tuple[str, ...], Row]:
    """The latest version of each key that was available at ``decision_time``.

    Rows published later are ignored, including later revisions of an earlier interval.
    ``version_field`` orders competing versions (``issued_at_utc`` for forecasts). Two
    different available rows with the same key and version are an error.
    """

    cutoff = require_aware(decision_time)
    chosen: dict[tuple[str, ...], tuple[datetime, Row]] = {}
    for row in rows:
        if parse_utc(str(row["available_at_utc"])) > cutoff:
            continue
        key = tuple(str(row[name]) for name in key_fields)
        version = parse_utc(str(row[version_field]))
        current = chosen.get(key)
        if current is None or version > current[0]:
            chosen[key] = (version, row)
        elif version == current[0] and dict(row) != dict(current[1]):
            raise TemporalIntegrityError(f"Conflicting rows for {key} at version {version}.")
    return {key: row for key, (_, row) in chosen.items()}


def join_one(
    left: Iterable[Row], right: Iterable[Row], *, on: Sequence[str]
) -> list[tuple[Row, Row]]:
    """Inner join in which every left row has exactly one right row.

    A duplicate right key would multiply left rows, and a missing one would silently
    drop an interval, so both are errors.
    """

    index: dict[tuple[str, ...], Row] = {}
    for row in right:
        key = tuple(str(row[name]) for name in on)
        if key in index:
            raise TemporalIntegrityError(f"Right side has a duplicate join key: {key}.")
        index[key] = row
    joined: list[tuple[Row, Row]] = []
    for row in left:
        key = tuple(str(row[name]) for name in on)
        if key not in index:
            raise TemporalIntegrityError(f"No right row for join key: {key}.")
        joined.append((row, index[key]))
    return joined
