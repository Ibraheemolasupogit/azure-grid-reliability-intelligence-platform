# Population and Denominators

The implemented population method is `customer_population_register` (changed in E02). The
earlier `observed_smart_meters` method is no longer accepted: meters are a telemetry sample,
not the customers served.

The register is the synthetic `customer_populations` dataset: one count per feeder and
customer segment, with an `effective_from` date.

- feeder: sum of its segments;
- substation and grid region: sum over their feeders in the asset inventory.

A feeder is **incomplete** if it has no population, if any of its rows starts after the
assessment window begins (the whole feeder is excluded, so the denominator cannot silently
shrink), or if any segment has more observed meters than registered customers. Any entity
containing an incomplete feeder publishes no KPI (`INCOMPLETE_CUSTOMER_POPULATION`).

Interrupted customers must be plausible: no outage, and **no set of simultaneous outages**
on a feeder, may exceed its population. Intervals are half-open. Without customer
identifiers, the whole overlapping set is flagged (`IMPLAUSIBLE_CUSTOMER_COUNT`). Repeat
interruptions at different times are legitimate, so SAIFI can exceed one.

Either problem blocks the default profile (exit 7). Interrupted-customer counts are never
used to infer denominators.

Limits: the register is synthetic; one count per feeder and segment, with no mid-window
population change; a segment missing from both the register and telemetry is not detected.
