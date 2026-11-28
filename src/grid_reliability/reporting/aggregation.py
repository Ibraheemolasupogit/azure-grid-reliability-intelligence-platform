"""Single-grain reliability aggregation and cross-grain reconciliation.

Region, substation and feeder rows describe the same customers. Any total must come
from exactly one grain, one run and one period. This module is the executable reference
for the equivalent DAX measures, which cannot be executed locally. KPI formulas are
unchanged from the reliability component.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from grid_reliability.reporting.models import ReportingError

GRAINS = ("grid_region", "substation", "feeder")
WITHHELD = "WITHHELD"
VALID = "VALID"
ADDITIVE_COLUMNS = (
    "population_denominator",
    "outage_count",
    "planned_outage_count",
    "unplanned_outage_count",
    "customer_interruptions",
    "customer_interruption_minutes",
)

Row = Mapping[str, object]


@dataclass(frozen=True)
class ReliabilityTotals:
    grain: str
    entity_count: int
    population_denominator: float
    outage_count: float
    planned_outage_count: float
    unplanned_outage_count: float
    customer_interruptions: float
    customer_interruption_minutes: float
    saifi: float | None
    saidi_minutes: float | None
    caidi_minutes: float | None
    kpi_validity: str


def aggregate_reliability(rows: Sequence[Row], grain: str) -> ReliabilityTotals:
    """Total one grain for one run and one period; refuse anything else."""

    if grain not in GRAINS:
        raise ReportingError(f"Unknown reliability grain: {grain}")
    selected = [row for row in rows if row.get("entity_type") == grain]
    if not selected:
        raise ReportingError(f"No reliability rows at grain: {grain}")
    if len({_period(row) for row in selected}) != 1:
        raise ReportingError("Reliability totals cannot combine runs or periods.")
    entities = [str(row.get("entity_key", "")) for row in selected]
    if len(entities) != len(set(entities)):
        raise ReportingError(f"Duplicate entity at grain: {grain}")
    totals = {column: sum(_number(row, column) for row in selected) for column in ADDITIVE_COLUMNS}
    validity = WITHHELD if any(row.get("kpi_validity") == WITHHELD for row in selected) else VALID
    population = totals["population_denominator"]
    interruptions = totals["customer_interruptions"]
    minutes = totals["customer_interruption_minutes"]
    publish = validity == VALID
    return ReliabilityTotals(
        grain=grain,
        entity_count=len(selected),
        saifi=interruptions / population if publish and population else None,
        saidi_minutes=minutes / population if publish and population else None,
        caidi_minutes=minutes / interruptions if publish and interruptions else None,
        kpi_validity=validity,
        **totals,
    )


def reconciliation_failures(rows: Sequence[Row]) -> list[str]:
    """Every grain present must carry the same additive totals for a run and period."""

    periods: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows:
        periods[_period(row)].append(row)
    failures: list[str] = []
    for (_, period_start), members in sorted(periods.items()):
        present = [grain for grain in GRAINS if any(r.get("entity_type") == grain for r in members)]
        totals = [aggregate_reliability(members, grain) for grain in present]
        for column in ADDITIVE_COLUMNS:
            values = {item.grain: getattr(item, column) for item in totals}
            if values and max(values.values()) - min(values.values()) > 1e-6:
                failures.append(
                    f"fact_reliability_kpi {column} does not reconcile across grains for "
                    f"period {period_start}: {values}."
                )
    return failures


def _period(row: Row) -> tuple[str, str]:
    return str(row.get("run_key", "")), str(row.get("period_start", ""))


def _number(row: Row, column: str) -> float:
    value = row.get(column)
    if value in (None, ""):
        raise ReportingError(f"Reliability row is missing {column}.")
    return float(str(value))
