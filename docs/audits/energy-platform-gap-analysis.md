# Gap Analysis: Enterprise Energy, Grid and Power Systems Intelligence Platform

Baseline: `84b9c7d`. Defect IDs refer to the [E00 baseline](energy-platform-e00-baseline.md).
Milestone IDs refer to the [roadmap](../milestones/enterprise-expansion-roadmap.md).

Maturity scale: **0** absent; **1** scaffold or documentation; **2** runs, but not
analytically valid; **3** valid on controlled data with tests of correctness; **4** evaluated,
monitored and reproducible end to end. No capability currently reaches 4. Engineering
plumbing (contracts, configuration, manifests) is the closest to 3.

## 1. Flagship workflow

Week-ahead demand forecast → uncertainty → simulated network constraint assessment →
flexibility optimisation → economic evaluation → governed human-review recommendation.

| Stage | Today | Maturity | Missing | Milestone |
| --- | --- | --- | --- | --- |
| Data | 48 hours maximum; incoherent load; no forecast-vintage weather | 2 | Multi-year, DST-correct, spatially consistent demand; weather forecasts with issue time; as-of semantics | E02 |
| Week-ahead forecast | 1 h and 4 h, the latter invalid | 1 | 168 h (or 336 half-hour) horizon, delivery-time features, day-ahead issue cut-off, rolling-origin evaluation | E03 |
| Uncertainty | Uncalibrated residual band | 1 | Quantiles or scenarios, calibration, proper scoring, spatial and temporal dependence | E04 |
| Network constraints | None. Feeder capacity is a scalar | 0 | Topology, impedances, ratings, power flow, scenario propagation, violation probability | E05 |
| Flexibility optimisation | None | 0 | Asset and bid model, constraints, solver, infeasibility handling | E06 |
| Economic evaluation | None | 0 | Cost, avoided-cost and risk measures against do-nothing and heuristic baselines | E07 |
| Human-review recommendation | Assistant templates; unsafe grounding | 1 | Structured recommendation record, evidence lineage, approve/reject audit, abstention | E08 |

### Contracts to define early

The stages should exchange versioned, typed artefacts rather than discovering one another's
CSV files. E02 should define these, with explicit units, timezone, interval convention
(start or end), power versus energy, sign convention and run lineage:

1. **Observation and forecast-vintage record**: valid time, issue time, available time.
2. **Probabilistic forecast**: entity, delivery interval, quantiles and/or joint scenarios.
3. **Network model**: buses, branches, transformers, ratings, load-to-bus mapping.
4. **Constraint assessment**: element, interval, limit, probability and magnitude of breach.
5. **Flexibility offer and dispatch schedule**: availability, capacity, duration, rebound, price.
6. **Economic evaluation** and **recommendation record**: assumptions, alternatives, evidence,
   reviewer decision.

Independent per-entity quantiles cannot be summed into a network-level quantile. E04 must
therefore deliver joint scenarios (or a justified dependence method) because E05 depends on
them.

## 2. Priority capability gaps

### 2.1 Demand and renewable forecasting (priority 1; maturity 1)

- **Reuse**: chronological-split concept, persistence baseline, selection on validation,
  metric record shape, run manifests.
- **Gaps**: D-03, D-10, D-11, D-13, D-26. No solar or wind data or models; no net demand; no
  holidays; no hierarchy reconciliation.
- **Done means**: leakage test by construction (every feature has an availability time at or
  before issue time); at least a seasonal-naive weekly baseline; rolling origins across all
  seasons; skill reported by horizon, entity, season and peak periods; untouched final holdout.

### 2.2 Probabilistic modelling and applied statistics (priority 2; maturity 1)

- **Gaps**: D-12. No pinball loss, CRPS, coverage diagnostics, reliability diagrams,
  dependence modelling, confidence intervals on metric differences, or sample-size rules.
- **Done means**: coverage within pre-declared tolerance by horizon and condition, with
  sampling uncertainty stated; peak and tail performance reported; sharpness reported next to
  coverage; no tuning on the final holdout.

### 2.3 Power systems modelling and simulated digital twin (priority 3; maturity 0)

- **Gaps**: D-18. The "network" is an ID hierarchy with random capacities and voltages.
- **Need**: a documented radial test network, either an openly licensed published feeder or
  benchmark (licence to be verified) or a small hand-specified one; AC power flow with a
  maintained library; thermal and voltage limits; load allocation; validation against
  published or hand-calculated cases; convergence and infeasibility reporting.
- **Honesty boundary**: call it a *simulated* network model. With no live measurements or
  state synchronisation it is not an operational digital twin.

### 2.4 Optimisation and flexibility procurement (priority 4; maturity 0)

- **Need**: decision variables, objective, network constraints (linearised sensitivities with
  AC power-flow verification of every accepted solution), availability, duration, ramp,
  rebound and notice constraints, uncertainty treatment, solver status and gap capture,
  heuristic and do-nothing baselines, hand-checkable cases.

### 2.5 Battery and EV optimisation (priority 5; maturity 0)

- **Need**: state-of-charge dynamics, efficiency, power and energy limits, terminal
  conditions, degradation cost, departure requirements, charger limits, perfect-foresight
  bound versus forecast-based rolling horizon.

### 2.6 Energy market intelligence (priority 6; maturity 0)

- **Need**: price, imbalance and flexibility-product data with licence and provenance;
  settlement-period and DST semantics; publication-time handling. E07 initially needs only a
  declared, versioned scenario price set.
- No market data source has been assessed in E00.

### 2.7 Production MLOps and model serving (priority 7; maturity 1)

- **Reuse**: configuration validation, checksums, model metadata and model-card outputs, CI.
- **Gaps**: no model serialisation and reload (coefficient values are not persisted for the
  linear forecaster or logistic model, so neither can be served); no registry, tracking,
  promotion gate, serving API, containers, scheduled orchestration, lock file, or
  actuals-joined monitoring; D-20, D-21, D-25.

### 2.8 Governed agentic AI (priority 8; maturity 1)

- **Gaps**: D-01, D-02, D-24. No agent, tool permissions, language model, or adversarial
  evaluation exists.
- **Need**: allow-listed read-only typed tools; no actuation tool; entity and claim
  verification against structured results; abstention; paraphrase, injection and
  unknown-entity evaluation sets held out from rule authors; human approval record. Safety
  must come from capability restriction and verification, not phrase matching.

### 2.9 Operational dashboards (priority 9; maturity 1)

- **Reuse**: star-schema intent, KPI catalogue, page specifications.
- **Gaps**: D-17. No rendered dashboard; the nine page specifications are largely generic
  (the two sampled differ mainly in title and audience); DAX has never been executed.

### 2.10 Controlled Azure and targeted GCP deployment (priority 10; maturity 1 Azure, 0 GCP)

- **Gaps**: D-22. No containers, artefact registry, OIDC federation, environment approvals,
  what-if evidence, budget controls, teardown, or deployment tests.
- **Approach**: deploy the smallest footprint the flagship needs, not the full reference
  architecture. GCP should have one named, bounded use case or be deferred.

## 3. Cross-cutting gaps

| Gap | Consequence | Milestone |
| --- | --- | --- |
| No semantic or physical invariant tests | Implausible results pass CI | E01 onwards |
| Stage coupling by directory globbing | Mixed and stale runs (D-02, D-17) | E01 (gate), E02 (contracts) |
| No numerical, network or optimisation libraries | Hand-written maths will not scale to the target | Dependency decision record in E02 |
| No as-of / bitemporal data model | Leakage cannot be excluded for weather, maintenance or markets | E02 |
| Data provenance and licensing process absent | Public data cannot be adopted safely | E02 |
| Secrets, threat model and controls cover only a blueprint | Serving and cloud stages need a refreshed threat model | E09, E14 |

The standard-library-only runtime was reasonable for a scaffold. It should not be kept for
the expansion. Some candidate libraries (for example NumPy, pandas and scikit-learn) happen
to be present on the audit machine but are **not** project dependencies. E00 installed nothing
and selects nothing.

## 4. Data strategy decision (owner input needed before E02)

| Option | Strength | Weakness |
| --- | --- | --- |
| A. Improved synthetic only | Full control, known truth, no licensing | Forecast skill claims only reflect the generator |
| B. Public data only | Realistic dynamics | Rarely includes matching network topology and local flexibility data |
| **C. Hybrid (recommended)** | Public demand and weather for forecast skill; simulated network and flexibility with declared assumptions | Needs licence review and an explicit scaling or allocation method |

With option C, every output must state which inputs are observed public data, which are
simulated, and which are assumed. Candidate sources need licence, coverage, granularity and
forecast-vintage availability checks; E00 did not perform that research. Historical weather
*forecasts* are the likely hardest input. If unavailable, results must be labelled as using
perfect or simulated weather foresight.

## 5. Out of scope for all planned milestones

Live control or switching, protection changes, alert suppression, autonomous dispatch,
use of confidential or personal grid data, regulatory submissions, and claims of operational
certification.
