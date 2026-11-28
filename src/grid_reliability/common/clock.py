"""Run timestamps that can be pinned for reproducible execution."""

from __future__ import annotations

import os
from datetime import UTC, datetime

from grid_reliability.common.exceptions import ConfigurationError

SOURCE_DATE_EPOCH = "SOURCE_DATE_EPOCH"


def utc_now() -> datetime:
    """Return the current UTC time, or the instant pinned by ``SOURCE_DATE_EPOCH``."""

    pinned = os.environ.get(SOURCE_DATE_EPOCH)
    if pinned is None or pinned == "":
        return datetime.now(tz=UTC)
    try:
        return datetime.fromtimestamp(int(pinned), tz=UTC)
    except (ValueError, OverflowError, OSError) as exc:
        raise ConfigurationError(f"{SOURCE_DATE_EPOCH} must be an integer epoch second.") from exc
