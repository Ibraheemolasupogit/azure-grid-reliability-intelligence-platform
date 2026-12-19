"""Retrospective partitions and evidence labelling for probabilistic work (E04A §4.1)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from datetime import date, timedelta
from enum import StrEnum

from grid_reliability.energy.forecasting.splits import (
    FIRST_TRAINING_ORIGIN,
    LAST_DEVELOPMENT_ORIGIN,
    ForecastOrigin,
    development_folds,
)

CALIBRATION_ORIGIN_START = date(2024, 6, 1)
CALIBRATION_ORIGIN_END = date(2024, 10, 31)
SELECTION_ORIGIN_START = date(2024, 1, 1)
SELECTION_ORIGIN_END = date(2024, 5, 31)


class EvidenceClass(StrEnum):
    """Whether a score may support an E04 exit claim."""

    RETROSPECTIVE = "RETROSPECTIVE"
    RETROSPECTIVE_CALIBRATION = "RETROSPECTIVE_CALIBRATION"
    RETROSPECTIVE_SELECTION = "RETROSPECTIVE_SELECTION"
    CONTROLLED_EVALUATION = "CONTROLLED_EVALUATION"


class RetrospectivePartition(StrEnum):
    """Named origin sets on the E03 benchmark seed."""

    TRAINING = "T"
    CALIBRATION = "C"
    SELECTION = "D"
    REPLICATION = "R"


def classify_origin(origin: ForecastOrigin) -> EvidenceClass:
    """Label an origin day for reporting. Never returns controlled evaluation."""

    day = origin.day
    if SELECTION_ORIGIN_START <= day <= SELECTION_ORIGIN_END:
        return EvidenceClass.RETROSPECTIVE_SELECTION
    if CALIBRATION_ORIGIN_START <= day <= CALIBRATION_ORIGIN_END:
        return EvidenceClass.RETROSPECTIVE_CALIBRATION
    return EvidenceClass.RETROSPECTIVE


def _inclusive_days(first: date, last: date) -> Iterator[date]:
    for offset in range((last - first).days + 1):
        yield first + timedelta(days=offset)


def partition_origins(partition: RetrospectivePartition) -> tuple[ForecastOrigin, ...]:
    """Fixed calendar windows from E04A §4.1 (E03 seed, development origins only)."""

    if partition is RetrospectivePartition.TRAINING:
        days = _inclusive_days(FIRST_TRAINING_ORIGIN, LAST_DEVELOPMENT_ORIGIN)
        return tuple(ForecastOrigin(day) for day in days)
    if partition is RetrospectivePartition.CALIBRATION:
        return tuple(
            ForecastOrigin(day)
            for day in _inclusive_days(CALIBRATION_ORIGIN_START, CALIBRATION_ORIGIN_END)
        )
    if partition is RetrospectivePartition.SELECTION:
        return tuple(
            ForecastOrigin(day)
            for day in _inclusive_days(SELECTION_ORIGIN_START, SELECTION_ORIGIN_END)
        )
    if partition is RetrospectivePartition.REPLICATION:
        folds = development_folds()
        return tuple(origin for fold in folds for origin in fold.validation)
    raise ValueError(f"Unknown partition: {partition}.")


def retrospective_partitions() -> dict[RetrospectivePartition, tuple[ForecastOrigin, ...]]:
    return {member: partition_origins(member) for member in RetrospectivePartition}


def assert_retrospective_evidence(
    evidence: EvidenceClass,
    *,
    context: str,
) -> EvidenceClass:
    """Fail closed when code paths that must not claim E04 exit see controlled evaluation."""

    if evidence is EvidenceClass.CONTROLLED_EVALUATION:
        raise ValueError(f"{context} cannot use controlled-evaluation evidence in E04B.")
    return evidence


def tag_origins(origins: Sequence[ForecastOrigin]) -> dict[date, EvidenceClass]:
    return {origin.day: classify_origin(origin) for origin in origins}


def assert_e04b_origins(origins: Iterable[ForecastOrigin]) -> None:
    """E04B retrospective runs must not include controlled-evaluation-labelled origins."""

    for origin in origins:
        assert_retrospective_evidence(classify_origin(origin), context=f"origin {origin.day}")


def calibration_contributor_exclusions(
    scoring_origin: ForecastOrigin,
) -> frozenset[RetrospectivePartition]:
    """Partitions blocked from calibrating method comparison on partition **D** (E04A §4.1)."""

    if classify_origin(scoring_origin) is EvidenceClass.RETROSPECTIVE_SELECTION:
        return frozenset({RetrospectivePartition.CALIBRATION})
    return frozenset()
