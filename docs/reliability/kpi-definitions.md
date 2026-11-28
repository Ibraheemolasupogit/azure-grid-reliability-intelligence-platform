# KPI Definitions

This is the repository's **own analytical convention** over synthetic data. It is not a
regulatory method, and **no regulatory compliance is claimed**.

## Reporting periods

A period is the half-open interval `[period_start, period_end)`. An interruption is
`[outage_start, restoration_time)`. All comparisons and durations use UTC instants, so they
measure elapsed time across clock changes.

| Term | Definition |
| --- | --- |
| **New** | `period_start <= outage_start < period_end` |
| **Carried in** | `outage_start < period_start < restoration_time` |
| **Carried out** | In the period (new or carried in) and `restoration_time > period_end` |
| **Overlap minutes** | `min(restoration_time, period_end) - max(outage_start, period_start)` |
| **Sustained** | **Full** duration at or above the threshold (5 minutes by default) |

- **Incidence** counts once, in the period containing the start. Adjacent periods therefore
  never count an interruption twice.
- **Downtime** is divided by actual overlap. Adjacent periods share it without gaps or
  double counting.
- A boundary never changes whether an interruption is sustained: a six-minute interruption
  split three and three contributes to downtime in both periods.

## Measures

`SAIFI = new sustained customer interruptions / population`

Unit: interruptions per customer. Carried-in interruptions add nothing.

`SAIDI = sum(customers_interrupted * overlap minutes, sustained, new or carried in) / population`

Unit: minutes per customer.

`CAIDI = period customer-minutes / new sustained customer interruptions`

Unit: minutes per interruption, `null` when there are no new interruptions. It keeps
`SAIDI = SAIFI * CAIDI` whenever it is defined. **It is not the mean duration of an
interruption** if any downtime is carried in or out: carried-in minutes raise it without
adding an interruption, and carried-out minutes are missing from it. Check
`carried_in_customer_minutes`, `carried_in_outage_count` and `carried_out_outage_count`
before interpreting it. With zero new interruptions and carried-in downtime, SAIFI is zero,
SAIDI is positive and CAIDI is `null`.

`ASAI = 1 - SAIDI / period minutes`, `ASUI = 1 - ASAI`

Every entity and the system use this one definition. Period minutes are elapsed minutes, so
a UK local day given with offsets has 1,380, 1,440 or 1,500. With plausible inputs ASAI lies
between zero and one. If SAIDI exceeded the period it would be `null`, not clamped; that
requires more customers off supply than exist, which also withholds the KPIs.

CTAIDI and CAIFI are `null`: outage records do not identify distinct customers.

## Other columns

| Column | Basis |
| --- | --- |
| `outage_count` and planned, unplanned, severe-weather and equipment counts | New interruptions of any duration |
| `mean_`, `median_`, `maximum_outage_duration_minutes`, restoration-within-target rate | **Full** duration of new sustained interruptions |
| `estimated_load_lost_mw_total` | New interruptions (MW, not energy) |
| `total_outage_duration_minutes`, `merged_outage_minutes`, `overlap_count` | Sustained downtime clipped to the period |

So mean duration multiplied by a count need not equal total duration.

## Combining periods and levels

For adjacent periods with an unchanged population: interruption counts, customer
interruptions, customer-minutes, SAIFI and SAIDI **add**; ASAI combines as the average
**weighted by period length**; CAIDI does **not** add and must be recomputed from summed
minutes and interruptions. The system summary applies this over the whole window, counting
each region's population once. Higher levels are recalculated from numerators and
denominators, not averaged.

## Limits

- `daily` and `weekly` periods are fixed 24-hour and 168-hour steps from `assessment_start`.
  They are **not** UK local days after a clock change. `monthly` is a 31-day step, **not a
  calendar month**, so it does not land on month or year boundaries. For calendar or local
  periods, run one assessment per period with explicit offsets.
- The final period may be shorter. Trend comparisons do not adjust SAIFI or SAIDI for
  unequal lengths.
- There are no ongoing interruptions: every record needs a restoration time.
- Outages outside the configured duration limits (1,440 minutes by default) or excluded by
  type contribute nothing, including carried-in downtime; they are counted as excluded.
- The plausibility gate examines every record overlapping the assessment window and is
  conservative: a flagged outage withholds each period it touches.
- One population applies to the whole window.
