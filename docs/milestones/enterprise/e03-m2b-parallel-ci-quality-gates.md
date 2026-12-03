# E03-M2B: Parallel CI Quality Gates

Baseline: `b97f3c3` (pre-change workflow). Status: **implemented locally, uncommitted, awaiting
owner review.** Implements **Rank 1 only** from
[E03-M2A](e03-m2a-ci-performance-investigation.md). Reference wall-clock: CI run **`46285454723`**
(**57.3 min**).

## Change summary

The single job **Static checks and test integrity** in `.github/workflows/ci.yml` is replaced
by **four parallel jobs** on `ubuntu-latest`, Python **3.11**, each with its own checkout,
`cache: pip`, and `pip install -c constraints.txt -e ".[dev,forecasting]"`.

| Job key | Display name | Steps (unchanged commands) |
| --- | --- | --- |
| `quality-static-coverage` | Static checks and coverage | Ruff lint, Ruff format, Mypy, `pytest --cov --cov-report=term-missing` |
| `quality-reverse` | Tests in reverse order | `make test-reverse` |
| `quality-isolation` | Runtime test isolation | `make verify-test-isolation` |
| `quality-independence` | Individual test independence | `make verify-test-independence` |

**Unchanged:** `on`, `permissions`, `GRID_REQUIRE_FORECASTING: "1"` on all four jobs, Actions
versions, `ci-profile`, `default-profile`, `forecasting-install` matrix, and `iac.yml`.

**Not done (per scope):** pytest-xdist, worker count changes, new dependencies, pip artefact
sharing, Actions version bumps.

## Sequencing and shared state

| Former order | Cross-job dependency? | Rationale |
| --- | ---: | --- |
| Static → coverage → reverse → isolation → independence | **No** | Each step only needed the installed tree on **one** runner; none consumed another step’s stdout or workspace artefacts. |
| Reverse after coverage | **No** | Independent full-suite invocations; reverse does not read coverage data. |
| Isolation after reverse | **No** | `verify_test_isolation.py` runs pytest in a **disposable copy** with sentinels; it does not depend on the checkout workspace having run tests first. |
| Independence after isolation | **No** | `verify_test_independence.py` builds its **own copy**, seeds CI stages, then runs each test in a subprocess. |

The old ordering guarded against **single-runner** contamination (e.g. a test mutating the job
workspace before the next step). Parallel jobs each start from a **clean checkout**, which is
**stricter** than running isolation after an in-job full suite on the same tree.

`ci-profile` still runs its own before/after pipeline and full `pytest` snapshot; it never
depended on the `quality` job completing first.

## Branch protection and required checks

**Checked, not modified:** GitHub API on `main` returned **no** required status checks and **no**
rulesets (`gh api .../branches/main/protection`, `.../rulesets`).

| If the repo uses… | Owner action after merge |
| --- | --- |
| **Workflow-level** “CI must pass” | None; workflow still fails if any job fails. |
| **Named job** check **Static checks and test integrity** | Replace with four checks (see table above) or require all jobs in the CI workflow. |
| **Rulesets** not visible to token | Manually confirm in GitHub Settings → Branches / Rules. |

Remote branch protection was **not** changed.

## Expected performance

From **measured** step times on run `46285454723` ([M2A](e03-m2a-ci-performance-investigation.md)):

| Metric | Before (1 job) | After (4 jobs, parallel) |
| --- | ---: | ---: |
| Critical-path pytest + static | ~57.3 min | **~25–27 min** (max of coverage ~24.5, independence ~13.8, reverse/isolation ~9.2, static ~0.3) |
| Est. wall-clock vs reference | 57.3 min | **~53–56% reduction** if concurrency matches reference run (utilisation ~1.87×) |
| Sum of job durations (billing) | ~57 min (quality only) | **~57–59 min** (four installs add ~0.6 min each in parallel billing) |
| Whole-workflow sum of jobs | ~107 min | **~125–135 min** estimated (quality portion + unchanged parallel jobs) |

**Acceptance:** first green push after merge: workflow `updatedAt − createdAt` **≤ 29.0 min**
(50% of 57.3 min), and all jobs green on attempt 1.

**Risk:** runs like `46265376042` (serialised jobs, ~109 min wall) may recur if account
concurrency is exhausted (**10 jobs** now vs **7** before).

## Validation plan (owner, on GitHub)

1. Commit and push `.github/workflows/ci.yml` and this record.
2. Confirm workflow **CI** succeeds on attempt 1; note run ID.
3. Record wall-clock and per-job durations (`gh run view <id> --json jobs`).
4. Confirm **`quality-static-coverage`** step **Tests with coverage** still enforces **80%**
   branch coverage (`pyproject.toml` `fail_under`).
5. Confirm **`forecasting-install`** matrix still passes on Ubuntu and macOS, 3.11 and 3.12.
6. Confirm **IaC** workflow still passes in parallel.
7. Update branch protection job names if applicable.

## Bounded local validation (agent, pre-push)

| Check | Result |
| --- | --- |
| `ci.yml` parses as YAML | Pass |
| Four quality jobs; same `python-version`, install lines, `GRID_REQUIRE_FORECASTING` | Pass (workflow review) |
| Commands match pre-M2B `quality` steps | Pass |
| Full suite / coverage | **Not run** (conservation) |

## Rollback

1. Revert `.github/workflows/ci.yml` to a single `quality` job named **Static checks and test integrity** with the five pytest/integrity steps after static checks (commit `b97f3c3` workflow).
2. Restore branch protection to require **Static checks and test integrity** if it was migrated.
3. Push; confirm run timing returns to ~57 min parallel baseline.

## Evidence boundaries

- No holdout, refit, deployment, or E03 receipt/ledger changes.
- No commit or push by the agent; owner performs git operations.

## Safe checkpoint

- **Code baseline for comparison:** `b97f3c3` workflow + run **`46285454723`**.
- **Post-acceptance:** add measured run ID and job table to this section under **Validation
  results** (owner).