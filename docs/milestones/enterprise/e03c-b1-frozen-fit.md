# E03C-B1: Frozen Model Fitting And Pre-holdout Threshold Validation

**Later update:** committed as `7948101`. The owner accepted the 5% limit, and the single
evaluation was run in [E03C-B2](e03c-b2-holdout-evaluation.md). The text below is the
E03C-B1 record as written; its statements about pending decisions, the unopened 2025
holdout and the missing ledger describe that time.

Status: **run locally, awaiting owner review.** Not committed. Base commit
`93d0a3a2c693c586b204f14d01289939c0db43fe` (E03C-A), for which the owner reports both
workflows and all seven CI jobs passed; this was not independently inspected.

**No 2025 holdout access was attempted.** The `evaluate` stage was not run, no grant was
issued, no authorisation record was created, and the attempt ledger
(`~/.grid-reliability/`) did not exist before or after. See
[what did read 2025 bytes](#reserved-year-statement). All data is synthetic. **Nothing here
measures forecasting accuracy on 2025 or on real data.**

## Result

| Item | Outcome |
| --- | --- |
| Safeguards on out-of-fold development forecasts | 72 of 72 task-folds passed; no productive-period renewable zero |
| Frozen fit | 18 of 18 models passed; fit health **PASSED** |
| Failed-fit safeguard validation | Injected faults and a real E03B failure behaved as expected |
| Receipt | Verified; SHA-256 `68881b78e57280fdba320272913a9ef753cb44bc94ac539edfc6405925e0effe` |
| Protocol, thresholds, model settings, source code, dependencies | Unchanged |
| Refits, search, downloads, installs, cloud access | None; the 18 models were fitted once |

## Entry checks

| Check | Result |
| --- | --- |
| Git at start | Clean `main` at `93d0a3a` |
| Workspace | Disposable copy; 507 of 507 tracked files equal to the commit, no untracked code, before and after the runs |
| Receipt code checksums against the commit | 174 compared (172 package files, 2 scripts), 0 differ |
| Environment | Existing isolated CPython 3.11.18 environment; five forecasting pins and PyYAML 6.0.3 confirmed; `pip check` passed |
| Protocol | `check-protocol` passed; `9d2f14c6b472abe11230db103cc3307eb9afe0fc2054064f55b8e98d3c6bfd64` |
| E03B tracked evidence | `evidence.json` `4903d224…ffe98`, `development-results.md` `165c8e1b…540c`, as pinned |
| E03B prediction-source hash | `af4077989ed9…3567`, equal to the E03B run |
| E03B run evidence | 763 of 763 checksums verified; no missing or extra file; `SHA256SUMS` `7c2e40f9…96f4` |
| Backup (`~/Desktop/energy-platform-evidence-backup/`) | 763 of 763 verified; byte-identical to the run directory. **Same disk volume** |

### Benchmark lineage

The benchmark was **not regenerated**. The build used by E03B was still in an earlier
session's temporary directory, and was copied byte for byte into the run directory.

| File | SHA-256 | Matches |
| --- | --- | --- |
| `manifest.json` | `45bf8e99773e00dadc8499d3a5f8def03b91b43a818554a3462f610d334e5022` | E03B lineage copy |
| `quality_report.json` | `431c5f34a110e58c8bc1a26bd2ba48ae50942ad9314c8685e4e2b2c7b76a6a61` | E03B lineage copy |
| `demand.csv` | `a0d87a2f386c956c000bb3d5d44ce0008d65a9f76a6a05dd1ddbe41bb03b9835` | Protocol pin |
| `network_topology.csv` | `433c48499f40afe002d4b7007e648fa16546d59ee3541fa5b621406ec07aa442` | Protocol pin |
| `renewable_generation.csv` | `c48bb1841645d7d06488f7654e75b29fba27e1355aaf5efe31824e78d7830103` | Protocol pin |
| `weather_forecasts.csv` | `bc8d30f5c902eb34b534e94fa294be3d41288b5f16dc2e5fbf6a01befec30653` | Protocol pin |

## Safeguards on development forecasts

**Inputs.** E03B stored raw out-of-fold forecasts for all six frozen configurations over all
12 monthly 2024 folds. **There was no gap and nothing was refitted.** Features were rebuilt
from 2023–2024 to locate productive half-hours. As a check on that rebuild, E03B's saved
models, applied to the rebuilt features, reproduced all 12 stored forecast sets (the six
2024-12 and six frozen-diagnostic artefacts) with a difference of 0 MW.

**Method.** The unchanged `holdout_checks.check_predictions`, with each fold's own
productive thresholds (25th percentile of that fold's training features) and normalisers.
The fit-parameter rules need a fitted model and were applied to the 18 frozen fits only.

Every target, horizon, region and fold is in
[threshold-results.md](../../forecasting/results/e03c-b1/threshold-results.md).

### Renewable zeros, 12 out-of-fold months

| Task | Region | Productive zeros / productive | Worst fold share | Night zeros / night points | Low-light zeros |
| --- | --- | --- | --- | --- | --- |
| Solar day | East | 0 / 5,121 | 0% | 4,000 / 8,562 | 1 |
| Solar day | North | 0 / 4,979 | 0% | 4,407 / 8,560 | 15 |
| Solar day | South | 0 / 5,120 | 0% | 4,494 / 8,570 | 8 |
| Solar week | East | 0 / 35,303 | 0% | 26,768 / 59,944 | 30 |
| Solar week | North | 0 / 34,038 | 0% | 31,915 / 59,921 | 49 |
| Solar week | South | 0 / 35,548 | 0% | 28,631 / 59,990 | 41 |
| Wind day | East / North / South | 0 / 13,457; 0 / 13,176; 0 / 13,402 | 0% | — | — |
| Wind week | East / North / South | 0 / 89,685; 0 / 88,285; 0 / 88,519 | 0% | — | — |

- **Night zeros are legitimate** (sun at or below the horizon at mid-interval): reported,
  never failed. They come from clipping ridge forecasts that hover around zero, so their
  share swings from 0% to 100% between folds and regions. It is not a health signal.
- **Low-light zeros** have the sun up but below 10°, or irradiance under the threshold. They
  are also outside the rule.
- **Wind zeros** outside productive periods: 1,123 / 1,652 / 1,182 day-ahead and
  4,716 / 7,012 / 5,109 week-ahead (East / North / South).
- No judged 48-step block contained any productive zero.
- **Other rules:** no missing, non-finite, constant or repeated forecast, including across
  fold boundaries. The smallest 48-step range was 0.033 MW (limit 1e-9). Raw renewable
  forecasts lay between −0.174 and 1.337 of capacity (limits −1 and 2); demand between
  0.428 and 1.790 normalisers (limits 0 and 5).
- **Stale-fit supplement:** E03B's stored `2024-frozen` forecasts (one fit on 2023, applied
  to all of 2024) also passed all six tasks with no productive zero.

### What this says about the provisional 5% limit

- It raised **no false positive** on these development forecasts: out of fold with monthly
  refits, out of fold from one stale fit, and in sample at the frozen fit.
- It **cannot calibrate the value**. The observed share was 0 everywhere, so a far stricter
  limit would also have passed. The evidence neither supports nor argues against 5%
  compared with any other limit.
- It says nothing certain about 2025. The final models train on two years and are up to
  12 months old at the last origin; the stale-fit check had one year of training and one
  year of application.
- Recommendation: **keep 5% unchanged.** Nothing observed justifies a new protocol version,
  which would also need a new fit and receipt. The decision is the owner's.

## Frozen fit

One run of the unchanged `fit` stage, 4 threads. 696 training origins (2023-01-29 to
2024-12-24), cutoff 2024-12-31 06:00 UTC. Errors are normalised **in-sample** MAE and the
training-median constant's MAE; they are health checks, **not accuracy**.

| Task | Region | Result | Rows | Columns | In-sample / constant | Productive zeros | Night zeros | Raw below zero / above capacity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Demand day | East | PASS | 33,408 | 133 | 0.0276 / 0.2686 | — | — | 0 / — |
| Demand day | North | PASS | 33,408 | 133 | 0.0272 / 0.2717 | — | — | 0 / — |
| Demand day | South | PASS | 33,408 | 133 | 0.0265 / 0.2655 | — | — | 0 / — |
| Demand week | East | PASS | 233,736 | 133 | 0.0311 / 0.2684 | — | — | 0 / — |
| Demand week | North | PASS | 233,736 | 133 | 0.0308 / 0.2714 | — | — | 0 / — |
| Demand week | South | PASS | 233,736 | 133 | 0.0299 / 0.2652 | — | — | 0 / — |
| Solar day | East | PASS | 33,408 | 72 | 0.0142 / 0.1192 | 0 / 10,230 | 6,162 / 16,428 | 6,193 / 0 |
| Solar day | North | PASS | 33,408 | 72 | 0.0139 / 0.1131 | 0 / 9,974 | 7,827 / 16,404 | 7,846 / 0 |
| Solar day | South | PASS | 33,408 | 72 | 0.0144 / 0.1215 | 0 / 10,341 | 5,918 / 16,448 | 5,922 / 0 |
| Solar week | East | PASS | 233,736 | 72 | 0.0188 / 0.1192 | 0 / 70,460 | 46,350 / 115,059 | 46,549 / 0 |
| Solar week | North | PASS | 233,736 | 72 | 0.0174 / 0.1131 | 0 / 68,641 | 50,177 / 114,891 | 50,224 / 0 |
| Solar week | South | PASS | 233,736 | 72 | 0.0189 / 0.1215 | 0 / 71,394 | 45,849 / 115,178 | 45,895 / 0 |
| Wind day | East | PASS | 33,408 | 76 | 0.0829 / 0.2015 | 0 / 26,351 | — | 1,727 / 0 |
| Wind day | North | PASS | 33,408 | 76 | 0.0681 / 0.1773 | 0 / 26,329 | — | 2,261 / 0 |
| Wind day | South | PASS | 33,408 | 76 | 0.0761 / 0.1788 | 0 / 26,504 | — | 1,881 / 0 |
| Wind week | East | PASS | 233,736 | 76 | 0.1213 / 0.2020 | 0 / 175,467 | — | 7,333 / 243 |
| Wind week | North | PASS | 233,736 | 76 | 0.1014 / 0.1772 | 0 / 175,467 | — | 10,264 / 241 |
| Wind week | South | PASS | 233,736 | 76 | 0.1074 / 0.1792 | 0 / 175,715 | — | 8,222 / 319 |

Frozen productive thresholds (East / North / South): irradiance 166.25 / 160.0 / 169.4 W/m²;
wind speed 3.57 / 3.12 / 3.38 m/s.

## Validation of the fit

Run after the fit, outside `frozen/`, without fitting a model.

| Property | Result |
| --- | --- |
| Each coefficient vector solves its ridge equation | 18 of 18; largest relative residual 2.3 × 10⁻¹² |
| Standardiser, intercept, design columns, metadata | Standardisers recomputed bit-identically; intercepts equal training-target means; columns and settings equal the protocol |
| Frozen statistics | Recomputed identically in two processes |
| Training errors and prediction checks | Recomputed from reloaded models; equal to `fit_health.json` |
| Training labels | 701,208 per target, each the value published by the cutoff. 360 per target (120 per region) were unpublished and excluded; latest label interval 2024-12-30 05:30 UTC |
| Loaded data | Latest actual and forecast intervals 2024-12-31 23:30 UTC; none in 2025 |
| Physical bounds | Clipped forecasts within `[0, ∞)` for demand and `[0, capacity]` for renewables; in-bound values unchanged |
| Raw bound violations | Largest below zero 0.51 MW and above capacity 0.99 MW, both wind week-ahead; clipping is relied on |
| Reload reproducibility | Training-origin forecasts bit-identical across fresh processes at 4 threads and 1 thread (6 of 6 task arrays) |

**Not done: an independent refit.** The instruction was to fit once. Reproducibility of the
*fit* rests on the deterministic solver, the equation check, E03B's earlier bit-identical
refits on Python 3.11 with 4 threads, and the E03C-A tests on invented data. It has not been
shown bit-for-bit for these 18 models.

### Failed-fit safeguard diagnostics

All on in-memory or temporary copies.

| Diagnostic | Result |
| --- | --- |
| Six fit-parameter faults on each of the 18 models | 108 of 108 raised the expected code |
| Forecast cases: unaltered; missing value or origin, infinity, constant block, repeated window, implausible value | As expected for all six tasks |
| Renewable cases: 6% scattered productive zeros, one all-zero productive block, nothing productive | Rejected with the expected code |
| Cases that must pass: 4% scattered productive zeros; every solar night value zeroed | Passed |
| All forecast cases | 60 of 60 as expected |
| Real failure: E03B pooled solar boosting (`lr0.03-leaf15-min100`), every all-zero fold of that configuration | 7 of 7 rejected |
| Receipt gate: one coefficient changed by 1e-12, statistics changed, extra frozen file | All refused; the unaltered copy was accepted |
| Second `fit` on the run directory | Refused |

The real failure triggered the all-zero, excess-zero, constant-block and repeated-window
rules. These diagnostics show that the named failure shapes are caught, not that every bad
forecast is (R-46). The `evaluate` route was **not** exercised here; its refusal behaviour
rests on the E03C-A tests.

## Receipt and artefacts

Run directory (Git-ignored, about 467 MB, **not backed up**):
`outputs/energy_forecasting/e03c-b1-9d2f14c6/`

| Path | Content |
| --- | --- |
| `receipt.json` | Run `ade13e78d9fa4f3692694612b6068c29`, created `2026-11-29T00:15:25Z`, mode `real` |
| `frozen/models/<technology>__<task>/<region>.json` | 18 ridge models (plain JSON) |
| `frozen/statistics.json` | `0efeb2619174be5f0ff8778960b2e3ff3e8a99c6a8f47b9a19aceb1d2092fcc7` |
| `frozen/fit_health.json` | `42aba4ed4e1ab45fd948d3ebab740e31391ad0ac35be62a14b6a325c210582b2` |
| `artifact_checksums.sha256` | The receipt and all 20 frozen files |
| `environment_fingerprint.json` | Interpreter, OS, hardware, installed distributions, source commit |
| `benchmark/`, `benchmark.sha256` | The exact benchmark the receipt names. **It contains 2025 values** |
| `development_validation/`, `fit_validation/` | Machine-readable results and logs |
| `resources/`, `fit.log`, `receipt_stage.log` | Memory and time records, stage output |
| `scripts/` | The validation scripts used; they are not part of the package |
| `SHA256SUMS` | Every file in the run directory |

The receipt does not cover the validation files. `declared_commit` is supplied by the caller;
the code checksums are the evidence. The records contain local file paths.

## Runtime and memory

macOS 15.6.1 arm64, one worker, 4 threads unless stated, process-tree memory sampled about
every 0.25 s by the unchanged supervisor (4 GB hard limit).

| Stage | Wall time | Peak process-tree memory |
| --- | --- | --- |
| Out-of-fold safeguard check | 141 s | 1.31 GB |
| `fit` | 97 s | 1.10 GB |
| `receipt` | 2 s | 0.21 GB |
| Fit validation, 4 threads | 141 s | 1.58 GB |
| Forecast reproduction, 1 thread | 90 s | 1.37 GB |

All were below the 2 GB target; the 4 GB limit was never triggered. A shorter spike could be
missed. Checksum, summary and documentation checks ran outside the supervisor.

## Repository validation

On a fresh disposable copy that included these documents, with the same environment:
`make quality` passed (lint, format, strict mypy on 172 source files, 543 tests, coverage
89.64% against the 80% threshold; 14 min 19 s of tests, outside the memory supervisor) and
the repository checker passed. The tests use invented data and a temporary ledger.
Reverse-order, isolation, one-at-a-time, pipeline-profile and Bicep checks were **not**
repeated; no code changed. The receipt also verified from this copy.

## Reserved-year statement

- **No holdout access attempt:** no `evaluate` run, `open_attempt`, grant, holdout loader
  call, authorisation record, `attempts/` directory or ledger entry.
- **No 2025 measured value was parsed or evaluated** by these runs. The unchanged
  development loader drops a row on its timestamp before parsing its values.
- **What did touch 2025 bytes:** checksum verification and the byte copy read whole files.
  The development loader's CSV reader splits every row, including 2025 rows, into text
  before reading the timestamp. The manifest and quality report were parsed by the loader's
  provenance check; they were not displayed or opened for review.
- The benchmark was not rebuilt, so no 2025 value was generated or re-validated.
- Earlier exposure of 2025 is
  [unchanged](../../forecasting/enterprise-experimental-design.md#prior-exposure-of-2025).

## Blockers and owner decisions

No safeguard failed. Before E03C-B2:

1. **Accept or reject the 5% limit** on the evidence above.
2. **Protect the run.** Back up the run directory to another disk. The E03B backup is on the
   same volume as the original.
3. **Protect the environment.** The interpreter and virtual environment used here are in a
   temporary directory that a reboot or cleanup can remove. The receipt requires CPython
   3.11.18, platform string `macOS-15.6.1-arm64-arm-64bit`, `arm64`, the six pinned
   packages, and 4 threads. Recreating the environment needs approval to install. **A macOS
   update would close this receipt** and require a new, disclosed fit.
4. **Do not change code before B2.** Any change to a `.py` file under
   `src/grid_reliability/` or to the two supervisor scripts closes the receipt.
   Documentation changes, including this record, do not.
5. Accept that no independent refit was run, or ask for one in a separate scratch run
   directory. The frozen run must not be refitted.
6. The E03C-A [owner review points](e03c-holdout-protocol.md#for-owner-review) on the
   meaning of "consumed" and the ledger's local trust limits still apply.

## E03C-B2 authorisation procedure (not executed)

Only the owner may write the record. No tool or assistant writes it.

**1. Prepare.** Finish decisions 1–5, review `frozen/fit_health.json` and `receipt.json`,
and commit the documentation if accepted. Use a disposable copy of committed code whose
package and supervisor files equal `93d0a3a`, and the matching environment. Because the
environment has an editable install of an older copy, set `PYTHONPATH` to the new copy's
`src`.

**2. Re-verify, immediately before authorising** (no 2025 value is parsed):

```bash
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
RUN="/absolute/path/to/outputs/energy_forecasting/e03c-b1-9d2f14c6"   # in the original repository
(cd "$RUN" && shasum -a 256 -c SHA256SUMS)
python scripts/run_holdout_evaluation.py --run "$RUN" --threads 4 -- receipt --benchmark "$RUN/benchmark"
python -m grid_reliability.energy.forecasting.holdout attempts --benchmark "$RUN/benchmark"
```

Expected: `receipt verified: 68881b78…0effe` and `previous attempts on this benchmark:
none`. Anything else: stop. The `receipt` stage adds a file under `$RUN/resources/`, which
`SHA256SUMS` does not list.

**3. The owner writes a JSON file** at a location they choose outside the repository, with
exactly these nine fields and no others:

| Field | Value |
| --- | --- |
| `schema` | `"e03c-authorisation-1"` |
| `decision` | `"AUTHORISE_SINGLE_2025_HOLDOUT_EVALUATION"` |
| `authorised_by` | The owner's own name, a non-empty string |
| `authorised_at_utc` | The actual UTC time of writing, as `"YYYY-MM-DDTHH:MM:SSZ"`, not before `2026-11-29T00:15:25Z` |
| `protocol_sha256` | `"9d2f14c6b472abe11230db103cc3307eb9afe0fc2054064f55b8e98d3c6bfd64"` |
| `receipt_sha256` | `"68881b78e57280fdba320272913a9ef753cb44bc94ac539edfc6405925e0effe"` |
| `attempt` | `1` (a number, not text) |
| `prior_attempts_disclosed` | `[]` |
| `rerun_reason` | `null` |

If any attempt exists by then, the last three values change as the
[protocol record](e03c-holdout-protocol.md#controlled-access) describes.

**4. The owner instructs E03C-B2**, giving the record's path. The single command is:

```bash
python scripts/run_holdout_evaluation.py --run "$RUN" --threads 4 -- evaluate \
  --benchmark "$RUN/benchmark" --authorisation /path/to/authorisation.json
```

Once the claim is written the attempt is **consumed**, whatever happens next, including a
crash, interruption, memory stop or failed prediction check. Exit code 0 means completed, 2
failed checks, 9 the memory limit. Afterwards back up the run directory and
`~/.grid-reliability/`.

## Delivered

Documentation only: this record, the generated
[threshold tables](../../forecasting/results/e03c-b1/threshold-results.md), and updates to
the E03C-A record, [roadmap](../enterprise-expansion-roadmap.md) and
[risk register](../../audits/implementation-risk-register.md). No source, test,
configuration, dependency or workflow file changed.

## Not verified

- GitHub Actions status (owner-reported), Linux, x86_64, other numerical libraries.
- An independent bit-for-bit refit of the 18 models.
- Any 2025 behaviour, including safeguard false positives.
- That a recreated environment passes the receipt check.

E03C-B2 and E04 have **not** been started.
