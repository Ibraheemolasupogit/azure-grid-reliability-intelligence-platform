# E02: Energy Data Foundations And Contracts

**Status: implemented locally with acceptance corrections; awaiting owner acceptance.
Uncommitted. Not yet run on GitHub.**

Baseline: `4ef8c10` (clean at start; the owner reports both GitHub workflows passed, which
was not independently inspected). No dependency was installed, no dataset downloaded, no
data API called, no terms accepted, no cloud authentication or deployment, no commit or
push. E03 has not started.

## Decisions applied

Great Britain; 30-minute primary interval; region → substation → feeder; public demand and
weather with a fictional simulated network (public data **not yet retrieved**); week-ahead
primary horizon with day-ahead evaluation (not built here); Azure primary, GCP targeted
secondary, AWS optional; repository name retained. Partial reporting is approved in
principle and **not implemented**; full-platform reporting remains strict.

### Decisions at acceptance review

| Decision | Applied as |
| --- | --- |
| NESO demand and forecast archives approved in principle | Register `APPROVED_IN_PRINCIPLE`; retrieval still refused pending exact licence confirmation and separate download authorisation |
| Defer MIDAS registration, Open-Meteo and ERA5 | Register `DEFERRED` |
| 30-minute interval only for the new energy layer | Legacy hourly pipeline preserved; its positional hourly lags (D-11) are untouched |
| Retain the standard library | No dependency added |
| Reserve 2025 as untouched forecasting test year | [Recorded below](#reserved-2025-test-year) |
| Correct reporting-period methodology | [Acceptance corrections](#acceptance-corrections) |

## Delivered

| Area | Change |
| --- | --- |
| Source assessment | [NESO and weather sources, licences, vintages and an approval proposal](../../data/public-source-assessment.md); machine-readable register with no external source approved |
| Contracts | Nine contracts, version 1.0.0, with units, keys, provenance and `data_origin` ([design](../../data/energy-data-contracts.md)) |
| Time | UTC instants, settlement date and period (46/48/50), refusal of naive, ambiguous and nonexistent times; as-of selection; one-to-one joins |
| Provenance | Dataset manifests with checksums and lineage; retrieval-evidence rules; consume-only-if-validated loader; consumer run-lineage **design** |
| Allocation | National demand can only be allocated with an `ALLOCATED` label and lineage; observed origins are rejected below national level |
| Synthetic data | Seeded, weather-driven demand and renewables, customer registers, bounded interruptions, forecast vintages, stress scenarios; separate CI fixture and benchmark |
| Quality | Streaming schema, time, completeness, integrity, unit and physical checks; benchmark sufficiency checks |
| Reliability | Register denominators, concurrency bounds, incomplete-population blocker, one ASAI definition, default window covering the generated 48 hours |
| Legacy generator | DST-safe stepping; `customer_populations` dataset and contract; bounded customer impacts |
| Dependencies | [ADR-011](../../architecture/decisions/ADR-011-no-new-dependencies-for-energy-data.md): none added |

### Behaviour changes to review

- Reliability schema is `8.0.0`; `observed_smart_meters` is rejected.
- ASAI is `1 - SAIDI / period`, and undefined (not clamped) when SAIDI exceeds the period.
- Ingestion and reliability reject timestamps without an offset; ingestion previously
  assumed UTC.
- The default reliability window is now two days; two of its ten outages end after it, and
  only their downtime inside it is counted.
- Legacy outage `customers_interrupted` and `estimated_load_lost_mw` values changed. For the
  shipped default and CI configurations, outage identifiers, feeder, asset, timing, cause,
  restoration method and severity, and the other five original datasets, were compared with
  the baseline and are unchanged. This keeps the outage-evaluation blocker in place for the
  same reason as before, rather than removing it by chance.
- Under other seeds or configurations, an outage with no customers left to interrupt is
  now dropped.
- Two tracked dashboard files changed by one line each: the stated reason for the blank
  System ASAI. This is not a reporting redesign.
- Existing tests were updated where they asserted replaced behaviour: observed-meter
  denominators, the old ASAI result (including a fixture with 10 interruptions on 5
  customers), default reliability blocking, dataset counts and ingestion counts. The
  blocking behaviour is now tested with injected bad inputs.

## Acceptance corrections

### Reporting-period convention

The first E02 version attributed a whole outage to the period where it started. It also had
two further defects, found while correcting it:

| Defect | Effect | Correction |
| --- | --- | --- |
| Downtime attributed wholly to the start period | Minutes after the period were counted in it; ASAI could become undefined | Downtime divided by actual overlap |
| Outages starting before the assessment window were discarded at load | Carried-in downtime vanished and availability was overstated | Any outage overlapping the window is loaded |
| System summary over several periods summed each region's population once per period and used one period's length for ASAI | Wrong system SAIFI, SAIDI, CAIDI inputs and ASAI whenever `period_frequency` was not `full` | Whole-window totals; each region's population once |

Incidence still belongs to the start period, so nothing is counted twice. SAIFI, SAIDI,
CAIDI, ASAI, duration columns, combination rules and limits are defined in
[KPI definitions](../../reliability/kpi-definitions.md). In particular, **period CAIDI is
not mean interruption duration** when downtime crosses a boundary. This is a local
convention; **no regulatory compliance is claimed**.

Related changes: three columns (`carried_in_outage_count`, `carried_out_outage_count`,
`carried_in_customer_minutes`); `total_outages` and planned and unplanned counts mean new
interruptions; `carried_in_outages` is reported separately; carried-in downtime is no
longer described as "no outage history" or "no unplanned outages". Reliability schema stays
`8.0.0`, which has not been committed or released. Reporting was not redesigned.

Tests cover year boundaries, each kind of partial overlap and both half-open edges,
simultaneous outages across a boundary, zero new interruptions with carried-in downtime,
clock-change days of 23 and 25 hours, sustained classification across a boundary, loading,
random multi-period sets checked against a minute-by-minute count, and daily versus
full-window runs of the real pipeline.

### Disposable verification

- `verify_pipeline_integrity.py` now builds and checks a profile in a disposable copy by
  default. `--current-tree` reads an existing run. `verify_default_profile.py` has no
  in-place mode. A regression test runs both from a seeded stand-in tree and requires its
  runtime and dashboard files to be unchanged.
- CI uses `inspect-integrity-ci` after its own pipeline run; the default-profile job needs
  one command.
- Bicep validation now compiles to standard output; it previously created and then deleted
  `infra/bicep/main.json`. Only the stand-in `az` test ran; real `az` was unavailable.
- `run-*`, stage, demo, data and clean targets still write to the working tree by design
  ([table](../../operations/local-development.md#verification-and-your-local-data)).

### Generated artefacts and Git

`.gitignore` covers `data/processed/*`, so benchmark and fixture CSVs, manifests, quality
reports and interrupted temporary files are ignored. Energy output is now restricted to
directories under `data/processed/energy/`. A test checks ignore rules, and a disposable
build of the benchmark, fixture and CI profile left Git status empty (W9).

## Incident: runtime folders written in the owner's tree

**What happened.** Early in E02, on 2026-11-28 at about 03:39 (system clock) and before any
source edit, `python3 scripts/verify_default_profile.py` was run in the owner's working
tree, although the E01 handover said to use a clean checkout. That version of the script
ran the pipeline in place, writing to the git-ignored `data/`, `outputs/` and `reports/`.

**Recovery actions.** Files other than `.gitkeep` with a creation time from 03:38 were
deleted, then empty directories created from then. `outputs/models`, created on 30 June,
was kept.

**What was observed.** After the run, the only files with earlier creation times were the
five `.gitkeep` placeholders. `git status` was clean, so tracked files had not changed.

**What this does not establish.**

- **It is not verified that pre-existing ignored files were left unchanged.** No file list
  or checksum was taken before the run.
- Several writers replace files by renaming a temporary file over them. A replaced file
  then has a **new** creation time, so creation times cannot distinguish a new file from a
  replaced one. Any earlier file at such a path (for example under `data/raw`,
  `data/interim` or `outputs/run_state`) could have been overwritten by the run and then
  removed by the cleanup.
- An earlier statement in this record and in the E02 report, that nothing earlier appeared
  to have been replaced, **overstated the evidence and is withdrawn**.
- The absence of older timestamped run folders was observed only through surviving files;
  directory contents and creation times were not recorded before cleanup. It does not
  cover fixed-name files.
- The 30 June `outputs/models` directory shows the tree existed before; whether runtime
  files existed then or at 03:39 is unknown.
- No backup was made, and Time Machine or other backups were not examined.

**If earlier local runtime files mattered,** check your own backups. Regenerating from the
checked-in configuration is not proof of recovering the same files: run IDs and timestamps
differ, and any local edits or custom inputs would not be reproduced.

**Prevention.** Verification now defaults to disposable copies, with a regression test. This
does not protect against running writing targets or pipeline modules directly.

## Reserved 2025 test year

2025 in the benchmark is reserved as the untouched forecasting test year: E03 development
(features, fitting, selection, tuning, thresholds and calibration) may use only 2023–2024,
and 2025 is evaluated once the method is frozen. No code enforces this yet.

**Prior exposure, stated plainly:** no forecasting model has been fitted or evaluated. But
E02 inspected statistics computed over the whole 2023–2025 range (value ranges, load and
capacity factors, forecast error by lead, interruption counts by year and constraint
counts) and tightened feeder capacity headroom after seeing that no half-hour in the range
exceeded firm capacity. The generator also defines all three years. So 2025 is untouched
by **model development**, not unseen. Changing the generator or seed after E03 development
starts would invalidate comparisons.

## Benchmark profile (synthetic)

Seed 20260201, 2023–2025: 3 regions, 6 substations, 12 feeders, 21,671 customers; 631,296
demand rows; 946,944 generation rows; 157,824 weather rows; 1,410,048 forecast rows; 165
interruptions (60 equipment, 43 weather, 35 planned, 27 third party; 59/39/67 by year; 3
overlapping pairs); 18 scenarios; 3 short and 3 long settlement days; 27 feeder half-hours
above firm capacity (maximum ratio 1.070); 14,681 with net export. All seven sufficiency
checks passed. Seeds 1 and 99 also passed them in the first E02 pass.

Observed ranges, as plausibility indications and **not** calibration: temperature −7.9 to
34.2 °C; 10 m wind 0.2 to 17.0 m/s; feeder load factor 0.46–0.54; winter demand above
summer; mean capacity factor solar 0.116 and wind 0.274; interruption median 81 minutes;
mean absolute temperature forecast error 0.52 °C on day 0 rising to 2.45 °C on day 8
(an assumption built into the generator, not a measured skill).

The benchmark is about 488 MB, is git-ignored, and has been built only in temporary copies.
Rebuild it with `make energy-data-benchmark`.

## Verification evidence

macOS, CPython 3.12.8, local only. All results below are from the final acceptance code.

| Code | Check | Result |
| --- | --- | --- |
| W1 | Ruff lint, Ruff format, strict mypy | Passed; 151 source files type-checked |
| W2 | pytest with coverage | 313 passed; 88.69% (threshold unchanged at 80%) |
| W3 | Reverse order | 313 passed |
| W4 | Isolation, seeded copy | 35 seeded runtime files unchanged (308 passed, 5 skipped by design) |
| W5 | Each test alone | 313 run, 0 failed |
| W6 | CI profile, inspection, tests, CI profile again (disposable copy) | All stages exit 0 both times; inspection passed both times; 173 runtime and dashboard files unchanged by tests; no tracked or unignored changes |
| W7 | `verify-default-profile` and `verify-integrity-ci` (disposable by default) | Default: outage prediction exit 7; assistant and reporting exit 6; reliability and the rest exit 0. CI: all exit 0. Integrity checks passed. No runtime files appeared in the working tree |
| W8 | Safeguards removed one at a time in disposable copies | 22 of 22 original checks and 15 of 15 acceptance checks caught. In the first E02 pass one of the 22 was missed until a direct test was added |
| W9 | Benchmark, fixture and Git ignore (disposable copy) | Benchmark passed validation and sufficiency (about 26 s, 346 MB peak, 488 MB on disk); data files identical to the first E02 build; benchmark, fixture and CI-profile output left Git status empty |
| W10 | Repository checker, blueprint checks | Passed (blueprint: 5 static checks) |
| W11 | Bicep | **Not validated**; `validate_bicep.sh` exit 3. Templates unchanged |

W8's original checks cover clock stepping, ambiguous and naive times, as-of availability,
duplicate joins, reliability concurrency, both generator caps, partial and incomplete
populations, ASAI clamping, the outage-evaluation blocker, night solar, origin-by-level,
gaps, validator concurrency, dataset purpose, source approval, failed-dataset refusal,
allocation labelling and both ingestion population rules. The acceptance checks cover
period clipping, carry-in at load and aggregation, incidence, the end boundary, sustained
classification, merged windows, multi-period system totals, reason codes,
approval-in-principle, output location, in-place verification, Bicep file deletion and the
ignore rule. The mutation scripts were temporary and are not committed.

During acceptance, one `make quality` run failed the coverage gate at 30.66% although all
313 tests passed: the new script regression test let pytest-cov also measure the source in
each disposable copy. Disposable copies no longer inherit coverage settings, giving 88.69%.
This also removed the "couldn't parse" coverage warnings that the baseline commit printed.
The 80% threshold and measured source are unchanged. W3–W7 ran after this fix.

For W7, checksums of the working tree's `data/`, `outputs/`, `reports/` and `dashboard/`
(28 files: placeholders and tracked dashboard text; no other runtime files existed) were
identical before and after the final verification run. This says nothing about the earlier
[incident](#incident-runtime-folders-written-in-the-owners-tree).

## Not verified

- GitHub Actions has not run these changes. CI uses CPython 3.11 on Linux, which was not
  available; byte identity across platforms is not established.
- No public dataset has been seen. Formats, completeness, history, clock-change rows and
  the settlement convention against NESO files are unverified.
- Source facts come from page reading through a fetch tool on one date.
- DAX was not executed and Bicep was not compiled. The changed `az bicep build --stdout`
  call has not run against real Azure CLI.
- The changed CI workflow has not run.
- That pre-existing ignored files survived the early incident unchanged.
- Synthetic realism and analytical validity are not established.

## Resolved and outstanding

Full traceability is in
[risk register section 7](../../audits/implementation-risk-register.md#7-e02-evidence-and-traceability).

| Disposition | Findings |
| --- | --- |
| Fixed | D-04, D-19 |
| Fixed in analytics; reporting measure open | D-09 |
| Partly addressed | D-13 (benchmark exists; forecasting does not use it), D-18 (new data coherent; legacy data and network physics are not) |
| Carried, unchanged | D-24 residual no-effect settings (moved to E09), D-25, D-28 |

| Blocker | Default profile | Unblocked by |
| --- | --- | --- |
| No outage events in a holdout split | Outage prediction exits 7; assistant and reporting refused | E16 |
| Multi-step forecasting invalid | Configuration rejected | E03 |
| Aggregate System ASAI | DAX blank | E13 |
| Reliability with impossible or incomplete customer inputs | Exits 7 (not triggered by current data) | Correct inputs |

Reporting stays blocked in the default profile until E16, or until the approved partial
reporting is designed and implemented in a later milestone.

Also noted, not changed: default-profile monitoring marks reliability
`RELIABILITY_KPI_UNAVAILABLE` as degraded. Interpreting which empty KPIs are expected
belongs with monitoring work (E09).

## Remaining owner actions

1. Accept these corrections, then commit and confirm both workflows.
2. Before any NESO retrieval: exact licence confirmation and separate download
   authorisation ([conditions](../../data/public-source-assessment.md#3-owner-decisions-e02-acceptance-2026-11-28)).
3. E03 scope, including whether the standard library is still sufficient. Any dependency
   needs a separate proposal.

## Next bounded milestone

**E03: week-ahead demand and renewable forecasting on the synthetic benchmark**, with
day-ahead evaluation. **Not started.** Suggested entry conditions:

1. E02 accepted, committed, and both workflows green.
2. An explicit standard-library scope, or an approved dependency proposal.
3. The target definition fixed (gross demand, generation and net demand).
4. Features built only through the as-of path, from weekly seasonal-naive and persistence
   baselines upward, with a future-perturbation leakage test; development on 2023–2024
   only, with 2025 reserved.

Real-data evaluation is a separate, later step after NESO download authorisation, because
it needs new retrieval and parsing code and its own validation.
