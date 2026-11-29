# E03C-B2: Single Frozen 2025 Holdout Evaluation

Status: **attempt 1 completed locally, awaiting owner review.** Not committed. Validated
commit `79481011a84112b998c7fd1718dfefd8783436f6` (E03C-B1). All data is synthetic and
forecast skill is built into it. **Nothing here measures real-world forecasting accuracy.**

The one authorised attempt is **consumed**. It was not retried. Nothing was refitted or
tuned, and no model, threshold, source file or dependency changed.

Full tables: [evaluation-results.md](../../forecasting/results/e03c-b2/evaluation-results.md).
Identifiers and checksums: [evidence.json](../../forecasting/results/e03c-b2/evidence.json).

## Outcome

| Item | Outcome |
| --- | --- |
| Attempt | 1, mode `real`, status **COMPLETED**, scored; claimed `2026-11-29T10:04:57Z`, finished `10:05:56Z`; exit code 0 |
| Failed-fit safeguards | All six tasks passed before any outcome was attached |
| Primary score | Frozen ridge lower than all three baselines in all six tasks |
| Monthly | Lower than the best baseline of that month in 72 of 72 task-months (three-region mean MASE) |
| Regional | Lower than every baseline in 54 of 54 task-region-baseline cases, for each of MAE, RMSE and MASE |
| Paired intervals | All 18 lie below zero with 14-origin and with 28-origin blocks; so do all 54 regional MW intervals |
| Week-ahead without overlap | All 63 subset means (3 tasks × 3 baselines × 7 phases) are below zero |
| Net demand | Lower than every baseline in 54 of 54 region cases (MAE, RMSE, MASE) |
| Resources | 60.4 s; peak process-tree memory 1.33 GB of the 4 GB limit; below the 2 GB target |

These counts are not independent tests: they share one year, one synthetic realisation and
the same forecasts.

## Access and authorisation

The owner created the authorisation record outside the repository, at `10:02:42Z`. The
assistant did not write or edit it (SHA-256 `b60169a1…34b4`). Before the claim, the
evaluator's validator accepted it: nine exact fields, protocol `9d2f14c6…bfd64`, receipt
`68881b78…0effe`, attempt 1, no prior attempts, null rerun reason, dated after the receipt.

A read-only gate script ran twice, once alone and again immediately before launch. Both
runs passed:

| Check | Result |
| --- | --- |
| Source | Repository and disposable copy: 509 tracked files equal to the commit; no untracked code |
| Execution | From the disposable copy, with its own `src`; CPython 3.11.18, `macOS-15.6.1-arm64-arm-64bit`, 4 threads |
| Environment | `pip check` passed; 6,551 installed files matched their recorded hashes |
| Protocol and receipt | Verified |
| Artefacts | 54 of 54 checksums, run directory and backup |
| Prior attempts | None; no ledger directory and no `attempts/` directory |
| Conditions | AC power, lid open, 476 GB free. Memory pressure level 2 (warning). Automatic macOS installation was still enabled |

Ledger entry:
`~/.grid-reliability/holdout-ledger/real/27a5d63d…4793/9d2f14c6…bfd64/001/`. Its claim is
byte-identical to the run directory's copy, and its outcome records the SHA-256 of
`results.json`, which matches the file:
`4deccd3683670ede627401e52d97e5ad069f58a74b99e25aee7abc73f0d17928`.

The evaluator writes no separate evaluation receipt. The evidence is the run receipt, the
claim and the outcome. `evidence.json` is an index compiled after the run, not evaluator
output.

## Primary results

Mean over 12 target months of the three-region mean MASE. Change is ridge against the
task's primary comparator, which was fixed from development results.

| Task | Ridge | Primary comparator | Change | Another baseline close to or better than the comparator |
| --- | --- | --- | --- | --- |
| Demand day | 0.546 | Weekly naive 0.991 | −44.9% | — |
| Demand week | 0.603 | Weekly naive 1.034 | −41.7% | — |
| Solar day | 0.352 | Daily naive 0.906 | −61.2% | Weekly naive 0.913 |
| Solar week | 0.467 | Daily naive 0.922 | −49.3% | Weekly naive 0.949 |
| Wind day | 0.327 | Persistence 0.964 | −66.0% | Daily naive 0.973 |
| Wind week | 0.473 | Persistence 1.076 | −56.0% | **Daily naive 1.066, better than the comparator** |

Pooled MAE ratios, a different aggregation, are 0.55 to 0.58 against weekly naive for
demand, 0.39 and 0.51 against daily naive for solar, and 0.34 and 0.44 against persistence
for wind.

### Paired comparisons against the primary comparator

Scaled mean difference per origin; negative favours ridge.

| Task | Mean | 95% interval, 14-origin blocks | 28-origin blocks | Origins won |
| --- | --- | --- | --- | --- |
| Demand day | −0.445 | −0.560 to −0.330 | −0.558 to −0.304 | 86.0% |
| Demand week | −0.431 | −0.532 to −0.317 | −0.530 to −0.285 | 97.2% |
| Solar day | −0.564 | −0.736 to −0.428 | −0.817 to −0.411 | 89.9% |
| Solar week | −0.463 | −0.611 to −0.353 | −0.676 to −0.336 | 95.5% |
| Wind day | −0.637 | −0.725 to −0.541 | −0.737 to −0.538 | 94.1% |
| Wind week | −0.599 | −0.669 to −0.505 | −0.668 to −0.493 | 97.5% |

Against the primary comparator, non-overlapping week-ahead subset means range from −0.455
to −0.408 (demand), −0.517 to −0.388 (solar) and −0.708 to −0.459 (wind).

## Net demand

Demand minus solar minus wind, using the frozen models, including the **solar day-ahead
ridge override**. It is derived, not clipped and has no model of its own.

| Horizon | Ridge | Weekly naive | Daily naive | Persistence | Change against the best baseline |
| --- | --- | --- | --- | --- | --- |
| Day-ahead mean MASE | 0.382 | 1.080 | 1.184 | 2.042 | −64.7% |
| Week-ahead mean MASE | 0.499 | 1.072 | 1.200 | 2.029 | −53.5% |

Ridge net-demand bias is between −0.007 and +0.023 MW by region. There are no monthly
results or paired intervals for net demand.

## Negative findings

1. **Solar forecasts are not zero at night.** Raw night forecasts were above zero at 14,982
   of 24,510 points day-ahead (largest 0.041 MW) and 104,229 of 171,571 week-ahead
   (0.034 MW). Clipping removes negatives only, so **the scored forecasts include these
   positive night values**. This is physically inconsistent. Night ratios against the
   naive comparator are meaningless because its night error is zero or almost zero.
2. **Some solar half-hour leads did not beat the comparator** on the three-region mean
   ratio: leads 9 and 40 day-ahead, and leads 9, 10, 39, 40, 57, 88, 105 and 136
   week-ahead. We infer, but did not verify, that these are low-light edges. Other solar
   leads have no ratio because the comparator error was zero.
3. **Ridge relies on clipping.** Below zero: solar 9,663 day and 68,767 week; wind 2,486 and
   10,662 (largest 0.42 MW). Wind week-ahead exceeded capacity at 614 points (largest
   0.63 MW). Clipping improved MASE: solar 0.358 → 0.352 and 0.473 → 0.467; wind
   0.330 → 0.327 and 0.478 → 0.473. Demand needed none.
4. **High demand is under-forecast.** Where actual demand exceeded the training 90th
   percentile, bias was −0.16 to −0.18 MW day-ahead and −0.20 to −0.24 MW week-ahead, and
   scaled MAE was about 0.86–1.03. This subgroup is chosen using outcomes, so it is
   diagnostic only and some conditional bias is expected.
5. **Uneven across the year.** Demand was worst in January (0.749 day, 0.843 week). Its
   margin over the best baseline was smallest in August (−21% and −17%). Solar scaled error
   was highest in late spring and summer. July solar week-ahead was only **9.5%** better
   than the best baseline (day-ahead 23.6%). Wind was worst in December week-ahead (0.708).
6. **Individual origins can lose.** Ridge lost on 14% of day-ahead demand origins against
   weekly naive, and 10% of day-ahead solar origins against daily naive. Winning on average
   does not mean winning every day.
7. **Week-ahead error grows with lead:** scaled MAE from day 1 to day 7 rises from 0.56 to
   0.65 (demand), 0.37 to 0.56 (solar) and 0.35 to 0.58 (wind).
8. **Small negative wind bias**, largest in South week-ahead (−0.042 MW).
9. **Dependence between origins is strong in some comparisons** (autocorrelation up to 0.99
   at lag 1), so the intervals may understate uncertainty.

## Against development scores (indicative only)

The closest development analogue is E03B's frozen diagnostic: fit on 2023, applied to all
of 2024. The periods, training length and MASE scales differ, so the differences do **not**
isolate degradation.

| Task | 2024 diagnostic, same ridge settings | 2025 |
| --- | --- | --- |
| Demand day / week | 0.533 / 0.594 | 0.546 / 0.603 |
| Solar day / week | 0.352 / 0.461 | 0.352 / 0.467 |
| Wind day / week | 0.308 / 0.445 | 0.327 / 0.473 |

The displaced solar day-ahead boosting model has **no 2025 score**, so 2025 cannot show
whether the override cost or gained accuracy.

## Safeguards and physical consistency

- All six tasks passed every prediction rule in every region: nothing missing, non-finite,
  constant, repeated or implausible.
- **No productive-period renewable zero** in solar or wind, so the 5% limit was not
  approached. This does not calibrate the value.
- Clipped forecasts lie within their bounds. No raw demand forecast was below zero or above
  summed feeder firm capacity.
- Night zeros under the safeguard definition: 3,026–3,566 of about 8,530 night points per
  region day-ahead, and about 22,800–23,000 of about 59,700 week-ahead.
- Point-in-time audit: 4,384,068 actual and 412,416 weather reads per technology. The
  smallest slack was 0 s for actuals (published exactly by the cutoff) and 3,600 s for
  weather. No read was later than its cutoff.
- Passing these rules does not show a forecast is right (R-46). Finding 1 passes them.

## Runtime and memory

`scripts/run_holdout_evaluation.py`, unchanged, 4 threads, one worker. Elapsed and awake
time 60.4 s, idle sleep prevented, 223 memory samples about every 0.25 s, peak
1,329,070,080 bytes. The 4 GB limit was not triggered. A shorter spike could be missed.
The gate checks ran outside the supervisor.

## Original intermittent macOS CI failure

| Item | Detail |
| --- | --- |
| Run | CI workflow run `46223668771` on `7948101`, **attempt 1** |
| Job | `Forecasting extra (macos-latest, Python 3.12)`; the other six jobs passed |
| Test | `test_the_supervisor_stops_a_tree_over_the_limit`; 1 failed, 223 passed in that job |
| Error | `PermissionError: [Errno 1] Operation not permitted` at `scripts/run_energy_forecasting.py:83` |
| Rerun | Attempt 2: all seven jobs passed. `IaC Blueprint Validation` passed on its first attempt |

The assistant read these from GitHub before the evaluation. The memory-limit branch sends
`SIGKILL` to the process group (line 78) and leaves the loop; the cleanup block then sees
the child not yet reaped and signals the group again (line 83), which macOS refused. That
the group was already exiting is an **inference**; it was not reproduced.

- **Effect:** after a memory-limit stop, the supervisor can raise instead of returning exit
  code 9, and then writes no resource record. The child has already been signalled.
- **Not affected:** a stage that ends by itself does not reach either call.
- **This evaluation** ended by itself with exit code 0, so the path did not run.
- **Not fixed.** Changing the script would have closed the receipt. A later fix must not
  change the evidence of this run (R-51).

## Reporting limitations

Accepted by the owner **before** the attempt.

| Not saved by the evaluator | Consequence |
| --- | --- |
| Monthly results by region | Months show only the three-region mean MASE |
| Monthly MAE, RMSE and bias | Not available |
| Net-demand monthly results and paired origin comparisons | Not available |
| Matching 2025 actual values | New metrics cannot be derived from the saved predictions alone |
| Per-origin errors | Only origin-level summaries are saved |

Filling these gaps would need another read of 2025 outside the one-time gate. None was
made, and it is not covered by this authorisation.

## Other limitations

- **Synthetic data** from one generator and seed; weather-driven skill is built in
  ([R-07](e03b-energy-forecasting.md#r-07-leakage-and-built-in-skill-investigation): solar
  and wind skill depends on the forecast weather). No claim about real grids.
- 2025 was untouched by model development but
  [not unseen](../../forecasting/enterprise-experimental-design.md#prior-exposure-of-2025).
- One year, 358 origins. December has 24 origins but the same weight as other months.
- 18 comparisons with no multiplicity adjustment; intervals are descriptive.
- The baselines are simple. No operational or statistical forecast was compared.
- Point forecasts only. No intervals or calibration (E04).
- One fit, up to 12 months old; no independent bit-for-bit refit.
- One machine and platform. Results were not reproduced by a second evaluation, and must
  not be.
- The attempt ledger and authorisation are local files: they prevent accidents, not
  deliberate bypass (R-45, R-48).

## Preservation

| Item | Location |
| --- | --- |
| Run directory (Git-ignored), including `attempts/001/` | `outputs/energy_forecasting/e03c-b1-9d2f14c6/` |
| Gate script and log, invocation, evaluator log, authorisation copy, renderer | `…/e03c-b2/` |
| Evaluation checksums (18 files) | `…/e03c-b2/E03C_B2_SHA256SUMS`, SHA-256 `29f3bf0e26b33be99b4e38c0e468c63cbfcb8ebc31f61c89e10a17a5c0298853` |
| Persistent ledger, **keep in place** | `~/.grid-reliability/` |
| New backup: run without `benchmark/`, ledger, authorisation; 66 files | `~/Desktop/energy-platform-evidence-backup/e03c-b2-9d2f14c6-attempt001/`; `BACKUP_SHA256SUMS` `d2f0a29d82ffb6de75e2e11586be3d38a6152c82c92048c53edf3ff19e7800ca` |
| Benchmark and frozen fit | Earlier backup `e03c-b1-9d2f14c6/` in the same folder |
| Environment | `e03c-b1-environment.tar.gz` in the same folder; restore untested |

All 66 backup checksums passed, and the run and ledger copies matched their sources. After
the evaluation, 43 of 43 non-benchmark entries of the E03C-B1 `SHA256SUMS` still matched.
The 11 benchmark entries were **not re-read** after the attempt; they matched immediately
before it. The renderer was added to `e03c-b2/` after the checksum list and backup were
made; it and the final documents are in a second folder,
`e03c-b2-9d2f14c6-attempt001-supplement/`, with its own `SHA256SUMS`. **Every backup is on the same disk volume as its original.** A copy on another disk
is still needed.

## Reserved-year statement

- **One grant, one attempt.** The evaluator parsed 2025 actuals and the weather vintages for
  the 358 evaluation origins after the claim.
- Before the claim, the readiness checks and the evaluator's own receipt check read whole
  benchmark files as bytes for checksums and parsed the manifest and quality report. They
  parsed no 2025 measured value.
- After the attempt, the assistant ran no evaluator stage and opened no benchmark file. All
  tables come from the evaluator's saved output.
- 2025 is now **spent** for model selection: any change made after seeing these results
  cannot be assessed on 2025 as an untouched holdout.

## Validation of this change

Documentation only. In a disposable copy the repository checker passed. `git diff --check`
was clean, 89 local links and anchors in the changed documents resolved, and
`evidence.json` parsed. `make quality` and the test suite were **not** rerun: no code,
test, configuration, dependency or workflow file changed.

E04 has **not** been started.
