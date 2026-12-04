"""Physical post-processing for probabilistic marginal outputs (E04A §6)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    ForecastSeries,
    PredictionInterval,
    PredictionIntervalSet,
)
from grid_reliability.energy.forecasting.probabilistic.schema import validate_interval_set

ZERO_MW = 1e-9
PREPROCESS_COVERAGE_SHIFT_PP = 2.0


class PostProcessFlag(StrEnum):
    NIGHT_SOLAR_ZEROED = "NIGHT_SOLAR_ZEROED"
    CAPACITY_CLIPPED = "CAPACITY_CLIPPED"
    DEMAND_NONNEGATIVE = "DEMAND_NONNEGATIVE"


@dataclass(frozen=True)
class PostProcessReport:
    flags: tuple[PostProcessFlag, ...]
    night_solar_points: int
    capacity_violations_before: int
    capacity_violations_after: int
    demand_negative_before: int


def _clip_interval(
    interval: PredictionInterval,
    *,
    lower_floor: float | None,
    upper_cap: float | None,
) -> PredictionInterval:
    lower = interval.lower_mw
    upper = interval.upper_mw
    if lower_floor is not None:
        lower = max(lower, lower_floor)
    if upper_cap is not None:
        upper = min(upper, upper_cap)
    if lower > upper:
        midpoint = (interval.lower_mw + interval.upper_mw) / 2.0
        lower = upper = midpoint
    return PredictionInterval(interval.nominal_level, lower, upper)


def post_process_interval_set(
    interval_set: PredictionIntervalSet,
    *,
    location_mw: float,
    series: ForecastSeries,
    sin_solar_elevation_mid: float | None = None,
    installed_capacity_mw: float | None = None,
) -> tuple[PredictionIntervalSet, PostProcessReport]:
    """Apply night solar zero, renewable caps and nonnegative demand bounds."""

    flags: list[PostProcessFlag] = []
    night_points = 0
    cap_before = cap_after = demand_neg = 0
    lower_floor: float | None = None
    upper_cap: float | None = None

    if (
        series is ForecastSeries.SOLAR
        and sin_solar_elevation_mid is not None
        and sin_solar_elevation_mid <= 0.0
    ):
        night_points = 1
        flags.append(PostProcessFlag.NIGHT_SOLAR_ZEROED)
        zeroed = [
            PredictionInterval(item.nominal_level, 0.0, 0.0) for item in interval_set.intervals
        ]
        result = PredictionIntervalSet(
            interval_set.target,
            tuple(zeroed),
            interval_set.point_forecast_mw,
            0.0,
        )
        validate_interval_set(result)
        return result, PostProcessReport(tuple(flags), night_points, 0, 0, 0)

    if series in (ForecastSeries.SOLAR, ForecastSeries.WIND) and installed_capacity_mw is not None:
        cap_hi = installed_capacity_mw + ZERO_MW
        for item in interval_set.intervals:
            over_cap = item.lower_mw < -ZERO_MW or item.upper_mw > cap_hi
            cap_before += int(over_cap)
        lower_floor = 0.0
        upper_cap = installed_capacity_mw
        flags.append(PostProcessFlag.CAPACITY_CLIPPED)

    if series is ForecastSeries.DEMAND:
        for item in interval_set.intervals:
            if item.lower_mw < -ZERO_MW:
                demand_neg += 1
        lower_floor = 0.0
        flags.append(PostProcessFlag.DEMAND_NONNEGATIVE)

    processed = [
        _clip_interval(item, lower_floor=lower_floor, upper_cap=upper_cap)
        for item in interval_set.intervals
    ]
    if series in (ForecastSeries.SOLAR, ForecastSeries.WIND) and installed_capacity_mw is not None:
        cap_hi = installed_capacity_mw + ZERO_MW
        for item in processed:
            cap_after += int(item.lower_mw < -ZERO_MW or item.upper_mw > cap_hi)

    result = PredictionIntervalSet(
        interval_set.target,
        tuple(processed),
        interval_set.point_forecast_mw,
        interval_set.predictive_median_mw,
    )
    validate_interval_set(result)
    return result, PostProcessReport(tuple(flags), night_points, cap_before, cap_after, demand_neg)


def empirical_coverage(actual_mw: float, lower_mw: float, upper_mw: float) -> float:
    """1.0 when covered, 0.0 otherwise."""

    if not all(math.isfinite(value) for value in (actual_mw, lower_mw, upper_mw)):
        raise ValueError("Coverage inputs must be finite.")
    return 1.0 if lower_mw <= actual_mw <= upper_mw else 0.0


@dataclass(frozen=True)
class CoverageShiftDiagnostic:
    nominal_level: float
    coverage_before: float
    coverage_after: float
    shift_pp: float
    flagged: bool
    reason: str | None

    @classmethod
    def from_samples(
        cls,
        *,
        nominal_level: float,
        actuals: Sequence[float],
        lowers_before: Sequence[float],
        uppers_before: Sequence[float],
        lowers_after: Sequence[float],
        uppers_after: Sequence[float],
    ) -> CoverageShiftDiagnostic:
        if not actuals:
            return cls(
                nominal_level, float("nan"), float("nan"), float("nan"), False, "EMPTY_SAMPLE"
            )
        before = sum(
            empirical_coverage(a, lower, upper)
            for a, lower, upper in zip(actuals, lowers_before, uppers_before, strict=True)
        ) / len(actuals)
        after = sum(
            empirical_coverage(a, lower, upper)
            for a, lower, upper in zip(actuals, lowers_after, uppers_after, strict=True)
        ) / len(actuals)
        shift_pp = abs(after - before) * 100.0
        flagged = shift_pp > PREPROCESS_COVERAGE_SHIFT_PP
        reason = "PREPROCESS_COVERAGE_SHIFT" if flagged else None
        return cls(nominal_level, before, after, shift_pp, flagged, reason)


def preprocess_coverage_diagnostics(
    *,
    actuals: Sequence[float],
    sets_before: Sequence[PredictionIntervalSet],
    sets_after: Sequence[PredictionIntervalSet],
) -> tuple[CoverageShiftDiagnostic, ...]:
    """Compare empirical coverage before and after post-processing (§6.4)."""

    if len(actuals) != len(sets_before) or len(actuals) != len(sets_after):
        raise ValueError("Diagnostic sequences must align.")
    diagnostics: list[CoverageShiftDiagnostic] = []
    for level in APPROVED_CENTRAL_INTERVAL_LEVELS:
        lowers_before = []
        uppers_before = []
        lowers_after = []
        uppers_after = []
        for before_set, after_set in zip(sets_before, sets_after, strict=True):
            by_before = {item.nominal_level: item for item in before_set.intervals}
            by_after = {item.nominal_level: item for item in after_set.intervals}
            low_b, up_b = by_before[level].lower_mw, by_before[level].upper_mw
            low_a, up_a = by_after[level].lower_mw, by_after[level].upper_mw
            lowers_before.append(low_b)
            uppers_before.append(up_b)
            lowers_after.append(low_a)
            uppers_after.append(up_a)
        diagnostics.append(
            CoverageShiftDiagnostic.from_samples(
                nominal_level=level,
                actuals=actuals,
                lowers_before=lowers_before,
                uppers_before=uppers_before,
                lowers_after=lowers_after,
                uppers_after=uppers_after,
            )
        )
    return tuple(diagnostics)
