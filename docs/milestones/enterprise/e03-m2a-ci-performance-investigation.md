# E03-M2A: CI Performance Investigation

Baseline: `b97f3c3`. Status: **investigation complete, uncommitted, awaiting owner review.** No
workflow, script or dependency changes were made in this milestone. E03-M2B would implement
an agreed subset of the recommendations below.

**Objective:** find a credible path to cut **PR wall-clock** duration by at least **50%**
without weakening any existing quality gate.

## Scope and preserved gates

The following must remain unchanged in substance:

| Gate | Current anchor |
| --- | --- |
| Full test coverage threshold (80%, branch coverage) | `quality` job, `pytest --cov` |
| Reverse-order suite | `make test-reverse` |
| Runtime file isolation after tests | `make verify-test-isolation` |
| Every test passes alone with CI-like seed data | `scripts/verify_test_independence.py` |
| CI profile pipeline before/after tests | `ci-profile` job |
| Default profile expected failures | `default-profile` job |
| Forecasting extra on Ubuntu and macOS, Python 3.11 and 3.12 | `forecasting-install` matrix |
| Supervisor memory and process-cleanup behaviour | E03-M1 tests and `run_energy_forecasting.py` |
| IaC blueprint validation | `iac.yml` |

Restrictions observed: no workflow edits, no new installs in CI, no Actions version bumps, no
deployments, no holdout re-evaluation, no commits.

## Measured baseline (GitHub Actions)

Evidence source: GitHub API (`gh run view`) on workflow runs attached to `main`. Durations are
**measured** from step `startedAt` / `completedAt` timestamps (UTC). Workflow wall-clock uses
run `createdAt` / `updatedAt`.

### Reference run (validated baseline commit)

| Field | Value |
| --- | --- |
| CI run | `46285454723` (attempt 1, success) |
| IaC run | `46285454743` (attempt 1, success) |
| Event | push, `fix: harden forecasting supervisor and process cleanup` |
| CI wall-clock | **57.3 min** (16:41:48 → 17:39:07 UTC) |
| IaC wall-clock | **0.5 min** (runs in parallel; not on critical path) |
| **Effective PR wall-clock** | **~57 min** (`max(CI, IaC)`) |

### Job durations (run `46285454723`)

| Job | Job duration (measured) | On critical path? |
| --- | ---: | :---: |
| Static checks and test integrity (`quality`) | **57.3 min** | yes |
| Forecasting extra (ubuntu-latest, Python 3.12) | 14.5 min | no (parallel) |
| Forecasting extra (ubuntu-latest, Python 3.11) | 12.0 min | no |
| Forecasting extra (macos-latest, Python 3.11) | 10.8 min | no |
| Forecasting extra (macos-latest, Python 3.12) | 10.8 min | no |
| CI profile, before and after tests | 1.4 min | no |
| Default profile blocks where documented | 0.4 min | no |

**Runner-minute sum** (all jobs, same run): **107.2 min** billed; utilisation **1.87×**
(parallelism factor vs wall-clock).

### Step durations inside `quality` (measured, run `46285454723`)

| Step | Duration |
| --- | ---: |
| Install project (`dev` + `forecasting`) | 0.2 min |
| Ruff lint + format | &lt;0.1 min |
| Mypy | 0.1 min |
| **Tests with coverage** | **24.5 min** |
| **Tests in reverse order** | **9.2 min** |
| **Tests leave seeded runtime files unchanged** | **9.2 min** |
| **Every test passes on its own** | **13.8 min** |
| **Sequential pytest and integrity total** | **~56.7 min** |

Static checks are negligible (~0.3 min). The job is dominated by **four back-to-back full-suite
or equivalent workloads** on one runner.

### Historical CI wall-clock (measured)

| Run ID | Headline | Wall (min) | Slowest job | Notes |
| --- | --- | ---: | --- | --- |
| `46285454723` | E03-M1 supervisor | **57.3** | quality 57.3 | validated baseline |
| `46199522887` | Holdout protocol | 58.2 | quality 58.2 | stable plateau |
| `46223668771` | E03C-B1 docs | 78.5 | quality 68.0 | longer coverage / integrity |
| `46265376042` | E03C-B2 docs | **109.3** | quality 57.4 | **jobs ran largely serial** (utilisation 1.0×) |
| `46175803833` | E03B forecasting | 20.1 | quality 20.1 | much smaller suite pre-expansion |

The post-E03 plateau for a **fully parallel** run is **~57–58 min**. Occasional **~78–109 min**
walls appear when GitHub does not schedule all seven jobs concurrently (account concurrency or
queueing), not because individual steps slowed.

### Forecasting matrix (measured, same reference run)

| Matrix cell | Install | Forecasting pytest step |
| --- | ---: | ---: |
| ubuntu 3.12 | 0.3 min | 14.2 min |
| ubuntu 3.11 | 0.3 min | 11.6 min |
| macos 3.11 | 0.3 min | 10.3 min |
| macos 3.12 | 0.3 min | 10.3 min |

The `forecasting-install` jobs **do not enable `cache: pip`** (unlike `quality` and
`ci-profile`). Install is minor compared with pytest.

## Workload anatomy

### Test inventory (measured locally on `b97f3c3`, Mac arm64, Python 3.12.8)

| Collection | Count | Time to collect |
| --- | ---: | ---: |
| Full suite | **560** tests | 3.15 s |
| `tests/unit/test_energy_forecasting_*.py` only | **224** tests | 1.37 s |

Local collection uses the owner’s existing editable install; versions match CI constraints
when the forecasting extra is present.

### Duplicated and sequential work per push (inference from workflow structure)

| Workload | Where | Approx. frequency per push |
| --- | --- | --- |
| Full suite with coverage | `quality` | 1× |
| Full suite reverse order | `quality` | 1× |
| Full suite in disposable copy | `verify_test_isolation` | 1× |
| Full suite once in populated tree | `ci-profile` | 1× |
| Each test in its own pytest process | `verify_test_independence` | **560×** subprocesses |
| Forecasting module tests | `forecasting-install` × 4 | 4× (subset, cross-platform) |

The **~224 forecasting tests** therefore execute **at least five times** on Ubuntu 3.11 alone
(once in `quality`, once in `ci-profile` full suite, once in isolation copy, once per
independence invocation that touches forecasting, plus the dedicated matrix job). Cross-platform
cells add four more full forecasting runs. This is **intentional** for matrix coverage; it
inflates **runner-minutes** more than **wall-clock** because matrix jobs are parallel.

### Individual-test isolation overhead (measured locally + measured CI)

| Probe | Result | Type |
| --- | --- | --- |
| `pytest` startup + one trivial test | 0.68 s cold, 0.51 s warm | **measured** (local) |
| `verification_workspace.create_copy` | 0.36 s | **measured** (local) |
| Independence duration on GitHub | 13.8 min for ~560 tests | **measured** |
| Effective mean time per isolated invocation | ~1.5 s/test end-to-end at 4 workers | **measured** (derived) |
| `verify_test_independence.py` parallelism | `ThreadPoolExecutor(max_workers=4)` | code fact |

Each independence failure mode requires a **fresh subprocess** (`python -m pytest -q node_id`).
That design is correct for the gate but multiplies interpreter and collection cost.

### Expensive test families (bounded profiling)

Full-suite `--durations` was **not** run (would duplicate CI’s 24 min gate). Bounded local
profiling on `tests/unit/test_process_supervisor.py` (17 tests, E03-M1):

| Slowest test (local) | Call time |
| --- | ---: |
| `test_supervise_raises_a_genuine_refusal` | 1.33 s |
| Normal-exit / memory-stop cases | 0.3–0.8 s |

**Inference:** supervisor and forecasting experiment tests dominate **per-test** cost when run
in isolation; independence amplifies that cost. Suite-level `--cov` adds instrumentation overhead
on every test (measured gap: ~15 min local full suite with coverage in E03-M1 record vs ~24.5 min
on `ubuntu-latest` in run `46285454723`).

### Pipeline and install

| Item | Measured on reference run | Note |
| --- | --- | --- |
| `ci-profile` full pytest | 1.1 min | tree snapshot gate |
| Double `run-ci-profile` + integrity | &lt;0.1 min each stage | cheap relative to pytest |
| `quality` pip install | 0.2 min | `cache: pip` enabled |
| Forecasting matrix pip install | 0.3 min/cell | **no** pip cache in workflow today |

Install and caching are **not** the critical-path bottleneck at current suite size.

### Memory and runners

| Concern | Evidence |
| --- | --- |
| Supervisor limit in tests | 4 GB tree cap, 2 GB target (E03-M1; unchanged) |
| Independence seeding | Runs `data_generation` + `ingestion` CI configs in copy before 560 isolates |
| Forecasting matrix | `OMP_NUM_THREADS=2` set in workflow |
| GitHub-hosted Ubuntu | Typically 4 vCPU, ~7 GB RAM (documented platform default; not re-measured here) |

Raising independence parallelism without splitting jobs increases **peak RAM** (several full
pytest processes plus sklearn stacks). That is a **risk**, not a measured failure.

## Bottleneck ranking (measured)

1. **Serial aggregation in `quality`** — four heavyweight pytest steps on one job (**~56.7 min**,
   **57.3 min** job total). This sets PR wall-clock when jobs run in parallel.
2. **Coverage-instrumented full suite** — **24.5 min** per forward run (largest single step).
3. **Per-test independence at 4 workers** — **13.8 min**; subprocess multiplication.
4. **Reverse and isolation full suites** — **~9.2 min** each; duplicate execution of the same 560
   tests with different harnesses.
5. **Forecasting matrix pytest** — up to **14.2 min** per cell; parallel, so second-order for
   wall-clock unless `quality` is shortened.
6. **Queueing / concurrency** — can **double** wall-clock (run `46265376042`) without changing
   step timings.

## Recommendations (ranked)

Savings below are **estimates** unless labelled measured. Wall-clock estimates assume **seven CI
jobs can run in parallel** (as on run `46285454723`). “Runner-minutes” means billed compute.

| Rank | Recommendation | Est. wall-clock saving | Est. runner-minute impact | Quality gates | Risk |
| --- | --- | --- | --- | --- | --- |
| **1** | **Split `quality` into parallel jobs**: (a) static + coverage, (b) reverse, (c) isolation, (d) independence. Same commands; no test selection changes. | **~30 min** → critical path **~25–27 min** (**~53%** vs 57.3 min) | **+~50 min** billed (four installs + duplicated suites across runners) | Preserved | Medium: needs shared concurrency; install duplication |
| **2** | **Reuse one build artifact** (wheel + constraints hash) for jobs (a)–(d) instead of four cold `pip install` | **~0–1 min** wall | **−~2 min** billed | Preserved | Low; artifact size and cache invalidation |
| **3** | **Raise independence `max_workers`** from 4 → 8 (or `min(8, cpu_count())`) **within** the independence job only | **~4–7 min** if step drops to **~7–10 min** | small increase | Preserved if no OOM | Medium: RAM on ubuntu; macOS not in this job today |
| **4** | **`pytest-xdist` for forward coverage run only** (`-n auto`, combine coverage per pytest-cov docs) | **~8–14 min** on coverage step | neutral to slight increase | Requires proof branch coverage still merges; sklearn/mp coverage comment in `pyproject.toml` | **High** until characterised on CI |
| **5** | **Enable `cache: pip` on forecasting matrix** | **&lt;1 min** wall | **−~1 min** total billed | Preserved | Low |
| **6** | **Document / request higher workflow concurrency** so runs like `46265376042` do not serialize | **0–52 min** when queueing occurs | none | Preserved | Org policy; not repo-only |
| **7** | **Shard forecasting matrix across Python versions** (e.g. 3.11 on Ubuntu+macOS, 3.12 on Ubuntu+macOS) without dropping OS coverage | **0 min** wall (already parallel) | **−~25%** matrix minutes | **Weakens** unless replaced by scheduled full matrix | Not recommended for PR gate |
| **8** | **Drop reverse or isolation in favour of the other** | large | large | **Weakens** E01 gates | Unacceptable |

### Credible path to ≥50% wall-clock reduction

**Primary path (Rank 1):** partition the four pytest integrity steps across parallel jobs. Critical
path becomes **max(coverage, independence, reverse, isolation) + static**, not their sum.

| Stage | Measured duration | After split (critical path) |
| --- | ---: | ---: |
| Coverage + static | 24.5 + 0.3 min | **~25 min** |
| Independence | 13.8 min | parallel |
| Reverse | 9.2 min | parallel |
| Isolation | 9.2 min | parallel |
| **Estimated PR wall-clock** | **57.3 min** | **~25–27 min** (**~53–56% reduction**) |

This meets the **50%** target with **no change to which tests run or how each gate is defined**.

**Secondary accelerator (Rank 3):** combine with higher independence parallelism to pull the
max down if coverage is optimised later (Rank 4).

**Not required for 50%:** changing forecasting matrix size, skipping `ci-profile`, or weakening
isolation semantics.

## Runner-minute trade-off

| Metric | Reference run `46285454723` | After Rank 1 (estimate) |
| --- | ---: | ---: |
| Wall-clock | 57.3 min | ~26 min |
| Sum of job durations | 107.2 min | ~130–140 min |

The platform optimises **developer wait time** at the cost of **more concurrent runners**.
That aligns with the stated goal (wall-clock) provided org concurrency limits are sufficient.

## Risks and mitigations

| Risk | Mitigation in a future E03-M2B |
| --- | --- |
| Concurrency starvation serialises jobs | Monitor utilisation; request limit increase; avoid merging jobs back together |
| Independence OOM at higher worker count | Cap workers from RAM probes in CI; fall back to 4 |
| Coverage + xdist incompatibility | Characterise on disposable branch before enabling; keep non-xdist job until proven |
| Duplicated installs drift | Pin with `constraints.txt`; optional artifact from one job |
| Supervisor / multiprocessing flakes | Keep forecasting matrix `OMP_NUM_THREADS=2`; do not parallelise memory-stop stress tests across workers in the same process tree |

## Acceptance criteria (for E03-M2B implementation)

An implementation milestone should be accepted only if **all** of the following hold:

1. **Wall-clock:** on a push to `main` with all jobs parallelised as on run `46285454723`, total
   CI workflow duration **≤ 29 min** (50% of **57.3 min**), measured from GitHub run timestamps.
2. **Gates:** every step in `.github/workflows/ci.yml` and `iac.yml` at `b97f3c3` still runs with
   equivalent commands; no reduction in Python/OS matrix for forecasting.
3. **Coverage:** branch coverage report still **≥ 80%** `fail_under` with no waived modules.
4. **Green workflows:** both **CI** and **IaC** succeed on attempt 1 on the implementation commit.
5. **Supervisor:** E03-M1 supervisor tests and receipts behaviour unchanged; no holdout re-run.
6. **Evidence:** one new milestone record with **measured** before/after run IDs and step tables
   (same format as this document).

## Local environment notes

| Check | Result |
| --- | --- |
| `HEAD` | `b97f3c3` (matches stated baseline) |
| Python | 3.12.8 available locally |
| pytest | 8.4.1 importable |
| Full suite / coverage | **not** re-run (conservation; E03-M1 local times remain supplementary) |

## Safe context-reset checkpoint

After owner review of **this document only**:

- Repository code and workflows remain at **`b97f3c3`** until the owner commits E03-M2A or E03-M2B.
- No evidence trees, holdout artefacts, attempt ledger, or E03 receipts were read or modified.
- Next authorised work: **owner approval of ranked recommendations**, then **E03-M2B** (workflow
  partitioning only, per restrictions at handover).
- A new agent session can start from: `b97f3c3` + this file path +
  `docs/milestones/enterprise/e03-m1-supervisor-reliability.md` + reference run **`46285454723`**.

## Evidence summary

| Kind | Source |
| --- | --- |
| Measured step and job durations | GitHub API, runs `46285454723`, `46265376042`, `46223668771`, `46199522887`, `46175803833` |
| Measured local subprocess overhead | One-off commands on `b97f3c3`, 2026-11-30 |
| Workflow structure | `.github/workflows/ci.yml`, `iac.yml`, `Makefile`, `scripts/verify_test_*.py` |
| Estimates | Wall-clock and runner-minute projections from measured step times and parallel critical-path algebra |