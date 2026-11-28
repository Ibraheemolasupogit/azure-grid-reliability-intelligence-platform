# Energy Data Contracts, Time And Provenance

E02 adds a versioned 30-minute energy data layer for a **fictional** distribution network
in a Great Britain setting, in `grid_reliability.energy`. It does not replace the legacy
hourly nine-stage pipeline, which no forecasting, network or optimisation work should
build on further. No pipeline stage consumes the energy datasets yet; E03 is the first
planned consumer.

## Contracts

YAML in [`configs/energy_contracts/`](../../configs/energy_contracts/) is the single source
of truth. Every contract is version `1.0.0`, and every row carries `data_origin`,
`source_id` and `schema_version`. Numeric fields must declare units.

| Dataset | Kind | Key | Main content and units |
| --- | --- | --- | --- |
| `network_topology` | reference | `node_id` | region → substation → feeder; firm capacity MW; kV; coarse region coordinates; `geography_scope` |
| `assets` | reference | `asset_id` | feeder circuit and transformer (MVA); solar and wind fleets (MW) |
| `customer_populations` | reference | `population_id` | customers per feeder and segment, effective-dated |
| `demand` | actual | geography, interval start | average **gross served** consumption, MW, positive |
| `renewable_generation` | actual | geography, technology, interval start | average embedded output, MW, export positive; installed MW |
| `weather_actuals` | actual | region, interval start | °C; m/s at 10 m; horizontal W/m² |
| `weather_forecasts` | forecast | region, issue time, valid start | as above, with issue time, availability, lead minutes, `vintage_basis` |
| `interruptions` | actual (simulated) | `interruption_id` | half-open `[start, end)`; customers; cause; reporting and availability times |
| `scenario_calendar` | reference | `scenario_id` | injected stress periods; `feature_eligible: false` |

Net demand is `demand − generation` and may be negative. It is derived, not stored.
Substation and region values are sums of feeders and are not stored. These are accounting
sums: there are **no losses, impedances or power flow** (E05).

## What a value is: `data_origin`

| Origin | Meaning |
| --- | --- |
| `OBSERVED` | Measured and published by an external source |
| `PUBLISHER_ESTIMATE` | A publisher's estimate, such as embedded generation |
| `PUBLISHER_FORECAST` | A publisher's forecast |
| `REANALYSIS` | Model reconstruction of past weather |
| `ALLOCATED` | Derived by distributing a larger-area value |
| `SYNTHETIC` | Invented by a seeded generator |
| `SIMULATED_OUTCOME` | A simulated event, such as an interruption |

**Allocated national demand is never feeder observation.** The demand contract permits
`OBSERVED` and `PUBLISHER_ESTIMATE` only at national level, and the validator rejects them
elsewhere. `allocate_national_demand` accepts national rows only, labels its output
`ALLOCATED`, and returns the shares and input origins as lineage. A static share carries no
local information, so skill measured on allocated data is national skill.

All current data is `SYNTHETIC` or `SIMULATED_OUTCOME`. The publisher origins are defined
for later use and have never been populated from a publisher.

## Time

- Instants are UTC, serialised with a trailing `Z`. Naive timestamps are rejected.
- Intervals are 30 minutes, labelled by **start**, with an explicit end.
- `settlement_date` is the `Europe/London` date; `settlement_period` counts elapsed
  half-hours from local midnight, giving 46, 48 or 50 periods. This convention has **not**
  yet been checked against a NESO file.
- Arithmetic is done in UTC. Ambiguous or nonexistent wall-clock times are refused.
- Legacy `smart_meter_events` document their timestamp as an interval **end**. Do not join
  legacy telemetry to energy intervals without converting.

## Availability and leakage

| Column | Meaning |
| --- | --- |
| `interval_start_utc` / `valid_start_utc` | When the value applies |
| `issued_at_utc` | When a forecast run was made |
| `available_at_utc` | Earliest time the value may be used |

- `as_of(rows, decision_time, ...)` returns only rows available at the decision time and,
  per key, the latest version. Later revisions are invisible to earlier views.
- `join_one` refuses duplicate right keys (which would multiply intervals) and missing keys
  (which would drop them).
- Synthetic delays are assumptions: actuals 24 hours after the interval, forecasts 5 hours
  after issue, interruption records 1 hour after restoration. `reported_at_utc` marks when
  an interruption became known; the full row, including restoration, is not available
  before `available_at_utc`.

These are controls a consumer must **use**. Nothing forces E03 to call them, so E03 needs
its own future-perturbation test on its real feature path.

## Provenance and lineage

Each dataset directory has `manifest.json`: purpose, seed, range, forecast horizon,
sources with licence and attribution, a lineage step with generator version and
configuration checksum, and per dataset the file checksum, record count, contract version,
contract checksum, units and feature eligibility. Synthetic sources have no retrieval time.

External files will need an `ExternalRetrieval` record: registered **approved** source,
URL, timezone-aware retrieval time, SHA-256 of the received bytes, and the registered
licence and attribution.

`load_validated_manifest(root, require_purpose=...)` is the supported way to consume a
dataset. It refuses changed files, the wrong purpose, unvalidated or failed data, and a
validation result for a different manifest. It is accident protection, not tamper-proofing.

### Run-lineage design for consumers (not yet implemented)

The E03B experiment loads the benchmark through `load_validated_manifest` and records the
four dataset checksums, but not this design's manifest and quality-report run receipt.

When a stage first consumes an energy dataset (E03):

1. load it only through `load_validated_manifest` with an explicit purpose;
2. record `manifest.json` and `quality_report.json` checksums as inputs in the stage's
   [run receipt](../operations/run-lineage-and-configuration.md), so regeneration makes
   dependants stale;
3. record the decision time, `vintage_basis` and publication-delay assumptions in the run
   manifest;
4. refuse to report evaluation results from a `ci_fixture`;
5. exclude datasets whose `feature_eligible` is false from feature construction.

## Validation

`make energy-data-ci` or `make energy-data-benchmark` generates and validates. The command
exits 1 on any issue and writes `quality_report.json`.

| Area | Checks |
| --- | --- |
| Schema | headers, types, required values, bounds, categories, units and contract version against the manifest |
| Time | UTC, half-hour alignment, 30-minute length, settlement mapping, availability not before the event |
| Completeness | per series: duplicates, ordering, gaps, full range; expected feeders, regions, fleets and daily forecast vintages |
| Integrity | unique keys, hierarchy, foreign keys, registered sources, origin allowed at geography level |
| Physics | substation capacity within its feeders; demand within 1.3 × firm capacity, scaled by customers on supply; generation within installed capacity; no solar in darkness |
| Reliability | one population per feeder and segment; no interruption, and no simultaneous set, above the feeder population |

Passing means structurally and physically consistent under these rules. It does **not**
establish realism or analytical validity.

## Synthetic design

| | CI fixture | Analytical benchmark |
| --- | --- | --- |
| Config | `energy_data_ci.yaml` | `energy_data_benchmark.yaml` |
| Output (ignored by Git) | `data/processed/energy/ci-fixture` | `data/processed/energy/benchmark` |
| Range | 3 days across the March 2026 clock change | 2023–2025 (1,096 days) |
| Network | 2 regions, 2 substations, 4 feeders | 3 regions, 6 substations, 12 feeders |
| Forecast horizon | 2 days | 9 days, issued daily at 00:00 UTC |
| Use | Mechanics only | Development and evaluation of methods on synthetic data |

All energy output must be a directory under the git-ignored `data/processed/energy/`.
**2025 is reserved as the forecasting test year**: do not use it for feature design, model
fitting, selection, tuning or threshold choice. E03A enforces this in the
[forecasting safeguards](../forecasting/enterprise-experimental-design.md#6-implemented-temporal-safeguards)
(accident prevention, not tamper-proofing; direct file reads bypass it). E03C-A added a
[separate, authorised route](../milestones/enterprise/e03c-holdout-protocol.md#controlled-access)
for the single frozen evaluation; it has not been used on the benchmark. Aggregate 2023–2025 statistics were already inspected in E02
([record](../milestones/enterprise/e02-energy-data-foundations.md#reserved-2025-test-year)).

The configuration loader allows only benchmark data under the benchmark path and requires
at least 730 days and 8 forecast days. A validated benchmark must also pass sufficiency
checks: both clock changes at least twice, each scenario type in at least two years, all
four interruption causes, at least 50 interruptions, at least one overlapping pair, and
net-export cases.

- **Seeds:** each random stream is derived from the seed and a stream name. The same seed
  and code gave byte-identical data files on the development machine; identity across
  operating systems or Python versions is **not** verified.
- **Weather:** seasonal and diurnal cycles plus autocorrelated national and regional
  components; irradiance from approximate solar elevation and cloud.
- **Demand:** registered customers × assumed per-segment profiles, with local-time daily
  shapes, weekends and three fixed holidays, temperature response with thermal inertia,
  autocorrelated noise, and loss of load for customers off supply.
- **Generation:** solar from irradiance; wind from a simplified power curve; both lose the
  interrupted share.
- **Scenarios:** cold snap, wind drought, two storms, clear spring and heatwave each year.
  Storms add weather-related faults.
- **Interruptions:** mostly partial-feeder; capped so that simultaneous interruptions never
  exceed customers served.

### Limits that matter for evaluation

- Demand and generation are generated **from** the weather, so a model given the same
  drivers can recover much of the relationship. Skill on this data is not evidence of
  real-world skill (R-07).
- Synthetic forecast error is built from later truth with independent, assumed error growth.
- Scenario dates fall in fixed months, one realisation per type and year (storms two):
  too few for tail claims (R-11).
- Fixed-date holidays only: no Easter or other movable bank holidays.
- No growth, electric vehicles, heat pumps, tariffs, curtailment or population change.
- Interruption rates, impacts and durations are invented; they are not utility statistics.
- Parameters are plausibility assumptions and are not calibrated to any public dataset.
