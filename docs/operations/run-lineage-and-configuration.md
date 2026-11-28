# Run Lineage And Configuration

## Run receipts

Each stage keeps one **current** receipt in `outputs/run_state/<stage>.json`. Starting a
stage invalidates its previous receipt. A receipt records run ID, profile, status,
checksums of inputs and outputs, upstream receipt fingerprints and limitation codes.

| Stage | Requires |
| --- | --- |
| ingestion | Verified raw manifest (records source checksums) |
| forecasting, asset_health, outage_prediction, reliability | ingestion |
| monitoring | Nothing: it observes, and reports failed or stale stages as failed |
| genai | Approved components: ingestion, forecasting, asset_health, outage_prediction, reliability, monitoring |
| reporting | ingestion and every included component |

| Block reason | Meaning |
| --- | --- |
| `UPSTREAM_MISSING` | No receipt |
| `UPSTREAM_NOT_SUCCEEDED` | Failed, blocked or interrupted |
| `UPSTREAM_ARTIFACT_CHANGED` | A recorded input or output changed or is missing |
| `UPSTREAM_STALE` | Something it was built from has since been re-run or become available |
| `UPSTREAM_PROFILE_MISMATCH` | CI and local runs mixed (`default` equals `local`) |
| `UPSTREAM_ARTIFACT_NOT_PUBLISHED` | A file on disk was not produced by that run |
| `UPSTREAM_RECEIPT_INVALID` / `_INCOMPATIBLE` | Unreadable or different receipt version |

| Exit code | Meaning |
| --- | --- |
| 6 | Refused: an upstream run is not consumable |
| 7 | Analytical blocker: the stage ran, wrote diagnostics, and its run is not consumable |

A blocked upstream command exits **6**. Reporting, the assistant and monitoring read only the runs
named by receipts, so older run directories are ignored.

Limits of this control:

- "Stale" means built from superseded inputs. It does not measure data age.
- It assumes one local user; concurrent runs are not coordinated.
- It detects accidental change. It is not tamper-proof security.
- A configuration error that stops a stage before it starts leaves its earlier receipt.
- A filtered run (for example `--entity-id`) becomes the current run, and downstream stages
  will consume that subset.
- A receipt marked succeeded means the stage executed. Its limitation codes say what is not
  analytically valid; reporting exposes them in `dim_component_run`.

Energy datasets have their own manifests and are not yet part of run receipts. The
[consumer lineage design](../data/energy-data-contracts.md#run-lineage-design-for-consumers-not-yet-implemented)
applies when E03 first consumes them.

## Reproducible execution

Set `SOURCE_DATE_EPOCH` to pin the clock used for generation, ingestion, forecast and
receipt timestamps. With `ci` configs, repeated runs then give identical `data/` files and
output CSV and assistant response files. Run reports still hold elapsed timings, and
`timestamp` run-ID strategies still use the real time.

`constraints.txt` pins the existing dependencies. It is not hash-locked.

## Configuration behaviour

Unknown keys are rejected by every pipeline loader.

| Setting | Supported value |
| --- | --- |
| reliability `customer_population_method` | `customer_population_register` |
| outage and reliability `analytical_blocker_policy` | `fail` (default), or `withhold` only in the `ci` profile |
| forecasting `forecast_horizons` | `[1]` only until E03 |
| `timezone` (ingestion, forecasting), reporting `reporting_timezone` | `UTC` |
| monitoring `distribution_drift_method` / `schema_drift_policy` / `comparison_window` | `absolute_mean_shift` / `warn` / `1` |
| monitoring `numeric_drift_threshold` / `categorical_drift_threshold` | Absolute mean shift / total variation (0–1) |
| monitoring `forecast_wape_threshold_percent` | Percent, matching the metric |
| genai `retrieval_method` / `citation_required` | `lexical_idf` / `true` |
| genai `source_roots`, `allowed_query_categories` | Enforced as filters |
| outage `include_asset_health_features` | `false` |
| reliability `benchmark_method` / `benchmark_scope` | `peer_median` / `entity_type` |
| reporting `fact_grains` / `dimension_inclusion` / `minimum_data_completeness` | Full set / full set / `0.0` |

Removed because nothing read them: asset-health `priority_thresholds` and `status_mapping`;
outage `asset_health_root` and `backtest_folds`; assistant `index_root`,
`restricted_action_patterns` and `minimum_grounding_coverage`; monitoring
`asset_health_distribution_threshold`, `reliability_distribution_threshold` and the single
`distribution_drift_threshold`.

**Still accepted with no effect on results** (kept for compatibility or provenance):
ingestion `batch_size`; forecasting and outage `random_seed` (these models are
deterministic); reporting `default_currency` and `schema_version`; the `--seed` option of
forecasting and outage prediction. `configs/base.yaml` service mappings are descriptive.
