"""Interval-baseline location models with matching residual pools (E04A §7.4)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from grid_reliability.energy.forecasting.baselines import BASELINES, baseline_forecast
from grid_reliability.energy.forecasting.pointintime import PointInTimeView
from grid_reliability.energy.forecasting.splits import DEVELOPMENT_START
from grid_reliability.energy.timebase import INTERVAL, require_aware

_LONDON = ZoneInfo("Europe/London")
MINIMUM_CLIMATOLOGY_POINTS = 3


class IntervalBaselineKind(StrEnum):
    """Approved interval baselines for gate G3-G4 comparison."""

    PERSISTENCE = "persistence"
    DAILY_SEASONAL_NAIVE = "daily_seasonal_naive"
    WEEKLY_SEASONAL_NAIVE = "weekly_seasonal_naive"
    CLIMATOLOGY = "climatology"


INTERVAL_BASELINE_KINDS: tuple[IntervalBaselineKind, ...] = tuple(IntervalBaselineKind)


def interval_baseline_point(
    kind: IntervalBaselineKind,
    view: PointInTimeView,
    target: datetime,
) -> float:
    """Origin-valid location forecast for an interval baseline at one target."""

    instant = require_aware(target)
    view.origin.lead_step(instant)
    if kind is IntervalBaselineKind.PERSISTENCE:
        return baseline_forecast("persistence", view, [instant])[0]
    if kind is IntervalBaselineKind.DAILY_SEASONAL_NAIVE:
        return baseline_forecast("daily_seasonal_naive", view, [instant])[0]
    if kind is IntervalBaselineKind.WEEKLY_SEASONAL_NAIVE:
        return baseline_forecast("weekly_seasonal_naive", view, [instant])[0]
    if kind is IntervalBaselineKind.CLIMATOLOGY:
        return climatology_forecast(view, instant)
    raise ValueError(f"Unknown baseline kind: {kind}.")


def climatology_forecast(view: PointInTimeView, target: datetime) -> float:
    """Mean actual at the same local month and half-hour slot, published by the origin."""

    local_target = target.astimezone(_LONDON)
    slot = local_target.hour * 2 + local_target.minute // 30
    month = local_target.month
    matched: list[float] = []
    cursor = DEVELOPMENT_START
    while cursor < target:
        observation = view.actual(cursor)
        if observation is not None:
            local = cursor.astimezone(_LONDON)
            if local.month == month and local.hour * 2 + local.minute // 30 == slot:
                matched.append(observation.value_mw)
        cursor += INTERVAL
    if len(matched) < MINIMUM_CLIMATOLOGY_POINTS:
        raise ValueError(
            f"Climatology requires at least {MINIMUM_CLIMATOLOGY_POINTS} historical points; "
            f"found {len(matched)} for {target}."
        )
    return sum(matched) / len(matched)


def map_e03_baseline_name(name: str) -> IntervalBaselineKind:
    """Translate E03 point baselines to interval baselines (climatology added for E04)."""

    if name == IntervalBaselineKind.CLIMATOLOGY.value:
        return IntervalBaselineKind.CLIMATOLOGY
    if name not in BASELINES:
        raise ValueError(f"Unknown E03 baseline {name}.")
    return IntervalBaselineKind(name)
