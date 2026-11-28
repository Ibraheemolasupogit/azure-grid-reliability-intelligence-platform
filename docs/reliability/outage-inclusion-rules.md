# Outage Inclusion Rules

An outage is included in a period if it **starts** in it or **carries downtime into** it.
Incidence counts only where it starts; downtime is divided by actual overlap
([convention](kpi-definitions.md#reporting-periods)).

The configuration controls:

- planned outage inclusion;
- unplanned outage inclusion;
- minimum duration;
- maximum duration;
- sustained interruption threshold.

Duration classes:

- `MOMENTARY_OR_SHORT`: below the sustained threshold;
- `SUSTAINED`: at or above the sustained threshold and below the restoration target;
- `PROLONGED`: at or above the restoration target.

SAIDI and SAIFI use validated event-level customer interruption values. ASAI is derived from SAIDI (see [KPI definitions](kpi-definitions.md)). Overlapping outages each count their own customer-minutes; the [concurrency rule](population-and-denominators.md) prevents the same feeder from losing more customers than it serves. Merged outage windows are reported as a descriptive measure only.
