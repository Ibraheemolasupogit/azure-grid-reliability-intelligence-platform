# E03B: Multi-horizon Forecasting And Development Evaluation

Status: **implemented locally, awaiting owner review.** Not committed. Base commit
`1d795900a725a605a2b01a0e6c2fdcd07a714fca` (E03A). At entry the tree was clean, local and
remote `main` matched, and both GitHub workflows had succeeded on that commit.

All data is synthetic and forecast skill is built into it. **Nothing below is real-world
forecasting accuracy.** Scores come from the 12 folds that were also used for tuning and
selection, so they are optimistic. **2025 was not trained on, evaluated or used to
select.** No prediction intervals, public data or cloud resources.

Full tables: [development results](../../forecasting/results/e03b/development-results.md)
(generated). Machine-readable record:
[evidence.json](../../forecasting/results/e03b/evidence.json).

## Read first: solar boosting failed to train in some folds

With the registered absolute-error loss, boosting starts from the **median** training
label. Solar is exactly zero at night, so in winter-weighted training windows more than
half the labels are zero and that median is exactly 0. Some of those fits then predicted
**exactly 0 MW everywhere**. Four single-fold refits (regional week-ahead, one region)
were used to diagnose it: the two failing fits had two-leaf trees and a training error
that did not move over 300 iterations; the other two trained normally.

Checked over every solar boosting configuration, fold and region (stored predictions):

| Training-label median | All-zero output | Non-zero output |
| --- | --- | --- |
| Above 0 | 0 | 1,224 |
| Exactly 0 | 336 | 168 |

A zero median was **necessary but not sufficient** here.

| Arm and horizon | Folds with a zero median | All-zero output |
| --- | --- | --- |
| Regional, day-ahead | 2024-02 to 2024-05 | None |
| Pooled, day-ahead | 2024-02 to 2024-05 | All regions in those folds |
| Regional, week-ahead | 2024-03 to 2024-05 | All regions in March and April, one region in May |
| Pooled, week-ahead | 2024-03 to 2024-05 | All regions in those folds |

Why some zero-median fits survive was **not established**; scikit-learn's split search was
not traced.

Consequences:

- The solar **pooled** and **week-ahead** boosting scores (MASE 1.10–1.39) measure this
  failure. They are **not** evidence about boosting's ability or about pooling.
- The selected **solar day-ahead** model is regional boosting. None of its folds produced
  all-zero output, but four of them met the failure's necessary condition. Treat it as
  **fragile**.
- Frozen-fit and 2024-12 training windows have a positive median (zero share about
  0.48–0.49, close to the 0.5 threshold). The margin for a future training window is small.
- The registered loss, settings, thresholds and selections were **not changed** after the
  results were seen. No automatic degeneracy check was added.

## Delivered

- Optional extra `forecasting` with pins in `constraints.txt`; a CI job installs it on
  Ubuntu and macOS with Python 3.11 and 3.12. The core package still needs PyYAML only.
- In `grid_reliability.energy.forecasting`: baselines, features built only through the
  point-in-time view, ridge and histogram gradient boosting with fold-fitted
  preprocessing, evaluation, the selection rule, and a checkpointed experiment CLI
  (`prepare`, `probe`, `search`, `finalize`, `verify`).
- `scripts/run_energy_forecasting.py` (memory-limited supervisor),
  `scripts/verify_forecasting_install.py` and
  `scripts/render_energy_forecasting_results.py`.
- Tests for selection rules, baselines, features, leakage, reproducibility, artefacts and a
  miniature end-to-end run. `*.npz` and `.coverage.*` added to `.gitignore`; pytest now
  names its coverage settings file.

The legacy hourly pipeline and the E01 and E02 code paths were not changed.

## Selection decisions

Registered rule: start at the best baseline; a more complex candidate replaces the current
choice only with at least 2% lower mean MASE and wins in at least 8 of 12 folds; a pooled
model may not worsen any region by more than 5%. Thresholds were not changed.

| Task | Best baseline (MASE) | Selected (MASE) | Reduction | Selected settings |
| --- | --- | --- | --- | --- |
| Demand, day-ahead | Weekly naive (0.966) | Ridge, regional (0.524) | 45.7% | penalty 10, 48 h temperature window |
| Demand, week-ahead | Weekly naive (0.977) | Ridge, regional (0.583) | 40.3% | penalty 100, 48 h window |
| Solar, day-ahead | Daily naive (0.983) | **Boosting, regional (0.325)**, fragile, see above | 66.9% | rate 0.03, 15 leaves, min leaf 100 |
| Solar, week-ahead | Daily naive (1.015) | Ridge, regional (0.477) | 53.0% | penalty 0.01 |
| Wind, day-ahead | Persistence (0.830) | Ridge, regional (0.296) | 64.3% | penalty 100 |
| Wind, week-ahead | Persistence (0.946) | Ridge, regional (0.432) | 54.3% | penalty 0.01 |

No model was adopted for beating persistence alone: every ladder starts at the best of the
three baselines, which is persistence only for wind. Selection here is a **development
choice**, not promotion to any operational use.

### Model comparison (mean MASE over 12 folds)

| Method | Demand day | Demand week | Solar day | Solar week | Wind day | Wind week |
| --- | --- | --- | --- | --- | --- | --- |
| Persistence | 5.690 | 5.619 | 2.843 | 2.848 | 0.830 | 0.946 |
| Daily seasonal-naive | 1.946 | 1.673 | 0.983 | 1.015 | 0.857 | 0.954 |
| Weekly seasonal-naive | 0.966 | 0.977 | 0.985 | 1.028 | 0.974 | 0.970 |
| Ridge, regional | 0.524 | 0.583 | 0.363 | 0.477 | 0.296 | 0.432 |
| Ridge, pooled | 0.529 | 0.586 | 0.358 | 0.474 | 0.294 | 0.432 |
| Boosting, regional | 0.586 | 0.652 | 0.325 | 1.097 ‡ | 0.299 | 0.436 |
| Boosting, pooled | 0.549 | 0.619 | 1.392 ‡ | 1.370 ‡ | 0.296 | 0.429 |

‡ Includes the training failure described above.

### Selected models by region (MW)

| Task | MAE East / North / South | RMSE | Bias | Best-baseline MAE |
| --- | --- | --- | --- | --- |
| Demand day | 0.168 / 0.153 / 0.143 | 0.219 / 0.203 / 0.187 | −0.015 / −0.004 / −0.004 | 0.309 / 0.276 / 0.268 |
| Demand week | 0.187 / 0.173 / 0.157 | 0.245 / 0.227 / 0.206 | −0.008 / +0.003 / −0.006 | 0.311 / 0.283 / 0.267 |
| Solar day | 0.071 / 0.048 / 0.042 | 0.154 / 0.112 / 0.093 | +0.001 / −0.006 / −0.004 | 0.200 / 0.146 / 0.132 |
| Solar week | 0.102 / 0.070 / 0.062 | 0.213 / 0.148 / 0.128 | +0.010 / +0.003 / +0.003 | 0.208 / 0.152 / 0.135 |
| Wind day | 0.196 / 0.154 / 0.260 | 0.287 / 0.231 / 0.373 | −0.002 / −0.007 / +0.036 | 0.553 / 0.470 / 0.670 |
| Wind week | 0.290 / 0.237 / 0.355 | 0.399 / 0.345 / 0.498 | −0.017 / −0.012 / +0.009 | 0.617 / 0.541 / 0.775 |

### Regional against pooled

**No pooled model was adopted in any task.**

- Ridge: pooled and regional mean MASE differ by at most 1.5% in every task (at most
  1.6% in any region). Pooled was slightly worse for
  demand and slightly better for solar (1.5% day-ahead, below the 2% threshold despite 11
  of 12 fold wins; 0.5% week-ahead). Wind differs by 0.6% day-ahead and not at all
  week-ahead.
- Demand boosting: pooling improved on regional boosting (every region better than the
  regional counterpart) but stayed behind regional ridge; against ridge its worst region
  was 6.4% (day) and 9.6% (week) worse.
- Wind boosting: pooled week-ahead had the lowest wind week-ahead score (0.429 against
  0.432), 0.8% better with 8 fold wins: below the threshold, so **not adopted**.
- Solar boosting: not interpretable (training failure).

Negative results: for demand at both horizons, regional boosting scored about 12% worse
than regional ridge and pooled boosting about 5–6% worse. Boosting did not clear the
threshold for wind; extra complexity bought little on this benchmark.

### Horizons and strata

- Selected models beat the best baseline (rMAE below 1) at every reported lead step and
  lead day. Week-ahead rMAE worsens from lead day 1 to 7: demand 0.56 → 0.62, solar
  0.38 → 0.54, wind 0.37 → 0.55 (the largest demand value is day 5, 0.62).
- Demand is weakest relative to the baseline in summer (rMAE 0.73 day, 0.78 week). Its
  scaled error rises above the training 90th percentile (0.84 against 0.52 overall, day)
  and in windows with a clock change (0.87, day).
- Solar scaled error is highest in spring and summer. Solar **night** rMAE is meaningless:
  the baseline is almost exact at night, so the ratio has a near-zero denominator.
- Paired 14-origin block-bootstrap intervals are in the generated results. Ridge pooled
  against regional includes zero for demand and wind, and excludes it, by a very small
  margin, for solar. **No interval was computed between solar day-ahead boosting and
  ridge**; only the registered pairs were run.

### Frozen diagnostic (reported, never used to select)

One fit through 2023 applied to all of 2024. Selected models: demand 0.533 day and 0.594
week; solar 0.321 and 0.461; wind 0.308 and 0.445. Solar boosting scores 0.31–0.43 here
because this training window has a positive median; for solar week-ahead and pooled
day-ahead this ordering **contradicts** the monthly ladder. The ladder stands as
registered.

### Derived net demand (demand − solar − wind)

Mean MASE of the selected components: **0.355** day-ahead and **0.468** week-ahead, against
0.996 for weekly naive, 1.135–1.137 for daily naive and 1.94 for persistence. It is an
accounting difference of separate models, not a model of its own.

## R-07 leakage and built-in skill investigation

The trigger (a model MAE below half the best baseline's) fired for **every solar and wind
family representative** in all three regions (13 investigations). It did not fire for
demand; the closest case, selected day-ahead ridge in GRID-SOUTH, is 0.533.

Procedure: refit the flagged configuration on all 12 folds without forecast weather. In all
13 cases the MAE ratio rose from 0.32–0.49 to 0.77–0.92 and no region stayed below 0.5, so
each is recorded as `SKILL_DEPENDS_ON_FORECAST_WEATHER`.

**Meaning:** the large gains come from forecast weather. In this generator, generation is
computed from weather and forecasts are perturbations of that same weather, so this is the
expected **built-in skill**, not evidence of real-world skill. The ablation does not by
itself exclude leakage; that rests on the checks below. It also cannot detect feature
choices shaped by knowledge of the generator (R-35).

## Physical bounds

Violations are counted on raw predictions, then clipped to zero for demand, and to
`[0, installed capacity]` for solar and wind. Per-model counts and the score before and
after clipping are in the generated results.

- Demand: no negative values and none above summed feeder firm capacity (a diagnostic, not
  a registered bound).
- Ridge breaks the lower bound often: solar day-ahead 12,925 of 51,696 points (largest
  0.036 MW); wind week-ahead 16,837 of 361,872 (largest 0.58 MW) below zero and 500 above
  capacity (largest 1.11 MW).
- Clipping lowers ridge MASE slightly (for example solar day-ahead 0.373 → 0.363, wind
  day-ahead 0.302 → 0.296) and barely changes boosting.
- Solar night values are **not** forced to zero (not registered). Ridge predicts up to
  0.058 MW at night; boosting predicts tiny positive values at most night points.

## Temporal leakage evidence

- All features and baselines were generated through the point-in-time view, with an
  independent audit of every value returned. Per technology: 8,523,216 actual reads and
  801,792 weather reads; minimum slack before the origin 0 s for actuals and 3,600 s for
  weather. No negative slack.
- Pre-search gate on the real benchmark (3 technologies × the 2024-01 and 2024-07 folds):
  all unknown actuals replaced, later revisions added and later vintages replaced.
  Features, baselines, labels, normalisers, MASE scales and peak thresholds were identical,
  as were all **48 of 48** model checks (ridge coefficients and standardiser, and
  predictions for both families and arms). No score was computed before the gate passed.
- Tests add future-perturbation checks on earlier predictions, a gate that must fail when
  preprocessing is deliberately made to see the future, and refusal of 2025.
- No random split: boosting uses `early_stopping=False` (the library default enables a
  random validation split on large samples) and a static test rejects random-splitting
  utilities. On more than 200,000 rows scikit-learn still draws a **seeded** subsample to
  choose histogram bin edges, from training rows only; it is not a validation split.
- 2025: containers and views refuse reserved intervals; the last development origin is
  2024-12-24. The loader still parses 2025 timestamps to discard those rows, and checksum
  and validation steps read whole files (unchanged from E03A).

## Clarifications fixed before any score existed

The design did not specify these. Each was fixed before the first real-benchmark score.

1. The 48-hour trailing temperature window is truncated at the vintage issue time.
2. The pooled 5% limit is checked against **both** the current choice and the same-family
   regional model (the stricter reading).
3. Ridge demand includes weekday indicators and lead interactions with daily, weekly and
   latest lags, 24-hour mean, temperature and trailing temperature; solar interacts lead
   with elevation and irradiance; wind with speed.
4. Ridge intercept is the training-target mean on standardised features; constant columns
   become zero. Boosting demand receives both temperature windows.
5. One configuration per family and arm is chosen across all regions, by mean MASE.
6. Solar elevation uses an independent textbook formula, not generator code.
7. R-07 procedure: the no-forecast-weather ablation and outcome rule above.
8. Saved models cover the 2024-12 and frozen folds for each family and arm representative.

During the run, checkpoint hashing was split before any real result existed into
prediction sources (which invalidate checkpoints) and scoring or selection sources
(recorded at preparation and finalisation). **No scoring or selection source changed
between preparation and finalisation.**

## Dependencies

| Package | Version | Declared licence |
| --- | --- | --- |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| scikit-learn | 1.8.0 | BSD-3-Clause |
| scipy | 1.17.1 | BSD |
| joblib | 1.5.3 | BSD-3-Clause |
| threadpoolctl | 3.6.0 | BSD-3-Clause |

- **Advisories:** the OSV database and PyPI reported none for these five versions when
  checked on 2026-11-28; none was yanked. This is a point-in-time check.
- **Clean installation:** from disposable copies into new virtual environments on macOS
  arm64, CPython 3.11.18 and 3.12.8: exact pins, `pip check` passed (about 225 and
  212 MB per environment). Only existing setuptools licence-metadata deprecation warnings.
  Global Python was not modified.
- **Bundled binaries:** the declared package licences are permissive, but the wheels carry
  compiled components under their own terms. NumPy and SciPy licence files (Linux and
  macOS) list OpenBLAS (BSD-3-Clause), LAPACK (BSD-3-Clause-Open-MPI), the GCC runtime
  (GPL-3.0-or-later with the GCC runtime library exception) and libquadmath
  (LGPL-2.1-or-later). scikit-learn bundles libgomp (Linux) or libomp (macOS); the SciPy
  macOS wheel bundles libgcc_s, libgfortran and libquadmath. This repository does not
  redistribute them. **A container image or other redistribution would carry obligations.**
  This is not legal advice.
- On these macOS wheels NumPy uses Apple Accelerate; Linux results may differ.

## Run, resources and interruptions

One worker process; numerical libraries limited to 4 threads. The supervisor samples
process-tree resident memory about every 0.25 s and kills the tree above 4 GB (never
triggered). A shorter spike could be missed.

| Stage | Wall time | Awake time | Peak process-tree memory |
| --- | --- | --- | --- |
| prepare (with leakage gate) | 22,485 s | about 10 min (from sample count) | 2.01 GB |
| probe (timing only) | 2,174 s | 71 s | 1.45 GB |
| search, 240 configurations | 7,338 s | 7,338 s | 1.91 GB |
| finalize (including 13 ablations and refits) | 362 s | 362 s | 1.82 GB |
| verify, Python 3.11, 4 threads | 124 s | 124 s | 1.61 GB |
| verify, Python 3.12, 1 thread | 271 s | 271 s | 1.69 GB |

- **Size estimate before the search:** 96 ridge and 144 boosting units; the largest fit has
  672,588 rows × 136 columns (pooled week-ahead). From the probe, about 5–6 hours awake was
  estimated; the search took about 2 hours.
- `prepare` peaked slightly **above the 2 GB target** and below the 4 GB limit.
- **Sleep:** the Mac slept during `prepare` and `probe` (on battery, lid closed at least
  once), inflating wall times and some probe fit times. `caffeinate -i` and an awake clock
  were then added to the supervisor; it prevents idle sleep, not lid-closed sleep. The
  search ran without sleep. Per-unit "seconds" in run records use the wall clock.
- No stage was killed or restarted, and the full search ran **once**. Beyond it: 24
  refits and the ablations in `finalize`, the verification refits, and a few single-fold
  solar fits to diagnose the failure.
- Run directory about 1.1 GB, including 642 MB of rebuildable prepared arrays.

## Reproducibility

- Benchmark: seed 20260201, generator 1.0.0. The four loaded datasets match the E03A
  checksums. For lineage, the reused benchmark's `manifest.json` is
  `45bf8e99773e00dadc8499d3a5f8def03b91b43a818554a3462f610d334e5022` and
  `quality_report.json` is
  `431c5f34a110e58c8bc1a26bd2ba48ae50942ad9314c8685e4e2b2c7b76a6a61`. These two were
  computed after the run; `run.json` does **not** record them, and the E03A consumer
  run-receipt design is still not implemented.
- Protocol hash `af4077989ed98305e600f4a1f9170cb91e7b056f456cf4283b980f4676db3567`; source
  hashes, grids, folds, seeds and environment are in `evidence.json`.
- `finalize`: 24 of 24 refits of the 2024-12 fold were bit-identical to the search.
- 48 saved artefacts:

| Verification | Reload bit-identical | Refit bit-identical | Largest refit difference |
| --- | --- | --- | --- |
| Python 3.11.18, 4 threads (as the search) | 48/48 | 48/48 | 0 MW |
| Python 3.12.8, 1 thread, same machine | 48/48 | 26/48 | 6.2 × 10⁻¹¹ MW |

The second check changed Python and thread count together, so the cause of the tiny
differences is not separated. Neither run tests another operating system or CPU.

**Evidence location (local, Git-ignored):**
`outputs/energy_forecasting/e03b-af4077989ed9/` holds the run records, all search
predictions, saved models and logs, plus:

- `diagnostics/`: solar scripts and outputs. The all-fold count was re-run at completion
  without fitting and reproduced 1,224 / 168 / 336; the single-fold refit output is copied
  from the session transcript, not re-run.
- `lineage/`: the benchmark `manifest.json` and `quality_report.json`.
- `logs/validation/`: mutation, full-suite and final quality logs, with re-run logs.
- `logs/dependencies/`: clean-install, advisory and licence-scan output copied from the
  session transcript. The licence scan's keyword "mentions" are substring matches and are
  not evidence of a licence.
- `SHA256SUMS`: checksum of every preserved file.

Prepared arrays and the benchmark CSV files were left out; `prepare` and the benchmark
target rebuild them. The logs contain local file paths. It is not backed up by Git. Ridge models are JSON;
boosting models are joblib, which is **pickle-based: load only files you created**.

### Refit instructions

From a disposable copy of the repository, in a new virtual environment:

```bash
python -m pip install -c constraints.txt -e ".[dev,forecasting]"
make energy-data-benchmark          # writes the ignored benchmark inside the copy
RUN=/path/to/new/run-directory
python scripts/run_energy_forecasting.py --run "$RUN" --threads 4 -- prepare \
  --benchmark data/processed/energy/benchmark --base-commit "$(git rev-parse HEAD)"
python scripts/run_energy_forecasting.py --run "$RUN" --threads 4 -- search
python scripts/run_energy_forecasting.py --run "$RUN" --threads 4 -- finalize
python scripts/run_energy_forecasting.py --run "$RUN" --threads 4 -- verify --label local
python scripts/render_energy_forecasting_results.py --run "$RUN" --out /path/to/tables
```

Completed search units are skipped on rerun. A disposable copy has its own Git index but
no history, so pass the base commit from the original repository. The `make` and
`--base-commit` lines were not re-executed as written for this record.

## Validation results

macOS 15.6.1 arm64, local only. Tests and profiles ran in disposable copies with isolated
virtual environments; lint, format and type checks also ran on the working tree during
development, as did focused tests.

| Check | Result |
| --- | --- |
| `make quality` (Ruff lint and format, strict mypy, tests with coverage), CPython 3.11.18 | Passed; 164 source files type-checked; 414 tests (357 at E03A, 57 new); coverage 89.28% (threshold unchanged at 80%) |
| Reverse order; isolation; each test alone | 414 passed; 35 seeded runtime files unchanged (409 passed, 5 skipped by design); 414 run individually, 0 failed |
| Forecasting, energy time, energy data and legacy forecasting tests | 167 passed (run before the final coverage-setting change) |
| Forecasting tests, CPython 3.12.8 | 101 passed (same timing) |
| Development-only environment (no forecasting libraries), `pytest --cov` | 376 passed, 2 test modules skipped; coverage 80.62%, **only just above the threshold** |
| `make verify-forecasting-install`, 3.11 and 3.12 | All five pins and imports confirmed |
| `verify-default-profile`, `verify-integrity-ci` | Default blocked exactly as documented; CI stages and inspections passed |
| Energy CI fixture; CI profile with inspection run twice; tests after the pipeline | Passed; 173 runtime and dashboard files unchanged by tests; no unignored changes in the copy (run before the final coverage-setting change) |
| Repository checker; blueprint checks | Passed; 5 passed |
| Bicep | **Not validated** (Azure CLI unavailable, validator exit 3); templates unchanged |
| E03A safeguards removed one at a time | 25 of 25 caught |
| E03B safeguards removed one at a time | 17 of 20 caught at first; 20 of 20 after adding three tests |
| Experiment code against the working tree | `src` and the supervisor identical; protocol and decision-source hashes match |
| Global Python; pre-existing runtime files | Global package list unchanged; all 28 files unchanged, new files only in the evidence directory |

### Defects found during validation

- **Missing tests:** nothing exercised three guards: the passed-leakage-gate requirement,
  refusal of changed prediction source, and refusal of another fold's statistics. Tests
  were added; no source changed.
- **CI-breaking coverage error:** the first complete quality run with the new tests ended
  in `Can't combine statement coverage data with branch data` although every test passed.
  Helper processes started from temporary directories (the memory-limit test's child, and
  the `multiprocessing` resource tracker started through scikit-learn's thread pool) did
  not find the coverage settings. CI's coverage step would have been affected. Fixed by
  passing `--cov-config=pyproject.toml` in the pytest settings and ignoring
  `.coverage.*`.
- **Lint:** eight style errors in the results renderer, written after the previous lint
  run. After the fix all 2,112 numbers in the regenerated tables were unchanged.

None of these changed prediction, scoring or selection code.

## Limitations

- Synthetic data with built-in skill; no real-world accuracy claim. 12 folds from one year
  serve both tuning and selection (R-36). Three similar regions are not independent
  evidence.
- Solar boosting training failure (above); the selected solar day-ahead model is fragile.
- Author knowledge of the generator may have shaped feature choices (R-35).
- Thresholds are judgement, not significance tests.
- Leakage safeguards prevent accidents; they are not tamper-proof.
- No prediction intervals or probabilistic evaluation. No serving, registry or monitoring.
- Saved models exist for two folds per representative; other folds require refitting.

## Not verified

- The changed GitHub workflow (nothing was committed or pushed), and therefore Linux.
  Python 3.11 was verified on macOS arm64 only; no local Linux check (Docker unavailable).
- x86_64, other BLAS libraries and cross-platform numerical identity.
- Bicep (Azure CLI unavailable).

## Decisions for owner review

1. **Solar boosting before any 2025 evaluation.** Options: (a) keep E03B as it is and
   report the failure; (b) pre-register a corrective protocol for solar boosting, such as
   training on geometric-daylight rows only or another loss, and rerun that comparison on
   2023–2024; (c) use regional ridge for solar day-ahead instead of the fragile model.
   Any change is made **after seeing 2024 results** and must be disclosed as such.
2. Whether the frozen 2025 protocol needs an automatic degenerate-fit check that stops the
   evaluation.
3. Accept the selections and thresholds as recorded.
4. Whether E03C should add the consumer run-receipt lineage before the final evaluation.

## Recommended E03C scope (proposal, not started)

**Entry:** E03B accepted and committed with green workflows, including the new
installation job on Linux; decisions 1 and 2 recorded before any 2025 value is read.

1. Record a method freeze: per task the model, settings, features, post-processing,
   metrics, strata and source and dependency hashes. If solar day-ahead changes, record
   the change and that it followed 2024 results.
2. Add the consumer run receipt, including benchmark manifest and quality-report
   checksums, and a stop rule for degenerate fits. Test both on development data only.
3. Add a separate, explicit access path for the reserved year, leaving the development
   guard unchanged. Test it on invented data before real use.
4. Fit each frozen method once on 2023–2024, check the fits **before** scoring, then run
   the registered 2025 origins once, without refitting.
5. Report selected models beside all three baselines, whatever the outcome. No tuning or
   reselection after 2025 is opened. Synthetic data, so no real-world accuracy claim.

Excluded: prediction intervals (E04), public data, cloud resources and serving.

E03C and E04 have **not** been started.
