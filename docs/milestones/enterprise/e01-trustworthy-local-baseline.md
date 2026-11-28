# E01: Trustworthy Local Baseline And Engineering Hardening

**Status: implemented locally; awaiting owner review, commit and a first CI run.**

Baseline: `e46d8a0` (E00, committed and pushed). No dependencies were installed, nothing
was deployed, no cloud service was used, and Bicep templates are unchanged. M1–M12
records are unchanged.

## Delivered

| Area | Change |
| --- | --- |
| Test isolation | Write guard over repository runtime and dashboard trees; isolated working directories; both repository-writing tests fixed; seeded-copy, one-at-a-time and reverse-order checks |
| Execution integrity | [Run receipts](../../operations/run-lineage-and-configuration.md); failure and staleness propagation; analytical blockers (exit 7); current-run-only consumers; referential closure; generator chronology fix |
| Reporting | Complete forecast, outage and monitoring fact keys; dimensions from their own assets; run status from receipts; cross-grain reconciliation; single-grain DAX with a tested Python reference; aggregate ASAI blank |
| Assistant | Exact allow-list; no `GROUNDED` status; exact entity matching; ranking, outage and methodology pathways disabled |
| Monitoring | Failed, blocked or stale runs are reported as failed or unavailable, never scored as healthy; WAPE unit and categorical drift threshold corrected |
| Reproducibility | Strict configuration; pinned-clock option; deterministic outage record order; `constraints.txt` |
| CI and validation | Behaviour checks; CI profile before and after tests; expected default-profile blocking; a skipped Bicep compilation exits 3 |
| Claims | Generated forecasting, outage, asset-health and reliability reports carry a `NOT VALIDATED` notice; unsupported statements about forecast intervals removed |

## Analytical blockers and limitations

A **blocker** means a stage cannot validly produce a result it exists to produce. A
**limitation** means a result is produced but is not validated.

| Blocker | Default profile | CI profile (`withhold`) | Unblocked by |
| --- | --- | --- | --- |
| Outages interrupt more customers than their feeder serves | Reliability exits 7; assistant and reporting refused | Affected KPIs withheld; stage status `COMPLETED_WITH_WITHHELD_RESULTS` | E02 |
| No outage events in a holdout split | Outage prediction exits 7; assistant and reporting refused | Marked not evaluable; same stage status | E16 |
| Multi-step forecasting is invalid | Configuration rejected | Configuration rejected | E03 |

`analytical_blocker_policy` defaults to `fail`. `withhold` is rejected outside the `ci`
profile. **A successful CI profile shows pipeline mechanics only.**

Forecasting requires only ingestion, so the outage and reliability blockers do not stop it.
They do stop reporting and the assistant in the default profile. Reporting will stay blocked
there until **both** E02 and E16 are done, because its configuration includes outage
prediction. Whether reporting should instead be able to exclude outage prediction is an
owner decision for E02.

Entity ASAI inconsistency (D-09) is treated as a limitation: aggregate DAX ASAI is blank,
while entity-level ASAI values are still produced where a run is not blocked.

## Unvalidated analytical capabilities

None of these is validated for decisions, even where its stage completes:

- **Demand forecasting:** one-step only; skill not demonstrated; intervals uncalibrated.
- **Outage-risk prediction:** not evaluable; PR-AUC and some features are wrong.
- **Asset health and maintenance priority:** unvalidated heuristic.
- **Reliability KPIs and score:** observed meters stand in for customers; ASAI unresolved.
- **Monitoring and drift:** no baselines; forecast and outage checks read one entity.
- **Assistant:** contained, not operationally validated; quotes are not verified.
- **Reporting measures:** DAX never executed.
- **Synthetic data:** not physically coherent; no network model.
- **Azure blueprint:** not compiled in this environment; not deployable as designed.

See [known limitations](../../known-limitations.md).

## Defect disposition

Full per-defect and per-risk traceability, including regression tests, evidence, residual
limitations and milestones, is in
[risk register section 6](../../audits/implementation-risk-register.md#6-e01-evidence-and-traceability).

| Disposition | Defects |
| --- | --- |
| Fixed | D-05, D-06, D-07, D-08 |
| Contained or failing closed; design still open | D-01, D-02, D-03, D-04, D-10, D-11, D-12, D-14 |
| Partly fixed | D-16, D-17, D-20, D-22, D-24, D-25, D-27, D-29 |
| Open | D-09, D-13, D-15, D-18, D-19, D-21, D-23, D-26, D-28 |

D-05 is fixed in the sense that the ingestion and duplicate-key failures are gone. The
default profile now stops at the analytical blockers instead.

The E00 roadmap proposal also listed DST (D-19), PR-AUC (D-15), voltage bounds (D-16) and
all-entity monitoring (D-20) under E01. The approved scope did not include them. D-19 is
assigned to E02, D-15 and the rest of D-16 to E16, and the rest of D-20 to E09.

## Verification evidence

Local run, CPython 3.12.8, ruff 0.16.4, mypy 1.16.1, pytest 8.4.1.

| Code | Check | Result |
| --- | --- | --- |
| V1 | Ruff lint, Ruff format, strict mypy | Passed; 340 files formatted; 139 source files type-checked |
| V2 | pytest with coverage | 193 passed; 88.01% (threshold unchanged at 80%) |
| V3 | Reverse order | 193 passed |
| V4 | Isolation | Seeded copy: 35 runtime files unchanged (188 passed, 5 skipped by design). Populated CI run: 160 runtime and dashboard files, 0 changed |
| V5 | Each test alone, with seeded CI data | 193 run, 0 failed |
| V6 | CI profile before tests, tests, CI profile again | All stages exit 0 both times; reporting 21 tables, 346 rows both times; tracked files unchanged; no unignored files |
| V7 | Default profile | Generation, ingestion, forecasting, asset health, monitoring exit 0; outage and reliability exit 7; assistant and reporting exit 6; no reporting outputs |
| V8 | Defect reintroduced or safeguard removed, in disposable copies | 16 of 16 caught by tests |
| V9 | `verify_pipeline_integrity.py` | CI: receipts, references, reporting keys and grains, assistant refusal and unknown entities, failure propagation passed. Default: receipts, references, blockers and propagation passed |
| V10 | Bicep | **Not validated.** `validate_bicep.sh` exit 3, `SKIPPED_TOOL_UNAVAILABLE`. Static text checks: 5 passed |
| V11 | Repository checker, links, history | Checker passed; no broken relative links; M1–M12 records and `infra/bicep` unchanged |

## Not verified

- GitHub Actions has not run either changed workflow.
- CI uses CPython 3.11 on Linux; neither it nor `constraints.txt` resolution there was tested.
- DAX was not executed.
- Bicep was not compiled or linted. Tests of the validation script use a stand-in `az`
  to test **status reporting only**.

## Handoff

- All E01 changes are uncommitted in the working tree; the owner performs Git operations.
- To re-verify: `make quality test-reverse verify-test-isolation verify-test-independence`,
  then in a clean checkout `make run-ci-profile verify-integrity-ci`, and in another
  `make verify-default-profile verify-integrity-local`.
- E02 has not started. Before it: confirm CI passes, then decide dependencies, public data
  sources and licences, geography, resolution, network level, and the reporting question
  above.
