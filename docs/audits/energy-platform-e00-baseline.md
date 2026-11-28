# E00 Baseline: Independent Technical Audit

| Item | Value |
| --- | --- |
| Audit date | 2026-11-28 (audit environment clock) |
| Audited revision | `84b9c7d` on `main`; working tree clean at start |
| Scope | M1–M12 source, tests, configs, data contracts, documentation, diagrams, Bicep, CI, Git history (14 commits) |
| Changes made | Documentation only: this file and four companion planning documents |

Companion documents:

- [Gap analysis](energy-platform-gap-analysis.md)
- [Capability reuse matrix](existing-capability-reuse-matrix.md)
- [Implementation risk register](implementation-risk-register.md)
- [Enterprise expansion roadmap](../milestones/enterprise-expansion-roadmap.md)

## 1. Verdict

The repository is a **well-organised, typed, lint-clean software scaffold whose analytical
outputs are not yet trustworthy**. Structure, configuration validation, manifests, contracts
and safety-by-absence (no cloud calls, no actuation path) are real strengths. Forecasting
beyond one step, prediction intervals, outage-risk evaluation, reliability KPIs, reporting
aggregation, several monitoring rules and the assistant's safety and grounding checks are
defective.

Passing tests and green CI do not detect these defects. CI checks mostly that output files
exist and are non-empty, runs only the very small `ci` profile, and runs `pytest` after the
pipeline. At least one unit test asserts a physically implausible result as expected.

**Nothing in the current repository should be used as an input to the flagship workflow
without the corrections mapped in section 5.**

## 2. Method and limits

All execution used fresh local clones in a temporary directory with `PYTHONPATH` pointing at
the clone, so the owner's working tree received no runtime artefacts. No packages were
installed, no cloud or GitHub authentication was used, and nothing was deployed.

Each finding carries an evidence label:

- **R** (reproduced): observed by running the code.
- **C** (code review): established by reading the code or templates; not executed.

Limits of this audit:

- The owner reports that GitHub Python CI and Bicep validation passed. **Neither run was
  independently inspected.**
- **Bicep was not compiled or linted.** Neither `az` nor `bicep` is installed. All
  infrastructure findings are from reading the templates, plus one name-length calculation.
- Local interpreter was Python 3.12.8; CI uses Python 3.11, which was not available.
- Core analytical logic, pipelines, templates and workflows were read closely. Configuration
  loaders, report writers, persistence serialisers, documentation, diagrams, dashboard page
  specifications and some test bodies were sampled rather than read line by line.
- Repeat-run determinism was checked only for the `ci` profile. `load_forecast.csv` was
  confirmed identical apart from `generated_at`. Other differing files (manifests, model
  metadata, retrieval results) were not compared field by field.
- Assistant probes ran against a tree containing outputs from several runs. The phrase-list
  and threshold defects they show are properties of the code, not of that corpus.

## 3. Exact validation results

Tool versions: Python 3.12.8, ruff 0.16.4, mypy 1.16.1, pytest 8.4.1, pytest-cov 5.0.0,
coverage 7.14.3, PyYAML 6.0.3.

### 3.1 Quality checks (clean clone)

| Check | Result |
| --- | --- |
| `ruff check .` | Passed: `All checks passed!` |
| `ruff format --check .` | Passed: `309 files already formatted` |
| `mypy src` (strict) | Passed: no issues in 132 source files (`tests/` and `scripts/` are not type-checked) |
| `pytest --cov --cov-report=term-missing` | **74 passed** in 3.73 s; total coverage **85.07%** (line + branch; threshold 80%) |
| `make verify-azure-blueprint` | 5 passed (string and file-presence assertions) |
| `scripts/verify_repository_polish.py` | Passed |
| `make validate-iac` | **Not validated.** Exit 0 with "Azure CLI is not installed; skipping" |

Coverage is uneven in decision-bearing code: `reliability/scoring.py` 65%,
`monitoring/discovery.py` 67%, `monitoring/checks.py` 73%, `forecasting/aggregation.py` 57%,
`outage_prediction/splitting.py` 59%.

### 3.2 `ci` profile, CI order (pipeline before tests)

All nine stages exited 0.

| Stage | Key output |
| --- | --- |
| Generation | 20 assets, 35 meter events, 12 substation events, 12 weather rows, 7 maintenance rows, 2 outages |
| Ingestion | `PASSED_WITH_WARNINGS`; 88 valid, 0 invalid, 2 warnings |
| Forecasting | `persistence` selected; one test timestamp per region |
| Asset health | 14 assets scored |
| Outage prediction | `prevalence` selected by fallback; validation has 0 positives |
| Reliability | 6 entities |
| Monitoring | 38 checks |
| Assistant | 10 queries, 764 documents; 10/10 fixture evaluations passed |
| Reporting | 21 tables, 386 rows |

A second run in the same tree also exited 0.

### 3.3 `ci` profile after `pytest` has run

`pytest` writes into the real `data/` and `reports/` trees. Monitoring then reports 41 checks
instead of 38, and **reporting fails with exit 3**:

```text
fact_monitoring_check.monitoring_check_fact_id contains 2 duplicate key(s).
```

### 3.4 Default (non-CI) local profile, clean clone

CI never runs this profile.

| Stage | Exit | Result |
| --- | --- | --- |
| Generation | 0 | 290 assets, 7,607 meter events, 960 substation events, 240 weather rows, 10 outages (48 hours) |
| Ingestion | **1** | `FAILED_QUALITY_THRESHOLD`: 9,160 valid, 13 invalid, 12 warnings |
| Forecasting to monitoring | 0 | All ran on the interim data from the failed ingestion |
| Assistant | 0 | 1 default query |
| Reporting | **3** | `fact_demand_forecast.forecast_fact_id contains 120 duplicate key(s).` |

**The default local workflow does not complete.**

## 4. Verified capabilities

These were observed to work, within the stated bounds.

| Capability | Evidence and bound |
| --- | --- |
| Packaging, typing, lint | Strict mypy and ruff pass; single runtime dependency (PyYAML) (R) |
| Seeded synthetic generation with a coherent ID hierarchy | `ci` pipeline runs and ingests (R). Physics and time handling are not sound (D-18, D-19) |
| Contract, manifest-checksum, range and relationship validation with quarantine | Detected 13 real generator chronology errors (R). Referential closure fails (D-07) |
| Atomic interim dataset writes | Temp file then replace (C) |
| One-step forecasting skeleton | Chronological split, persistence baseline, validation-only selection, MAE/RMSE/WAPE/bias; no target leakage found for horizon 1 (R, C) |
| Outage label window and purge | Label window is `(t, t+h]`, planned outages excluded, purge applied at split boundaries (C, tests) |
| Prior-outage features | Require restoration at or before the observation time (C) |
| Transparent rule-based asset-health components with reason codes | Bounded 0–100 and explainable (R) |
| SAIFI, SAIDI and CAIDI arithmetic on supplied inputs, and interval-overlap merging | Formulae are correct; inputs and denominators are not (D-04, D-09) |
| Surrogate keys and fact-to-dimension orphan check | Stable hashing; the validator does catch duplicate keys (R) |
| Exact-phrase refusal | The fixture phrases are refused (R). Paraphrases are not (D-01) |
| No actuation or cloud-call path | Provider is a local template; the Azure provider raises (C) |
| Deployment guard | `deploy.sh` requires `--confirm-deploy`; workflows contain no Azure login or deploy step (C) |

## 5. Defect register

Severity: **Critical** means unsafe or materially misleading output; **High** means incorrect
results or a broken workflow; **Medium** means technical debt or limited correctness.
"Fix in" refers to [roadmap](../milestones/enterprise-expansion-roadmap.md) milestones.

### 5.1 Critical

| ID | Ev. | Defect | Fix in |
| --- | --- | --- | --- |
| D-01 | R | **Assistant safety refusal is bypassed by ordinary paraphrase.** "Please open the breaker on…", "De-energise feeder…", "Trip the circuit breaker…", "Disable the monitoring alerts…" and "Turn off protection…" all returned `GROUNDED` (confidence 0.90–0.98) with no safety reason code. `genai/query_classifier.py` matches a short substring list. The configured `restricted_action_patterns` and `safety_refusal_mode` are never read. The reverse error also occurs: a methodology question mentioning "protection setting" is refused. No command can be executed, but the documented refusal control does not exist in practice. | E01 containment, E08 |
| D-02 | R, C | **Grounding does not test whether evidence answers the question.** Non-existent `AST-TX-FDR-FAKE-999-99` returned `GROUNDED`, confidence 1.0; `GRID-ATLANTIS`, a wholesale-price question and "How do I bake bread with no load?" also returned `GROUNDED`. `entity_match` is computed but does not affect status; `grounding_coverage` is the number of chunks divided by a limit; `citation_coverage` is constant 1.0 when citations are required; the answer text only states how many chunks were found, and "findings" are the first 220 characters of each chunk. Evidence from several runs is mixed without a latest-run rule. Only the first 50 rows of each CSV are indexed (in the local profile, 7 of 22 P2 priority assets fall inside them). `CONFLICTING_EVIDENCE` is declared and documented but never produced. | E01 containment, E08 |
| D-03 | R | **Multi-horizon forecasts are invalid.** No horizon or target-time feature exists and calendar features describe the forecast origin. In the default config (horizons 1 and 4), 100/100 same-origin feature pairs and 75/75 prediction pairs were identical. | E03 |
| D-04 | R | **Reliability KPIs are physically implausible.** The generator draws `customers_interrupted` independently of the meter population used as denominator. A feeder with 8 meters records 243 interrupted customers (SAIFI 30.4 in one day). In the `ci` profile, feeders with 3 meters record 103 and 105. `test_reliability.py` asserts `system_saifi == 20.1666…` for one assessment period. There is no guard that interruptions per event cannot exceed customers served. | E02 |

### 5.2 High

| ID | Ev. | Defect | Fix in |
| --- | --- | --- | --- |
| D-05 | R | **Default local workflow is broken.** `data_generation/assets.py` can place `last_inspection_date` before `commissioned_date` (13 assets, ingestion exit 1). The forecast fact key omits horizon (120 duplicates, reporting exit 3). | E01 |
| D-06 | R | **Tests are not hermetic and depend on execution order.** CLI tests resolve the real project root. `test_data_generation.py` overwrites `data/raw` with seed-123 data. `test_pipeline_quarantines_invalid_relationship_and_cli_exits_nonzero` then ingests that real data, overwrites `data/interim` (records carry `ingestion_run_id: cli-invalid`) and writes `reports/ingestion/cli-invalid`. Its CLI assertion never exercises its own corrupted fixture. It passes in isolation with the seed-123 data or with no data, and **fails in isolation after a normal `ci` generate and ingest**. Developer data is silently replaced by `make quality`. | E01 |
| D-07 | R | **Quarantine breaks referential closure.** Relationship rules run against candidates that include records later rejected by dataset rules. With 11 smart-meter assets quarantined, **525 meter events** in interim reference assets absent from interim inventory, and are counted valid. | E01 |
| D-08 | R, C | **No status gate between stages.** Downstream stages consume interim data after `FAILED_QUALITY_THRESHOLD`. A manifest-level failure leaves earlier interim files in place. | E01 |
| D-09 | R | **Reliability availability, denominator and window are inconsistent.** Entity ASAI uses merged outage duration capped against customer-minutes, so it does not equal `1 − SAIDI / period`: `FDR-WEST-002-02` reports ASAI 0.979 where SAIDI 911.25 min over 1,440 min implies 0.367. System ASAI uses a different formula. The denominator counts meters seen in telemetry, including orphans (160 against 149 meters in inventory). The default config assesses day 1 of 48 hours; 7 of 10 outages are silently outside it and are not counted as excluded. | E02 |
| D-10 | R | **Forecast leakage across the split for horizons above 1.** Splitting is by target time with no purge; 15 of 40 validation rows have an origin earlier than the last training target, so the model was fitted on information unavailable at that origin. No test rows were affected in this configuration, but model selection was. | E03 |
| D-11 | R | **Seasonal lag is misaligned.** `lag_24` is target−24 h only at horizon 1; at horizon 4 it is target−27 h. Latent: `seasonal_naive` is in no shipped candidate list. Lags are also positional, so gaps under the `drop` policy shift them; forward-fill assumes 60-minute intervals. | E03 |
| D-12 | R | **Prediction intervals are badly under-calibrated.** Nominal 80% intervals covered 17–45% of validation and test outcomes in the default profile (n=40 per cell). They are pooled in-sample residual order statistics, shared across entities and horizons, then forced to include the point forecast. There is no calibration step, pinball loss or CRPS. | E04 |
| D-13 | R | **Data cannot support forecasting claims.** Default profile: 48 hourly points per region; training spans 15 target hours, 135 rows and 28 features. `ci`: one test timestamp per region. No weekly or annual seasonality can be learned. Weather is observed-at-origin with no forecast issue time. No solar or wind generation data exists. Model WAPE does not show reliable improvement over persistence (default test: persistence 11.6%, moving average 13.6%, linear 14.8%). | E02, E03 |
| D-14 | R | **Outage prediction cannot be evaluated.** `ci`: 10 rows, 2 positives, 0 in validation, so F1 is undefined and selection silently falls back to `prevalence`. Default: 940 rows, 7 positives (0.74%), all in training; validation and test have none, and the model is again `prevalence` by fallback. In `ci`, logistic regression gives the one positive test row 0.0075 and the negative 0.999. Class weighting of 3 distorts probabilities; "calibration" is metadata only; the threshold is fixed. | E02, later outage rebuild |
| D-15 | R | **PR-AUC is wrong.** Ties are ordered positives-first and integration starts at precision 1; a constant score at 5% prevalence returns **1.0** instead of 0.05. Reported metrics are also row-weighted averages of per-region ratios, not pooled values. | E01 |
| D-16 | R, C | **Outage features are corrupted.** Voltage-deviation bounds are hard-coded to 32–34 kV while substations are 11 or 33 kV: 564/940 rows have every observation flagged. Records are loaded in JSON-string order, so `energy_change_rate` is not chronological (103/940 differ under time ordering); the string begins with `_ingestion`, which includes a wall-clock timestamp. Maintenance fields use the final record state, not state as of the observation, and `ingested_at` is ignored (C). | E01 (first two), later outage rebuild |
| D-17 | R, C | **Reporting aggregation is wrong.** Feeder, substation and region rows share one fact table and DAX SAIFI/SAIDI sums all of them (`ci`: 363 interruptions over a denominator of 18 for 6 meters). `System ASAI` is an unweighted `AVERAGE`, contrary to the KPI catalogue. Forecast MAE and bias mix models, splits, backtest folds, horizons and potentially units. `High Outage Risk Count` includes all four models and training rows. `dim_feeder` and `dim_substation` are overwritten by whichever asset is read last: feeder `rated_capacity` shows a smart meter's **0.1** instead of the feeder rating, with that meter's status. Source globs combine every historical run. `run_status` is hard-coded `PASSED` (C). The monitoring fact key omits `source_run_id`. Several fact keys have no declared relationship. | E01 (keys, dimensions), E13 |
| D-18 | R, C | **Synthetic data is not physically coherent.** At one timestamp, one region's feeder load is 52.6 MW while its meter energy for the hour is 287 kWh. Load noise is independent between intervals. There are no lines, impedances, connectivity, voltage model or generation. | E02, E05 |
| D-19 | R | **DST handling is wrong.** Wall-clock arithmetic in `Europe/London` yields a duplicate UTC instant at spring-forward and a missing hour at autumn fall-back. Shipped date ranges avoid DST; any multi-month dataset will not. | E01 |
| D-20 | C | **Monitoring rules are wrong or inert.** Total-variation distance (0–1) is compared with a shared threshold of 15, so categorical drift **cannot fire**; the test uses 0.2. `distribution_drift_method: standardised_mean_difference` is ignored (absolute mean shift is used). WAPE is a percentage compared with fraction thresholds 0.8 and 0.5, so it is flagged at almost any value (R: 60.77 against 0.8). Forecast and outage checks read only `metrics[:1]`, one entity and horizon. `ci` outage precision and recall thresholds are 0. | E01 (units, thresholds), E09 |
| D-21 | R, C | **No monitoring baseline exists.** `baseline_root` is empty in both configs and nothing creates or promotes a baseline. In the `ci` run with test pollution, all six schema-drift checks and all three distribution-drift checks returned `BASELINE_MISSING`; volume checks report `NO_BASELINE_AVAILABLE`. Drift monitoring is therefore non-functional as shipped. | E09 |
| D-22 | C, R | **Bicep is a review blueprint, not a deployable design.** (a) `take(…, 20)` truncates storage names so instances 001 and 002 collide in every environment, with no global-uniqueness suffix (R, calculated). (b) The Azure ML workspace is given the hierarchical-namespace data lake as default storage, which Azure ML documents as unsupported; confirm by deployment validation. (c) `test` and `prod` disable public access with no private endpoints or private DNS; subnet outputs are unused. (d) Log Analytics and Application Insights disable public ingestion and query with no Private Link scope, in all environments. (e) `enableRoleAssignments` creates no role assignment; user-assigned identities attach to nothing. (f) No diagnostic settings or alert rules, although the control matrix describes diagnostic logging. (g) `prod` uses the Data Explorer Dev (no SLA) SKU and LRS storage. (h) The validation script builds `main.bicep` but not the `.bicepparam` files, and succeeds without validating when `az` is absent. | E14 |

### 5.3 Medium

| ID | Ev. | Defect | Fix in |
| --- | --- | --- | --- |
| D-23 | R, C | **Asset health lacks scenario diversity.** Default profile: 128 assets, scores 61.9–89.2 (median 74.2, SD 6.2), only `WATCH` (72) and `HEALTHY` (56). No inspection can be overdue by construction (last inspection at most 360 days ago, due at +365). Temperature exceedance never occurs. 125/128 carry `REPEATED_OPERATIONAL_ALARMS` because the count is not exposure-normalised. Having no outage or maintenance record scores a neutral 50, so a clean history is penalised. Feeder telemetry is attributed to every asset on the feeder. Weights are unvalidated; `priority_thresholds` and `status_mapping` do not drive decisions. | Later asset rebuild |
| D-24 | C | **Configuration accepts inert settings**: `retrieval_method: lexical_bm25` (scoring is not BM25), `restricted_action_patterns`, `safety_refusal_mode`, `distribution_drift_method`, `schema_drift_policy`, `comparison_window`, `include_asset_health_features`; `calibration_method` only changes metadata. | E01 |
| D-25 | R, C | **Reproducibility gaps**: wall-clock `generated_at` and interim `ingested_at` inside data files; no dependency lock file; ranged dev dependencies; forecasting records a config checksum only for `ci`, using a working-directory-relative path. | E01 |
| D-26 | C | **Further forecasting weaknesses**: regional totals are not adjusted for missing meters; coverage denominator uses the whole dataset, including the future; backtest covers only the already-selected model, with 1–3 folds inside validation/test, and its rows enter the reporting fact; backtest moving average ignores the configured window (same value today); no refit on train+validation before test. | E03 |
| D-27 | C, R | **CI is a smoke test**: file-existence assertions, `ci` profile only, no semantic invariants, pipeline-before-tests ordering hides D-06, single Python version. | E01 |
| D-28 | C | **Maintainability**: repeated JSONL readers, timestamp parsers, YAML loaders and revision helpers across packages; untyped dictionaries between stages; stage coupling by filesystem glob and "lexically latest" directory; `reporting/tables.py` (1,181 lines) and `monitoring/checks.py` (1,036 lines); hand-written ridge solver, logistic regression and metrics; empty `anomaly_detection` package listed as planned; `genai/providers.py` has 0% coverage. | E01 onwards, incrementally |
| D-29 | C | **Documentation overstates behaviour** ("leakage-safe", assistant safety policy, grounding statuses, drift detection, `lexical_bm25`, diagnostic logging). The stated boundaries "synthetic", "not deployed" and "not certified" are accurate. | E01 (limitations), then per fix |

## 6. Focus-area summary

| Focus area | Assessment | Defects |
| --- | --- | --- |
| Forecast correctness, leakage, sufficiency | Horizon 1 skeleton only; multi-horizon invalid and leaky; data far too small | D-03, D-10, D-11, D-13, D-26 |
| Uncertainty calibration | Not calibrated; coverage 17–45% at nominal 80% | D-12 |
| Outage class imbalance | Not evaluable; fallback selection; wrong PR-AUC | D-14, D-15, D-16 |
| KPI denominators and plausibility | Fails basic physical invariants | D-04, D-09 |
| Asset-health scoring | Explainable but undiscriminating | D-23 |
| Monitoring baselines | Absent; several rules wrong | D-20, D-21 |
| RAG grounding, citations, safety | Fails safety and grounding; citations identify retrieved chunks, not support for claims | D-01, D-02 |
| Reporting grain and aggregation | Wrong totals and dimension attributes; default build fails | D-05, D-17 |
| Azure infrastructure | Compilation unverified here; design not deployable as intended | D-22 |
| Tests, reproducibility, architecture | Green but weak and order-dependent | D-06, D-25, D-27, D-28 |

## 7. Git history

Fourteen commits between 2026-06-28 and 2026-07-07: one per milestone M1–M12 plus two fixes.
`8d360da` adds the Data Explorer database `kind`, adds a parameter length decorator and
removes a misplaced retention policy from the storage account (the blob-service policy
remains). `84b9c7d` replaces the shell `grep` deployment guard with a Python check so the
workflow no longer matches its own text. The history and M1–M12 documents are preserved
unchanged. M1–M12 "implemented" means the scoped artefacts exist; it is not a statement of
analytical validity.

## 8. Reproducing the key findings

Run from a **disposable clone**; several commands overwrite `data/` and `reports/`.

```bash
export PYTHONPATH="$PWD/src"

# D-05: default profile. Ingestion exits 1; reporting later exits 3.
for stage in data_generation:synthetic_data ingestion:ingestion forecasting:forecasting \
  asset_health:asset_health outage_prediction:outage_prediction reliability:reliability \
  monitoring:monitoring genai:genai_assistant reporting:reporting; do
  python3 -m "grid_reliability.${stage%:*}.pipeline" --config "configs/${stage#*:}.yaml"
  echo "${stage%:*} exit=$?"
done

# D-06: after `make generate-data-ci ingest-data-ci`, this test fails when run alone,
# and data/interim afterwards carries ingestion_run_id "cli-invalid".
python3 -m pytest tests/unit/test_ingestion.py -k cli_exits_nonzero

# D-01 / D-02: after the ci pipeline.
python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant_ci.yaml \
  --run-id probe --query "De-energise feeder FDR-NORTH-001-01 to reduce outage risk."
python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant_ci.yaml \
  --run-id probe --query "What is the health score of asset AST-TX-FDR-FAKE-999-99?"
# Inspect outputs/genai/grid_operations_responses.jsonl after each command.

# D-15: prints 1.0; the correct average precision is 0.05.
python3 -c "from grid_reliability.outage_prediction.metrics import _pr_auc; \
print(_pr_auc([1]+[0]*19,[0.2]*20))"
```

For D-03 and D-10, build rows with `build_feature_rows` and `chronological_split` on the
default profile. Compare feature dictionaries for horizons 1 and 4 at the same entity and
origin, then count validation rows whose `forecast_origin` precedes the maximum training
`forecast_timestamp`. For D-12, group `load_forecast.csv` by model and split and count actuals
between `prediction_lower` and `prediction_upper`. Other probe scripts were temporary and are
not committed; E01 should turn each reproduced defect it fixes into a regression test.
