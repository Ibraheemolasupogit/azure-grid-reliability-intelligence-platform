"""Leakage-safe historical forecast errors for residual pools (E04A section 4.2-4.3)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from grid_reliability.energy.forecasting.pointintime import ActualSeries
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    ForecastSeries,
    ProbabilisticTarget,
)
from grid_reliability.energy.forecasting.probabilistic.purging import chronologically_before
from grid_reliability.energy.forecasting.probabilistic.temporal import (
    require_label_at_cutoff,
    require_probabilistic_target,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon
from grid_reliability.energy.timebase import INTERVAL, require_aware


class ForecastProvenance(StrEnum):
    """How a point forecast was produced."""

    ORIGIN_OUT_OF_SAMPLE = "ORIGIN_OUT_OF_SAMPLE"
    IN_SAMPLE_FITTED = "IN_SAMPLE_FITTED"


class ResidualExtractionError(ValueError):
    """Raised when a residual cannot join a calibration pool."""


@dataclass(frozen=True)
class OriginForecastError:
    """One origin-valid error contributor (signed residual = actual - forecast)."""

    contributor_origin: ForecastOrigin
    target: ProbabilisticTarget
    actual_mw: float
    forecast_mw: float
    provenance: ForecastProvenance

    @property
    def residual_mw(self) -> float:
        return self.actual_mw - self.forecast_mw

    @property
    def identity(self) -> ResidualIdentity:
        target = self.target
        return ResidualIdentity(
            self.contributor_origin.day,
            target.horizon,
            target.region_id,
            target.series,
            target.target_start,
        )


@dataclass(frozen=True)
class ResidualIdentity:
    """Unique key for one contributor-origin forecast error."""

    contributor_day: date
    horizon: Horizon
    region_id: str
    series: ForecastSeries
    target_start: datetime


def receiving_calibration_cutoff(scoring_origin: ForecastOrigin) -> datetime:
    """Publication cutoff for labels pooled to calibrate the forecast at ``scoring_origin``."""

    return scoring_origin.issued_at


def require_origin_valid_error(
    row: OriginForecastError,
    *,
    scoring_origin: ForecastOrigin | None = None,
) -> OriginForecastError:
    """Reject in-sample fitted errors, wrong cutoffs and future contributors."""

    if row.provenance is not ForecastProvenance.ORIGIN_OUT_OF_SAMPLE:
        raise ResidualExtractionError(
            "In-sample fitted residuals cannot calibrate prediction intervals; "
            "use origin-valid out-of-sample forecasts only."
        )
    if row.contributor_origin != row.target.origin:
        raise ResidualExtractionError(
            f"Forecast origin {row.contributor_origin.day} does not match target origin "
            f"{row.target.origin.day}."
        )
    cutoff = require_aware(row.target.publication_cutoff)
    if cutoff <= row.contributor_origin.issued_at:
        raise ResidualExtractionError(
            "Calibration residuals require publication_cutoff strictly after the contributor "
            "origin issue time."
        )
    if scoring_origin is not None:
        if not chronologically_before(row.contributor_origin, scoring_origin):
            raise ResidualExtractionError(
                f"Contributor origin {row.contributor_origin.day} is not before scoring "
                f"origin {scoring_origin.day}."
            )
        if cutoff != receiving_calibration_cutoff(scoring_origin):
            raise ResidualExtractionError(
                "Residual label must be published by the receiving forecast calibration cutoff."
            )
    return row


def earliest_label_observation_cutoff(target_start: datetime) -> datetime:
    """Earliest cutoff that can observe the target under the benchmark publication lag."""

    return target_start + INTERVAL + timedelta(hours=24)


def extract_origin_forecast_error(
    *,
    contributor_origin: ForecastOrigin,
    horizon: Horizon,
    region_id: str,
    series: ForecastSeries,
    target_start: datetime,
    actual_series: ActualSeries,
    forecast_mw: float,
    provenance: ForecastProvenance,
    receiving_calibration_cutoff_at: datetime,
) -> OriginForecastError:
    """Build one residual using labels published by the receiver's calibration cutoff."""

    cutoff = require_aware(receiving_calibration_cutoff_at)
    minimum = earliest_label_observation_cutoff(target_start)
    if cutoff < minimum:
        raise ResidualExtractionError(
            f"Receiving calibration cutoff {cutoff} cannot observe label for {target_start}."
        )
    target = require_probabilistic_target(
        contributor_origin,
        horizon,
        region_id,
        series,
        target_start,
        cutoff,
    )
    actual_mw = require_label_at_cutoff(actual_series, target)
    row = OriginForecastError(contributor_origin, target, actual_mw, float(forecast_mw), provenance)
    return require_origin_valid_error(row)


def assert_unique_residual_identities(rows: Sequence[OriginForecastError]) -> None:
    """Reject duplicate contributor forecast errors in one batch."""

    seen: set[ResidualIdentity] = set()
    for row in rows:
        key = row.identity
        if key in seen:
            raise ResidualExtractionError(f"Duplicate residual identity: {key}.")
        seen.add(key)


def collect_origin_errors(
    rows: list[OriginForecastError],
    *,
    scoring_origin: ForecastOrigin | None = None,
) -> tuple[OriginForecastError, ...]:
    """Validate uniqueness and freeze a batch of residual contributors."""

    assert_unique_residual_identities(rows)
    return tuple(require_origin_valid_error(row, scoring_origin=scoring_origin) for row in rows)
