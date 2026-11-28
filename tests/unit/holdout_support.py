"""A small invented dataset and schedule for the frozen-evaluation tests."""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from support import REPOSITORY_ROOT

from grid_reliability.energy.forecasting.holdout_access import Schedule
from grid_reliability.energy.forecasting.splits import Fold, ForecastOrigin

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))
from write_invented_holdout_fixture import seal, write_fixture

__all__ = ["seal", "tiny_schedule", "write_tiny_fixture"]

# Every fifth day, so that two years of seasons are covered cheaply.
TRAINING_DAYS = tuple(date(2023, 2, 1) + timedelta(days=i) for i in range(0, 692, 5))
EVALUATION_DAYS = tuple(date(2024, 12, 31) + timedelta(days=i) for i in range(36))


def tiny_schedule() -> Schedule:
    """About 140 training origins and 36 evaluation origins in 12 groups of three."""

    return Schedule(
        tuple(ForecastOrigin(day) for day in TRAINING_DAYS),
        tuple(
            Fold(
                f"tiny-{n:02d}",
                tuple(ForecastOrigin(day) for day in EVALUATION_DAYS[3 * n : 3 * n + 3]),
            )
            for n in range(12)
        ),
    )


def write_tiny_fixture(root: Path) -> Path:
    last = EVALUATION_DAYS[-1] + timedelta(days=8)
    return write_fixture(
        root,
        origin_days=[*TRAINING_DAYS, *EVALUATION_DAYS],
        end=datetime(last.year, last.month, last.day, tzinfo=UTC),
    )
