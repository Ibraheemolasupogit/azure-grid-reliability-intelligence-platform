# E03-M2B: Parallel CI Quality Gates

Baseline workflow: `b97f3c3`. Implementation commit: **`ac2044b`**. Status: **complete, accepted on
functional grounds.** Implements **Rank 1 only** from
[E03-M2A](e03-m2a-ci-performance-investigation.md).

This is **not** a clean end-to-end performance benchmark: attempt 1 cancelled two macOS jobs;
attempt 2 retried the workflow after a long queue gap. Durations below mix owner-verified
summary figures with GitHub API timestamps where noted.

## Change summary

The single job **Static checks and test integrity** was replaced by **four parallel jobs** on
`ubuntu-latest`, Python **3.11**, each with checkout, `cache: pip`, `GRID_REQUIRE_FORECASTING:
"1"`, and `pip install -c constraints.txt -e ".[dev,forecasting]"`.

| Job key | Display name | Gate (unchanged commands) |
| --- | --- | --- |
| `quality-static-coverage` | Static checks and coverage | Ruff, Mypy, `pytest --cov --cov-report=term-missing` |
| `quality-reverse` | Tests in reverse order | `make test-reverse` |
| `quality-isolation` | Runtime test isolation | `make verify-test-isolation` |
| `quality-independence` | Individual test independence | `make verify-test-independence` |

`ci-profile`, `default-profile`, `forecasting-install` (Ubuntu and macOS, 3.11 and 3.12), and
`iac.yml` were not altered in this milestone.

## Sequencing and shared state

Parallel jobs do not share workspaces. Isolation and independence each use disposable copies;
no cross-job ordering is required. This is **stricter** than the former single-runner sequence
for workspace contamination.

## GitHub verification

| Workflow | Run | Attempt | Outcome |
| --- | --- | ---: | --- |
| CI | `47161765924` | 2 | All **ten** jobs passed (owner-verified; functional acceptance) |
| CI | `47161765924` | 1 | **Eight** jobs passed; **two** macOS forecasting jobs **cancelled**; workflow failed |
| IaC | `47161765772` | 1 | Passed (owner-verified) |

**Aggregate semantics:** a green merge still requires every job in the workflow to succeed;
attempt 1 did not meet that bar because of cancellations.

### Post-close-out verification (`81588a1`)

Documentation close-out commit **`81588a1`** on `main` triggered both workflows on the same
tree (no workflow file changes in that commit).

| Workflow | Run | Attempt | Outcome | Wall-clock |
| --- | --- | ---: | --- | ---: |
| CI | `47325057144` | 1 | All **ten** jobs passed | **40 min 11 s** (owner-verified; API `createdAt`→`updatedAt`) |
| IaC | `47325057212` | 1 | Passed | **35 s** (owner-verified; API span) |

| Metric | Value | Source |
| --- | ---: | --- |
| Sequential reference (pre-M2B) | **57 min 19 s** | Run `46285454723` ([M2A](e03-m2a-ci-performance-investigation.md)) |
| Parallel complete run (all green, attempt 1) | **40 min 11 s** | Run `47325057144` attempt 1 |
| Observed reduction | **29.9%** | Owner calculation vs sequential reference |

**Critical path (API, `47325057144` attempt 1):** **Static checks and coverage** **40.13 min**
(longest job). This run is **not** directly comparable to the **32 min 39 s** span on
`47161765924` attempt 1 (different scheduling, queueing, and cache state).

### Wall-clock comparison (owner-verified vs sequential reference)

| Metric | Value | Source |
| --- | ---: | --- |
| Sequential reference (pre-M2B critical path) | **57 min 19 s** | Run `46285454723` ([M2A](e03-m2a-ci-performance-investigation.md)); owner rounds to 57m 19s |
| Parallel attempt 1 workflow span | **32 min 39 s** | Owner-verified; API attempt-1 job span **32.63 min** (`47161765924` attempt 1) |
| Observed reduction | **43.0%** | Owner calculation vs reference |
| M2A / M2B target (50% wall-clock, attempt 1 all green) | **Not achieved** | 43.0% &lt; 50%; attempt 1 not all green |

**Critical path on attempt 1 (measured, API):** **Static checks and coverage** **32.60 min**
(longest job); independence **25.78 min** ran in parallel and did not extend wall-clock.

### Job durations — CI attempt 1 (`47161765924`, measured)

| Job | Conclusion | Duration (min) |
| --- | --- | ---: |
| Static checks and coverage | success | 32.60 |
| Individual test independence | success | 25.78 |
| Forecasting extra (macos-latest, Python 3.12) | cancelled | 15.02 |
| Forecasting extra (macos-latest, Python 3.11) | cancelled | 15.02 |
| Runtime test isolation | success | 11.23 |
| Forecasting extra (ubuntu-latest, Python 3.12) | success | 11.05 |
| Tests in reverse order | success | 9.95 |
| Forecasting extra (ubuntu-latest, Python 3.11) | success | 7.72 |
| CI profile, before and after tests | success | 1.13 |
| Default profile blocks where documented | success | 0.40 |

**Sum of job durations (attempt 1, billed where jobs ran):** **~129.9 min** (includes partial
time on cancelled macOS jobs). This is **not** the same as wall-clock.

### Job durations — CI attempt 2 (`47161765924`, measured)

All ten jobs **success**. Same step commands; macOS forecasting jobs completed.

| Job | Duration (min) |
| --- | ---: |
| Static checks and coverage | 32.60 |
| Individual test independence | 25.78 |
| Forecasting extra (macos-latest, Python 3.12) | 12.80 |
| Runtime test isolation | 11.23 |
| Forecasting extra (macos-latest, Python 3.11) | 11.07 |
| Forecasting extra (ubuntu-latest, Python 3.12) | 11.05 |
| Tests in reverse order | 9.95 |
| Forecasting extra (ubuntu-latest, Python 3.11) | 7.72 |
| CI profile, before and after tests | 1.13 |
| Default profile blocks where documented | 0.40 |

**Sum of job durations (attempt 2):** **~123.7 min** (API).

**Attempt 2 scheduling caveat:** workflow `createdAt` to `updatedAt` spans many hours because
the retry was queued later; that interval must **not** be used as PR wait time. Use attempt
job spans (~32.6 min critical path) or attempt-1 owner wall only.

### Runner-minute trade-off (reference vs parallel)

| | Sequential (`46285454723`) | Parallel attempt 2 (measured sum) |
| --- | ---: | ---: |
| Workflow wall-clock (parallel scheduling) | 57.3 min | **~32.6 min** critical-path span on attempt 1/2 |
| Sum of all job durations | 107.2 min | **123.7 min** |

Extra concurrent runners buy shorter critical path at higher billed minutes.

## Cancellation and contention

| Observation | Status |
| --- | --- |
| Two macOS forecasting jobs cancelled on attempt 1 while Ubuntu and quality jobs finished | **Measured** (API) |
| **Concurrent workflow / runner contention** as cause of cancellation or queueing | **Unconfirmed** contributing factor (owner + inference; no org concurrency logs in repo) |
| Ten concurrent CI jobs vs seven before M2B | **Fact**; increases pressure on shared concurrency limits ([M2A](e03-m2a-ci-performance-investigation.md) risk) |

Cancellation **invalidates** using attempt 1 alone as proof that macOS forecasting still passes
under load; attempt 2 supplies that evidence.

## Performance acceptance outcome

| Criterion | Result |
| --- | --- |
| Preserve all gates and matrix | **Met** (attempt 2) |
| ≥50% wall-clock vs `46285454723` on first green attempt 1 | **Not met** (43.0%; attempt 1 not fully green) |
| Parallel architecture | **Accepted** on functional grounds |

Further performance work is **not** part of E03-M2B; **E03-M3** (Actions modernisation) is a
separate milestone ([record](e03-m3-github-actions-modernisation.md)).

## Branch protection

Repo API previously showed no required check names on `main`. If named checks referenced
**Static checks and test integrity**, migrate to the four quality job display names above.
Remote settings were not changed in this milestone.

## Rollback

Revert `.github/workflows/ci.yml` at `ac2044b` to the single `quality` job from `b97f3c3` and
restore any migrated branch-protection names.

## Evidence boundaries

No holdout access, refitting, deployment, or changes to E03 receipts or attempt ledger in
this close-out. Documentation only; owner holds commit **`ac2044b`**.