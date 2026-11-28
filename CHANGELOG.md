# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased] - E01 trustworthy local baseline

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
