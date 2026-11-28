"""Reliability KPI formulas and helper calculations."""

from __future__ import annotations

from datetime import datetime
from statistics import median

from grid_reliability.reliability.config import ReliabilityConfig
from grid_reliability.reliability.models import ClassifiedOutage


def starts_in_period(start: datetime, period_start: datetime, period_end: datetime) -> bool:
    """Incidence: each interruption belongs to the one period containing its start."""

    return period_start <= start < period_end


def in_period(
    start: datetime, restoration: datetime, period_start: datetime, period_end: datetime
) -> bool:
    """Whether an interruption starts in a period or carries downtime into it.

    Periods and interruptions are half-open, so one restored exactly at the period start,
    or starting exactly at the period end, is not part of the period.
    """

    return starts_in_period(start, period_start, period_end) or start < period_start < restoration


def overlap_minutes(
    start: datetime, restoration: datetime, period_start: datetime, period_end: datetime
) -> float:
    """Elapsed minutes of an interruption that fall inside a period (UTC instants)."""

    overlap = min(restoration, period_end) - max(start, period_start)
    return max(0.0, overlap.total_seconds() / 60)


def reliability_kpis(
    outages: list[ClassifiedOutage],
    population: int,
    period_start: datetime,
    period_end: datetime,
    config: ReliabilityConfig,
) -> dict[str, float | int | None]:
    """KPIs for one half-open period.

    * Incidence (interruption counts, SAIFI, event counts and event statistics) comes
      only from interruptions that **start** in the period.
    * Downtime (durations, customer-minutes, SAIDI, ASAI) is the **overlap** of every
      interruption with the period, including those carried in from earlier.
    * Whether an interruption is sustained depends on its full duration, so a boundary
      cannot turn it into a momentary one.

    This is a documented local convention, not a regulatory method.
    """

    relevant = [
        outage
        for outage in outages
        if in_period(outage.outage_start, outage.restoration_time, period_start, period_end)
    ]
    new = [o for o in relevant if starts_in_period(o.outage_start, period_start, period_end)]
    carried_in = [o for o in relevant if o.outage_start < period_start]
    threshold = config.sustained_interruption_threshold_minutes
    sustained = [o for o in relevant if o.duration_minutes >= threshold]
    new_sustained = [o for o in new if o.duration_minutes >= threshold]

    def minutes_in_period(outage: ClassifiedOutage) -> float:
        return overlap_minutes(
            outage.outage_start, outage.restoration_time, period_start, period_end
        )

    customer_interruptions = sum(o.customers_interrupted for o in new_sustained)
    customer_minutes = sum(o.customers_interrupted * minutes_in_period(o) for o in sustained)
    carried_in_minutes = sum(
        o.customers_interrupted * minutes_in_period(o)
        for o in sustained
        if o.outage_start < period_start
    )
    # Restoration statistics describe whole events, counted once, where they start.
    durations = [float(o.duration_minutes) for o in new_sustained]
    mean_duration = sum(durations) / len(durations) if durations else None
    merged_minutes, overlap_count = merged_outage_minutes(sustained, period_start, period_end)
    period_minutes = (period_end - period_start).total_seconds() / 60
    saifi = customer_interruptions / population if population > 0 else None
    saidi = customer_minutes / population if population > 0 else None
    caidi = customer_minutes / customer_interruptions if customer_interruptions else None
    asai = service_availability(saidi, period_minutes)
    within_target = [
        o for o in new_sustained if o.duration_minutes <= config.restoration_target_minutes
    ]
    return {
        "outage_count": len(new),
        "planned_outage_count": sum(1 for o in new if o.outage_type == "planned"),
        "unplanned_outage_count": sum(1 for o in new if o.outage_type == "unplanned"),
        "severe_weather_outage_count": sum(1 for o in new if o.severe_weather_related),
        "equipment_failure_outage_count": sum(1 for o in new if o.equipment_related),
        "carried_in_outage_count": len(carried_in),
        "carried_out_outage_count": sum(1 for o in relevant if o.restoration_time > period_end),
        "carried_in_customer_minutes": float(carried_in_minutes),
        "customer_interruptions": customer_interruptions,
        "customer_interruption_minutes": float(customer_minutes),
        "total_outage_duration_minutes": float(sum(minutes_in_period(o) for o in sustained)),
        "mean_outage_duration_minutes": mean_duration,
        "median_outage_duration_minutes": float(median(durations)) if durations else None,
        "maximum_outage_duration_minutes": max(durations) if durations else None,
        "estimated_load_lost_mw_total": sum(o.estimated_load_lost_mw for o in new),
        "restoration_within_target_rate": len(within_target) / len(new_sustained)
        if new_sustained
        else None,
        "merged_outage_minutes": merged_minutes,
        "overlap_count": overlap_count,
        "saifi": saifi,
        "saidi_minutes": saidi,
        "caidi_minutes": caidi,
        "asai": asai,
        "asui": 1 - asai if asai is not None else None,
        "ctaidi_minutes": None,
        "caifi": None,
    }


def service_availability(saidi_minutes: float | None, period_minutes: float) -> float | None:
    """``ASAI = 1 - SAIDI / period``, the one definition used for every entity and system.

    SAIDI counts only downtime inside the period, so it can exceed the period only if
    more customers are off supply than exist. ASAI is then undefined, not clamped.
    """

    if saidi_minutes is None or period_minutes <= 0:
        return None
    unavailability = saidi_minutes / period_minutes
    if unavailability > 1 + 1e-9:  # tolerance for floating-point accumulation only
        return None
    return max(0.0, 1 - unavailability)


def merged_outage_minutes(
    outages: list[ClassifiedOutage],
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> tuple[float, int]:
    """Length of the union of outage windows, optionally clipped to a period."""

    windows = sorted(
        (
            max(o.outage_start, period_start) if period_start else o.outage_start,
            min(o.restoration_time, period_end) if period_end else o.restoration_time,
        )
        for o in outages
    )
    if not windows:
        return 0.0, 0
    merged: list[tuple[datetime, datetime]] = []
    overlaps = 0
    for start, end in windows:
        if not merged or start >= merged[-1][1]:
            merged.append((start, end))
            continue
        overlaps += 1
        if end > merged[-1][1]:
            merged[-1] = (merged[-1][0], end)
    minutes = sum((end - start).total_seconds() / 60 for start, end in merged)
    return minutes, overlaps
