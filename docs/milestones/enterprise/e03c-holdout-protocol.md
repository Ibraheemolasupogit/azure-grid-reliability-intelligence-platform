# E03C-A: Frozen Holdout Protocol And Evaluation Readiness

**Later update:** committed as `93d0a3a`; the owner reports both workflows and all seven CI
jobs passed. The frozen fit and development-data threshold validation were run in
[E03C-B1](e03c-b1-frozen-fit.md). The text below is the E03C-A record as written; its
statements that the fit has not been run describe that time. 2025 was later opened once in
[E03C-B2](e03c-b2-holdout-evaluation.md); statements below that it is unopened also describe
that time.

Status: **implemented locally, with the final acceptance corrections, awaiting owner
review.** Not committed. Base commit
`b40d1cf30c570cfa9651cef0bc1af79d7ff4c2f6` (E03B), for which the owner reports both
workflows and all four forecasting matrix environments passed; this was not independently
inspected.

**The 2025 holdout has not been unlocked, loaded or scored.** The synthetic benchmark was
not built or read in this step, the frozen fit has not been run on it, and no authorisation
record exists. Every evaluation-workflow run used invented data. No search was run, and the
generator, dependencies, E03B sources and E03B evidence are unchanged.

## Owner acceptance decisions

| Decision | Recorded as |
| --- | --- |
| All six regional ridge configurations | Frozen |
| Evaluate only the selected models and all three baselines | Approved |
| Original E03B solar boosting results | Preserved unchanged |
| Monthly MASE aggregation with the frozen error scale | Approved |
| 5% unexpected-renewable-zero limit | **Retained provisionally**, subject to development-data validation before holdout access |
| A failed real holdout attempt | Consumes that attempt |

The two acceptance corrections are [persistent attempt tracking](#persistent-attempt-ledger)
and the [quality-command contract](#quality-command-contract).

## Frozen configurations

One ridge model per region: 6 tasks × 3 regions = **18 fits**, made once.

| Task | Frozen model | Settings | Design columns | Primary comparator |
| --- | --- | --- | --- | --- |
| Demand, day-ahead | Ridge, regional | penalty 10, 48 h temperature window | 133 | Weekly seasonal-naive |
| Demand, week-ahead | Ridge, regional | penalty 100, 48 h window | 133 | Weekly seasonal-naive |
| Solar, day-ahead | Ridge, regional (**override**) | penalty 10 | 72 | Daily seasonal-naive |
| Solar, week-ahead | Ridge, regional | penalty 0.01 | 72 | Daily seasonal-naive |
| Wind, day-ahead | Ridge, regional | penalty 100 | 76 | Persistence |
| Wind, week-ahead | Ridge, regional | penalty 0.01 | 76 | Persistence |

### The solar day-ahead override

**Post-development, pre-holdout:** decided by the owner after the 2024 results were seen and
before any 2025 evaluation.

| | Original E03B selection (preserved) | Frozen for 2025 |
| --- | --- | --- |
| Model | Gradient boosting, regional: rate 0.03, 15 leaves, min leaf 100 | Ridge, regional: penalty 10 |
| Development MASE, 12 folds | 0.325 | 0.363 (about 12% higher) |
| 2024 frozen diagnostic MASE | 0.321 | 0.352 |

- **Reason: robustness.** Absolute-error boosting predicted zero everywhere in some solar
  folds, and the selected model met that failure's necessary condition in four folds
  ([E03B](e03b-energy-forecasting.md#read-first-solar-boosting-failed-to-train-in-some-folds)).
- The selection rule was **not** rerun and its recorded outcome is unchanged. Penalty 10 is
  the best regional ridge setting E03B had already recorded for this task.
- It trades measured development accuracy for robustness. No paired interval between the
  two was computed. Ridge forecasts below zero often (12,925 of 51,696 development points,
  largest 0.036 MW) and relies on the registered clipping.

## Protocol

[`configs/holdout_protocol_e03c.json`](../../../configs/holdout_protocol_e03c.json), SHA-256
`9d2f14c6b472abe11230db103cc3307eb9afe0fc2054064f55b8e98d3c6bfd64`.

The acceptance corrections replaced the first, never-committed pin (`cd4f4c14…25a0`). The
only differences are added entries: the attempt ledger, consumption of failed or
interrupted real attempts, the owner acceptance decisions and the provisional status of the
5% limit. Frozen models and failed-fit thresholds are identical. No receipt, authorisation
or attempt existed under the earlier pin.

It records the models, original selection and override; raw feature and ordered design
column names; preprocessing; baselines and metrics; clipping; uncertainty; failed-fit
rules; origins, groups and boundaries; benchmark dataset checksums; package versions; E03B
evidence and source checksums; and what an authorisation must contain.

"Immutable" means **changes cannot go unnoticed**: the checksum is pinned in
`holdout_protocol.py`, and verification rebuilds the content from the live code and E03B
evidence. Editing the file, a rule threshold, a metric setting, a frozen model or an E03B
source is refused. A deliberate change to both file and pin would pass; only review and Git
history show it.

| Item | Frozen value |
| --- | --- |
| Training origins | 696: 2023-01-29 to 2024-12-24. The six later 2024 origins are left out |
| Fit cutoff | 2024-12-31 06:00 UTC; labels and statistics only from values published by then |
| Evaluation origins | 358: 2024-12-31 to 2025-12-23, daily at 06:00 UTC |
| Horizons, features, baselines, clipping | As in E03B, from unchanged source |
| 2025 inputs | Actuals already published at each origin; that day's weather vintage only |
| Refit, recalibration or rescaling in 2025 | None |
| Primary score | Mean over 12 target-month groups of the 3-region mean MASE, all with the frozen scale |
| Also reported | Pooled per-region MAE, RMSE, bias, MASE; ratios to all three baselines; leads and strata; derived net demand |

### Two points that change or complete the earlier design

Both are **approved by the owner**.

1. The [E03A final protocol](../../forecasting/enterprise-experimental-design.md#final-evaluation-protocol-later-step-not-e03b)
   said to report **every** frozen candidate. This protocol evaluates the six frozen models
   and all three baselines only. Other candidates, including the displaced boosting model,
   will have **no** 2025 score.
2. The design did not define the 2025 primary average. Monthly groups by target start, each
   with the frozen scale, mirror the E03B frozen diagnostic. December has 24 origins and
   carries the same weight as the other months; pooled per-region results are reported
   beside it.

### Paired comparisons and uncertainty

The frozen model is compared with **each** of the three baselines on identical points. The
primary comparator is the E03B best development baseline and is never re-chosen on 2025.

| Summary | Definition |
| --- | --- |
| Unit | One forecast origin: mean paired absolute-error difference over its window; negative favours the model |
| Primary interval | The E03B moving-block bootstrap: 14-origin blocks, 2,000 resamples, seed 20260201, 95% percentile; scaled mean and MW by region |
| Sensitivity | The same with 28-origin blocks |
| Origin level | Mean, median, 10th and 90th percentiles, share of origins won, autocorrelation at lags 1, 6, 7 and 14 |
| Week-ahead overlap | The mean on each of 7 origin subsets spaced 7 days apart, whose target windows do not overlap, with the range across subsets |

Adjacent week-ahead windows share six of seven target days. Blocks of 14 origins are longer
than that overlap, and the spaced subsets remove it, but **neither makes origins
independent**: weather and model error persist longer. The subsets are small (about 51
origins) and are not independent of each other. There are 18 comparisons with no
multiplicity adjustment; intervals are descriptive, from one year of one synthetic
realisation.

## Run receipt

`receipt.json` is written by the frozen fit. It records a unique run identifier and time,
mode, protocol checksum, declared commit, checksums of every package source file and both
supervisor scripts, Python, platform, packages, thread settings, seeds, execution settings
and memory limits, benchmark manifest, quality-report and dataset checksums, the schedule,
checksums of every frozen model, statistic and health file, and whether fit health passed.

Before any access, evaluation requires identical code, Python, platform, packages, thread
settings, benchmark files and frozen artefacts. The declared commit is supplied by the
caller and not verified; the code checksums are the evidence.

The E03B run itself still lacks this lineage. A regenerated benchmark has a new manifest
timestamp, so its manifest and quality-report checksums will differ from E03B's; the four
dataset checksums must still match.

## Failed-fit safeguards

Any failure stops the run. There is no fallback, substitution, refit or automatic threshold
change. **The rules read forecasts, forecast weather, solar geometry and frozen training
statistics, never actual outcomes**, so stopping cannot depend on accuracy.

| Code | Rule (per region) |
| --- | --- |
| `MISSING_PREDICTIONS` | Origins or array shape differ from the schedule |
| `MISSING_OR_NAN_PREDICTIONS`, `NON_FINITE_PREDICTIONS` | Any unwritten or NaN value; any infinity |
| `CONSTANT_FORECAST_BLOCK` | Raw range of a 48-step block is at most 1e-9 MW |
| `IDENTICAL_TO_PREVIOUS_ORIGIN` | Whole raw window equals the previous origin's |
| `IMPLAUSIBLE_MAGNITUDE` | Raw renewable outside −1 to 2 × capacity; raw demand outside 0 to 5 × normaliser |
| `ALL_ZERO_IN_PRODUCTIVE_PERIOD` | A block with at least 6 productive half-hours has every one clipped to zero (≤ 1e-6 MW) |
| `EXCESS_ZEROS_IN_PRODUCTIVE_PERIODS` | More than 5% of all productive half-hours are zero |
| `NO_PRODUCTIVE_PERIOD_TO_CHECK` | A renewable series with nothing productive cannot pass |
| Fit codes | Non-finite parameters, non-positive scale, coefficient count mismatch, all coefficients zero, too few rows, or in-sample error not below a constant (training median) |

**Night against failure.** Zero rules apply only to *productive* half-hours:

- **Solar:** sun at least 10° up at mid-interval **and** forecast irradiance at or above the
  25th percentile of sunlit training values.
- **Wind:** forecast wind speed at or above its 25th training percentile. No turbine cut-in
  value or generator constant is used.

Night zeros are counted and reported, never failed. The percentiles are frozen at the fit.

**When they run:** fit checks, and the prediction rules on all training-origin forecasts, at
the frozen fit before any authorisation; then the prediction rules on every 2025 forecast
**before** any outcome is attached. All six tasks are checked, and nothing is scored if any
fails.

**The 5% limit is provisional.** The development-data validation it depends on is the
frozen fit's health gate: the same rules, including this limit, applied to the 18 models'
forecasts for all 696 training origins in the real 2023–2024 data. If it fails, evaluation
is refused. That validation has **not** been run. It is **in-sample**, so it can show that
the limit rejects a sound-looking fit, but not how forecasts for unseen periods will behave.
The recorded zero counts are in `frozen/fit_health.json` for review before authorisation.

**Limits.** Thresholds are judgement. They have been exercised on **invented data only**.
False positives on benchmark data are possible (R-44); biased, partly stale or otherwise
plausible bad forecasts can pass (R-46).

## Controlled access

| | Development | Holdout |
| --- | --- | --- |
| Code | Unchanged E03B modules, which still refuse 2025 | New `holdout_*` modules |
| Entry | `load_development_data` | `read_holdout_data`, which needs a `HoldoutGrant` |
| Fitting | Allowed | Impossible by construction: training history is refused, labels are all missing, training labels refuse 2025 origins, statistics are the frozen ones |
| Outcomes | — | Attached only after every prediction check passes |

The grant comes only from `open_attempt`. The **mode comes from the data**: the pinned
benchmark is `real`; a directory marked `invented_fixture` is a rehearsal and is refused if
any file matches a pinned benchmark checksum. The real route always uses the registered
schedule and requires a record with exactly these fields:

| Field | Required value |
| --- | --- |
| `schema` | `e03c-authorisation-1` |
| `decision` | `AUTHORISE_SINGLE_2025_HOLDOUT_EVALUATION` |
| `authorised_by` | The owner's name |
| `authorised_at_utc` | UTC time, not before the receipt |
| `protocol_sha256`, `receipt_sha256` | As printed by the `receipt` stage |
| `attempt` | 1 for the first; otherwise the next number |
| `prior_attempts_disclosed` | Every earlier attempt, for example `["001"]`; `[]` at first |
| `rerun_reason` | `null` at first; required afterwards |

The receipt exists only after the frozen fit, so a record cannot be prepared in advance. The
attempt is written **before** any 2025 value is parsed. **No tool writes this record: the
owner must.** `prior_attempts_disclosed` holds the ledger identifiers
(`<protocol sha256>/<number>`) that the `receipt` and `attempts` stages print.

A grant reads only the dataset files its attempt was recorded against, and stops working
once the attempt's outcome is recorded.

### Persistent attempt ledger

Attempts are recorded outside the repository and every run directory, in the user account's
`~/.grid-reliability/holdout-ledger/`:

```text
<mode>/<benchmark key>/lock
<mode>/<benchmark key>/<protocol sha256>/<number>/claim.json, outcome.json
```

| Property | Behaviour |
| --- | --- |
| Location | Fixed, from the account database rather than `HOME`; no option or environment variable moves it |
| Key | Benchmark, then protocol. The benchmark key hashes the four dataset checksums **only**: a regenerated manifest or quality report, with a new timestamp, does not restart the count |
| Counting | Numbers run across **all** protocol versions of one benchmark. A new protocol or new run directory cannot restart them |
| Repeat | Real: only a new record with the next number, a reason and every earlier identifier. Rehearsal: refused |
| Concurrency | One operating-system lock per benchmark, held from the claim until the outcome is recorded. Others are refused, even with a correctly numbered rerun record |
| Outcomes | `COMPLETED`, `FAILED_PREDICTION_CHECKS`, `ERROR`, `INTERRUPTED` |
| Interrupted | Ctrl-C is recorded at once. A killed process (including by the memory limit) or power loss leaves a claim without an outcome: it is reported as `INTERRUPTED` and written as such at the next request or by `attempts` |
| Consumed | Every claimed attempt, whatever its outcome. A crash after the entry directory exists but before the claim is complete also counts |
| Not consumed | Requests refused before a claim: failed receipt checks, missing or wrong authorisation, a concurrent request |
| Fail closed | An unwritable ledger, unexpected content, a numbering gap, or a run directory remembering an attempt the ledger lacks refuses access. An unreadable outcome still counts |

The run directory keeps its own copy of the claim and outcome beside the predictions and
results; the ledger is authoritative.

**Local trust limits (R-45, R-48).**

- It prevents accidents. It does **not** authenticate who wrote the record, and code can read
  the CSV files directly.
- The ledger is ordinary files owned by the user who runs the evaluation. **Deleting or
  editing it, using another user account or machine, or editing code defeats it.** It
  prevents accidental repetition; it is no evidence against deliberate repetition. If
  `~/.grid-reliability` is lost, a surviving run directory is refused, but a new one would
  start at attempt 1. Back it up with the run.
- The lock is advisory (`flock`), POSIX only, and not reliable on network file systems.
- The key is exact bytes. Re-encoding the CSV files gives a new key, but the real route
  accepts only the pinned checksums.
- A command-line rehearsal writes to the same ledger under `rehearsal/`, so the same
  invented fixture cannot be rehearsed twice by accident. Tests use a temporary ledger, and
  a write guard forbids them the real one.
- After the claim, all 2025 actuals are parsed into memory because earlier ones are inputs
  to later origins. "Not scored" does not mean "never read".
- As before, checksum and quality validation read whole files, including 2025.
- 2025 is untouched by model development but
  [not unseen](../../forecasting/enterprise-experimental-design.md#prior-exposure-of-2025).

## How E03C-B would run (not run)

Each step needs the owner's go-ahead. Use one disposable copy of the **committed** code and
one new virtual environment, on one machine, without updates between steps.

```bash
python -m pip install -c constraints.txt -e ".[dev,forecasting]"
make energy-data-benchmark        # inside the copy; do not open the quality summaries
BENCH=data/processed/energy/benchmark
RUN=/path/to/new/holdout-run      # outside the copy; back it up
python scripts/run_holdout_evaluation.py --run "$RUN" --threads 4 -- fit \
  --benchmark "$BENCH" --declared-commit COMMIT_FROM_ORIGINAL_REPOSITORY
python scripts/run_holdout_evaluation.py --run "$RUN" --threads 4 -- receipt --benchmark "$BENCH"
python -m grid_reliability.energy.forecasting.holdout attempts --benchmark "$BENCH"
# Stop. The owner reviews frozen/fit_health.json and receipt.json, then, only if
# authorising, writes the record described above.
python scripts/run_holdout_evaluation.py --run "$RUN" --threads 4 -- evaluate \
  --benchmark "$BENCH" --authorisation /path/to/authorisation.json
```

Use the same `--threads` value throughout. Exit code 2 means a failed check; 9 means the
memory limit was hit. These commands have not been run against the benchmark. A disposable
copy can be removed afterwards; the attempt ledger stays in the user account.

## Delivered

| File | Role |
| --- | --- |
| `configs/holdout_protocol_e03c.json` | Pinned protocol |
| `energy/forecasting/holdout_protocol.py` | Frozen models, build and verification |
| `energy/forecasting/holdout_access.py` | Schedule, dataset identity, authorisation, attempts (standard library) |
| `energy/forecasting/holdout_ledger.py` | Persistent attempt ledger and per-benchmark lock (standard library) |
| `energy/forecasting/holdout_data.py` | Holdout containers, view, loader, label-free inputs |
| `energy/forecasting/holdout_checks.py` | Failed-fit rules |
| `energy/forecasting/holdout_scoring.py` | Paired comparisons and origin-level uncertainty |
| `energy/forecasting/holdout_receipt.py` | Receipt and pre-access verification |
| `energy/forecasting/holdout.py` | `check-protocol`, `fit`, `receipt`, `evaluate` |
| `scripts/run_holdout_evaluation.py` | Runs stages under the unchanged E03B memory supervisor |
| `scripts/write_invented_holdout_fixture.py` | Invented fixtures; does not use the generator |
| `tests/unit/test_energy_forecasting_holdout*.py` | Tests; the `forecasting-install` matrix picks them up |
| `tests/unit/test_quality_contract.py` | Quality-command and coverage-enforcement contract |
| `Makefile`, `scripts/verify_forecasting_install.py`, `tests/conftest.py` | Quality contract and its instructions; per-test ledger and a guard on the real one |

The holdout loader repeats the development loader's aggregation rather than changing it,
which would have invalidated the E03B protocol hash. A test requires both to agree on
2023–2024.

## Controlled access and workflow tests

All on invented data. The real-mode branch is driven by presenting a fixture as the
benchmark, with a test-only authorisation.

| Property | Evidence |
| --- | --- |
| Real route closed without a record; 13 field mismatches and 3 malformed files refused | No attempt directory is created |
| One attempt per record; reruns need a reason and full disclosure | Access tests |
| New run directory, copy of a fitted run, regenerated manifest, new protocol version | Refused by the ledger |
| Six processes released together with one valid test record | Exactly one claim; five refused |
| Rerun record while an attempt runs | Refused as in progress |
| Process killed with `SIGKILL` after claiming | `INTERRUPTED`, consumed, lock released; rerun needs disclosure |
| Success, failed checks, error, Ctrl-C | Recorded in the ledger with that status |
| Relabelled benchmark files and other datasets refused | Identity tests |
| Any change after the fit to models, statistics, code, protocol, benchmark lineage, threads or packages | Refused before the loader is called |
| Overwriting **every 2025 value**, and separately every value unpublished at the cutoff, then refitting | All frozen files bit-identical |
| Overwriting everything unknown at one evaluation origin | Forecasts up to that origin bit-identical; later ones change |
| Evaluation with all fitting functions disabled | Completes; frozen files unchanged |
| A zeroed solar forecast, or an origin never prepared | Stops; outcome attachment is never called; no results file |
| Crash after the claim | Attempt consumed |
| Failed frozen fit | Holdout stays closed |

**Safeguards removed one at a time** (disposable copy): 33 of 33 caught by the new tests,
covering authorisation, attempts, grant, identity, containers, receipt, health gate,
schedule, single fit, no scoring after failure, every prediction rule, two fit rules and
both protocol checks. After the acceptance corrections, **16 of 16** further removals were
caught: lock, release timing, cross-protocol counting, benchmark key, fixed location,
interrupted and error records, ledger consistency, run cross-check, finished grants,
rehearsal repeats, grant-to-benchmark binding, outcome recording and the two quality-gate
conditions. Two first attempts at these removals broke the ledger generally; they were
redone to remove only the named property.

## Resource requirements

**Rehearsal on invented data at full size:** the registered 696 training and 358 evaluation
origins; row counts equal to the benchmark's recorded counts for demand, generation and
weather forecasts. macOS arm64, CPython 3.11.18, 4 threads, one worker, process-tree memory
sampled about every 0.25 s.

| Stage | Peak process-tree memory | Wall time |
| --- | --- | --- |
| `fit` (18 models and fit checks) | 1.39 GB | 96 s |
| `receipt` | 0.18 GB | 2 s |
| `evaluate` (358 origins, checks and scoring) | 1.08 GB | 59 s |

All were below the 2 GB target; the 4 GB limit was never triggered. The run directory was
11 MB and the invented fixture 233 MB. Both stages passed their checks, which shows only
that the rules accept well-behaved invented data: it **says nothing about the benchmark**.
The rehearsal predates the attempt ledger and was **not repeated**: the ledger adds a few
small files, a lock and one more checksum pass over four dataset files. Benchmark
generation and validation (about 25 s and 333 MB in E03A) are extra. The real
route validates the benchmark through the E02 manifest, so expect somewhat different times.
A spike shorter than the sampling interval could be missed.

## Dependencies

None added or changed. Existing isolated environments with the E03B pins were reused.

## Quality-command contract

| Command | Needs | Does | Is it the quality gate? |
| --- | --- | --- | --- |
| `make quality` | `.[dev,forecasting]` at the pins; checked **first**, with install instructions on failure | Lint, format, strict mypy, full tests with `GRID_REQUIRE_FORECASTING=1` (no forecasting test may skip), **80% coverage of the whole package** | Yes |
| `make test-cov` | The same | The coverage step alone | Part of it |
| `make quality-core` | `.[dev]` | Lint, format, tests; forecasting model tests skip. No type check or coverage threshold, and says so | **No** |

- **Why not add tests to lift development-only coverage:** the shortfall is forecasting code
  that cannot be imported without NumPy. Reaching 80% would have meant unrelated tests
  that exercise none of it.
- The threshold, coverage settings and measured source are unchanged; nothing is excluded.
  A test checks this, the command definitions and the CI job.
- CI already installs the extra and requires forecasting tests in its coverage job. The
  workflow is unchanged.
- **Correction to the first E03C-A report:** it said `make quality` with only `.[dev]`
  "would now fail". It **already failed at E03B** (`b40d1cf`): mypy reports 14 errors
  without NumPy, checked on an export of that commit. What E03C-A newly lowered was the
  bare `pytest --cov` figure (80.62% to about 76%). That bare command is outside the
  contract and still fails without the extra.

## Validation results

macOS arm64, local only, in disposable copies with the existing isolated environments.

### Acceptance corrections (final tree)

| Check | Result |
| --- | --- |
| `make quality`, CPython 3.11.18: pinned-extra check, lint, format, strict mypy, full tests with coverage | Passed; 172 source files type-checked; **543 tests** (414 at E03B, 129 new); coverage **89.64%** (threshold 80%) |
| Changed test files (holdout and quality contract): reverse order | 129 passed |
| Same: isolation | 35 seeded runtime files unchanged; 129 passed |
| Same: each test alone | 129 run individually, 0 failed |
| Same: CPython 3.12.8 | 129 passed |
| Protocol check and repository checker | Passed |
| Development-only: `make quality` and `make test-cov` | Both **refused before running**, naming the missing pins and the install command (intended) |
| Development-only: `make quality-core` | Passed: lint, format, 432 tests, 3 forecasting modules skipped; states it is not the quality gate |
| New safeguards removed one at a time | 16 of 16 caught |
| E03B evidence | All 763 checksums verified; `SHA256SUMS` unchanged (`7c2e40f9…96f4`); `evidence.json` and `development-results.md` unchanged |
| Owner's files | 769 files under `data/`, `outputs/`, `reports/` unchanged; system Python package list unchanged; no install command run; the real `~/.grid-reliability` ledger **was not created** |

**Deliberately not repeated**, to avoid redundant expensive runs: reverse order, isolation
and one-at-a-time runs over the *whole* suite (the changed `tests/conftest.py` applies to
every test; the whole suite ran once, in normal order), the pipeline-profile checks, the
full-size rehearsal, and the first round of 33 safeguard removals. No pipeline code changed.
CI runs the whole-suite variants on commit.

### Earlier E03C-A run (before the corrections)

On the tree before these corrections: 514 tests passed with coverage 89.47%, including
whole-suite reverse order, isolation (35 files unchanged) and each test alone; 488 focused
forecasting, energy and legacy tests; 201 forecasting tests on 3.12.8; the CI profile with
inspections before and after tests (173 files unchanged); the energy CI fixture, integrity,
default-profile, install and blueprint checks. 33 of 33 safeguard removals were caught.
Bicep was **not validated** (Azure CLI unavailable); templates are unchanged.

A first run then had failed an E03B guard and the link check (its copies predated this
record), and its package-list comparison was invalid.

**One E03B test changed.** `test_the_reserved_year_cannot_be_prepared_trained_or_evaluated`
required that only `splits.py` name the 2025 origins. It now also allows
`holdout_access.py` and `holdout_data.py`, and newly requires that no non-holdout module
import any holdout module. Its other assertions are unchanged. No E03B source changed.

**CI cost:** the new tests take about 3 to 4 minutes locally and run in the `quality` job
(including its reverse, isolation and independence steps) and all four matrix environments.
Runner times are unknown.

## Remaining blockers

Before any 2025 evaluation:

1. **Owner review and commit, then green workflows.** The new code, ledger, lock and quality
   contract have not run on GitHub or Linux.
2. **The frozen fit on the real 2023–2024 data has not been run.** It needs your go-ahead.
   It is also the development-data validation on which the **provisional 5% limit**
   depends. It uses development access only, but building the benchmark writes 2025 into
   files in the disposable copy. If a rule fails, any change is a new protocol version,
   recorded as made after development and before the holdout.
3. **Accept or reject the 5% limit** after reviewing that fit's health file.
4. **Owner authorisation** bound to that fit's receipt.
5. The regenerated benchmark must match the pinned dataset checksums. Cross-platform
   identity of the generator is unverified, so use the E03B machine type, and keep the same
   code and environment between fit and evaluation.

## For owner review

1. Is **in-sample** validation of the 5% limit (the fit health gate) what you meant? An
   out-of-sample development check would need additional work before the holdout.
2. Confirm the reading of "consumed": any claimed attempt, including errors and
   interruptions. Requests refused before a claim are not attempts. A further attempt is
   possible only with a new authorisation that discloses all earlier ones.
3. Accept the [local trust limits](#persistent-attempt-ledger), and decide where the ledger
   and holdout run directory are backed up.
4. A failed 2025 check consumes the attempt. Changing a rule or code afterwards means a new
   fit, receipt and authorisation, made after 2025 inputs and forecasts were seen (outcomes
   remain unscored). The ledger will require the earlier attempt to be disclosed.

## Not verified

- GitHub Actions, Linux (including its `flock` behaviour here), x86_64 and other numerical
  libraries. Windows is unsupported by the ledger.
- Ledger behaviour on network or synchronised file systems, and durability under real power
  loss (simulated by a failed write and a killed process).
- Any behaviour on benchmark data, including rule false positives and 2025 behaviour.
- Bicep; templates unchanged.

E03C-B and E04 have **not** been started.
