# Enterprise Energy Forecasting: Experimental Design

E03A design for forecasting on the synthetic 30-minute benchmark
([contracts](../data/energy-data-contracts.md)). It is separate from the legacy hourly
[forecasting pipeline](forecasting-design.md), which is unchanged.

**E03B has fitted and evaluated the baselines and candidates on 2023–2024 only**
([record](../milestones/enterprise/e03b-energy-forecasting.md)).
**Later:** 2025 was evaluated once in E03C-B2
([record](../milestones/enterprise/e03c-b2-holdout-evaluation.md)); statements below that it
is unevaluated describe their own milestone. E03C-A froze the evaluation protocol
([section 16](#16-e03c-a-frozen-protocol)). All data is invented. **Nothing measured here describes real-world forecasting
accuracy.** Sections written at E03A keep their wording unless marked.

Status of each part:

| Part | State |
| --- | --- |
| Origins, horizons, splits, point-in-time access, benchmark loading, metric arithmetic | Implemented in E03A in [`grid_reliability.energy.forecasting`](../../src/grid_reliability/energy/forecasting/) (standard library) |
| Baselines, features, candidates, comparisons, strata, bootstrap, selection | Implemented in E03B; see [section 15](#15-e03b-implementation-clarifications-and-outcome) |
| Final 2025 evaluation | Protocol and access path implemented in E03C-A and tested on invented data; **not run** |
| New dependencies | Approved and adopted in E03B as the optional `forecasting` extra |
| Probabilistic forecasting | Finalised in E04A — [enterprise-probabilistic-experimental-design.md](enterprise-probabilistic-experimental-design.md); retrospective evidence vs E04C controlled evaluation; E04B after E04A commit + CI; not implemented |

## 1. What the benchmark provides

Pinned: seed `20260201`, generator `1.0.0`, 2023-01-01 to 2026-01-01 UTC; 3 regions,
6 substations, 12 feeders. It **must not be regenerated or reparameterised to change
forecasting results.** The loader refuses another seed, range, purpose or generator version.

| Fact from the generator and contracts | Consequence for the design |
| --- | --- |
| Actuals are published 24 hours after each interval ends | At a 06:00 origin the newest actual is the interval starting 05:30 on the previous day, 24.5 hours old |
| Weather vintages are issued daily at 00:00 UTC, available 05:00, covering 9 days | One vintage covers the whole week-ahead window |
| A vintage exists only if its 9 days fit before 2026 | The last vintage is 2025-12-23, which fixes the last 2025 origin |
| Late-2024 vintages have valid times in 2025, built by perturbing 2025 weather | Development must filter forecasts by **valid** time, not only issue time |
| Each vintage draws its error independently | Combining vintages could cancel error in a way real forecasts need not; only one vintage is used |
| No revisions exist | Revision handling is tested on hand-built data only |
| Demand local-time shapes, weekends and three fixed holidays | Calendar features use UK local time; movable holidays are absent |
| Interruptions remove demand and embedded generation | Targets contain outage dips that cannot be known at the origin |
| Each region has one feeder with wind per substation; all feeders have solar | 3 regions × 3 targets = 9 complete series |

## 2. Targets, units and grain

| Target | Definition | Unit | Primary grain | Modelled as |
| --- | --- | --- | --- | --- |
| `demand` | Half-hourly average **gross served** consumption, before netting embedded generation; includes loss of load during interruptions | MW | region × half-hour | MW (normalised for pooled models) |
| `solar` | Half-hourly average embedded solar output, export positive | MW | region × half-hour | capacity factor, scored in MW |
| `wind` | As above, wind | MW | region × half-hour | capacity factor, scored in MW |

- A regional value is the sum of its feeders. A missing or duplicated feeder is an error;
  partial sums are never formed. It is known only when its **last** constituent is.
- Installed capacity is the sum of the feeders' static `installed_capacity_mw`.
- These are accounting sums: no losses or power flow.
- **Net demand** (`demand − solar − wind`) is derived from the three component forecasts,
  has no model of its own, may be negative, and is scored as a derived series.
- **Deferred:** substation and feeder forecasts. E05 constraint work will need them; this
  design does not show that regional skill carries down.

## 3. Origins and horizons

| Item | Definition |
| --- | --- |
| Origin | 06:00 UTC on day D, daily; one hour after the weather vintage is available |
| Day-ahead | 48 half-hours, `[D+1 00:00, D+2 00:00)` UTC; leads 18.0 to 41.5 hours |
| Week-ahead | 336 half-hours, `[D+1 00:00, D+8 00:00)` UTC; leads 18.0 to 185.5 hours |
| Method | Direct multi-step: one row per origin and target, with lead as a feature. No recursion on forecast values |

Day-ahead is the first 48 intervals of the week-ahead window from the same origin, but the
two are **separate tasks**, fitted and selected separately.

**Windows are UTC days, not UK settlement days.** This keeps exactly 48 and 336 intervals;
a UK local day has 46 or 50 on clock-change days. During British Summer Time the window is
offset one hour from the settlement day. This is a design choice for owner review. The
06:00 origin is also a choice, not a market gate-closure time.

## 4. Splits and the reserved year

An interval belongs to the period in which it **happens**. The actual for 2024-12-31 23:30
is published in 2025 but is a 2024 observation.

| Use | Origins | Targets | Fitting |
| --- | --- | --- | --- |
| Burn-in | 2023-01-01 to 01-28 | — | History for lags only |
| Initial training | from 2023-01-29 | 2023 | — |
| 12 development folds | 2024-01-01 to 2024-12-24 (359), by origin month | up to 2024-12-31 23:30 | Expanding window; refit at each fold's first origin |
| Frozen diagnostic | the same 359 | the same | One fit at 2024-01-01 06:00 |
| **Final test** | 2024-12-31 to 2025-12-23 (358) | within 2025 | One frozen fit |

- Both horizons share one origin set, so results are comparable. Day-ahead therefore does
  not use origins 2024-12-25 to 12-30, although its windows would fit.
- **Training rows:** origin before the fit cutoff **and** target published by the cutoff.
  This purges unpublished targets without a hand-set gap.
- Training features are built as of each training origin, from that origin's vintage, so
  training and prediction see the same information. Actual weather is never substituted.
- Anything estimated from data (scalers, normalisers, imputation, MASE scales, thresholds)
  uses only what was published by the fit cutoff.
- **No random splits.** No shuffled K-fold, leave-one-out or random early-stopping holdout.
  In scikit-learn this means `early_stopping=False` for histogram gradient boosting (its
  default turns on a random holdout for large samples) and no default `RidgeCV`.

Monthly refitting in development differs from the single fit used in 2025, where a model
may be up to 12 months old. The frozen diagnostic shows this gap. It is **reported, never
used to select.** The January fold trains on 2023 only, so early folds have seen one
example of each season.

### Final evaluation protocol (later step, not E03B)

1. Freeze and commit the method: features, candidates, hyperparameters, selection outcome,
   metric code and benchmark checksums.
2. The owner approves unlocking 2025. **No unlock code path exists now**; adding one must
   be a separate, reviewable change.
3. Fit once at 2024-12-31 06:00 on development origins only (through 2024-12-24). The six
   later 2024 origins are deliberately left out.
4. At each 2025 origin, **inputs** may include 2025 actuals already published. That is
   ordinary forecasting input. There is no refit, recalibration or rescaling in 2025.
5. Evaluate once; report every frozen candidate and baseline, whatever the result. Any
   rerun, including for a defect, is disclosed with both results.

**Superseded in part at E03C-A** ([section 16](#16-e03c-a-frozen-protocol)): the text above
is the E03A wording. Step 2's access path now exists, and step 5 is narrowed to the six
frozen models and all three baselines.

### Prior exposure of 2025

2025 is untouched by **model development**; it is **not unseen**:

- In E02, statistics over 2023–2025 as a whole were inspected (value ranges, load and
  capacity factors, forecast error by lead, interruption counts by year, constraint
  counts), and feeder capacity headroom was then tightened.
- In E03A, those recorded statistics were reread, and the generator source, which defines
  all three years, was read. The designer therefore knows the data-generating process.
  Feature choices are **not blind** to it.
- In E03A the benchmark was rebuilt unchanged in a disposable copy. Validation reads all
  years; its printed result showed status, issue counts and whole-range row counts. Its
  value summaries were not opened, and no 2025 value was inspected.

To limit the generator-knowledge problem: forecasting code must not import generator
formulae (a static test checks this), and thresholds, knots and smoothing windows come
from the predeclared grids in section 8, not from generator constants.

## 5. Point-in-time feature availability

| Input | Rule at origin T (day D) | Feature use |
| --- | --- | --- |
| Actual demand and generation | Latest version with `available_at_utc <= T` | Allowed |
| Latest actual | Newest published interval (D−1 05:30) | Persistence and level |
| Daily seasonal value for target t | Nearest `t − k × 24 h` that is published | Allowed. Day-ahead: k = 2 or 3. Week-ahead: k = 2 to 9 |
| Weekly seasonal value | Nearest `t − k × 7 d` that is published | Allowed; 7 or 14 days back |
| Trailing statistics | Windows ending at the latest published interval | Allowed |
| Weather forecast | Only the vintage issued D 00:00, available by T. **No fallback** to another vintage | Temperature, wind speed, irradiance at target times |
| Trailing forecast weather (thermal inertia) | Causal windows within the same vintage; D 00:00 is at least 24 h before every target | Allowed |
| Calendar | Computed from the target time: UK local half-hour and weekday, weekend, the three fixed holidays, annual harmonics, clock-change flag, lead | Allowed (known in advance) |
| Solar geometry, region coordinates, installed capacity | Deterministic or static | Allowed |
| `weather_actuals` | Not loaded in E03 | **Prohibited**, at target times and as a proxy forecast. Admitting lagged observations needs a design change |
| `interruptions` | Not loaded | **Prohibited** as a feature; the table has no announcement time, even for planned work |
| `scenario_calendar` | `feature_eligible: false` | **Prohibited** |
| Later revisions and later vintages | Invisible | **Prohibited** |

Lags are elapsed UTC time, never row positions or wall-clock arithmetic (D-11). Series with
gaps are refused, so a lag steps further back only because a value is unpublished.

The static capacity and population reference data carry no publication time; they are
treated as known throughout, which is valid only because they never change here.

## 6. Implemented temporal safeguards

| Safeguard | Where |
| --- | --- |
| Reserved intervals refused when actual or weather containers are built (weather by valid time) | `pointintime.py` |
| Views, training labels and training origins refused beyond the last development origin | `splits.py`, `pointintime.py` |
| Loader opens four datasets only and drops 2025 rows on timestamp before parsing values | `benchmark.py` |
| Pinned seed, range, generator version and purpose; validated, unchanged files only | `benchmark.py` |
| Availability filtering and latest-known revision selection | `ActualSeries.known_at` |
| Elapsed-time seasonal lookup restricted to the origin's own targets | `PointInTimeView.seasonal_actual` |
| Single same-day vintage, no substitute | `PointInTimeView.weather` |
| Training label only if published by the fit cutoff, from an earlier origin | `training_label` |
| Gaps, early availability, ambiguous versions, partial or duplicate feeder sums refused | `pointintime.py`, `benchmark.py` |
| History for the MASE scale stops at the first unpublished value | `history_known_at` |

**Limits.** These prevent accidents; they are not tamper-proof. Code can still open the
CSV files or private attributes directly. Checksum verification and validation read all
years (neither result is returned by the loader), and the loader parses 2025 timestamps in
order to discard rows. `scoring_actual` and `training_label` return targets: the API cannot
stop a caller feeding them into a feature. The metric functions cannot tell where their
inputs came from. At E03A no feature matrix or fitted preprocessing existed; E03B added
them and repeats the future-perturbation test on the real feature and fitting path.

## 7. Baselines

All use only the view. None is fitted.

| Baseline | Forecast for target t |
| --- | --- |
| Persistence | The latest published actual, held flat over the horizon |
| Daily seasonal-naive | `seasonal_actual(t, 1)` |
| Weekly seasonal-naive | `seasonal_actual(t, 7)` |

Persistence holds an early-morning value, 24.5 hours old at the origin. For demand that is
near a trough and for solar near zero or low, so it is a **floor, not the bar to beat**.
The comparison bar for each technology and task is the **best of the three** on the
development folds. After clock changes, UTC lags are misaligned by an hour with local-time
demand shapes; this is reported as a stratum and the definitions are not altered after
seeing results.

## 8. Candidate models

| Order | Candidate | Content | Dependency |
| --- | --- | --- | --- |
| 1 | **Ridge regression** (interpretable) | Demand: local half-hour × rest-day effects, annual harmonics, lags, heating and cooling hinges and trailing forecast temperature. Solar: forecast irradiance, solar elevation and interactions. Wind: piecewise-linear basis in forecast wind speed. All: lead interactions | NumPy |
| 2 | **Histogram gradient boosting** | Same information, absolute-error loss, deterministic settings | scikit-learn |
| Deferred | Dynamic harmonic regression with ARMA errors, or other state-space models | Multiple seasonality and a stale origin make 336-step use costly; ridge is the interpretable statistical candidate | Statsmodels |
| Deferred | LightGBM | Only if candidate 2 is inadequate or too slow | LightGBM |
| Excluded | Neural networks | Not justified by 9 synthetic series | — |

Predeclared search space, at most 12 configurations per family, technology and task:

| Family | Grid |
| --- | --- |
| Ridge | penalty ∈ {0.01, 0.1, 1, 10, 100, 1000} on standardised features; trailing temperature window ∈ {24 h, 48 h} causal mean (solar and wind: no window, so 6) |
| Ridge fixed bases | temperature hinges every 3 °C from 3 to 24; wind knots every 2 m/s from 2 to 16 |
| Gradient boosting | learning rate ∈ {0.03, 0.1}; leaf nodes ∈ {15, 31, 63}; minimum leaf samples ∈ {100, 500}; 300 iterations; `early_stopping=False`; fixed `random_state` |

Predictions are clipped to be non-negative, and renewable predictions to installed
capacity; baselines already satisfy this. Widening a grid after seeing fold results is a
recorded design change.

## 9. Regional versus global models

| Arm | Fitted models per technology and task | Normalisation |
| --- | --- | --- |
| **Regional** (default) | One per region | Demand and lags divided by that region's training mean; renewables as capacity factor |
| **Global** | One pooled over the 3 regions, with region as a category | The same, so only pooling differs |

Both arms use identical features, folds, training rows, grids and metrics, and each family
is compared within itself. Nothing is pooled across technologies. A training mean that is
not positive is an error, not replaced.

Global is adopted only if it meets the [selection rule](#11-selection-rule) **and** no
region's MASE worsens by more than 5%. All nine series are reported for both arms. Three
regions are very little evidence, and all share one generating function, which **favours
pooling by construction**. No general conclusion about global models can be drawn.

## 10. Metrics

For series s, stratum S and error `e = forecast − actual` (MW):

| Metric | Definition |
| --- | --- |
| MAE | `mean(|e|)` — primary error |
| RMSE | `sqrt(mean(e²))` |
| Bias | `mean(e)`; positive means over-forecast |
| MASE | `MAE / Q_s`, where `Q_s = mean(|y_t − y_(t−336)|)` over history published by the fit cutoff |
| Relative MAE | model MAE / baseline MAE on **identical** points, for each of the three baselines |
| Capacity-normalised MAE | renewables: MAE / regional installed MW |
| Mean-normalised MAE | demand: MAE / mean(|actual|) of the same points |

- One weekly scale serves both horizons, so their MASE values are comparable. It is an
  in-sample scale that ignores publication delay, so **MASE below 1 does not mean the
  operational weekly baseline was beaten.** Use relative MAE for that.
- Each fold uses its own scale; the frozen 2025 evaluation uses the scale at its single fit.
- MAPE is not used: solar is zero at night.

### Zero denominators and missing values

| Case | Result |
| --- | --- |
| Denominator ≤ 1e-9 MW, including a perfect forecast (0/0) | Undefined, `ZERO_DENOMINATOR` |
| MASE scale ≤ 1e-9 MW | Undefined, `ZERO_SCALE` |
| History no longer than 336 half-hours | Undefined, `TRAINING_SHORTER_THAN_SEASON` |
| Any undefined member of a cross-series mean | Summary undefined, with the count; members are not dropped |
| Missing or non-finite forecast or actual, or no points | Error. Coverage must be 100% for every model and baseline |

No epsilon is added to a denominator. A series with an undefined primary metric cannot
support selection; that is reported to the owner, not worked around. Capacity or mean
denominators of zero follow the same rule.

### Aggregation and horizon-specific reporting

Compute per series over pooled points. Across series, take the **unweighted mean of
dimensionless metrics** only; never pool MW errors across technologies. Week-ahead windows
overlap, so one target appears at several leads; report by lead and do not treat points as
independent.

| Report | Content |
| --- | --- |
| Day-ahead | Overall and each of 48 lead half-hours |
| Week-ahead | Overall, lead day 1 to 7, and the 336-step curve |
| Per fold | All folds, not only the average |
| Strata | Season, rest day or working day, windows containing a clock change |
| Solar | All intervals (primary) and daylight only. The mask must come from solar geometry, never from actuals. Night zeros lower both MAE and the MASE scale |
| Peaks (demand) | Targets above the training 90th percentile. Conditions on outcomes, so diagnostic only |
| Optional diagnostics | Interruption-affected and scenario periods. Needs a separate evaluation-only loader; never used to fit, filter or select |

Uncertainty: for differences between two methods, average paired absolute errors per
origin, then use a moving-block bootstrap over origins (14-day blocks, 2,000 resamples,
fixed seed) and report 95% intervals. One year of one synthetic realisation limits what
this means.

## 11. Selection rule

Declared before any result exists; the thresholds are judgement, not statistics.

1. Primary score, per technology and task: mean over 12 folds of the 3-region mean MASE.
2. Order of simplicity: best baseline, regional ridge, global ridge, regional boosting,
   global boosting.
3. Starting from the best baseline and moving up, a candidate replaces the current choice
   only if it lowers the score by **at least 2%** and wins in **at least 8 of 12 folds**.
4. A negative result (a baseline is retained) is acceptable and reported.
5. If any candidate's MAE is below half the best baseline's, stop and investigate leakage
   and built-in skill before reporting it (R-07).

The same 12 folds serve tuning and comparison, so development scores are optimistic. Only
the frozen 2025 run is free of that selection effect, and it is still synthetic.

## 12. Benchmark limitations

- Demand and generation are generated **from** the weather, and weather forecasts are
  perturbations of that same weather. **Forecast skill is built in.**
- Forecast error growth is assumed, with no bias, regime dependence or real model failures;
  vintages have independent errors.
- Weather is a seasonal cycle plus autoregressive noise; no growth, EVs, heat pumps,
  tariffs, curtailment, outage of generation for its own reasons, or capacity change.
- Only three fixed-date holidays; no Easter or other movable holidays.
- Three highly similar regions sharing national weather components: series are not
  independent evidence.
- One year for selection and one for the final test; about one scenario per type per year.
- Publication delay is a fixed 24 hours and there are no revisions or missing data. Real
  sources revise and arrive irregularly (R-29).
- Interruption effects are invented and unpredictable at the origin.
- Cross-platform byte identity of the benchmark is unverified.
- Nothing is calibrated to real data.

**Permitted claim:** a method's behaviour under controlled, leakage-checked conditions on
synthetic data. **Not permitted:** any statement of accuracy for a real network, or that a
ranking here would hold on real data.

## 13. Resource expectations

| Item | Measured on macOS arm64, CPython 3.12.8 |
| --- | --- |
| Benchmark generation and validation | about 25 s, 333 MB peak |
| Development load (stdlib objects) | about 10 s, about 0.6 GB peak |
| 4.2 million seasonal lookups with all vintages (696 origins × 9 series) | about 21 s |

## 14. Dependency proposal

**Approved and adopted in E03B** at the pins below, as the optional `forecasting` extra
([verification](../milestones/enterprise/e03b-energy-forecasting.md#dependencies)). The
rest of this section is the E03A proposal as written.

### Current state

Declared: PyYAML at runtime; mypy, pytest, pytest-cov, ruff and type stubs for
development. The development machine's global Python happens to have NumPy 2.4.6, pandas
2.3.3, SciPy 1.17.1 and scikit-learn 1.8.0. They are **not** project dependencies, CI does
not have them, and no repository code imports them. Statsmodels and LightGBM are absent.

### Assessment

| Package | Verdict | Reason |
| --- | --- | --- |
| NumPy | **Add** | Arrays for about 0.7 million training rows per pooled fit |
| scikit-learn | **Add** | Tested ridge and histogram gradient boosting; quantile loss available for E04 |
| pandas | Do not add | Loading, aggregation and as-of logic already exist in the standard library; adds `python-dateutil`, `pytz`, `tzdata` |
| Statsmodels | Defer | No E03B candidate needs it; 0.15.0 requires pandas, patsy, formulaic and packaging |
| LightGBM | Defer | Duplicates boosting; needs NumPy, SciPy and narwhals, and on macOS typically a separately installed OpenMP library (`libomp`) |

### Proposed versions

As an optional extra, for example `forecast`, installed in CI and pinned in
`constraints.txt`.

| Package | Pin | Range | Licence (PyPI metadata) | Role |
| --- | --- | --- | --- | --- |
| numpy | 2.4.6 | `>=2.4,<2.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | direct |
| scikit-learn | 1.8.0 | `>=1.8,<1.9` | BSD-3-Clause | direct |
| scipy | 1.17.1 | constrained `<1.18` | BSD (classifier) | required by scikit-learn |
| joblib | 1.5.3 | constrained | BSD-3-Clause | required |
| threadpoolctl | 3.6.0 | constrained | BSD-3-Clause | required |

Why not the newest releases (PyPI metadata read on 2026-11-28): NumPy 2.5.5 and SciPy
1.18.1 require Python ≥ 3.12, so they cannot serve 3.11. scikit-learn 1.9.1 supports 3.11
but adds a `narwhals` dependency; joblib 1.6.0 adds `cloudpickle`. Fixes and security
notices in the newer releases were **not** reviewed; do that at adoption.

**Compatibility:** PyPI lists CPython 3.11 and 3.12 wheels for the NumPy, SciPy and
scikit-learn pins on macOS (arm64 and x86_64) and Linux (x86_64 and aarch64, glibc;
tags `manylinux_2_27`/`2_28`); joblib and threadpoolctl are pure Python. On Apple silicon
the listed SciPy and scikit-learn wheels need macOS 12 or later. Nothing was installed or
tested; Python 3.11 was not available locally.

**Licences:** all are permissive and appear compatible with this MIT project; this is not
legal advice. Binary wheels bundle compiled components (such as BLAS and OpenMP or
compiler runtimes) under their own terms, some with runtime-library exceptions. Check the
licence files in the actual wheels on both platforms at adoption. pandas, Statsmodels and
patsy declare BSD licences; the LightGBM 4.7.0 licence file is MIT.

**Footprint:** download about 62 MB for CPython 3.11 Linux x86_64 and about 34 MB for
CPython 3.12 macOS 14 arm64 (sum of listed wheels). Installed size of the same versions on
this macOS arm64 machine: about 122 MB (SciPy 71, scikit-learn 30, NumPy 20, joblib 1).
Linux installed size was not measured.

**Memory:** peak process memory fitting **random** arrays with 30 `float64` features using
the already present global packages (no benchmark data, no accuracy measured):

| Rows | Represents | Ridge | Gradient boosting (300 iterations, 63 leaves) |
| --- | --- | --- | --- |
| 245,000 | one regional week-ahead fit | 0.30 GB | 0.44 GB (about 5 s) |
| 735,000 | pooled week-ahead fit | 0.54 GB | 0.77 GB (about 6 s) |

These include about 0.18 GB of imports and exclude the loader. **Estimate** for E03B:
1.5 to 2 GB peak if the loaded data is held while fitting, and up to a few hours for the
full grid. Real features, categories, platforms and thread counts will differ.

### Alternatives

| Option | Gain | Cost |
| --- | --- | --- |
| Standard library only | No change to dependencies | Hand-written solver, very slow at this size; no practical gradient boosting |
| NumPy only (smallest) | About 20 MB installed here; ridge is a few lines | No gradient boosting without writing one. Reasonable if the owner wants ridge and baselines first |
| **NumPy + scikit-learn (recommended)** | Both priority candidate families | About 122 MB and five packages |
| LightGBM instead of scikit-learn boosting | Often faster | Still needs NumPy and SciPy; macOS OpenMP setup; ridge written by hand |

Recommendation: approve NumPy and scikit-learn at the pins above. It is the smallest
addition that covers **both** interpretable regression and gradient boosting.

## 15. E03B implementation clarifications and outcome

The [E03B record](../milestones/enterprise/e03b-energy-forecasting.md) lists the
[clarifications fixed before any score existed](../milestones/enterprise/e03b-energy-forecasting.md#clarifications-fixed-before-any-score-existed),
including how the pooled 5% limit is measured and how trailing temperature windows are
truncated. The registered thresholds, grids and absolute-error loss were not changed after
results were seen.

**Outcome that affects this design:** gradient boosting with absolute-error loss can fail
on solar. It starts from the median training label, which is exactly zero when more than
half the labels are night zeros, and some such fits predicted zero everywhere
([evidence](../milestones/enterprise/e03b-energy-forecasting.md#read-first-solar-boosting-failed-to-train-in-some-folds)).
The design did not anticipate this. Section 8 is left as registered; any correction needs
an owner decision before the 2025 evaluation and must be disclosed as made after seeing
2024 results.

## 16. E03C-A frozen protocol

The [E03C-A record](../milestones/enterprise/e03c-holdout-protocol.md) and
[`holdout_protocol_e03c.json`](../../configs/holdout_protocol_e03c.json) govern the 2025
evaluation. Where they differ from the sections above, they take precedence. Differences:

| Topic | Change | When decided |
| --- | --- | --- |
| Solar day-ahead model | Regional ridge (penalty 10) replaces the E03B selection, boosting. The selection rule was not rerun | **After** 2024 results, **before** any 2025 value was opened |
| What is evaluated | Six regional ridge models and all three baselines. Other E03B candidates are not fitted or scored on 2025 (narrows final-protocol step 5) | E03C-A |
| 2025 primary score | Mean over 12 target-month groups, each scaled by the single frozen scale, as in the frozen diagnostic; region metrics pooled over all points are also reported | E03C-A |
| Primary comparator | Each task's best E03B development baseline, fixed in the protocol | E03C-A |
| Uncertainty | The 14-origin block bootstrap is unchanged; added: a 28-origin sensitivity, per-origin summaries and, week-ahead, non-overlapping origin subsets | E03C-A |
| Failed fits | Predeclared [stop rules](../milestones/enterprise/e03c-holdout-protocol.md#failed-fit-safeguards) (section 8 did not anticipate them). The 5% renewable-zero limit is provisional until validated on development data | E03C-A |
| Reruns | Step 5's disclosed reruns are enforced by a [persistent attempt ledger](../milestones/enterprise/e03c-holdout-protocol.md#persistent-attempt-ledger); a failed or interrupted real attempt is consumed | E03C-A acceptance |

Grids, features, origins, horizons, baselines, clipping and metric definitions are
unchanged. No hyperparameter search was run.
