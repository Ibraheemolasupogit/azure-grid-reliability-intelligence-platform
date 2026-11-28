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
