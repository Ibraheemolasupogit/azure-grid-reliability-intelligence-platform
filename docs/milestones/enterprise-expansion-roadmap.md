# Enterprise Expansion Roadmap

Proposed expansion into an Enterprise Energy, Grid and Power Systems Intelligence Platform.
E00–E02 are complete ([E01 record](enterprise/e01-trustworthy-local-baseline.md), commit
`4ef8c10`; [E02 record](enterprise/e02-energy-data-foundations.md), commit `a053e82`, for
which the owner reports both workflows passed). E03A is complete (commit `1d79590`, both
workflows passed; [record](enterprise/e03a-forecasting-design.md)). E03B is complete
(commit `b40d1cf`; the owner reports both workflows and all four forecasting matrix
environments passed; [record](enterprise/e03b-energy-forecasting.md)). E03C-A is complete
(commit `93d0a3a`; the owner reports both workflows and all seven CI jobs passed;
[record](enterprise/e03c-holdout-protocol.md)). E03C-B1, the frozen fit, is committed as
`7948101` ([record](enterprise/e03c-b1-frozen-fit.md); both workflows passed, CI on its
second attempt). E03C-B2, the single 2025 evaluation on synthetic data, completed on
attempt 1 ([record](enterprise/e03c-b2-holdout-evaluation.md)). E03 is complete (`c7e3299`;
the owner reports both workflows passed). E03-M1 supervisor reliability is on `main`
(`b97f3c3`). E03-M2A documented CI bottlenecks ([record](enterprise/e03-m2a-ci-performance-investigation.md));
E03-M2B parallel quality gates are **complete** at `ac2044b` ([record](enterprise/e03-m2b-parallel-ci-quality-gates.md));
post-close-out CI on `81588a1` passed all ten jobs on attempt 1 in **40 min 11 s** (run
`47325057144`). **E03-M3** Actions modernisation is **complete** at `5f6d93e`
([record](enterprise/e03-m3-github-actions-modernisation.md)); CI `47336387186` and IaC
`47336387431` passed on attempt 1. **E04A** is **committed** at `e6d8908`
([record](enterprise/e04a-probabilistic-forecasting-design.md)); owner reports CI and IaC passed on
attempt 1. **E04B.1** contracts and leakage safeguards are on `main` at **`d0988b4`**
([record](enterprise/e04b.1-probabilistic-contracts.md)). **E04B.2** RBI is on `main` at
**`7ec1323`** ([record](enterprise/e04b.2-residual-prediction-intervals.md)). **E04B.3** block
conformal is on `main` at **`04f1a0a`**
([record](enterprise/e04b.3-block-conformal-prediction.md); CI/IaC passed on attempt 1).
**E04B.4** ridge quantile regression is **owner-approved locally** (L-BFGS-B multistart + SLSQP certified candidate pool)
([record](enterprise/e04b.4-ridge-quantile-regression.md)); E04B.5 copula scenarios implemented locally ([record](enterprise/e04b.5-gaussian-copula-scenarios.md)); **awaiting owner review**. **E04B.6 checkpoint CLOSED** — integration complete on working tree; bounded preflight evidence recorded; **statistical feasibility + full retrospective BLOCKED** ([record](enterprise/e04b.6-retrospective-integration.md)).
started.

## Owner decisions (recorded at E02 approval)

- Great Britain; 30-minute primary interval; region → substation → feeder.
- Public historical demand and weather with a fictional simulated distribution network.
- Primary forecasting horizon week-ahead, with day-ahead evaluation.
- Azure primary, GCP targeted secondary, AWS optional; repository name retained.
- Future partial reporting is approved in principle: unavailable components excluded and
  clearly identified. Full-platform reporting remains strict. Not yet implemented.

At E02 acceptance:

- NESO historical demand and forecast archives are approved **in principle**; exact licence
  confirmation and separate download authorisation are still required.
- MIDAS registration, Open-Meteo and ERA5 are deferred.
- The 30-minute interval applies only to the new energy layer; the legacy hourly pipeline
  is preserved.
- The standard-library implementation is retained.
- **2025 is reserved as the untouched forecasting test year.**

## Owner decisions (recorded at E01 approval)

- Original M1–M12 implementation and history are preserved; no repository rename yet.
- Outage-prediction and asset-health rebuilds (E16) are **mandatory later**, and must not
  block the primary forecasting and optimisation workflow.
- Azure remains the primary cloud. Targeted GCP (E15) is a **mandatory later** objective,
  subject to budget and explicit deployment approval. AWS remains optional.
- Preferred future data strategy: public demand and weather data with simulated networks.

The completed M1–M12 [roadmap](roadmap.md) and milestone records are preserved unchanged. E
milestones are a new sequence that builds on them. Defect IDs refer to the
[E00 baseline](../audits/energy-platform-e00-baseline.md); see also the
[gap analysis](../audits/energy-platform-gap-analysis.md),
[reuse matrix](../audits/existing-capability-reuse-matrix.md) and
[risk register](../audits/implementation-risk-register.md).

## 1. Principles

1. Correctness before capability.
2. One bounded milestone at a time, with owner review at every exit.
3. Thin end-to-end flagship before breadth.
4. Exit criteria are behavioural evidence, not file existence.
5. Every output states its data provenance: observed, simulated or assumed.
6. Human review only; no actuation path.
7. Optional extensions never block a mandatory exit.

## 2. Classification

| Class | Milestones | Meaning |
| --- | --- | --- |
| Mandatory: flagship core | E01–E08 | Required for the primary workflow |
| Mandatory: platform | E09, E13 | Required to operate and show the flagship |
| Mandatory: priority extensions | E10, E11, E12, E14 | Named owner priorities; start only after E08 |
| Mandatory: later, non-blocking | E15, E16 | Required, but never a dependency of the flagship |
| Optional | AWS and every "optional" bullet | Needs a separate owner decision |

E14 and E15 are mandatory, but **each cloud authentication, what-if or deployment action
still needs explicit owner approval**, and E15 is also subject to budget.

## 3. Dependency graph

```mermaid
flowchart LR
    E00["E00 Audit"] --> E01["E01 Trust baseline"]
    E01 --> E02["E02 Data and contracts"]
    E02 --> E03["E03 Week-ahead forecast"]
    E03 --> E04["E04 Probabilistic"]
    E02 --> E05["E05 Network model"]
    E04 --> E05
    E05 --> E06["E06 Flexibility optimisation"]
    E06 --> E07["E07 Economics"]
    E07 --> E08["E08 Governed recommendation"]
    E08 --> E09["E09 MLOps and serving"]
    E06 --> E10["E10 Battery and EV"]
    E07 --> E11["E11 Market intelligence"]
    E08 --> E12["E12 Governed agentic AI"]
    E09 --> E12
    E08 --> E13["E13 Dashboards"]
    E09 --> E13
    E09 --> E14["E14 Controlled Azure"]
    E14 -.-> E15["E15 Targeted GCP"]
    E08 -.-> E16["E16 Outage and asset rebuild"]
```

E05 network construction and power-flow verification can begin once E02 contracts exist.
Its probabilistic assessment cannot exit before E04.

## 4. Milestones

### E00: Independent audit and gap analysis

**Status: complete, awaiting owner review.** Documentation only.

### E01: Trust baseline

**Status: complete.** The approved scope differs from the text
below, which is the E00 proposal; see the [E01 record](enterprise/e01-trustworthy-local-baseline.md).

**Objective:** make the existing local workflow hermetic, gated, runnable and honest, without
adding any new capability.

**Credits:** all existing scaffolding, validation, manifests, CI.

**In scope:**

1. Hermetic tests: no test reads or writes the real `data/`, `outputs/` or `reports/`; fix
   the order-dependent CLI test; add a guard for this (D-06).
2. Default local profile completes: fix inspection chronology in the generator; add horizon
   to the forecast fact key and `source_run_id` to the monitoring fact key (D-05, D-17).
3. Referential closure after quarantine, and a status gate so downstream stages refuse failed
   ingestion, including stale interim files (D-07, D-08).
4. Contained correctness fixes with regression tests: DST (D-19), PR-AUC and metric pooling
   (D-15), nominal-voltage bounds and chronological ordering (first two parts of D-16),
   monitoring units, per-metric thresholds and all-entity evaluation (D-20), feeder and
   substation dimensions (D-17).
5. Implement or reject inert configuration keys (D-24); separate wall-clock run metadata from
   deterministic data content; add a lock file using **existing** dependencies (D-25). If
   generating one needs a new tool, ask the owner first.
6. CI: run the default profile; run tests before and after the pipeline; add semantic
   invariants (D-27).
7. Containment and honesty: add a known-limitations notice linking this audit; correct
   overstated claims (D-29). Mark assistant output as unverified, with safety and grounding
   not fit for reliance; stop it emitting `GROUNDED` when a named entity is not in evidence.
   This is containment, **not** a safety fix.

**Explicitly excluded:** new models, new dependencies, week-ahead forecasting, interval
recalibration, multi-horizon redesign (D-03, D-10, D-11 are replaced in E03), reliability
population redesign (D-04, D-09 are E02), assistant redesign, reporting measure redesign, Bicep
changes, cloud access.

Until E02 and E03, multi-horizon forecasts, intervals and reliability KPIs must be labelled
**not valid**.

**Exit criteria:**

- Default and `ci` profiles both exit 0 for all nine stages, in clean clones, with tests run
  before and after.
- The full suite passes in reversed order and each previously dependent test passes alone.
- Hashes of pre-existing runtime files are unchanged after `pytest`.
- Zero orphan references in accepted interim data.
- A failed-ingestion fixture proves downstream refusal.
- Each fixed defect has a regression test that fails on `84b9c7d`.
- Repeated runs produce identical analytical data content.

**Size guard:** if item 4 or 7 grows beyond contained fixes, move the remainder to its owning
milestone and record why.

### E02: Energy data foundation and contracts

**Status: complete** (commit `a053e82`; [record](enterprise/e02-energy-data-foundations.md)).
Delivered with synthetic data only. Public data retrieval was **not** performed and needs
approval, so the "multi-year demand and weather" and forecast-vintage items are met by a
synthetic benchmark and labelled substitutes. Real-data ingestion and its sufficiency
report remain outstanding. Run lineage for energy datasets is designed, not implemented.
The text below is the original proposal.

- **Depends:** E01. **Decided:** hybrid public and simulated data. **Owner decisions still
  needed:** dependency set, source licences.
- **Also carries:** daylight-saving handling (D-19).
- **Mandatory:** versioned contracts with units, interval and sign conventions and
  valid/issued/available times; multi-year DST-correct demand and weather; forecast vintages
  or a declared substitute; solar and wind inputs; customer population source and physical
  invariants, with the reliability denominator, ASAI and window corrections (D-04, D-09);
  energy-consistent hierarchy (D-18); run-lineage design; dependency decision record.
- **Optional:** additional regions or public sources.
- **Exit:** invariant and availability-time tests pass; provenance and sufficiency report.

### E03: Week-ahead demand and renewable forecasting

- **Depends:** E02. Starts on the synthetic benchmark; 30-minute week-ahead with day-ahead
  evaluation. Development uses 2023–2024 only; 2025 is the reserved test year. Real-data evaluation needs source approval and new ingestion code. NESO
  historical actuals include later revisions, and its demand forecast archives cover
  cardinal points only.
- **Mandatory:** issue-time-defined 7-day forecasts; weekly seasonal-naive and persistence
  baselines; leakage-safe features; multi-origin, multi-season backtest; untouched holdout;
  solar, wind and net-demand forecasts; reloadable model artefacts and basic experiment
  records (resolves D-03, D-10, D-11, D-26).
- **Optional:** hierarchy reconciliation; further model families.
- **Exit:** future-perturbation leakage test; skill over baselines by horizon with
  uncertainty, or an honest negative result.

E03 is delivered in separately reviewed steps. The list above is the exit for all of E03.

| Step | Scope | Status |
| --- | --- | --- |
| E03A | [Experimental design](../forecasting/enterprise-experimental-design.md), splits, point-in-time safeguards, metric definitions, dependency proposal. No models | Complete, commit `1d79590` ([record](enterprise/e03a-forecasting-design.md)) |
| E03B | Baselines, features, ridge and gradient boosting, regional versus pooled comparison, development folds on 2023–2024 only, artefacts and run records | Complete, commit `b40d1cf` ([record](enterprise/e03b-energy-forecasting.md)) |
| E03C-A | Frozen protocol, run receipt, failed-fit checks, controlled access, persistent attempt ledger, quality-command contract; invented data only | Complete, commit `93d0a3a` ([record](enterprise/e03c-holdout-protocol.md)) |
| E03C-B1 | Frozen fit on 2023–2024 and pre-holdout threshold validation | Complete, commit `7948101` ([record](enterprise/e03c-b1-frozen-fit.md)) |
| E03C-B2 | The single authorised 2025 evaluation | Attempt 1 completed and consumed; complete, commit `c7e3299` ([record](enterprise/e03c-b2-holdout-evaluation.md)) |
| E03-M1 | Forecasting supervisor reliability (R-51); a later code version than the E03 evidence | Complete on `main`, `b97f3c3` ([record](enterprise/e03-m1-supervisor-reliability.md)) |
| E03-M2A | CI performance investigation; no implementation | Complete ([record](enterprise/e03-m2a-ci-performance-investigation.md)) |
| E03-M2B | Parallel CI quality gates (Rank 1 from M2A); four jobs replace one sequential job | Complete, `ac2044b`; functional acceptance; 43% on `47161765924` attempt 1; all-green **40 min 11 s** on `47325057144` (**29.9%** vs sequential ref); 50% target not met ([record](enterprise/e03-m2b-parallel-ci-quality-gates.md)) |
| E03-M3 | GitHub Actions modernisation (`checkout`/`setup-python` Node 24); no gate changes | Complete, `5f6d93e`; CI `47336387186` 10/10 attempt 1, **40 min 36 s**; IaC `47336387431` attempt 1, 28 s ([record](enterprise/e03-m3-github-actions-modernisation.md)) |

### E04: Probabilistic forecasting and calibration

- **Depends:** E03. **E03 2025 holdout is consumed and closed.** All **2023–2024** work is
  **retrospective development/calibration evidence** only. E04 exit uses a **separate
  seeded evaluation corpus** (proposed seed `20260402`) under **E04C** with owner
  authorisation ([E04A design](../forecasting/enterprise-probabilistic-experimental-design.md)).
- **Mandatory:** RBI baseline; block conformal primary candidate; ridge quantile regression
  challenger; rolling ridge location; pinball, coverage, width, Winkler and calibration
  diagnostics; training-defined high-demand strata; joint scenarios (resolves D-12).
- **Optional:** CRPS; boosting for QR (deferred); Bayesian methods.
- **Exit:** gates G1–G8 on **authorised E04C-B evaluation** only, or
  `CALIBRATION_NOT_ACHIEVED`. E04B does **not** trigger holdout access.

| Step | Scope | Status |
| --- | --- | --- |
| E04A | [Probabilistic experimental design](../forecasting/enterprise-probabilistic-experimental-design.md): retrospective vs controlled evaluation, methods, gates, limitations | Complete, commit `e6d8908` ([record](enterprise/e04a-probabilistic-forecasting-design.md)) |
| E04B.1 | Typed probabilistic contracts, partitions, purging, schema validation, access guards | Complete, `d0988b4` ([record](enterprise/e04b.1-probabilistic-contracts.md)) |
| E04B.2 | RBI, calibration pools, interval baselines, post-process, probabilistic metrics | Complete, `7ec1323` ([record](enterprise/e04b.2-residual-prediction-intervals.md)) |
| E04B.3 | Block conformal, finite-sample quantile ranks, block dependence diagnostics | Complete, `04f1a0a` ([record](enterprise/e04b.3-block-conformal-prediction.md)) |
| E04B.4 | Ridge quantile regression (7 τ, L2 pinball, isotonic correction) | Owner-approved locally; certified candidate audit + 60/63 reference grid ([record](enterprise/e04b.4-ridge-quantile-regression.md)) |
| E04B.5 | Gaussian copula scenarios (S=200), dependence estimation, diagnostics, streaming | Implemented locally; awaiting owner review ([record](enterprise/e04b.5-gaussian-copula-scenarios.md)) |
| E04B.6 | Retrospective runner, method selection, receipts, preflight | Implemented locally; preflight only ([record](enterprise/e04b.6-retrospective-integration.md)) |
| E04B.7+ | Full D/C/R benchmark, method-freeze receipt on pinned benchmark | Awaiting E04B.6 preflight approval |
| E04C-A | Pin seed `20260402`, calendar, warm-up, generator; protocol; dual authorisation contract | Not started |
| E04C-B | Owner **evaluation** authorisation; single scored pass | Not authorised |

### E05: Simulated network model and constraint assessment

- **Depends:** E02 contracts; E04 for exit.
- **Mandatory:** documented radial network; load and generation mapping; AC power flow;
  thermal and voltage limits; scenario-based breach probability and magnitude; convergence
  handling.
- **Optional:** unbalanced three-phase; outage contingencies.
- **Exit:** reference cases match within declared tolerances. Described as simulated only.

### E06: Flexibility procurement optimisation

- **Depends:** E05.
- **Mandatory:** flexibility offer model; constrained optimisation under scenarios; rebound,
  availability, duration and non-delivery treatment; AC verification; solver diagnostics;
  do-nothing and heuristic baselines.
- **Optional:** stochastic, robust or chance-constrained variants.
- **Exit:** hand-checkable cases; no accepted schedule breaches limits in verification;
  infeasibility is reported rather than masked.

### E07: Economic evaluation

- **Depends:** E06.
- **Mandatory:** versioned assumptions; cost and avoided-cost comparison; risk measures;
  sensitivity and break-even; out-of-sample realised evaluation against actuals.
- **Optional:** portfolio or multi-year investment-deferral analysis.
- **Exit:** every value traces to assumptions and runs.

### E08: Governed recommendation and flagship integration

- **Depends:** E07.
- **Mandatory:** typed recommendation record with evidence lineage, uncertainty,
  alternatives, limitations and expiry; abstention rules; reviewer approve/reject audit;
  deterministic explanation from structured results; replacement or removal from the flagship
  path of the current safety and grounding logic (D-01, D-02); one-command end-to-end run.
- **Optional:** natural-language querying.
- **Exit:** end-to-end acceptance scenarios covering no constraint, feasible procurement,
  infeasible and insufficient evidence. No actuation interface.

### E09: Production MLOps and model serving

- **Depends:** E08 (basic tracking starts in E03).
- **Mandatory:** registry and promotion gates; batch orchestration; containerised local
  serving with schema validation; baselines and promotion process; actuals-joined point and
  calibration monitoring (D-20, D-21); rollback; threat-model update.
- **Optional:** online serving at scale; shadow deployment.
- **Exit:** reproducible train–register–promote–serve–rollback demonstration with induced
  drift.

### E10: Battery and EV optimisation

- **Depends:** E06; E07 for value.
- **Mandatory:** state of charge, efficiency, limits, degradation, EV departure needs,
  rolling horizon versus perfect-foresight bound.
- **Optional:** vehicle-to-grid; value stacking.

### E11: Energy market intelligence

- **Depends:** E07; source licence approval.
- **Mandatory:** governed market data with publication-time semantics; price scenarios usable
  by E07 and E10; backtested summaries.
- **Optional:** price forecasting and market-event narratives.

### E12: Governed agentic AI

- **Depends:** E08 and E09.
- **Mandatory:** read-only typed tools, permission and budget limits, claim verification,
  abstention, held-out adversarial and grounding evaluation, audit trail. The flagship must
  remain correct with the agent disabled.
- **Optional:** multi-agent patterns; hosted model providers (separate cloud approval).

### E13: Operational dashboards

- **Depends:** E08 and E09.
- **Mandatory:** one rendered local dashboard for forecast uncertainty, constraints,
  schedule, economics, review state and model health; correct grain and measures verified
  against source results (rest of D-17).
- **Optional:** Power BI or Fabric publication (needs cloud approval).

### E14: Controlled Azure deployment

- **Depends:** E09.
- **Mandatory, in separately approved steps:** compile and lint templates and parameters;
  fix D-22; reduce to the flagship footprint; cost estimate and budgets; what-if; one dev
  deployment; smoke test; teardown.
- **Optional:** test environment, private networking hardening, further services.

### E15: Targeted GCP deployment (mandatory later; needs budget and approval)

- **Depends:** E14 lessons. Needs one named use case, cost limit and teardown.

### E16: Outage-risk and asset-health rebuild (mandatory later, non-blocking)

- **Depends:** E02 and E08. Needs event-rich data, as-of features, calibrated rare-event
  evaluation and scenario-diverse asset conditions (D-14, D-15, rest of D-16, D-23). The existing
  modules remain labelled as unvalidated demonstrations until then.

## 5. Coverage of owner priorities

| Owner priority | Milestones |
| --- | --- |
| 1. Demand and renewable forecasting | E02, E03 |
| 2. Probabilistic modelling and statistics | E04 |
| 3. Power systems and simulated digital twin | E05 |
| 4. Optimisation and flexibility procurement | E06, E07 |
| 5. Battery and EV optimisation | E10 |
| 6. Market intelligence | E11 |
| 7. MLOps and serving | E03 (basic), E09 |
| 8. Governed agentic AI | E08 (governance), E12 |
| 9. Operational dashboards | E13 |
| 10. Azure and targeted GCP | E14, E15 |

## 6. Decisions needed from the owner

After E03:

1. Review [E03-M1](enterprise/e03-m1-supervisor-reliability.md) and, after committing it,
   check the CI results.
2. Copy the evidence, attempt ledger and environment archive to another disk.

Before real data:

2. NESO: exact licence confirmation, then separate download authorisation
   ([conditions](../data/public-source-assessment.md#3-owner-decisions-e02-acceptance-2026-11-28)).
3. When, if ever, to revisit the deferred weather sources.

## 7. Recommended next bounded milestone

**Owner decision only.** E04A is at `e6d8908`. Review **E04B.1**; then start **E04B.2** (methods and
retrospective runs). **E04C** needs E04C-A pins (D-E04-07) and **separate** generation and
evaluation authorisations (D-E04-08). Spent **2025** must not be reopened.
