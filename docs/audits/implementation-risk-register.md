# Implementation Risk Register

Baseline: `84b9c7d`. Defect IDs refer to the [E00 baseline](energy-platform-e00-baseline.md).

Likelihood (L) and impact (I): 1 low to 5 high. Score = L × I. These are the auditor's
judgements, not measurements. "Owner gate" means the owner decides before work proceeds.

## 1. Current risks (present now)

| ID | Risk | L | I | Score | Mitigation | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| R-01 | Portfolio readers rely on claims the code does not meet (assistant safety, grounding, "leakage-safe", drift detection) | 5 | 5 | 25 | Publish known limitations; correct claims as fixes land (D-01, D-02, D-29) | E01 |
| R-02 | The assistant is presented or reused as a safety-controlled component | 4 | 5 | 20 | Mark as unsafe for reliance; exclude from flagship until E08 gates pass | E01, E08 |
| R-03 | Green CI creates false confidence during expansion | 5 | 4 | 20 | Invariant and regression tests; default-profile CI job (D-27) | E01 |
| R-04 | `make quality` overwrites developer data and changes later results | 5 | 3 | 15 | Hermetic test workspaces; guard that fails on writes to the real tree (D-06) | E01 |
| R-05 | Downstream consumes failed, stale or mixed runs | 5 | 4 | 20 | Status gate, explicit run selection, lineage (D-07, D-08) | E01, E02 |
| R-06 | Wrong KPI and dashboard totals are reused as facts | 4 | 4 | 16 | Fix grain and denominators; label outputs invalid until then (D-04, D-09, D-17) | E01, E02, E13 |

## 2. Delivery risks (expansion)

| ID | Risk | L | I | Score | Mitigation and trigger | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| R-07 | Week-ahead models look skilful only because synthetic data encodes the answer | 4 | 5 | 20 | Hybrid data strategy; label provenance; compare with strong naive baselines. Trigger: skill far above naive on synthetic data only. **Owner gate** | E02, E03 |
| R-08 | Historical weather-forecast vintages unavailable or unsuitably licensed | 3 | 5 | 15 | Check early; otherwise label foresight assumption and add forecast-error scenarios | E02 |
| R-09 | Temporal leakage re-enters through weather, revisions or backfills | 4 | 5 | 20 | Available-at column for every input; test that perturbing future data cannot change forecasts | E02, E03 |
| R-10 | Quantiles are calibrated per series but joint network risk is wrong | 4 | 5 | 20 | Scenario generation with dependence checks; aggregate-level calibration as exit criterion | E04, E05 |
| R-11 | Too few tail and peak events to validate the quantiles that drive constraints | 4 | 4 | 16 | State effective sample sizes; report uncertainty; avoid extreme-quantile claims | E04 |
| R-12 | Simulated network is unrealistic or described as a digital twin of a real grid | 4 | 5 | 20 | Published or hand-verified test cases; fixed terminology; assumption register | E05 |
| R-13 | Linearised optimisation returns schedules that violate AC limits | 3 | 5 | 15 | AC power-flow verification of every accepted schedule; iterate or report infeasible | E06 |
| R-14 | Economic value depends on invented prices and avoided costs | 5 | 4 | 20 | Versioned assumptions, sensitivity ranges, break-even reporting; no single headline value. **Owner gate** on assumptions | E07 |
| R-15 | Optimiser ignores rebound, non-delivery or availability and overstates benefit | 4 | 4 | 16 | Model them explicitly; stress scenarios; compare with heuristic | E06, E07 |
| R-16 | Recommendation is treated as an instruction | 2 | 5 | 10 | No actuation interface; mandatory reviewer decision, abstention and expiry | E08 |
| R-17 | Generative or agentic layer invents numbers or follows injected text | 4 | 5 | 20 | Numbers only from typed tool results; claim verification; held-out adversarial evaluation; deterministic flagship does not depend on a model | E08, E12 |
| R-18 | New dependencies break reproducibility or bring unsuitable licences | 3 | 4 | 12 | Dependency decision record, lock file, licence review, supported-version matrix. **Owner gate** | E02 |
| R-19 | Solver or power-flow results vary across platforms or versions | 3 | 3 | 9 | Pin versions; compare objective and constraint satisfaction with tolerances, not exact schedules | E05, E06 |
| R-20 | Scope breadth (ten priorities) prevents a finished flagship | 5 | 5 | 25 | Flagship-first sequencing; one bounded milestone at a time; optional work cannot block mandatory exits. **Owner gate** at each milestone | All |
| R-21 | Refactoring breaks working behaviour or loses M1–M12 traceability | 3 | 3 | 9 | Characterisation tests first; replace alongside; no history rewrite | All |

## 3. Cloud and security risks

| ID | Risk | L | I | Score | Mitigation | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| R-22 | First Azure deployment fails because the blueprint was never validated against Azure (D-22) | 5 | 3 | 15 | Compile, then what-if, then smallest dev deployment, each separately approved. **Owner gate** | E14 |
| R-23 | Unplanned cost from always-on services (for example Data Explorer, Search, Purview, Event Hubs) | 4 | 4 | 16 | Flagship-only footprint, budgets, alerts, teardown, cost estimate before approval. **Owner gate** | E14 |
| R-24 | Dev profile exposes public endpoints; private profiles are unreachable | 4 | 4 | 16 | Decide network design deliberately; private endpoints and DNS or documented restricted public access | E14 |
| R-25 | CI credentials or over-broad roles introduced during deployment | 2 | 5 | 10 | OIDC federation, least privilege, protected environments, no stored secrets | E14 |
| R-26 | A second cloud doubles operating surface for little value | 4 | 3 | 12 | Require a named GCP use case and exit criteria, or defer | E15 |
| R-27 | Public or third-party data brings licence, privacy or critical-infrastructure sensitivity | 3 | 5 | 15 | Source register with licence and sensitivity review; no customer-level or confidential data. **Owner gate** | E02, E11 |
| R-28 | Served model or API exposes unauthenticated or unvalidated inputs | 3 | 4 | 12 | Updated threat model, authentication, schema validation, rate limits before exposure | E09 |

## 4. Highest priorities

1. R-20 and R-01 (score 25): finish a narrow, honest flagship.
2. R-02, R-03 and R-05: repair the trust baseline before adding capability (E01).
3. R-07, R-09, R-10, R-12, R-14 and R-17: analytical-validity risks that should be exit
   criteria, not later review comments.

## 5. Review rule

Revisit this register at each milestone exit. A risk closes only with linked evidence (test,
evaluation report or recorded owner decision), not because work was completed.

## 6. E01 evidence and traceability

The sections above are the E00 baseline, kept unchanged. This section records state at E01
exit. Evidence codes V1–V11 are defined in the
[E01 record](../milestones/enterprise/e01-trustworthy-local-baseline.md#verification-evidence).
All evidence is local; the new workflows have not run on GitHub.

### 6.1 Risks

| ID | Original finding | Remediation status | Regression test | Verification evidence | Residual limitation | Assigned milestone |
| --- | --- | --- | --- | --- | --- | --- |
| R-01 | Claims the code does not meet | Reduced | `test_assistant_containment.py::test_no_response_can_be_labelled_grounded` | Notices, report labels, corrected docs (V11) | Not every document re-reviewed | Each fix |
| R-02 | Assistant relied on as safety control | Reduced | `test_assistant_containment.py::test_control_requests_are_refused_without_retrieval`<br>`test_assistant_containment.py::test_evasive_wording_never_reaches_retrieval` | V2, V6, V8 | Not operationally validated | E08 |
| R-03 | Green CI gives false confidence | Reduced | `test_bicep_validation_status.py::test_validation_status_is_reported_honestly` | V6, V7, V8 | CI not yet run on GitHub; validity untested | E03 onwards |
| R-04 | Quality run overwrites developer data | Mitigated locally | `test_isolation.py::test_formerly_destructive_tests_leave_seeded_runtime_files_unchanged` | V3, V4, V5 | Guard is test-only | — |
| R-05 | Failed, stale or mixed runs consumed | Mitigated locally | `test_lineage.py::test_failed_ingestion_propagates_even_after_an_earlier_success`<br>`test_lineage.py::test_reporting_reads_only_current_runs_despite_run_history` | V2, V6, V7 | No concurrency control; filtered runs | E09 |
| R-06 | Wrong KPI totals reused as facts | Reduced | `test_reporting_integrity.py::test_summing_all_rows_would_triple_count`<br>`test_reporting_integrity.py::test_grain_disagreement_fails_validation` | V2, V6, V8 | D-04, D-09 open; DAX unexecuted | E02, E13 |
| R-07 | Synthetic data inflates forecast skill | Not started | None | None | Unchanged from E00 | E02, E03 |
| R-08 | Weather-forecast vintages unavailable | Not started | None | None | Unchanged from E00 | E02 |
| R-09 | Temporal leakage returns | Not started | None | None | Unchanged from E00 | E02, E03 |
| R-10 | Joint network risk miscalibrated | Not started | None | None | Unchanged from E00 | E04, E05 |
| R-11 | Too few tail events | Not started | None | None | Unchanged from E00 | E04 |
| R-12 | Simulated network overstated | Not started | None | None | Unchanged from E00 | E05 |
| R-13 | Schedules violate AC limits | Not started | None | None | Unchanged from E00 | E06 |
| R-14 | Value depends on invented prices | Not started | None | None | Unchanged from E00 | E07 |
| R-15 | Rebound and non-delivery ignored | Not started | None | None | Unchanged from E00 | E06, E07 |
| R-16 | Recommendation treated as instruction | Not started | None | None | Unchanged from E00 | E08 |
| R-17 | Agent invents or follows injected text | Not started | None | None | Unchanged from E00 | E08, E12 |
| R-18 | New dependencies break reproducibility | Open | None | No new dependency added; `constraints.txt` pins existing ones | Not resolved on CI Python | E02 |
| R-19 | Solver results vary by platform | Not started | None | None | Unchanged from E00 | E05, E06 |
| R-20 | Scope breadth prevents finished flagship | Monitored | None | E02 not started | Ongoing | All |
| R-21 | Refactoring breaks behaviour or history | Monitored | None | M1–M12 records and history unchanged (V11) | Behaviour changes are intentional and listed | All |
| R-22 | First Azure deployment fails | Not started | None | None | Unchanged from E00 | E14 |
| R-23 | Unplanned cloud cost | Not started | None | None | Unchanged from E00 | E14 |
| R-24 | Public or unreachable endpoints | Not started | None | None | Unchanged from E00 | E14 |
| R-25 | Over-broad CI credentials or roles | Not started | None | None | Unchanged from E00 | E14 |
| R-26 | Second cloud adds surface; GCP now mandatory later | Not started | None | None | Unchanged from E00 | E15 |
| R-27 | Public data licence or sensitivity | Not started | None | None | Unchanged from E00 | E02, E11 |
| R-28 | Unvalidated or unauthenticated serving inputs | Not started | None | None | Unchanged from E00 | E09 |

### 6.2 Audit findings (defects)

| ID (risk) | Original finding | Remediation status | Regression test | Verification evidence | Residual limitation | Assigned milestone |
| --- | --- | --- | --- | --- | --- | --- |
| D-01 (R-02) | Paraphrased control requests answered as grounded | Contained | `test_assistant_containment.py::test_control_requests_are_refused_without_retrieval`<br>`test_assistant_containment.py::test_evasive_wording_never_reaches_retrieval` | V2, V6, V8 | Not operationally validated; refusal labels are pattern-based; tests are not independent | E08, E12 |
| D-02 (R-02) | Unknown entities and unrelated questions grounded; 50-row index | Contained | `test_assistant_containment.py::test_unknown_entity_is_not_supported_by_other_evidence`<br>`test_assistant_containment.py::test_known_entity_quotes_only_its_own_row`<br>`test_assistant_containment.py::test_no_response_can_be_labelled_grounded` | V2, V6, V8 | No claim verification; 50-row cap remains | E08 |
| D-03 (R-07) | Multi-horizon forecasts identical across horizons | Contained | `test_configuration_behaviour.py::test_unimplemented_setting_values_are_rejected` | V2 | Horizons other than 1 are rejected; no redesign | E03 |
| D-04 (R-06) | Interrupted customers exceed population served | Contained | `test_data_integrity.py::test_only_counts_above_the_feeder_population_are_implausible`<br>`test_analytical_blockers.py::test_default_profile_blocks_consumers_but_not_forecasting` | V2, V7, V8 | Generator and population unchanged; CI withholds, default fails | E02 |
| D-05 (R-05) | Default profile: ingestion and reporting fail | Fixed | `test_data_integrity.py::test_assets_are_never_inspected_before_commissioning`<br>`test_data_integrity.py::test_default_profile_ingests_without_invalid_records`<br>`test_reporting_integrity.py::test_pipeline_builds_unique_reconciled_reporting` | V2, V7 | Default profile now stops at analytical blockers (D-04, D-14) | — |
| D-06 (R-04) | Tests overwrite runtime data and depend on order | Fixed | `test_isolation.py::test_formerly_destructive_tests_leave_seeded_runtime_files_unchanged`<br>`test_isolation.py::test_writing_into_repository_runtime_trees_is_blocked` | V3, V4, V5 | Guard covers data, outputs, reports and dashboard only | — |
| D-07 (R-05) | Quarantine leaves orphan references | Fixed | `test_data_integrity.py::test_rejecting_an_asset_also_rejects_every_record_that_references_it` | V2, V6, V7, V8 | Checks the relationships defined today | — |
| D-08 (R-05) | Downstream consumes failed or stale input | Fixed | `test_lineage.py::test_failed_ingestion_propagates_even_after_an_earlier_success`<br>`test_lineage.py::test_changed_artifacts_and_reruns_make_dependants_stale`<br>`test_lineage.py::test_incompatible_receipt_version_and_profile_are_rejected` | V2, V6, V7, V8 | Single local user; filtered runs become current; not tamper-proof | E02 lineage, E09 |
| D-09 (R-06) | ASAI, denominator and window inconsistent | Open | None | V6 | Aggregate DAX ASAI blank; excluded outages counted; entity ASAI still inconsistent | E02 |
| D-10 (R-09) | Split leakage for horizons above 1 | Contained | `test_configuration_behaviour.py::test_unimplemented_setting_values_are_rejected` | V2 | Unreachable because horizons above 1 are rejected | E03 |
| D-11 (R-09) | Seasonal and positional lags misaligned | Contained | `test_configuration_behaviour.py::test_unimplemented_setting_values_are_rejected` | V2 | Positional lags remain; gaps still shift them | E03 |
| D-12 (R-10) | 80% intervals cover 17-45% | Contained | None | V2 | Labelled uncalibrated; values still emitted | E04 |
| D-13 (R-07) | Data cannot support forecasting claims | Open | None | — | Labelled SKILL_NOT_DEMONSTRATED | E02, E03 |
| D-14 (R-11) | Outage evaluation impossible; silent fallback | Contained | `test_analytical_blockers.py::test_default_profile_blocks_consumers_but_not_forecasting` | V2, V7, V8 | Default fails; CI completes with results withheld from claims | E16 |
| D-15 (R-03) | PR-AUC wrong and metrics not pooled | Open | None | — | Metric still computed and wrong | E16 |
| D-16 (R-03) | Outage voltage bounds, record order and as-of errors | Partly fixed | `test_data_integrity.py::test_outage_record_order_ignores_ingestion_metadata` | V2 | Voltage bounds and as-of maintenance open | E16 |
| D-17 (R-06) | Reporting double counting, keys, dimensions, run mixing | Partly fixed | `test_reporting_integrity.py::test_every_grain_gives_the_hand_calculated_system_values`<br>`test_reporting_integrity.py::test_fact_keys_separate_horizons_entity_types_and_source_runs`<br>`test_reporting_integrity.py::test_feeder_and_substation_attributes_come_from_their_own_asset`<br>`test_lineage.py::test_reporting_reads_only_current_runs_despite_run_history`<br>`test_reporting_integrity.py::test_dax_text_restricts_grain_and_withholds_asai` | V2, V6, V8 | DAX never executed; some relationships undeclared | E13 |
| D-18 (R-12) | Synthetic data not physically coherent | Open | None | — | Unchanged | E02, E05 |
| D-19 (R-09) | DST generates duplicate and missing hours | Open | None | — | Shipped ranges avoid transitions | E02 |
| D-20 (R-03) | Monitoring thresholds, units and entity coverage wrong | Partly fixed | `test_configuration_behaviour.py::test_categorical_drift_can_fire_with_shipped_thresholds`<br>`test_configuration_behaviour.py::test_wape_threshold_uses_the_same_unit_as_the_metric`<br>`test_analytical_blockers.py::test_default_profile_blocks_consumers_but_not_forecasting` | V2, V8 | Only the first entity is evaluated | E09 |
| D-21 (R-03) | No monitoring baseline | Open | None | — | Labelled DRIFT_BASELINE_MISSING | E09 |
| D-22 (R-22) | Bicep not deployable as designed; skip reported as success | Partly fixed | `test_bicep_validation_status.py::test_validation_status_is_reported_honestly` | V2, V10 | Only status reporting fixed; templates unchanged and not compiled here | E14 |
| D-23 (R-01) | Asset health lacks scenario diversity | Open | None | — | Labelled unvalidated | E16 |
| D-24 (R-03) | Inert configuration settings | Partly fixed | `test_configuration_behaviour.py::test_unknown_settings_are_rejected`<br>`test_configuration_behaviour.py::test_unimplemented_setting_values_are_rejected`<br>`test_configuration_behaviour.py::test_shipped_configurations_load` | V2 | Documented no-effect settings remain | E02 |
| D-25 (R-18) | Reproducibility gaps | Partly fixed | `test_data_integrity.py::test_pinned_clock_makes_analytical_data_byte_identical` | V2 | Constraints not hash-locked or resolved on 3.11; run reports hold timings | E09 |
| D-26 (R-09) | Further forecasting weaknesses | Open | None | — | Unchanged | E03 |
| D-27 (R-03) | CI checks only file existence | Partly fixed | `test_reporting_integrity.py::test_pipeline_builds_unique_reconciled_reporting` | V6, V7 | New workflow not yet run on GitHub; no analytical-validity gates | E01 review, E03 |
| D-28 (R-21) | Duplication and coupling | Open | None | — | Stage coupling reduced by receipts; duplication remains | E02 onwards |
| D-29 (R-01) | Documentation overstates behaviour | Partly fixed | None | V11 | Portfolio and domain text not exhaustively re-reviewed | Each fix |
