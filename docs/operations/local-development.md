# Local Development

## Prerequisites

- Python 3.11 or later.
- A local virtual environment.
- No Azure credentials are required for Milestone 1.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
make install
```

`make install` installs the `dev` and `forecasting` extras, pinned by `constraints.txt`.
To run the platform without the optional modelling libraries, install `-e ".[dev]"`;
forecasting model tests are then skipped. `make verify-forecasting-install` checks the
pinned versions. Use a virtual environment, not a global Python.

## Quality Checks

```bash
make quality
```

This is the quality gate. It first checks that **both** extras are installed at their
pinned versions, then runs Ruff, Ruff format check, mypy, and the full tests with coverage
(at least 80% of the whole package; forecasting tests may not skip).

With the `dev` extra only, `make quality-core` runs lint, format and the tests that do not
need the modelling libraries. It is **not** the quality gate: it checks neither types nor
coverage, because both depend on those libraries. `make test-cov` needs both extras.

## Verification And Your Local Data

| Command | Writes to your working tree? |
| --- | --- |
| `make verify-integrity-ci`, `make verify-default-profile`, `make verify-integrity-local` | No: each builds and checks a profile in a disposable copy |
| `make verify-test-isolation`, `make verify-test-independence` | No: disposable copies |
| `make inspect-integrity-ci`, `make inspect-integrity-local` | No: read the run already in this tree |
| `make quality`, `make test`, `make verify-azure-blueprint` | No runtime data; tests are guarded. Tool caches and coverage files are written |
| `python3 scripts/verify_repository_polish.py`, `make validate-iac` | No |
| The holdout `evaluate` stage, including a rehearsal on invented data, and `holdout attempts` | The given run directory, and the persistent [attempt ledger](../milestones/enterprise/e03c-holdout-protocol.md#persistent-attempt-ledger) under `~/.grid-reliability/`. **Do not delete it** |
| `make run-ci-profile`, `run-local-profile`, stage, demo and `energy-data-*` targets | **Yes:** they replace files under the git-ignored `data/`, `outputs/` and `reports/`, with no backup |
| `make clean-*` | **Yes:** they delete |

Before running a writing target, make sure nothing under those folders needs keeping.

This protection covers the commands above. Running a pipeline module directly still writes
to the project it is run from. A disposable copy includes checked-in and other
non-runtime files (but not `.env`) in the system temporary folder, and is removed on exit.

## Configuration

See [run lineage and configuration](run-lineage-and-configuration.md).

Base settings live in `configs/base.yaml`. Local non-secret overrides may be set through environment variables shown in `.env.example`.

Do not commit `.env`, Azure credentials, generated data, trained models, report outputs, or local caches.

