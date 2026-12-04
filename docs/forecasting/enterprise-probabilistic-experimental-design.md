# Enterprise Probabilistic Energy Forecasting: Experimental Design (E04A)

Design for uncertainty-aware day-ahead and week-ahead forecasts on the synthetic
30-minute benchmark family used in E02–E03
([point design](enterprise-experimental-design.md)). Point forecasting through E03C-B2 is
complete. **The E03 2025 holdout is spent and closed** forever. E04A is **design only**; no
models, datasets, partitions or metrics are implemented here.

**Evidence classes (use consistently in all E04 documents):**

| Class | Corpus | May support E04 exit? |
| --- | --- | --- |
| **Retrospective evidence** | E03 seed `20260201`, 2023–2024 only | **No** — development, calibration tuning, method freeze |
| **Controlled evaluation** | E04 seed `20260402`, E04C corpus after **separate** owner authorisations | **Yes** — gates G1–G8 on E04C-B only |

All **2023–2024** scores are retrospective (E03B already selected point models on all twelve
2024 months). **E03 2025 is spent and closed.** Exit requires **controlled evaluation** under
E04C (section 4.4–4.7).

| Part | State |
| --- | --- |
| Targets, grain, origins, horizons, point-in-time rules | Inherited from E03 (implemented) |
| Uncertainty methods, retrospective partitions, E04C corpus spec | This document (E04A) |
| Implementation and retrospective scores | **E04B** (not started) |
| Frozen protocol, controlled access, final evaluation | **E04C** (not started; no auto-authorisation) |

## 1. Objectives

1. Deliver **marginal** predictive distributions for **gross demand**, **solar**, **wind**
   and **derived net demand** at day-ahead (48) and week-ahead (336) steps, per region.
2. **Primary candidate:** block time-series conformal prediction on **rolling ridge**
   locations. **Baseline:** residual-based intervals (RBI). **Challenger:** quantile
   regression (ridge only). Boosting is **deferred** (section 6).
3. Fit selection and calibration on **leakage-safe retrospective** 2023–2024 partitions
   only (section 4.1–4.3).
4. Prespecify **E04C** evaluation governance: new seeded corpus, frozen protocol, attempt
   ledger and **owner authorisation** before any final read (section 4.4–4.6).
5. Prespecify **metrics, acceptance gates, failure modes, budgets and reproducibility**
   (sections 5–11). **Simultaneous coverage remains diagnostic**; gate tolerances are fixed
   (not widened to rescue results).
6. Design **joint scenarios** and downstream interfaces (section 8).
7. Address E03C-B2 failure shapes: night solar (R-53), high-demand tails, quantile
   crossing, renewable bounds (section 6).

## 2. Statistical assumptions and limitations

### 2.1 Assumptions (explicit)

| Assumption | Use | Risk |
| --- | --- | --- |
| Retrospective 2024 scores are optimistic for method choice | E04B comparison only | R-36; mitigated by E04C unseen corpus |
| Scores are exchangeable **within** a conformal block only | Block conformal | **Does not imply** valid coverage under temporal dependence (§2.4) |
| **Purged** origin sets remove target-window overlap leakage | Calibration pools | Required; see §4.3 |
| Ridge rolling fit at `o` uses only rows published by `o` | Location model | Same as E03 |
| Gaussian copula with **regional, per-lead-day** Spearman matrix approximates dependence | Scenarios | Cross-lead and cross-region dependence simplified |
| Generator knowledge (R-35) | Interval width | Disclosed; cannot remove |

### 2.2 Synthetic limitations

- Built-in weather skill on **both** corpora if the same generator family is used; E04C
  corpus must be labelled **synthetic**; no real-world calibration claim.
- Tail events remain sparse (R-11); τ = 0.05 / 0.95 **report only**, not exit gates.
- **2024 is not independent** of E03B point-model selection; all 2024 metrics are tagged
  `RETROSPECTIVE_DEVELOPMENT_EVIDENCE`.

### 2.3 Marginal versus simultaneous coverage

| Concept | Role |
| --- | --- |
| **Marginal coverage** | **Exit gates G1–G2** on E04C evaluation only |
| **Simultaneous coverage** | **Diagnostic only** on E04C (and retrospective reports) |
| **Net-demand coverage** | Reported; not assumed equal to component marginals |

### 2.4 Conformal inference under temporal dependence (limitation)

Block conformal pools scores under **within-block exchangeability**. That assumption
**alone does not guarantee** conformal validity when origins are temporally dependent
(E03C-B2 lag-1 autocorrelation up to 0.99). Therefore:

- **Coverage claims on E04C** are reported as **empirical marginal coverage** under this
  design and fixed tolerances G1–G2, **not** as finite-sample conformal guarantees.
- **Between-block dependence diagnostics** (mandatory on retrospective **C** and reported
  on **controlled evaluation**):
  1. Autocorrelation of pooled nonconformity scores at **block boundaries** (lags 1 and 7
     origins).
  2. Standardised mean shift between consecutive blocks (same stratum).
  3. Flag `CONFORMAL_BLOCK_DEPENDENCE` when lag-1 |ρ| > **0.5** or mean shift exceeds
     **2σ** of the within-block score spread.

High flags **do not widen** G1–G2; they **qualify** written coverage statements and must
appear in E04C-B reports.

### 2.5 Scenario dependence and downstream stochastic optimisation (limitation)

Independent **per-region** and **per-lead-day** Gaussian copulas **cannot** be assumed to
preserve **system-wide** dependence or **coherent week-long** joint trajectories. Therefore:

- Scenario exports carry `JOINT_TRAJECTORY_NOT_MODELED`.
- **Stochastic optimisation** (scenario-weighted objectives or chance constraints fed by
  draws) is **not approved** from E04 outputs until **dependence validation** (§8.4) passes
  on **controlled evaluation** scenarios.
- Deterministic schedules from marginal quantiles (e.g. median components) remain allowed
  with explicit marginal-only risk labelling.

## 3. Inherited scope (E03)

- Series, grain, origins, horizons, `PointInTimeView` rules: unchanged.
- **E03 benchmark (seed `20260201`):** development and retrospective calibration only;
  **2025 bytes closed** to loaders and E04 code paths.
- **Ridge penalties / feature recipe:** start from E03C frozen settings for comparability;
  **rolling ridge refit** at each origin is the **primary** location path (§4.3). E04B may
  tune **uncertainty** hyperparameters only on retrospective partitions, not re-run E03
  point-model selection grids.

## 4. Partitions and evaluation governance

### 4.1 Retrospective development benchmark (E03 seed `20260201`, 2023–2024)

All intervals belong to the year in which they **occur**. Origins through
`LAST_DEVELOPMENT_ORIGIN` (2024-12-24). **2025 forbidden.**

| Partition | Origins (inclusive) | Role | Evidence label |
| --- | --- | --- | --- |
| **T** Training | Expanding to each fit cutoff | Rolling ridge, QR, residual pools | `RETROSPECTIVE` |
| **C** Calibration | 2024-06-01 – 2024-10-31 | Conformal scores, copula estimation, isotonic tuning | `RETROSPECTIVE_CALIBRATION` |
| **D** Method comparison | 2024-01-01 – 2024-05-31 | Compare RBI vs conformal vs QR; pick frozen method for E04C | `RETROSPECTIVE_SELECTION` |
| **R** Replication | Twelve E03 monthly folds; optional Nov–Dec 2024 | Sensitivity and engineering tests | `RETROSPECTIVE` — **not for exit claims** |

**Nov–Dec 2024:** may be scored in E04B for diagnostics but remains **retrospective
evidence** only — not controlled evaluation and not an E04 exit surface.

### 4.2 Target availability and training rows

For origin `o` with `fit_cutoff = o.issued_at`:

1. **Training row** eligible iff training origin `< o` **and** every target in the row has
   `published_at ≤ fit_cutoff` (E03 `training_label` purge).
2. **Scoring target** at instant `t` eligible iff `t` lies in the horizon window for `o`
   **and** `published_at(t) ≤ fit_cutoff` when `t` is used as a **label** in calibration;
   at evaluation origins, labels may be future relative to cutoff only on the **E04C**
   corpus under protocol rules.
3. **Statistics** (scalers, MASE scales, **high-demand thresholds** §6.6): computed only
   from values with `published_at ≤ fit_cutoff`.

### 4.3 Horizon-overlap purging (mandatory for calibration and conformal)

Week-ahead targets from adjacent origins overlap. When origin `o` contributes a
nonconformity score or residual to a pool used to calibrate origin `o′` (or global
calibration that includes `o′`):

- **Exclude** origin `o` from that pool if the half-hour sets
  `targets(o, WEEK_AHEAD) ∩ targets(o′, WEEK_AHEAD) ≠ ∅`.
- **Day-ahead:** purge if day-ahead windows overlap (same calendar next-day window between
  consecutive origins — treat every origin pair; default rule: purge prior origins within
  **7 days** of `o′` for week-ahead conformal pools unless proven disjoint).
- Document effective pool size after purge; if `< 30` scores, apply starvation merge (§10).

Rolling ridge **primary:** refit ridge at every origin `o` on **T** through `o` only.

**Frozen-coefficient sensitivity (secondary report only):**

- Coefficients taken from the rolling fit at the **latest origin `o*`** with `o*.day < o.day`
  **and** `o*.issued_at` strictly before `o.issued_at`.
- **Prohibited:** using 2024-12-31 or December-2024 fits to score earlier 2024 origins; using
  E03C-B1 frozen receipt coefficients for retrospective origins unless that fit date
  precedes the scored origin under the rule above.

### 4.4 Controlled evaluation corpus (E04 seed — not generated in E04A)

A **separate** synthetic dataset, not byte-identical to the E03 benchmark files. Owner
**accepted seed `20260402`** (D-E04-07). **Exact** evaluation calendar, historical
**warm-up** period, generator configuration and manifest checksums are **not** frozen in
E04A; they **must** be pinned in **E04C-A** before any generation.

| Attribute | Owner decision | E04A default proposal (superseded by E04C-A pins) |
| --- | --- | --- |
| **Seed** | **`20260402`** (accepted) | — |
| Generator | Freeze in E04C-A | `1.0.0` unless owner approves bugfix minor |
| Benchmark UTC span | Freeze in E04C-A | `2027-01-01` – `2028-01-01` |
| Warm-up / history | Freeze in E04C-A | ≥ 28 days before first evaluation origin (match E03 lag convention) |
| Evaluation origins | Freeze in E04C-A | Daily 06:00 UTC through **2027** only, disjoint from E03 spent **2025** |
| Geography | Same contracts | 3 regions |

Storage: separate manifest under ignored `data/energy/e04_eval/` (path in E04C-A); **not**
merged into the E03 loader.

**Controlled evaluation independence:** disjoint seed and calendar era from E03C-B2 2025;
no re-read of spent 2025 files. **Not** independence from generator knowledge (R-35).

### 4.5 Milestone split: E04B vs E04C

| Milestone | Scope | Holdout |
| --- | --- | --- |
| **E04B** | Code, metrics, retrospective D/C/R runs on E03 seed; method freeze receipt; tests | **No** E04C corpus access; **no** authorisation |
| **E04C-A** | Frozen protocol JSON; **pinned** seed, generator, warm-up, evaluation calendar, manifest schema; access guards; attempt ledger | Requires **generation authorisation** (D-E04-08) before bytes are built |
| **E04C-B** | Single **scored evaluation** on E04C corpus | Requires **evaluation authorisation** (D-E04-08); gates G1–G8 apply **here only** |

**No automatic authorisation:** E04B completion and hosted CI **do not** unlock corpus
generation or scoring. **E04B entry** requires E04A committed with green hosted CI
(D-E04-06).

### 4.6 Authorisation gates (owner D-E04-08)

Two **separate, explicit** owner authorisations, each outside the repository, bound to the
E04C-A protocol pin:

| Authorisation | Permits | Does **not** permit |
| --- | --- | --- |
| **Generation** | Build E04C corpus files per pinned config; compute manifest checksums | Scoring, metric computation, tuning on E04C outcomes |
| **Evaluation** | One scoring pass (E04C-B); read E04C measured values inside the gate | Regeneration with changed config; automatic retry without new auth |

Neither authorisation is implied by E04A acceptance, E04A commit, E04B merge or green CI.

### 4.7 Controlled evaluation protocol (outline for E04C-A)

Mirrors E03C discipline; calendar pins in E04C-A:

1. Owner approves **E04C-A protocol pin** (includes frozen seed, generator, warm-up, evaluation calendar).
2. Owner issues **generation authorisation**; corpus built once per protocol version unless
   a new protocol pin and new generation auth are recorded.
3. Fit point and uncertainty models under frozen E04B choices using **retrospective** E03-seed
   data only — **no** E04C bytes in training or calibration tuning.
4. Owner issues **evaluation authorisation**; **one** scoring pass; ledger namespace
   `prob-eval` (separate from E03 `real`).
5. Reruns consume evaluation attempts; disclose dual outcomes.

## 5. Leakage-safe chronological protocol (summary)

For every retrospective origin `o` in D or C:

1. Build features with `PointInTimeView` at `o`.
2. Fit **rolling ridge** on training rows (§4.2).
3. Fit uncertainty method with scores pooled from purged origins `< o` (§4.3).
4. Score `o` out-of-sample for method comparison.

E04C scoring origins follow the same **information rules** at each evaluation origin on the
E04C corpus; no refit on E04C except as predeclared in protocol (default: **frozen**
coefficients and calibration parameters from retrospective fit end).

## 6. Physical constraints, post-processing and strata

### 6.1 Night-time solar (R-53)

Sun below horizon at mid-interval (geometry only). Degenerate quantiles at 0 before metrics.

### 6.2 Renewable capacity

Clip to `[0, installed_capacity_mw]` before metrics; log pre-clip violations.

### 6.3 Quantile crossing

Isotonic rearrangement on τ grid; log crossing rate.

### 6.4 Post-processing coverage validation

After night-zero and capacity post-processing, **recompute empirical coverage** on the
affected stratum sample (productive solar, all demand, etc.). If coverage shifts by
**> 2 pp** from pre-post-process on retrospective **C**, emit
`PREPROCESS_COVERAGE_SHIFT` and report both values. E04C exit uses **post-process** intervals
for G1–G2.

### 6.5 High-demand strata (**training-defined**)

At fit cutoff, per region, threshold `H = quantile_0.90(demand_history)` using only demand
actuals published by cutoff. A point is **high-demand** if its actual demand exceeds `H`
**defined from training at that origin** — threshold must not use evaluation-corpus futures
or full-period outcomes. Report pinball at τ ∈ {0.75, 0.90, 0.95}, coverage and bias on this
stratum (**diagnostic** on retrospective; **reported** on E04C).

### 6.6 Net demand

Marginal reporting from components; joint path via scenarios (§8).

## 7. Uncertainty methods

Shared: E03 features, rolling ridge location, §6 post-processing, no random holdouts,
no boosting in E04B.

### 7.1 RBI — **baseline** (Family A)

| Item | Value |
| --- | --- |
| Location | Rolling ridge |
| Residuals | On purged calibration origins, strata: month × lead-day × series × region |
| Intervals | Empirical symmetric residuals; 50%, 80%, 90% central |
| Role | **Baseline for G3–G4** on E04C; must beat best **interval baseline** (§7.4) |

Gaussian-MAD arm: retrospective sensitivity only.

### 7.2 Block conformal — **primary candidate** (Family C)

| Item | Value |
| --- | --- |
| Location | Rolling ridge |
| Score | `|y − ŷ|` or interval nonconformity from RBI inner band |
| Blocks | **14 consecutive origins** (≈ 2 weeks), non-overlapping block assignment for score pools |
| **Assumption** | Exchangeability **within** block only; see §2.4 for validity limits and between-block diagnostics |
| Adjustment | `(1 − α)` quantile of pooled scores within block-stratum; strata merge tree as §10 |
| Selection | Adopted for E04C if on **D** mean pinball at τ ∈ {0.1, 0.5, 0.9} is **≤ RBI + 2%** and not worse on Winkler 80%; else **frozen RBI** with disclosed negative conformal result |

Optional CQR-style inner quantiles from QR τ = 0.1/0.9: E04B may implement if RBI margins
are too wide; owner gate in E04C-A if it changes protocol pin.

### 7.3 Quantile regression — **challenger** (Family B)

| Item | Value |
| --- | --- |
| Model | **Ridge only** per τ |
| τ grid | **{0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95}** |
| Boosting | **Deferred** beyond E04B |
| Grid | ≤ 3 penalties per τ per task (predeclared) |
| Role | Report on D and E04C; **not** default exit method unless conformal and RBI both fail G3 and QR wins on E04C (predeclared fallback, owner-visible in protocol) |

### 7.4 Interval baselines (mandatory on E04C)

Seasonal-naive, persistence and climatology residual intervals (as before), all with rolling
location baselines matched to method rules.

### 7.5 Retrospective method freeze (E04B exit to E04C-A)

Lock: chosen family (conformal or RBI), block size, strata merge tree, τ grid for QR reports,
post-process order, purging rule version. **No** E04C checksums in E04B receipt.

## 8. Joint uncertainty and downstream use

### 8.1 Dependence model (Gaussian copula)

| Dimension | Modelling choice | Not modelled in v1 |
| --- | --- | --- |
| **Variables** (demand, solar, wind) | Spearman → Gaussian copula **per region** | Cross-variable tail dependence beyond copula |
| **Regions** | **Independent** copulas per region (3 separate correlation matrices) | Cross-region coupling |
| **Lead time** | Separate 3×3 correlation per **lead day** (1–7); constant within day across 48 half-hours of that day for week-ahead; day-ahead uses lead day 1 only | Full 336×336 lead coupling |

Estimation: rank residuals on **retrospective C** with purging; apply to E04C scenarios with
frozen matrices.

### 8.2 Scenario budget **S = 200**

| Rationale | Detail |
| --- | --- |
| Downstream | E05/E06 need empirical breach frequencies; coarse tail ~1-in-200 |
| Compute | 200 × 3 regions × 336 steps × 3 variables fits 4 GB when streamed per origin |
| Variance | Binomial SE on 90% tail event ≈ 2.1% at p=0.1 with S=200 |

**Convergence diagnostics (specified, not implemented in E04A):**

1. **Batch stability:** split draws into 4 batches of 50; net-demand 90th percentile per
   region-origin; report `range_batches / median`.
2. **Diagnostic threshold:** `range_batches / median ≤ 0.02` → `SCENARIO_STABLE`; else
   `SCENARIO_UNSTABLE` (report only, default **not** blocking exit).
3. **Spearman check (G7):** Frobenius norm between scenario-implied and calibration
   correlation `< 0.15` per lead-day (diagnostic).

Draw seed: `20260401` (distinct from corpus seed).

### 8.4 Dependence validation before stochastic optimisation

Because of §2.5, controlled evaluation exports include a boolean
`dependence_validation_passed`, default **false** until all checks pass on **E04C-B**
scenarios:

| Check | Purpose |
| --- | --- |
| **Cross-region net demand** | Spearman correlation matrix of regional net-demand scenario means vs retrospective **C** (Frobenius gap < **0.20**) |
| **Lead coherence** | Autocorrelation of scenario median net demand along the 336-step path within each origin vs actual ACF on **C** (lag 1–48); flag if mean absolute gap > **0.15** |
| **System aggregate** | Compare total demand scenario spreads to component-sum spreads (mean ratio in [0.85, 1.15]) |

Pass → `dependence_validation_passed: true`; **E06** may use **S**-scenario stochastic
programmes as designed. Fail → **E06 stochastic optimisation blocked**; E05/E07 may still
use marginals or deterministic percentiles with `STOCHASTIC_OPT_NOT_APPROVED`.

### 8.5 Downstream (E05–E08)

Congestion assessment (E05) may consume scenarios with §2.5 labelling. **E06 stochastic**
objectives require §8.4 pass. Governed records cite marginal vs simultaneous limits and
conformal qualification (§2.4).

## 9. Metrics

Pinball (full τ grid for QR; {0.1, 0.5, 0.9} for gate summaries), empirical coverage,
interval width, Winkler (80% central), reliability bins (10), conditional strata (season,
lead day, clock-change week, **training-defined high-demand**, productive solar),
crossing/violation rates, `PREPROCESS_COVERAGE_SHIFT`, `CONFORMAL_BLOCK_DEPENDENCE`,
scenario diagnostics, §8.4 dependence validation.

## 10. Failure modes

Starvation merge tree, `CALIBRATION_STARVED`, `ReservedDataError` on 2025 or pre-auth E04C,
memory exit 9, unauthorised E04C access, protocol pin mismatch.

## 11. Acceptance gates — **E04C final evaluation only**

Tolerances are **fixed** (owner correction E04A.5). Failure → report; no gate widening.

| Gate | Criterion |
| --- | --- |
| G1 | 80% marginal coverage per task × region within **±5 pp**; week-ahead lead days 6–7 ±**8 pp** |
| G2 | 90% marginal coverage ±5 pp (±8 pp lead days 6–7) |
| G3 | Mean pinball ≤ best **interval baseline** + **2%** (τ 0.1, 0.5, 0.9) |
| G4 | Winkler 80% ≤ baseline |
| G5 | Post-process night-solar violations **0%** |
| G6 | Post-process capacity violations **0%** |
| G7 | Scenario Spearman distance diagnostic (§8.2) |
| G8 | Single authorised E04C attempt; receipts and manifest checksums |
| G9 | Simultaneous component coverage | **Diagnostic only** |

**D-12:** selected method on E04C must not reproduce legacy 17–45% 80% coverage; else
`CALIBRATION_NOT_ACHIEVED`.

Retrospective **D/C/R** outputs **must not** be used to claim E04 exit.

## 12. Computational budget

4 GB hard / 2 GB target supervisor; local-first; existing `forecasting` pins; E04B ≤ 2×
E03B prepare estimate; QR ridge 7 τ grid bounded by penalty grid.

## 13. Reproducibility

Separate receipts: E04B (E03 manifest only); E04C (E04 eval manifest + protocol pin).
No spent 2025 paths.

## 14. Owner decisions (recorded at E04A finalisation)

| ID | Status |
| --- | --- |
| D-E04-01 Rolling vs frozen location | **Resolved:** rolling **primary**; frozen stale only §4.3 |
| D-E04-02 Conformal vs RBI | **Resolved:** RBI baseline; conformal **primary** if within +2% pinball on **D** |
| D-E04-03 QR / boosting | **Resolved:** ridge QR on 7 τ grid; **boosting deferred** |
| D-E04-04 Widen G1–G2 | **Resolved:** **do not widen** |
| D-E04-05 Simultaneous exit gate | **Resolved:** diagnostic only (G9) |
| D-E04-06 **E04B entry** | **Resolved:** E04B authorised **only after** E04A is **committed** and **hosted CI succeeds** (attempt 1 green on `main`, same contract as prior milestones) |
| D-E04-07 **E04C seed and calendar** | **Resolved:** accept seed **`20260402`**; **exact** evaluation calendar, warm-up, generator config and manifest pins **frozen in E04C-A** (default proposal §4.4 until pinned) |
| D-E04-08 **E04C access** | **Resolved:** **separate explicit owner authorisation** for **corpus generation** and for **scored evaluation**; neither implied by E04B or CI |

## 15. Roadmap mapping

| Step | Content |
| --- | --- |
| **E04A** | This design (finalised for commit) |
| **E04B** | Implement; retrospective D/C/R only |
| **E04C-A** | Protocol, access, optional corpus generation |
| **E04C-B** | Authorised evaluation; **E04 exit** G1–G8 |