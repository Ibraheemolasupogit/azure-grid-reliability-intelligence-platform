# E04A: Probabilistic Energy Forecasting Experimental Design

**Status: finalised locally; ready for owner commit.** No commit or push in this session.
Baseline: **`5f6d93e`** (E03-M3 closed). **E04B and E04C not started.**

**Scope:** experimental design and governance only.

## Evidence classes

| Class | Where | E04 exit? |
| --- | --- | --- |
| **Retrospective evidence** | E03 seed `20260201`, partitions D/C/R on 2023–2024 | **No** |
| **Controlled evaluation** | E04 seed `20260402`, E04C corpus after dual authorisation | **Yes** (G1–G8 on E04C-B) |

E03 **2025** remains closed. Nov–Dec 2024 is retrospective only, not controlled evaluation.

## Owner decisions (recorded)

| ID | Decision |
| --- | --- |
| D-E04-01 – D-E04-05 | Resolved (see [design §14](../../forecasting/enterprise-probabilistic-experimental-design.md#14-owner-decisions-recorded-at-e04a-finalisation)) |
| **D-E04-06** | **E04B** may start **only after** this E04A documentation is **committed** and **hosted CI passes** (attempt 1 green on `main`) |
| **D-E04-07** | Accept seed **`20260402`**; freeze exact evaluation calendar, warm-up, generator and manifest in **E04C-A** |
| **D-E04-08** | **Separate explicit owner authorisation** for **corpus generation** and for **scored evaluation**; never automatic |

## Methodological limitations (added at finalisation)

1. **Conformal (§2.4):** within-block exchangeability does not guarantee coverage under
   temporal dependence; coverage claims are empirical and qualified; mandatory
   **between-block dependence diagnostics** (`CONFORMAL_BLOCK_DEPENDENCE`).
2. **Copula scenarios (§2.5, §8.4):** independent regional and per-lead-day copulas do not
   preserve system-wide dependence or week-long trajectories; **stochastic optimisation**
   blocked until `dependence_validation_passed` on controlled evaluation scenarios.

## Delivered documents

| Document |
| --- |
| [enterprise-probabilistic-experimental-design.md](../../forecasting/enterprise-probabilistic-experimental-design.md) |
| [enterprise-expansion-roadmap.md](../enterprise-expansion-roadmap.md) |
| [implementation-risk-register.md](../../audits/implementation-risk-register.md) §15 |
| [forecasting/README.md](../../forecasting/README.md), [CHANGELOG.md](../../../CHANGELOG.md), [enterprise-experimental-design.md](../../forecasting/enterprise-experimental-design.md) (cross-links) |

E03-M3 hosted verification: [e03-m3-github-actions-modernisation.md](e03-m3-github-actions-modernisation.md#verification-hosted).

## Retrospective partitions (E03 seed)

| ID | Origins 2024 | Role |
| --- | --- | --- |
| D | Jan–May | Uncertainty method comparison → freeze for E04C |
| C | Jun–Oct | Calibration, conformal blocks, copula estimation (purged) |
| R | Monthly folds / late 2024 optional | Engineering only |

## Controlled evaluation (E04C — spec only)

- Seed **`20260402`** accepted; calendar and warm-up **pinned in E04C-A** (default proposal in design §4.4).
- **Generation auth** then **evaluation auth** (D-E04-08).

## E04B entry (after this commit)

Implement RBI / block conformal / ridge QR; rolling ridge; retrospective receipts only.
**No** E04C bytes.

## Validation (this session)

| Check | Result |
| --- | --- |
| Internal consistency review | Eight documentation files aligned on retrospective vs controlled evaluation |
| `git diff --check` | See below (owner commit gate) |

**Excluded:** implementation, corpus generation, 2025 access, dependencies.