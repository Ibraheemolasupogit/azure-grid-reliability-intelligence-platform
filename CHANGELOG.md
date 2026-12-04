# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased] - E04B.2 residual prediction intervals (local, uncommitted)

### Added

- RBI residual extraction (`ORIGIN_OUT_OF_SAMPLE` only), purged calibration pools with
  starvation merges, empirical central 50/80/90% intervals, interval baselines (persistence,
  seasonal-naive, climatology), physical post-processing and `PREPROCESS_COVERAGE_SHIFT`
  diagnostics, pinball / coverage / width / Winkler metrics (stdlib-only).
- [E04B.2 milestone record](docs/milestones/enterprise/e04b.2-residual-prediction-intervals.md).

### Changed

- Enterprise roadmap E04B.2 row; risk register R-59/R-46/R-53; forecasting documentation index.

## [Released] - E04B.1 probabilistic contracts

### Added

- `grid_reliability.energy.forecasting.probabilistic`: marginal forecast contracts (demand,
  solar, wind, derived net demand), approved quantile and central-interval schemas,
  retrospective partition labels, horizon-overlap purging, schema validation, and fail-closed
  E04C / 2025 access guards; 4 GB memory constants in `supervisor_budget.py` (no NumPy).
- [E04B.1 milestone record](docs/milestones/enterprise/e04b.1-probabilistic-contracts.md).

### Changed

- Enterprise roadmap E04 steps; risk register R-59 mitigation; forecasting documentation index.

## [Released] - E04A probabilistic experimental design

### Added

- Probabilistic forecasting experimental design: **retrospective evidence** (E03 seed
  2023–2024) vs **controlled evaluation** (seed `20260402`, E04C); RBI baseline; block
  conformal primary candidate; ridge QR on seven quantiles; dual E04C authorisations;
  conformal temporal-dependence and copula trajectory limitations; dependence validation
  before stochastic optimisation.
- [E04A milestone record](docs/milestones/enterprise/e04a-probabilistic-forecasting-design.md)
  (commit `e6d8908`).

### Changed

- E03-M3 complete at `5f6d93e`; enterprise roadmap and risk register §15 updated.
- Owner decisions D-E04-06 – D-E04-08 recorded (E04B after E04A commit + CI; E04C-A pins;
  separate generation vs evaluation authorisation).

## [Released] - E03C-A frozen holdout protocol and evaluation readiness

### Added

- Pinned 2025 evaluation protocol, run receipt, failed-fit stop rules, authorised
  reserved-year access separate from development access, paired comparisons with
  origin-level uncertainty, and a memory-limited runner. Tested on invented data only.
  **2025 has not been evaluated.**
- Persistent holdout attempt ledger outside run directories, with a per-benchmark lock;
  failed and interrupted attempts are recorded and consumed. Local safeguard only.
- `make quality-core` for development-only installs (not the quality gate).

### Changed

- For the 2025 evaluation only, regional ridge replaces the E03B solar day-ahead
  selection (gradient boosting): decided after development and before any 2025
  evaluation. E03B evidence and sources are unchanged.
- `make quality` and `make test-cov` now require the pinned forecasting extra and forbid
  skipping its tests. The 80% coverage threshold and measured code are unchanged.

## E03B multi-horizon forecasting and development evaluation

### Added

- Optional `forecasting` extra (NumPy, scikit-learn and their requirements, pinned) and a
  CI installation job.
- Baselines, point-in-time features, ridge and gradient boosting, selection rule,
  checkpointed experiment CLI with a memory limit, and results for 2023-2024 on synthetic
  data. 2025 not evaluated; no prediction intervals.

### Known issue

- Solar gradient boosting with the registered absolute-error loss fails in some training
  windows; see the E03B record.

## E03A forecasting experimental design

### Added

- Experimental design for day-ahead and week-ahead forecasting on the synthetic benchmark.
- `grid_reliability.energy.forecasting`: origins, splits, reserved-2025 guard,
  point-in-time views, development-only benchmark loader and metric definitions, with
  tests. No model or baseline; no new dependency. The legacy pipeline is unchanged.

## E02 energy data foundations

### Added

- Versioned 30-minute energy contracts, settlement-period handling, as-of and join
  safeguards, source register, dataset manifests, allocation labelling and validation.
- Seeded synthetic energy data with separate CI fixture and analytical benchmark.
- Legacy `customer_populations` dataset and contract.
- Public data source and licence assessment (no data retrieved).

### Changed

- **Breaking:** reliability denominators come from the customer register;
  `observed_smart_meters` is rejected; reliability schema `8.0.0`.
- **Breaking:** one ASAI definition, `1 - SAIDI / period`.
- **Breaking:** reliability downtime is divided by actual period overlap, including
  carried-in downtime; incidence counts where an interruption starts. New carried-in and
  carried-out columns.
- **Breaking:** verification commands run in disposable copies by default;
  `inspect-integrity-*` reads an existing run.
- **Breaking:** timestamps without an offset are rejected by ingestion and reliability.
- The default profile now stops only at the outage-evaluation blocker.

### Fixed

- Interruptions can no longer exceed the feeder population, singly or simultaneously.
- Clock changes no longer duplicate or skip generated intervals.
- Carried-in outages are no longer dropped, and multi-period system totals no longer count
  populations once per period.
- Bicep validation no longer writes or deletes `infra/bicep/main.json`.

## E01 trustworthy local baseline

### Changed (breaking)

- Pipeline stages require current, successful upstream run receipts and exit 6 when blocked.
- Outage prediction and reliability exit 7 on unresolved analytical blockers, so the default
  profile no longer completes. Only the CI profile may withhold results and continue.
- `make validate-iac` exits 3, instead of 0, when Bicep cannot be compiled.
- Forecasting accepts only one-step-ahead horizons; the default profile no longer forecasts 4 steps.
- The assistant accepts only an allow-list of requests and never reports a response as grounded.
- Unknown and unimplemented configuration settings are rejected; monitoring drift and WAPE
  threshold keys were renamed.
- Reliability KPIs are withheld when an outage interrupts more customers than its feeder serves.

### Fixed

- Tests no longer write into the repository or depend on execution order.
- Monitoring no longer reports unreadable reliability or asset-health runs as healthy.
- Default-profile ingestion and duplicate-key failures; reporting keys, feeder and substation dimensions,
  referential closure after quarantine and reliability grain aggregation are corrected.

## [0.12.0] - 2026-07-06

### Added

- Milestone 12 portfolio polish, reviewer guidance, interview documentation, documentation indexes, and final deliverables summary.
- Repository polish verification script and unit test coverage for required docs, diagrams, Makefile targets, runtime artifact hygiene, overclaim phrases, obvious secrets, and Markdown links.
- `portfolio-check` Makefile target for high-level final QA.

### Changed

- Reworked the root README into a concise interview-ready landing page with explicit local-first, synthetic data, Azure blueprint, and not deployed boundaries.
- Updated the milestone roadmap to show all 12 milestones complete with honest scope notes.

## [0.1.0] - 2026-06-28

### Added

- Milestone 1 repository foundation and architecture scaffold.
- Python package structure under `src/grid_reliability`.
- Shared configuration, path, logging, metadata, and exception utilities.
- Architecture, governance, operations, and roadmap documentation.
- Mermaid architecture diagrams.
- Baseline tests and GitHub Actions CI.
