"""Physical plausibility gate for reliability inputs.

This changes no KPI formula. It withholds KPIs when their inputs are impossible.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from grid_reliability.energy.physics import peak_concurrent
from grid_reliability.reliability.models import ClassifiedOutage

IMPLAUSIBLE_REASON = "IMPLAUSIBLE_CUSTOMER_COUNT"
INCOMPLETE_POPULATION_REASON = "INCOMPLETE_CUSTOMER_POPULATION"


def implausible_outage_ids(
    outages: Sequence[ClassifiedOutage], feeder_populations: Mapping[str, int]
) -> frozenset[str]:
    """Outages that cannot be true given the customers registered on their feeder.

    An outage is implausible if it alone interrupts more customers than the feeder
    serves, or has a negative count, or is part of a set of simultaneous outages that
    together do so. Without customer identifiers, which of an overlapping set is wrong
    cannot be known, so the whole set is flagged.
    """

    by_feeder: dict[str, list[ClassifiedOutage]] = {}
    for outage in outages:
        by_feeder.setdefault(outage.feeder_id, []).append(outage)
    flagged: set[str] = set()
    for feeder_id, items in by_feeder.items():
        population = feeder_populations.get(feeder_id, 0)
        for outage in items:
            if not 0 <= outage.customers_interrupted <= population:
                flagged.add(outage.outage_id)
            # Concurrency only changes when an outage starts, so check those instants.
            active = [
                other
                for other in items
                if other.outage_start <= outage.outage_start < other.restoration_time
            ]
            total = peak_concurrent(
                (o.outage_start, o.restoration_time, o.customers_interrupted) for o in active
            )
            if total > population:
                flagged.update(other.outage_id for other in active)
    return frozenset(flagged)
