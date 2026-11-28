# E03A: Forecasting Experimental Design And Temporal Safeguards

**Status: implemented locally; awaiting owner review. Uncommitted. Not run on GitHub.**

Baseline: `a053e82` (clean at start). The owner reports both GitHub workflows passed on it;
this was not independently inspected. No dependency was installed or declared, no external
dataset downloaded (public package metadata and the LightGBM licence file were read for the
dependency assessment), no cloud operation, no commit or push. E03B and E04 have not
started. **No model or baseline was fitted or evaluated, and no forecast error was
computed.**

## Delivered

| Area | Change |
| --- | --- |
| [Experimental design](../../forecasting/enterprise-experimental-design.md) | Targets, grain, origins, horizons, splits, feature availability, baselines, candidates, regional versus global, metrics, selection rule, final protocol, limitations, dependency proposal |
| `energy/forecasting/splits.py` | Horizons, daily origins, 12 folds, frozen diagnostic fold, 358 pre-registered final origins (dates only), reserved-year guards |
| `energy/forecasting/pointintime.py` | Reserved-refusing containers, as-of actuals, seasonal lookup, same-day weather vintage, training-label eligibility |
| `energy/forecasting/benchmark.py` | Pinned, validated, development-only loader; complete regional sums |
| `energy/forecasting/metrics.py` | MAE, RMSE, bias, MASE scale, ratios with explicit undefined values |
| Tests | `test_energy_forecasting_safeguards.py` and `test_energy_forecasting_metrics.py` (44 tests) |
| Records | Risk register section 9, roadmap, contracts note, forecasting index, changelog |

The legacy hourly pipeline, the generator, benchmark configuration, contracts, dependencies
and CI workflows are unchanged.

## Design in brief

9 regional series (demand, solar, wind × 3), MW, 30-minute. Origin 06:00 UTC; targets from
00:00 UTC next day; 48 and 336 steps, direct. Development: monthly expanding folds over
359 origins in 2024, trained from 2023. Final: one frozen fit, 358 origins in 2025.
Baselines: persistence, daily and weekly seasonal-naive. Candidates: ridge, then histogram
gradient boosting; regional by default against pooled global. Primary score MASE, with
relative MAE against every baseline.

## Findings from the benchmark's timing

- With the 24-hour publication delay, the newest actual at an origin is 24.5 hours old.
  Day-ahead daily-seasonal inputs are 2 or 3 days old, not 1; week-ahead weekly inputs are
  7 or 14 days old.
- Vintages end on 2025-12-23, so that is the last 2025 origin with a same-day vintage.
- Some 2024 vintages have 2025 valid times derived from 2025 weather. Filtering by issue
  time alone would have leaked them.
- Persistence from an early-morning value is a weak floor, so the comparison bar is the
  best of the three baselines.

## 2025 exposure

2025 is untouched by model development but **not unseen**. E02 inspected 2023–2025
aggregate statistics and then tightened feeder headroom. E03A reread those recorded
statistics and read the generator. It also rebuilt the unchanged benchmark in a disposable
copy, seeing validation status and whole-range row counts only
([details](../../forecasting/enterprise-experimental-design.md#prior-exposure-of-2025)).

## Validation results

macOS 15.6.1 arm64, CPython 3.12.8, local only. Tests, builds and profiles ran in disposable copies;
lint, format and type checks were also run read-only on the working tree during development,
as were the focused tests (with bytecode and pytest caching disabled on the first runs).

| Code | Check | Result |
| --- | --- | --- |
| A1 | Ruff lint, Ruff format check, strict mypy | Passed; 156 source files type-checked |
| A2 | Focused regression: new safeguard and metric tests, energy time, energy data, legacy forecasting | 110 passed |
| A3 | `make quality` (full suite with coverage) | 357 passed (313 before E03A, 44 new); 88.83% (threshold unchanged at 80%) |
| A4 | Reverse order; suite again after the CI profile | 357 passed each time; 173 runtime and dashboard files unchanged by tests |
| A5 | Isolation; each test alone | 35 seeded runtime files unchanged (352 passed, 5 skipped by design); 357 run individually, 0 failed |
| A6 | Real benchmark, structure only | Generation and validation passed (333 MB peak). Loader: 9 series × 35,088 half-hours ending 2024-12-31 23:30; 314,064 weather rows per region. All weather and seasonal lookups resolved for 696 origins × 9 series (4,209,408 seasonal lookups). 108 perturbation checks (12 fold-start origins × 9 series) changed no input. Load about 10 s, 0.6 GB peak |
| A7 | Safeguards removed one at a time | 25 of 25 caught by the new tests |
| A8 | `verify-default-profile`, `verify-integrity-ci`, energy CI fixture, CI profile with inspection run twice | Default blocked exactly as documented; CI stages and inspections passed both times; no tracked or unignored changes in the copy |
| A9 | Repository checker, blueprint checks, Bicep | Checker passed; 5 blueprint checks passed; Bicep **not validated** (Azure CLI unavailable, validator exit 3); templates unchanged |

Development-loader checksums from the A6 build (SHA-256), for E03B run records:

| File | SHA-256 |
| --- | --- |
| `network_topology.csv` | `433c48499f40afe002d4b7007e648fa16546d59ee3541fa5b621406ec07aa442` |
| `demand.csv` | `a0d87a2f386c956c000bb3d5d44ce0008d65a9f76a6a05dd1ddbe41bb03b9835` |
| `renewable_generation.csv` | `c48bb1841645d7d06488f7654e75b29fba27e1355aaf5efe31824e78d7830103` |
| `weather_forecasts.csv` | `bc8d30f5c902eb34b534e94fa294be3d41288b5f16dc2e5fbf6a01befec30653` |

The loader pins seed, range, generator version and purpose, **not** these checksums,
because cross-platform byte identity is unverified.

One focused test failed on its first run: the test created revisions with the same
availability time as real rows, and the safeguard correctly refused them. The test was
fixed; the safeguard was not changed. The scratchpad structural-check script also failed
once on a name clash before running any check.

## Not verified

- GitHub Actions, CPython 3.11 and Linux.
- Installation or behaviour of any proposed dependency version in a clean environment;
  memory figures come from already present global packages on random arrays.
- Safeguards on a real feature matrix or fitted preprocessing, which do not exist.
- The A6 and A7 scripts were temporary and are not committed.
- Realism or analytical validity of the synthetic data.

## Decisions for owner review

1. Dependencies: NumPy and scikit-learn, or NumPy only, or neither
   ([proposal](../../forecasting/enterprise-experimental-design.md#14-dependency-proposal)).
2. UTC-day windows instead of UK settlement days, and the 06:00 UTC origin.
3. Regional primary grain, with substation and feeder forecasts deferred.
4. One frozen fit for 2025, with no refit during the year.
5. The selection thresholds (2%, 8 of 12 folds, 5% worst-region limit) and search grids.
6. That the 2025 evaluation is a separate step after E03B.

## Recommended E03B scope

**Entry:** E03A accepted and committed with green workflows; decisions above made.

1. Add only the approved dependencies, as an optional extra with pins; check licences in
   the installed wheels; confirm CI on Python 3.11.
2. Implement the three baselines and the evaluation harness (strata, per-lead reports,
   bootstrap, coverage checks) on the 12 folds and the frozen diagnostic.
3. Build features only through `PointInTimeView`; test future perturbation on the **real**
   feature matrix and fitted preprocessing, and test that random splitting is disabled.
4. Ridge first, reviewed against baselines; then histogram gradient boosting.
5. Regional and global arms; derived net demand; the predeclared selection rule.
6. Reloadable model artefacts (or documented refit from pinned inputs), run receipts with
   manifest and quality-report checksums, and basic experiment records.
7. Report results, including negative ones, labelled synthetic.

**Excluded:** any 2025 evaluation or unlock path, intervals and quantiles (E04), feeder
forecasts, public data, Statsmodels and LightGBM, legacy pipeline changes, benchmark
regeneration with different content, cloud.

If NumPy only is approved, stop after baselines and ridge.
