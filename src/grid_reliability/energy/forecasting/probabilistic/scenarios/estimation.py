"""Leakage-safe Spearman residual dependence estimation (E04A §8.1)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.calibration import (
    eligible_calibration_errors,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    COMPONENT_SERIES,
    ForecastSeries,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    EvidenceClass,
    RetrospectivePartition,
    classify_origin,
)
from grid_reliability.energy.forecasting.probabilistic.residuals import OriginForecastError
from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    MIN_COPULA_SAMPLE_SIZE,
    WEEK_AHEAD_LEAD_DAYS,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.copula import (
    CopulaCorrelationMatrix,
    validate_and_repair_correlation,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.ranks import (
    spearman_correlation_matrix,
)
from grid_reliability.energy.forecasting.probabilistic.strata import lead_day
from grid_reliability.energy.forecasting.probabilistic.temporal import FORECASTING_REGION_IDS
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

_COPULA_SERIES_ORDER: tuple[ForecastSeries, ...] = (
    ForecastSeries.DEMAND,
    ForecastSeries.SOLAR,
    ForecastSeries.WIND,
)
_IDENTITY_CORRELATION: tuple[tuple[float, ...], ...] = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)


class DependenceEstimationStatus(StrEnum):
    OK = "OK"
    INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
    INDEPENDENCE_FALLBACK = "INDEPENDENCE_FALLBACK"


@dataclass(frozen=True)
class CopulaStratumEstimate:
    region_id: str
    lead_day: int
    matrix: CopulaCorrelationMatrix
    status: DependenceEstimationStatus
    aligned_observations: int


@dataclass(frozen=True)
class RegionalCopulaModel:
    """Frozen per-lead-day copulas for one region (independent across regions)."""

    region_id: str
    by_lead_day: Mapping[int, CopulaStratumEstimate]


@dataclass(frozen=True)
class CopulaDependenceModel:
    """Regional, per-lead-day Gaussian copula parameters."""

    horizon: Horizon
    scoring_origin: ForecastOrigin
    regions: Mapping[str, RegionalCopulaModel]

    def matrix_for(self, region_id: str, lead: int) -> CopulaCorrelationMatrix:
        regional = self.regions[region_id]
        return regional.by_lead_day[lead].matrix


@dataclass(frozen=True)
class _TripletKey:
    contributor_day: date
    target_start: datetime
    region_id: str
    horizon: Horizon
    lead: int


def estimate_copula_dependence(
    errors: Sequence[OriginForecastError],
    *,
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
    restrict_partition: RetrospectivePartition | None = RetrospectivePartition.CALIBRATION,
) -> CopulaDependenceModel:
    """Estimate Spearman residual dependence with purging at ``scoring_origin``."""

    eligible = eligible_calibration_errors(errors, scoring_origin, horizon)
    if restrict_partition is not None:
        eligible = tuple(
            error for error in eligible if _contributor_partition(error) is restrict_partition
        )
    grouped: dict[tuple[str, int], list[tuple[float, float, float]]] = defaultdict(list)
    buckets: dict[_TripletKey, dict[ForecastSeries, float]] = {}
    for error in eligible:
        if error.target.series not in COMPONENT_SERIES:
            continue
        if error.target.region_id not in FORECASTING_REGION_IDS:
            continue
        lead = lead_day(error.target.origin, error.target.target_start, horizon)
        if horizon is Horizon.WEEK_AHEAD and not 1 <= lead <= WEEK_AHEAD_LEAD_DAYS:
            continue
        if horizon is Horizon.DAY_AHEAD and lead != 1:
            continue
        key = _TripletKey(
            error.contributor_origin.day,
            error.target.target_start,
            error.target.region_id,
            horizon,
            lead,
        )
        buckets.setdefault(key, {})[error.target.series] = error.residual_mw
    for key, series_map in buckets.items():
        if set(series_map) != COMPONENT_SERIES:
            continue
        demand, solar, wind = (series_map[series] for series in _COPULA_SERIES_ORDER)
        grouped[(key.region_id, key.lead)].append((demand, solar, wind))
    regions: dict[str, RegionalCopulaModel] = {}
    for region_id in sorted(FORECASTING_REGION_IDS):
        lead_map: dict[int, CopulaStratumEstimate] = {}
        lead_values = (
            (1,) if horizon is Horizon.DAY_AHEAD else tuple(range(1, WEEK_AHEAD_LEAD_DAYS + 1))
        )
        for lead in lead_values:
            samples = grouped.get((region_id, lead), [])
            lead_map[lead] = _estimate_stratum(region_id, lead, samples)
        regions[region_id] = RegionalCopulaModel(region_id, lead_map)
    return CopulaDependenceModel(horizon, scoring_origin, regions)


def _contributor_partition(error: OriginForecastError) -> RetrospectivePartition | None:
    evidence = classify_origin(error.contributor_origin)
    if evidence is EvidenceClass.RETROSPECTIVE_CALIBRATION:
        return RetrospectivePartition.CALIBRATION
    if evidence is EvidenceClass.RETROSPECTIVE_SELECTION:
        return RetrospectivePartition.SELECTION
    if evidence is EvidenceClass.RETROSPECTIVE:
        return RetrospectivePartition.TRAINING
    return None


def _estimate_stratum(
    region_id: str,
    lead: int,
    samples: Sequence[Sequence[float]],
) -> CopulaStratumEstimate:
    count = len(samples)
    if count < MIN_COPULA_SAMPLE_SIZE:
        matrix = validate_and_repair_correlation(_IDENTITY_CORRELATION, sample_size=count)
        status = DependenceEstimationStatus.INSUFFICIENT_SAMPLE
        if count == 0:
            status = DependenceEstimationStatus.INDEPENDENCE_FALLBACK
        return CopulaStratumEstimate(region_id, lead, matrix, status, count)
    spearman = spearman_correlation_matrix(samples)
    matrix = validate_and_repair_correlation(spearman, sample_size=count)
    return CopulaStratumEstimate(region_id, lead, matrix, DependenceEstimationStatus.OK, count)
