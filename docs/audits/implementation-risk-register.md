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

## 7. E02 evidence and traceability

Sections 1–6 are earlier records, kept unchanged. This section records state at E02 exit.
Codes W1–W11 are defined in the
[E02 record](../milestones/enterprise/e02-energy-data-foundations.md#verification-evidence).
All E02 evidence is local; the changes have not run on GitHub. Unlisted risks and defects
are as stated in section 6.

### 7.1 New risks

| ID | Risk | L | I | Score | Mitigation | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| R-29 | NESO historical actuals contain later revisions and no vintage was found, so real-data backtests can look better than live use | 4 | 4 | 16 | Declare publication delay and revision limitation; archive retrievals with checksums from first approval | E03 |
| R-30 | NESO historic demand forecasts cover cardinal points only, with time bases described differently, so a half-hourly official benchmark is not available | 4 | 3 | 12 | Compare at cardinal points only after verifying time bases against files; keep naive baselines at all periods | E03 |

### 7.2 Risk status

| ID | Status at E02 | Regression test | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- |
| R-03 | Reduced | `test_energy_data.py::test_validator_rejects_each_injected_defect` | W2, W8 | E02 not yet run on GitHub; no analytical-validity gates | E03 |
| R-06 | Reduced | `test_reliability_fixtures.py::test_every_level_matches_hand_calculated_values` | W2, W8 | Aggregate DAX ASAI absent; DAX unexecuted | E13 |
| R-07 | Open | None | Documented in the data design | Synthetic forecast skill is built in | E03 |
| R-08 | Assessed; open | None | [Source assessment](../data/public-source-assessment.md) | No settled multi-year weather vintages; labelled substitutes only | E03 |
| R-09 | Reduced | `test_energy_time.py::test_as_of_selects_only_what_was_known_at_the_decision_time`<br>`test_energy_time.py::test_as_of_does_not_leak_a_later_revision_of_an_earlier_interval` | W2, W8 | Controls are not yet used by any forecasting path | E03 |
| R-11 | Open | None | W9 | One scenario per type per year (storms two); 165 interruptions | E04, E16 |
| R-12 | Unchanged | None | Data labelled fictional and simulated | No network physics | E05 |
| R-18 | Mitigated for E02 | None | ADR-011; no dependency added | Not resolved on CI Python locally; E03 will need review | E03 |
| R-20 | Monitored | None | E02 bounded; E03 not started | Ongoing | All |
| R-21 | Monitored | None | Behaviour changes listed in the E02 record | Breaking reliability changes | All |
| R-27 | Assessed; owner gate open | `test_energy_data.py::test_retrieval_evidence_requires_an_approved_source_and_complete_record`<br>`test_energy_data.py::test_no_external_source_is_approved_or_accessed` | W2, W8 | No external data retrieved; licence texts need rechecking at first use | E02 owner decision, E11 |

### 7.3 Audit findings

| ID (risk) | E02 status | Regression test | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- |
| D-04 (R-06) | Fixed | `test_data_integrity.py::test_legacy_outages_and_populations_are_consistent`<br>`test_data_integrity.py::test_legacy_generator_caps_simultaneous_interruptions_at_the_feeder_population`<br>`test_reliability_fixtures.py::test_concurrent_interruption_bounds`<br>`test_analytical_blockers.py::test_bad_reliability_inputs_still_block_the_default_profile` | W2, W7, W8 | Synthetic register; no customer identifiers | — |
| D-09 (R-06) | Fixed in analytics (period convention corrected at acceptance) | `test_reliability_fixtures.py::test_system_values_use_the_same_asai_definition_as_entities`<br>`test_reliability_periods.py::test_year_boundary_carry_out_and_carry_in`<br>`test_reliability_fixtures.py::test_meters_never_change_the_denominator` | W2, W7, W8 | Period CAIDI is not mean duration across boundaries; aggregate DAX ASAI blank | E13 |
| D-13 (R-07) | Partly addressed | `test_energy_data.py::test_ci_fixture_validates_and_cannot_be_used_as_a_benchmark` | W9 | Forecasting still uses legacy data; benchmark is synthetic | E03 |
| D-14 (R-11) | Unchanged; still blocking | `test_analytical_blockers.py::test_default_profile_blocks_consumers_but_not_forecasting` | W7, W8 | Not evaluable | E16 |
| D-18 (R-12) | Partly addressed | `test_energy_data.py::test_demand_and_generation_respond_to_a_full_feeder_interruption`<br>`test_energy_data.py::test_interruptions_never_exceed_customers_at_any_instant` | W2, W9 | Legacy telemetry incoherent; no losses, lines or power flow | E05 |
| D-19 (R-09) | Fixed | `test_energy_time.py::test_legacy_pipeline_is_correct_across_clock_changes`<br>`test_energy_time.py::test_periods_per_settlement_day` | W2, W8 | Settlement convention unverified against NESO files | — |
| D-24 (R-03) | Unchanged residual | None | — | Documented no-effect settings remain | E09 |
| D-25 (R-18) | Partly fixed (unchanged for legacy) | `test_energy_data.py::test_same_seed_gives_identical_files_and_another_seed_does_not` | W9 | Cross-platform identity unverified; constraints not hash-locked | E09 |
| D-28 (R-21) | Open | None | — | Timestamp parsing and concurrency logic shared where touched; other duplication remains | E03 onwards |

## 8. E02 acceptance corrections

This section records changes made at E02 acceptance review and supersedes section 7 where
they differ. Evidence codes refer to the final
[E02 record](../milestones/enterprise/e02-energy-data-foundations.md#verification-evidence).
All evidence is local.

### 8.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-31 | Verification overwrites a developer's ignored runtime data. **Occurred** early in E02 | 2 | 3 | 6 | Mitigated for verification commands: disposable by default; regression test `test_generated_artifacts.py::test_verification_scripts_leave_the_tree_they_are_run_from_unchanged` (W2, W8). L was higher before this change | The [incident](../milestones/enterprise/e02-energy-data-foundations.md#incident-runtime-folders-written-in-the-owners-tree) cannot be shown to have preserved earlier files. Run targets and direct module execution still write in place | Closed for verification; monitor |
| R-32 | Period KPIs are misread, especially CAIDI with carried-in or carried-out downtime, or presented as regulatory figures | 3 | 4 | 12 | Documented convention, carried-in columns, no compliance claim; reconciliation tests (W2) | Reporting does not surface the carried-in columns | E13 |
| R-33 | The 2025 test year is contaminated during development | 3 | 5 | 15 | Reserved by recorded owner decision; prior aggregate exposure disclosed in the E02 record | **Not enforced by code**; generator defined and summarised all years | E03 |

### 8.2 Updates to existing risks and findings

| ID | Update | Regression test | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- |
| R-04 | The E01 mitigation covered tests only; verification scripts could still write in place until now. See R-31 | `test_generated_artifacts.py::test_verification_scripts_leave_the_tree_they_are_run_from_unchanged`<br>`test_bicep_validation_status.py::test_validation_status_is_reported_honestly` | W2, W7, W8 | Writing targets remain by design; Bicep change unverified with real Azure CLI | — |
| R-06 | Corrected three period defects: whole-outage attribution, discarded carried-in outages, and multi-period system totals | `test_reliability_periods.py::test_periods_add_up_and_match_a_minute_by_minute_count`<br>`test_reliability_periods.py::test_zero_new_interruptions_with_carried_in_downtime`<br>`test_reliability_periods.py::test_loading_keeps_carried_in_outages_and_respects_half_open_edges`<br>`test_reliability_periods.py::test_clock_change_days_use_elapsed_time`<br>`test_reliability_periods.py::test_pipeline_daily_periods_reconcile_with_the_full_window` | W2, W8 | `monthly` is a 31-day step; daily periods are not UK local days; unequal final periods in trends; score uses new events for three components | E13, E16 |
| R-07 | Unchanged: forecasting continues on synthetic data while weather sources are deferred | None | None | Skill is built in | E03 |
| R-08 | Open: Open-Meteo, ERA5 and MIDAS deferred by owner | `test_energy_data.py::test_no_external_source_is_approved_or_accessed` | W2 | No approved public weather observations or forecast vintages | After E03 decision |
| R-18 | Standard library retained by owner decision | None | ADR-011 | Revisit for E03 | E03 |
| R-27 | NESO approved in principle only; others deferred | `test_energy_data.py::test_retrieval_evidence_requires_an_approved_source_and_complete_record` | W2, W8 | Exact licence unconfirmed; no download authorised | Before retrieval |
| R-29, R-30 | Unchanged; apply when NESO retrieval is authorised | None | None | As stated in 7.1 | E03 onwards |
| Generated artefacts | Benchmark, fixtures and runtime outputs are ignored; energy output restricted to the ignored directory | `test_generated_artifacts.py::test_generated_data_and_benchmark_files_are_ignored_by_git`<br>`test_generated_artifacts.py::test_energy_data_cannot_be_written_outside_the_ignored_directory` | W8, W9 | `git add -f` would override ignore rules | — |

## 9. E03A evidence and traceability

This section records state at E03A and supersedes earlier sections where they differ; they
are otherwise unchanged. Codes A1–A9 are defined in the
[E03A record](../milestones/enterprise/e03a-forecasting-design.md#validation-results). All
evidence is local. No model or baseline has been fitted or evaluated.

### 9.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-34 | Library defaults introduce random splits (histogram boosting early stopping, `RidgeCV` leave-one-out, shuffled folds) or preprocessing is fitted on later data | 3 | 5 | 15 | Prohibited in the design | No models exist yet, so **nothing enforces this**; E03B needs tests | E03B |
| R-35 | Feature choices reproduce generator formulae because the generator is known | 4 | 4 | 16 | Static import guard; predeclared bases and grids; disclosed | Cannot be removed; knowledge is not detectable by code | E03B |
| R-36 | Repeated use of 12 folds for tuning and selection makes development scores optimistic | 4 | 3 | 12 | Bounded grids, predeclared selection rule, frozen 2025 run | Thresholds are judgement; one validation year | E03B |
| R-37 | The single frozen fit used for 2025 behaves unlike monthly-refit development folds | 3 | 3 | 9 | Frozen diagnostic fold on 2024, reported but not used to select | Diagnostic fit has one year of training, the final fit two | E03B |
| R-38 | Newer numerical releases drop Python 3.11, so pins age without fixes | 3 | 3 | 9 | Upper bounds; review releases and security notices at adoption | Newer releases not reviewed | E03B, E09 |
| R-39 | Safeguards are bypassed by reading files directly or using scoring or label values as features | 3 | 5 | 15 | Single supported path; code review; repeat perturbation test on the real feature matrix | Not tamper-proof | E03B |

### 9.2 Updates to existing risks and findings

| ID | E03A update | Regression test | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- |
| R-07 | Open. Strong baselines, investigation trigger and claim limits specified | None | Design sections 11–12 | Skill is built in; no skill measured | E03B |
| R-09 | Reduced: point-in-time path for the new layer | `test_energy_forecasting_safeguards.py::test_changing_everything_unknown_at_the_origin_changes_no_input`<br>`test_energy_forecasting_safeguards.py::test_only_the_origin_vintage_is_used_with_no_fallback`<br>`test_energy_forecasting_safeguards.py::test_training_labels_must_be_published_by_the_fit_cutoff` | A2, A6, A7 | No feature matrix or fitted preprocessing uses it yet | E03B |
| R-18 | Dependency proposal prepared; nothing added | None | Design section 14 | 3.11 and Linux installation untested | E03B |
| R-33 | **Mitigated for the supported path:** reserved intervals refused by code | `test_energy_forecasting_safeguards.py::test_containers_and_views_refuse_the_reserved_year`<br>`test_energy_forecasting_safeguards.py::test_loading_drops_reserved_rows_before_parsing_their_values`<br>`test_energy_forecasting_safeguards.py::test_folds_cover_2024_once_in_order_without_reaching_2025` | A2, A6, A7 | Direct file reads bypass it; validation reads all years; aggregate 2025 statistics were previously inspected and the generator was read | Final evaluation |
| D-03, D-10, D-11 | Replacement **designed** (direct multi-step, purged labels, elapsed-time lags). Legacy defects remain contained and unchanged | Seasonal and label tests above | A2 | No new forecasting model exists | E03B |
| D-13, D-26 | Open | None | — | Nothing forecasts from the benchmark yet | E03B |

## 10. E03B evidence and traceability

This section records state at E03B and supersedes earlier sections where they differ; they
are otherwise unchanged. Evidence is in the
[E03B record](../milestones/enterprise/e03b-energy-forecasting.md). It is local only; the
changed workflow has not run on GitHub. Test files are `test_energy_forecasting_*.py`.

### 10.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-40 | A model family fails silently on zero-inflated targets. **Occurred:** solar boosting with absolute-error loss predicted zero everywhere in some folds; the selected solar day-ahead model met the necessary condition in four folds without failing | 4 | 4 | 16 | Open. Investigated and disclosed; protocol unchanged. **Owner gate** before 2025 | Why some zero-median fits survive is unknown; **no automatic degeneracy check** | Before E03C |
| R-41 | Saved boosting artefacts are pickle-based and can run code when loaded | 2 | 4 | 8 | Checksum verified before load; ridge stored as JSON; artefacts local and ignored | A checksum does not make an untrusted file safe | E09 |
| R-42 | Redistributing environments or images carries bundled-binary licence obligations | 2 | 3 | 6 | Recorded; nothing redistributed | Review before any container or package release | E09, E14 |
| R-43 | Experiment evidence is lost or cannot be tied to its inputs | 3 | 3 | 9 | Checksummed checkpoints, run manifest, copy under ignored `outputs/` | Not backed up; benchmark manifest and quality-report checksums are not in the run manifest; no consumer run receipt | E03C, E09 |

### 10.2 Updates to existing risks and findings

| ID | E03B update | Regression test | Residual limitation | Milestone |
| --- | --- | --- | --- | --- |
| R-07 | **Observed and investigated:** trigger fired for all solar and wind representatives; without forecast weather no region stayed below half the baseline MAE. Open | `test_energy_forecasting_selection.py::test_investigation_triggers_strictly_below_half` | Skill is built into the synthetic data; no real-world claim possible | Real-data step |
| R-09, R-39 | Reduced: perturbation gate on the real feature and fitting path, 48/48 model checks identical | `test_energy_forecasting_models.py::test_poisoning_the_unknown_changes_no_feature_preprocessing_fit_or_prediction`<br>`test_energy_forecasting_models.py::test_the_gate_fails_when_preprocessing_sees_the_future` | Not tamper-proof; gate covers two folds per technology | — |
| R-34 | Mitigated: early stopping disabled; random-splitting utilities rejected | `test_energy_forecasting_models.py::test_boosting_runs_every_iteration_without_a_validation_split`<br>`test_energy_forecasting_models.py::test_no_random_splitting_utility_is_imported_or_named` | The library draws a seeded subsample of training rows for bin edges | — |
| R-35 | Unchanged | None | Cannot be removed or detected by code | — |
| R-36 | Realised: 240 configurations tuned and selected on the same 12 folds | None | Development scores are optimistic | E03C |
| R-37 | Frozen diagnostic reported; for solar boosting it contradicts the monthly ladder because of R-40 | None | Final fit has two years of training, the diagnostic one | E03C |
| R-18 | Mitigated locally: five pins, no advisories reported on 2026-11-28, clean installs on 3.11 and 3.12 on macOS arm64, bundled licences reviewed | CI job `forecasting-install` (not yet run) | Linux unverified; not hash-locked; point-in-time advisory check | CI at commit, E09 |
| R-38 | Unchanged | None | Newer releases not adopted | E09 |
| R-33 | Held: no reserved interval trained on, evaluated or used to select | `test_energy_forecasting_models.py::test_the_reserved_year_cannot_be_prepared_trained_or_evaluated` | As in section 9.2 | E03C |
| D-03, D-10, D-11 | Replaced **in the new energy layer** by direct multi-step forecasting with purged labels and elapsed-time lags. Legacy defects remain contained | Perturbation and label tests above | The legacy pipeline is unchanged | — |
| D-13, D-26 | Partly addressed: the benchmark is now forecast and evaluated in the new layer | None | Synthetic only; legacy forecasting unchanged | E03 |

## 11. E03C-A evidence and traceability

This section records state at E03C-A and supersedes earlier sections where they differ;
they are otherwise unchanged. Evidence is in the
[E03C-A record](../milestones/enterprise/e03c-holdout-protocol.md). It is local, uses
invented data only and has not run on GitHub. **The 2025 holdout has not been opened.** Test
files are `test_energy_forecasting_holdout*.py`.

### 11.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-44 | A failed-fit rule stops a sound model (false positive). Ridge often forecasts below zero before clipping, and the zero-share limit has never met benchmark data | 3 | 4 | 12 | Open. The same rules run on training-origin forecasts at the frozen fit, before authorisation | Passing on 2023–2024 does not guarantee passing in 2025. A stop after opening consumes the attempt; any later threshold change is made after seeing 2025 inputs and forecasts and must be disclosed | E03C-B |
| R-45 | The authorisation or single-attempt gate is bypassed: a record written by someone other than the owner, a copied or new run directory, edited code with a new pin, or direct file reads | 2 | 5 | 10 | Record bound to protocol and receipt checksums; attempts claimed before access; changes visible in Git | Not authentication, not tamper-proof; the attempt record is per run directory | E03C-B, E09 |
| R-46 | A bad forecast passes every check, for example a plausible but biased or partly stale one | 3 | 4 | 12 | Checks target observed and named failure shapes; all baselines are reported | Checks are not a skill test and deliberately use no outcome | E03C-B |
| R-47 | The environment or benchmark differs between the frozen fit and the evaluation, or the regenerated benchmark does not match the pins | 2 | 3 | 6 | Receipt requires identical code, Python, platform, packages, threads and benchmark files; dataset checksums are pinned | Cross-platform generator identity is unverified; an operating-system update would require a new, disclosed fit | E03C-B |

### 11.2 Updates to existing risks and findings

| ID | E03C-A update | Regression test | Residual limitation | Milestone |
| --- | --- | --- | --- | --- |
| R-40 | Reduced for the evaluation: the owner replaced the fragile model with regional ridge, and predeclared checks stop all-zero productive output. The boosting failure itself is **not fixed or explained** | `test_energy_forecasting_holdout.py::test_the_e03b_failure_shape_is_caught`<br>`test_energy_forecasting_holdout.py::test_night_zeros_are_legitimate_and_reported` | Development MASE of the replacement is worse (0.363 against 0.325) | E03C-B |
| R-43 | Mitigated for the frozen run: the receipt records code, dependency, benchmark manifest, quality-report and frozen-artefact checksums, seeds and settings | `test_energy_forecasting_holdout.py::test_the_fit_writes_eighteen_models_and_a_complete_receipt`<br>`test_energy_forecasting_holdout.py::test_anything_changed_since_the_fit_keeps_the_holdout_closed` | The E03B run itself still lacks these; evidence is not backed up | E09 |
| R-33 | Held. A reserved-year route now exists, separate from unchanged development code, and needs authorisation for the benchmark | `test_energy_forecasting_holdout.py::test_no_reserved_value_can_change_the_frozen_fit`<br>`test_energy_forecasting_holdout.py::test_the_real_route_needs_authorisation_bound_to_the_receipt`<br>`test_energy_forecasting_holdout_access.py::test_the_real_holdout_is_closed_without_authorisation` | As R-45; earlier aggregate exposure of 2025 remains | E03C-B |
| R-09, R-39 | Reduced for evaluation: point-in-time rules reused unchanged; holdout containers cannot supply fitting statistics | `test_energy_forecasting_holdout.py::test_a_forecast_uses_only_what_its_origin_could_know`<br>`test_energy_forecasting_holdout.py::test_holdout_containers_cannot_supply_fitting` | Not tamper-proof; 2025 values are in memory as later origins' inputs | — |
| R-36 | Unchanged; no further tuning | None | Development scores remain optimistic | E03C-B |
| R-37 | Unchanged: one frozen fit, up to 12 months old | None | Measured only by the evaluation itself | E03C-B |
| R-41 | Not relevant to the frozen models: all are ridge JSON | `test_energy_forecasting_holdout.py::test_the_fit_writes_eighteen_models_and_a_complete_receipt` | Saved E03B boosting artefacts remain pickle-based | E09 |

## 12. E03C-A acceptance corrections

This section records state after the acceptance corrections and supersedes section 11 where
they differ. Evidence is local and uses invented data only. **The 2025 holdout has not been
opened**, and the frozen fit has not been run on the benchmark.

### 12.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-48 | The persistent attempt ledger is lost, moved or bypassed, so an earlier attempt is forgotten | 2 | 5 | 10 | Fixed per-user location; refuses unexpected content, numbering gaps and run directories it does not know | Local files the user can delete or edit; another account or machine starts empty; not backed up; advisory POSIX lock, unreliable on network file systems | E03C-B, E09 |
| R-49 | A development-only contributor mistakes `make quality-core` for the quality gate | 2 | 3 | 6 | The command states what it does not check; `make quality` and `make test-cov` require the extra; CI enforces full coverage | A bare `pytest --cov` without the extra still reports under 80% | E09 |

### 12.2 Updates to existing risks and findings

| ID | Update | Regression test | Residual limitation | Milestone |
| --- | --- | --- | --- | --- |
| R-44 | The owner **provisionally** retains the 5% limit, subject to validation on development data before holdout access: the frozen fit's health gate | `test_energy_forecasting_holdout.py::test_a_failed_fit_keeps_the_holdout_closed` | Not yet run on benchmark data; the validation is in-sample | E03C-B |
| R-45 | Reduced for **accidental** repetition: attempts are now counted outside run directories, by benchmark and protocol, across protocol versions, under a lock. This replaces section 11's "the attempt record is per run directory" | `test_energy_forecasting_holdout_access.py::test_concurrent_attempts_give_exactly_one_claim`<br>`test_energy_forecasting_holdout_access.py::test_a_killed_attempt_is_recorded_as_interrupted_and_stays_consumed`<br>`test_energy_forecasting_holdout_access.py::test_a_new_protocol_version_does_not_restart_the_count`<br>`test_energy_forecasting_holdout.py::test_a_fresh_copy_of_the_run_cannot_repeat_the_evaluation` | Deliberate bypass is unchanged: no authentication or tamper-evidence; see R-48 | E03C-B, E09 |

## 13. E03C-B1 evidence and traceability

This section records state at E03C-B1 and supersedes earlier sections where they differ;
they are otherwise unchanged. Evidence is in the
[E03C-B1 record](../milestones/enterprise/e03c-b1-frozen-fit.md). It is local. The frozen
fit has now run on the benchmark and passed. **The 2025 holdout has not been opened** and no
access was attempted. No source or test file changed, so no regression test is new.

### 13.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-50 | The frozen run cannot be evaluated because its environment, benchmark copy or run directory is lost. The interpreter and environment are in temporary storage; the run directory is not backed up | 3 | 3 | 9 | Open. **Owner gate** before E03C-B2. Exact benchmark copied into the run directory; environment fingerprint and checksums recorded | A lost run or changed platform needs a new, disclosed fit and receipt; a lost benchmark copy cannot be rebuilt with the same manifest checksum. Recreating the environment is untested and needs install approval | E03C-B2 |

### 13.2 Updates to existing risks and findings

| ID | E03C-B1 update | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- |
| R-44 | **Reduced.** No false positive: 72 of 72 out-of-fold task-folds, six stale-fit tasks and the in-sample health gate passed, with zero productive-period renewable zeros. The out-of-fold check adds to the in-sample validation. The 5% limit stays provisional until the owner decides | Safeguard results and fit health | The zero observations **cannot calibrate** the 5% value; 2025 false positives remain possible, and a stop after opening consumes the attempt | E03C-B2 |
| R-46 | Unchanged. Named fault shapes and E03B's real all-zero output were rejected | 108 fit faults, 60 forecast cases, 7 real failed folds | Plausible but wrong forecasts can still pass | E03C-B2 |
| R-47 | **Reduced for the benchmark:** E03B's exact build was reused, so regeneration is unnecessary if the copy survives. Receipt verified | Matching lineage checksums | Code, platform, package or thread changes still close the receipt; see R-50 | E03C-B2 |
| R-40 | Held for the frozen models: no all-zero or constant output. The boosting failure is still not fixed or explained | Safeguard results | As in section 11.2 | E03C-B2 |
| R-43 | E03B evidence and a backup both verified (763 of 763, identical). The frozen run has a receipt and checksums | Entry checks | The E03B backup shares the original's disk volume; the E03C-B1 run has no backup | E09 |
| R-48 | Unchanged. The ledger does not exist yet because no attempt has been made | Checked before and after | As in section 12.1 | E03C-B2 |
| R-33 | Held: nothing in 2025 was parsed, trained on or evaluated; labels were limited to values published by the cutoff | [Reserved-year statement](../milestones/enterprise/e03c-b1-frozen-fit.md#reserved-year-statement) | Whole-file checksums and CSV row splitting read 2025 bytes as text; the preserved benchmark copy contains 2025 | E03C-B2 |
| R-09, R-39 | Held: 701,208 training labels per target match values published by the cutoff | Fit validation | Not tamper-proof | — |
| R-18 | Unchanged: no dependency added | Environment fingerprint | Not hash-locked | E09 |

## 14. E03C-B2 evidence and traceability

This section records state after the single 2025 evaluation and supersedes earlier sections
where they differ; they are otherwise unchanged. Evidence is in the
[E03C-B2 record](../milestones/enterprise/e03c-b2-holdout-evaluation.md). It is local and
the data is synthetic. **Attempt 1 completed and is consumed.** No source or test file
changed, so no regression test is new.

### 14.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-51 | The memory supervisor raises `PermissionError` on macOS after stopping a process tree, losing exit code 9 and the resource record | 2 | 3 | 6 | **Fixed locally in [E03-M1](../milestones/enterprise/e03-m1-supervisor-reliability.md), after E03; uncommitted, not yet run in CI.** Previously seen in CI runs `46223668771` and `46265376042`; reproduced locally. One verified kill path; real refusals still raise; descendants are also stopped after a normal exit. After review, a `ps` failure keeps the original error and reports unverified cleanup (targeted tests only; full suites predate this). The path did not run in the E03C-B2 evaluation | Descendants that leave the process group escape; with `ps` failing, termination is attempted but unverified, and a refused signal can leave the group running. The frozen receipt records the old script, so it does not verify against this code | E03-M1 |
| R-52 | Reporting gaps limit diagnosis: no monthly results by region or monthly MAE, RMSE or bias, no monthly or paired net-demand results, no saved actuals or per-origin errors | 5 | 2 | 10 | **Accepted by the owner** before the attempt; disclosed | Cannot be filled without another read of 2025, which is not authorised. Future evaluators should save these inside the gate | E04 design |
| R-53 | Solar forecasts are positive at night, including after clipping, because post-processing removes negatives only | 5 | 2 | 10 | **Observed** in 2025: raw night values above zero at 14,982 of 24,510 day-ahead and 104,229 of 171,571 week-ahead points, up to 0.041 MW. No rule fails on them. Not changed | Physically inconsistent outputs, which also enter net demand. A night rule is a new model version that 2025 cannot assess untouched | E04 |

### 14.2 Updates to existing risks and findings

| ID | E03C-B2 update | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- |
| R-07 | **Open and decisive for any claim.** The frozen ridge beat all three baselines in all six tasks, on data whose weather-driven skill is built in | Evaluation results; E03B investigation | No evidence about real-world accuracy | E03 exit, real data |
| R-44 | No stop in 2025: all rules passed and there were no productive-period renewable zeros | `prediction_checks.json` | The 5% value remains uncalibrated | Closed for this evaluation |
| R-46 | Illustrated: forecasts with positive night solar values passed every rule (R-53). High demand was under-forecast | Evaluation results | Rules are not a skill or physics test | E04 |
| R-33 | 2025 was opened once, through the gate, after authorisation. **It is now spent** as an untouched holdout | Ledger claim and outcome | Later changes cannot be assessed on 2025 as unseen; earlier aggregate exposure remains | E04 design |
| R-36, R-37 | 2025 scores are close to the 2024 frozen diagnostic for the same ridge settings; wind is about 6% higher | Record comparison | Periods, training length and scales differ, so degradation is not isolated | E04 |
| R-40 | No all-zero or constant ridge output. The displaced boosting model has no 2025 score, so the override's accuracy effect is unknown | Safeguards | The boosting failure remains unexplained | — |
| R-45 | One owner-created record was validated and recorded with the claim. The assistant did not write it | Ledger claim | Still no authentication or tamper-evidence | E09 |
| R-47, R-50 | The evaluation ran with the fit's exact source, platform, packages, threads and benchmark. **R-50 no longer blocks the evaluation** | Gate log and receipt verification | Environment archive restore is untested; the live environment is in temporary storage | E09 |
| R-43, R-48 | The ledger now exists. Evaluation files and ledger are checksummed and backed up (66 of 66 verified) | Preservation table | **All backups share the originals' disk volume.** The ledger is still ordinary local files | Owner action, E09 |
| R-09, R-39 | The point-in-time audit found no read after its cutoff in 2025 | Lineage in `prediction_checks.json` | Not tamper-proof | — |
| R-18 | Unchanged: no dependency added or changed | Gate environment checks | Not hash-locked | E09 |

## 15. E04A evidence and traceability

This section records state at E04A (including the design correction) and supersedes
earlier sections where they differ. Evidence is in the
[E04A record](../milestones/enterprise/e04a-probabilistic-forecasting-design.md) and
[probabilistic design](../forecasting/enterprise-probabilistic-experimental-design.md).
Documentation only; **2025 and E04C corpora were not accessed or generated.** E04A is
**finalised** for commit; owner decisions D-E04-06 – D-E04-08 recorded in the design §14.

### 15.1 New risks

| ID | Risk | L | I | Score | Status and mitigation | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-54 | 2024 retrospective scores mistaken for independent holdout evidence | 4 | 4 | 16 | **Mitigated in design:** all 2024 tagged `RETROSPECTIVE_*`; exit only on E04C corpus | E03B point selection on all of 2024 irreversible | E04C |
| R-55 | Block conformal under-coverage when temporal dependence breaks exchangeability | 3 | 4 | 12 | **Mitigated in E04B.3:** block pools, finite-sample ranks, `CONFORMAL_BLOCK_DEPENDENCE` diagnostics; empirical coverage qualified per §2.4 | Finite-sample conformal validity not claimed | E04C-B |
| R-56 | Stochastic optimisers use scenarios without joint trajectory validity | 4 | 5 | 20 | §8.4 `dependence_validation_passed`; else `STOCHASTIC_OPT_NOT_APPROVED` | Marginal quantiles still usable with labels | E04C-B, E06 |
| R-60 | E04B starts before E04A commit or without hosted CI | 2 | 3 | 6 | **Closed by D-E04-06:** E04B only after E04A commit + green CI | Process | E04B |
| R-57 | Seven-quantile ridge QR exceeds 4 GB on week-ahead grids | 3 | 3 | 9 | **Partial (E04B.4):** matrix-in API, ≤3 penalties/τ, multistart+SLSQP certified pool with audit; production path O(n·p) only (stationarity LS (p+1)×n_free, no dense n×n); owner-approved SLSQP as **candidate** not verification reference; reference 63-cell grid uses **contract** tests not fixed acceptance counts; hosted Ubuntu/macOS observed **59–61/63** accepted (FP at ‖g‖₂≈0.025 boundary, e.g. `linear_2d` τ=0.25 λ=0.01); runner chunking + E04B.6 grid scale still open | Certificate count not portable across BLAS/OS; extreme τ/small λ may fail-closed; spike blind spot until E04B.5 runner | E04B.5, E04B.6 |
| R-58 | E04C corpus generated or scored without authorisation | 3 | 5 | 15 | **D-E04-08:** separate generation and evaluation authorisations; `prob-eval` ledger | Not tamper-proof | E04C-A, E04C-B |
| R-59 | Horizon-overlap purging omitted, inflating calibration on synthetic data | 3 | 4 | 12 | **Mitigated in E04B.1–B.4:** purging on RBI, conformal pools and QR training rows + tests | Sparse finest strata may still starve after block filter | E04B.6 |

### 15.2 Updates to existing risks and findings

| ID | E04A update | Regression test | Evidence | Residual limitation | Milestone |
| --- | --- | --- | --- | --- | --- |
| R-03 | M3 green on `5f6d93e` | None | CI `47336387186`, IaC `47336387431` | E04C validity pending | E04C-B |
| R-10 | Copula per region × lead day; §2.5 + §8.4 before stochastic E06; G7/G9 diagnostics | None | Design §2.5, §8 | System-wide trajectories not modeled | E04C-B, E05, E06 |
| R-11 | Extreme τ report-only on E04C | None | Design §11 | Small tails | E04C-B |
| R-33 | 2025 closed; E04C disjoint era designed | None | Design §4.4 | Generator knowledge remains | E04C |
| R-36 | Retrospective 2024 used only for uncertainty method freeze, not exit | None | Design §4.1 | Optimistic development scores | E04B |
| R-46, R-53 | Night mask, post-process coverage check, training-defined high-demand | **Partial (E04B.2–B.3):** night solar zero, coverage-shift diagnostic, conformal post-process path; high-demand strata reporting still open | `postprocess.py`, E04B.2/E04B.3 tests | High-demand pinball strata not wired to runners | E04B.6 |
| D-12 | Exit calibration on E04C only | None | Design §11 | Legacy emitters until E04B | E04C-B |
| R-52 | E04C protocol must save actuals and intervals at scoring | None | Design §4.6 | E03C-B2 2025 gaps permanent | E04C-A |
| R-45, R-48 | New `prob-eval` ledger; same bypass limits as E03C | None | Design §4.5 | Local files | E04C-A |
