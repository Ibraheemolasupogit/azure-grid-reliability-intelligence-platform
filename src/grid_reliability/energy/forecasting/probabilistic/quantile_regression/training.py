"""Leakage-safe quantile-regression training rows (E04A §4.3)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from grid_reliability.energy.forecasting.probabilistic.purging import purged_calibration_origins
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon
from grid_reliability.energy.timebase import require_aware


class QRTrainingLeakageError(ValueError):
    """Training row violates publication or horizon-purge rules."""


@dataclass(frozen=True)
class QRTrainingRow:
    """One labelled example with origin metadata for purge checks."""

    contributor_origin: ForecastOrigin
    features: tuple[float, ...]
    target_mw: float
    label_available_at: datetime


def filter_leakage_safe_training_rows(
    rows: Sequence[QRTrainingRow],
    *,
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    feature_publication_cutoff: datetime,
    enforce_conservative_week_gap: bool = False,
) -> tuple[QRTrainingRow, ...]:
    """Keep rows whose origins are purged relative to ``scoring_origin`` and published on time."""

    allowed = frozenset(
        purged_calibration_origins(
            (row.contributor_origin for row in rows),
            scoring_origin,
            horizon,
            enforce_conservative_week_gap=enforce_conservative_week_gap,
        )
    )
    kept: list[QRTrainingRow] = []
    for row in rows:
        if row.contributor_origin not in allowed:
            continue
        if require_aware(row.label_available_at) > require_aware(feature_publication_cutoff):
            continue
        kept.append(row)
    return tuple(kept)


def assert_training_rows_leakage_safe(
    rows: Iterable[QRTrainingRow],
    *,
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    feature_publication_cutoff: datetime,
    enforce_conservative_week_gap: bool = False,
) -> None:
    """Fail closed when any row would leak information into ``scoring_origin``."""

    seen: list[QRTrainingRow] = list(rows)
    filtered = filter_leakage_safe_training_rows(
        seen,
        scoring_origin=scoring_origin,
        horizon=horizon,
        feature_publication_cutoff=feature_publication_cutoff,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
    )
    if len(filtered) != len(seen):
        raise QRTrainingLeakageError(
            "Training rows include a contributor excluded by horizon purging or cutoff."
        )
