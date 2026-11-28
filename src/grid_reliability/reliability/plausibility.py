"""Physical plausibility gate for reliability inputs.

This does not change any KPI formula. It withholds KPIs when their inputs are
impossible, until the customer-population redesign in a later milestone.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from grid_reliability.reliability.models import ClassifiedOutage

IMPLAUSIBLE_REASON = "IMPLAUSIBLE_CUSTOMER_COUNT"


def implausible_outage_ids(
    outages: Sequence[ClassifiedOutage], feeder_populations: Mapping[str, int]
) -> frozenset[str]:
    """Outages interrupting more customers than their feeder serves."""

    return frozenset(
        outage.outage_id
        for outage in outages
        if outage.customers_interrupted > feeder_populations.get(outage.feeder_id, 0)
    )
