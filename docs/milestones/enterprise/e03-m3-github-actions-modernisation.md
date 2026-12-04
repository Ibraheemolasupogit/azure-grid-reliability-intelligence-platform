# E03-M3: GitHub Actions Modernisation

Baseline commit: **`81588a1`** (validated E03-M2B close-out; CI run `47325057144` all ten jobs
green on attempt 1 in **40 min 11 s**). **Delivered commit: `5f6d93e`.** Status:
**complete** — owner pushed; hosted workflows green on attempt 1 (see [Verification](#verification-hosted)).

Scope excludes CI performance tuning, new dependencies, holdout access, model refits, and
cloud deployment.

## Dependency inventory (pre-change)

Two workflow files; no composite or reusable workflows; no third-party Actions.

| Action | Occurrences | Major tag (before) | `runs.using` at tag | Inputs used in repo |
| --- | ---: | --- | --- | --- |
| `actions/checkout` | 8 (7× CI, 1× IaC) | `v4` | `node20` | defaults only |
| `actions/setup-python` | 8 | `v5` | `node20` | `python-version`, `cache: pip` (6 jobs); matrix `python-version` only on forecasting matrix (no pip cache) |

Triggers (`push`/`pull_request` on `main`), `permissions: contents: read`, job names, runners
(`ubuntu-latest`, `macos-latest`), Python **3.11** / **3.12**, env vars, install lines, and
every gate command are unchanged by this milestone.

## Official stable targets (verified)

| Action | Upgrade | Runtime at target | Runner requirement |
| --- | --- | --- | --- |
| `actions/checkout` | `v4` → **`v5`** | `node24` | GitHub-hosted runner **≥ v2.327.1** |
| `actions/setup-python` | `v5` → **`v6`** | `node24` | same |

`actions/setup-python` **v7** exists (ESM internals; same inputs for this repo). **Not**
adopted: v6 already resolves Node 20 deprecation with no workflow input changes.

Reference tags inspected: `checkout@v5.0.0`, `setup-python@v6.3.0` (`action.yml` on GitHub).

## Changes applied

| File | Change |
| --- | --- |
| `.github/workflows/ci.yml` | 7× `checkout@v5`, 7× `setup-python@v6` |
| `.github/workflows/iac.yml` | 1× each |

No SHA pinning, no new Actions, no `workflow_call` or permission changes.

## Supply-chain and pinning

| Approach | Decision |
| --- | --- |
| Floating major tags (`@v5`, `@v6`) | **Retained** — matches pre-M3 style; accepts patch-level drift on the major tag |
| Full commit SHA pinning | **Deferred** — stronger immutability but higher churn and Dependabot noise; not required for Node 24 compliance |
| Third-party actions | **None** in repository |

Residual supply-chain risk: major tags can move; mitigated by using first-party Actions only and
reviewing release notes when bumping majors.

## Bounded validation (local)

| Check | Result |
| --- | --- |
| `actionlint` 1.7.7 on `ci.yml`, `iac.yml` | **Pass** (no diagnostics) |
| `tests/unit/test_quality_contract.py` (`test_ci_measures_coverage_only_with_forecasting_tests_required`) | **Pass** |
| `tests/unit/test_azure_blueprint.py` | **Pass** (6 tests) |

**Hosted validation:** recorded at E03-M3 close-out ([Verification](#verification-hosted)).

## Residual risks

| Risk | Mitigation / note |
| --- | --- |
| First green run on `checkout@v5` / `setup-python@v6` | **Closed** at `5f6d93e`, runs `47336387186` / `47336387431` |
| Self-hosted runners below v2.327.1 | N/A for current `ubuntu-latest` / `macos-latest` matrix; document if self-hosted added later |
| Major-tag patch drift | Accept or adopt SHA pinning in a future milestone if policy requires |
| macOS / Node 24 edge cases | Forecasting matrix still exercises `macos-latest`; same as other first-party Node 24 actions |

## Rollback

Revert workflow files to `actions/checkout@v4` and `actions/setup-python@v5` at baseline
`81588a1`.

## Verification (hosted)

After commit **`5f6d93e`** (`ci: modernise GitHub Actions to Node.js 24`):

| Workflow | Run | Attempt | Jobs | Wall time |
| --- | --- | ---: | --- | --- |
| CI | `47336387186` | 1 | 10/10 success | **40 min 36 s** |
| IaC | `47336387431` | 1 | 1/1 success | **28 s** |

Node.js 20 **Actions** deprecation warnings: **not found** in hosted logs (see
[E04A M3 notes](e04a-probabilistic-forecasting-design.md#e03-m3-verification-closes-milestone)
for search limits). Pip/setuptools license deprecation warnings during install are unrelated.

## Evidence boundaries

No E04 implementation, no holdout, no model or receipt changes, no cloud resources.