"""Purged residual calibration pools with starvation merges (E04A section 4.3, 10)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.evidence import (
    EvidenceClass,
    RetrospectivePartition,
    classify_origin,
)
from grid_reliability.energy.forecasting.probabilistic.purging import (
    chronologically_before,
    purged_calibration_origins,
)
from grid_reliability.energy.forecasting.probabilistic.residuals import (
    ForecastProvenance,
    OriginForecastError,
    receiving_calibration_cutoff,
)
from grid_reliability.energy.forecasting.probabilistic.strata import (
    MergedStratumKey,
    ResidualStratumKey,
    starvation_merge_sequence,
    stratum_key_for_target,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

MIN_CALIBRATION_SAMPLES = 30


class CalibrationPoolStatus(StrEnum):
    """Outcome of building a stratum pool at one scoring origin."""

    OK = "OK"
    MERGED = "MERGED"
    INSUFFICIENT_CALIBRATION_DATA = "INSUFFICIENT_CALIBRATION_DATA"
    CALIBRATION_STARVED = "CALIBRATION_STARVED"


@dataclass(frozen=True)
class CalibrationPoolResult:
    residuals: tuple[float, ...]
    status: CalibrationPoolStatus
    merge_level: int
    finest_stratum: ResidualStratumKey
    effective_key: MergedStratumKey
    candidate_origins: int
    purged_origins: int
    raw_count: int
    effective_pool_size: int
    fallback_level: int
    residual_provenance: tuple[ForecastProvenance, ...]

    def __post_init__(self) -> None:
        if self.effective_pool_size != len(self.residuals):
            raise ValueError("effective_pool_size must match residuals length.")
        if self.fallback_level != self.merge_level:
            raise ValueError("fallback_level must match merge_level.")


def matches_merged_stratum(error: OriginForecastError, key: MergedStratumKey) -> bool:
    target = error.target
    finest = stratum_key_for_target(
        series=target.series,
        region_id=target.region_id,
        origin=target.origin,
        target_start=target.target_start,
        horizon=target.horizon,
    )
    if finest.series is not key.series:
        return False
    if key.region_id is not None and finest.region_id != key.region_id:
        return False
    if key.lead_day is not None and finest.lead_day != key.lead_day:
        return False
    return not (key.month is not None and finest.month != key.month)


def eligible_calibration_errors(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    *,
    enforce_conservative_week_gap: bool = False,
    contributor_partition: RetrospectivePartition | None = None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> tuple[OriginForecastError, ...]:
    """Out-of-sample errors eligible for a purged pool at ``scoring_origin``."""

    contributor_origins = {error.contributor_origin for error in errors}
    purged = purged_calibration_origins(
        contributor_origins,
        scoring_origin,
        horizon,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
    )
    return tuple(
        _eligible_errors(
            errors,
            scoring_origin,
            frozenset(purged),
            contributor_partition=contributor_partition,
            exclude_contributor_partitions=exclude_contributor_partitions,
        )
    )


def _eligible_errors(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    purged_set: frozenset[ForecastOrigin],
    *,
    contributor_partition: RetrospectivePartition | None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> list[OriginForecastError]:
    receiver_cutoff = receiving_calibration_cutoff(scoring_origin)
    kept: list[OriginForecastError] = []
    for error in errors:
        if error.contributor_origin not in purged_set:
            continue
        if not chronologically_before(error.contributor_origin, scoring_origin):
            continue
        if error.target.publication_cutoff != receiver_cutoff:
            continue
        if contributor_partition is not None and not _origin_in_partition(
            error.contributor_origin, contributor_partition
        ):
            continue
        if exclude_contributor_partitions and any(
            _origin_in_partition(error.contributor_origin, excluded)
            for excluded in exclude_contributor_partitions
        ):
            continue
        if error.provenance is not ForecastProvenance.ORIGIN_OUT_OF_SAMPLE:
            continue
        kept.append(error)
    return kept


def _origin_in_partition(origin: ForecastOrigin, partition: RetrospectivePartition) -> bool:
    label = classify_origin(origin)
    if partition is RetrospectivePartition.CALIBRATION:
        return label is EvidenceClass.RETROSPECTIVE_CALIBRATION
    if partition is RetrospectivePartition.SELECTION:
        return label is EvidenceClass.RETROSPECTIVE_SELECTION
    return label is not EvidenceClass.CONTROLLED_EVALUATION


def partition_eligible_origins(
    origins: Iterable[ForecastOrigin],
    partition: RetrospectivePartition | None,
) -> tuple[ForecastOrigin, ...]:
    """Restrict contributor origins to a retrospective partition when requested."""

    kept = []
    for origin in origins:
        if partition is None or _origin_in_partition(origin, partition):
            kept.append(origin)
    return tuple(kept)


def purged_residual_pool(
    errors: Sequence[OriginForecastError],
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    finest: ResidualStratumKey,
    *,
    enforce_conservative_week_gap: bool = False,
    contributor_partition: RetrospectivePartition | None = None,
    exclude_contributor_partitions: frozenset[RetrospectivePartition] = frozenset(),
) -> CalibrationPoolResult:
    """Collect signed residuals for one scoring origin and stratum with purging and merges."""

    contributor_origins = {error.contributor_origin for error in errors}
    purged = purged_calibration_origins(
        contributor_origins,
        scoring_origin,
        horizon,
        enforce_conservative_week_gap=enforce_conservative_week_gap,
    )
    purged_set = frozenset(purged)
    eligible = _eligible_errors(
        errors,
        scoring_origin,
        purged_set,
        contributor_partition=contributor_partition,
        exclude_contributor_partitions=exclude_contributor_partitions,
    )
    raw_count = sum(
        1 for error in eligible if matches_merged_stratum(error, MergedStratumKey.finest(finest))
    )
    merge_sequence = starvation_merge_sequence(finest)
    provenance_set: set[ForecastProvenance] = set()

    for index, key in enumerate(merge_sequence):
        pool_rows = [error for error in eligible if matches_merged_stratum(error, key)]
        provenance_set = {row.provenance for row in pool_rows}
        pool = [error.residual_mw for error in pool_rows]
        if len(pool) >= MIN_CALIBRATION_SAMPLES:
            status = CalibrationPoolStatus.OK if index == 0 else CalibrationPoolStatus.MERGED
            return _pool_result(
                tuple(pool),
                status,
                key.merge_level(),
                finest,
                key,
                len(contributor_origins),
                len(contributor_origins) - len(purged),
                raw_count,
                tuple(sorted(provenance_set, key=lambda item: item.value)),
            )

    final_key = merge_sequence[-1]
    pool_rows = [error for error in eligible if matches_merged_stratum(error, final_key)]
    pool = [error.residual_mw for error in pool_rows]
    provenance = tuple(sorted({row.provenance for row in pool_rows}, key=lambda item: item.value))
    status = (
        CalibrationPoolStatus.INSUFFICIENT_CALIBRATION_DATA
        if not pool
        else CalibrationPoolStatus.CALIBRATION_STARVED
    )
    return _pool_result(
        tuple(pool),
        status,
        final_key.merge_level(),
        finest,
        final_key,
        len(contributor_origins),
        len(contributor_origins) - len(purged),
        raw_count,
        provenance,
    )


def _pool_result(
    residuals: tuple[float, ...],
    status: CalibrationPoolStatus,
    merge_level: int,
    finest: ResidualStratumKey,
    effective_key: MergedStratumKey,
    candidate_origins: int,
    purged_origins: int,
    raw_count: int,
    provenance: tuple[ForecastProvenance, ...],
) -> CalibrationPoolResult:
    return CalibrationPoolResult(
        residuals,
        status,
        merge_level,
        finest,
        effective_key,
        candidate_origins,
        purged_origins,
        raw_count,
        len(residuals),
        merge_level,
        provenance,
    )


def pool_allows_calibrated_intervals(result: CalibrationPoolResult) -> bool:
    """True only when the owner-approved minimum sample size is met after merges."""

    return (
        result.status in {CalibrationPoolStatus.OK, CalibrationPoolStatus.MERGED}
        and result.effective_pool_size >= MIN_CALIBRATION_SAMPLES
    )
