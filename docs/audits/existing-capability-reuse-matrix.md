# Existing Capability Reuse Matrix

Baseline: `84b9c7d`. Defect IDs refer to the [E00 baseline](energy-platform-e00-baseline.md).

Decisions:

- **Reuse**: keep and extend; only incidental change expected.
- **Fix**: keep the design; correct listed defects before relying on it.
- **Refactor**: keep concepts and tests of intent; restructure the implementation.
- **Replace**: build a new implementation; keep the old one until the replacement passes its
  exit criteria, then retire it in a separate, reviewed change.
- **Defer**: outside the flagship path; leave as is, labelled with known limitations.

No decision removes Git history or M1–M12 documents.

## 1. Foundation and data

| Capability (location) | Decision | Reuse value | Required before reliance | Milestone |
| --- | --- | --- | --- | --- |
| Package layout, ruff, strict mypy, Makefile (`pyproject.toml`, `Makefile`) | Reuse | High | Lock file; type-check tests later | E01 |
| Paths, settings, exceptions, logging (`common/`) | Reuse | High | Make this the single home for shared IO and time helpers | E01 |
| Validated YAML configuration (per-package `config.py`) | Refactor | Medium-high; safe-path checks are good | Remove or implement inert keys (D-24); consolidate loaders | E01 |
| Data contracts (`configs/data_contracts/`) | Fix | High | Add units, interval convention, available-at time, version policy | E02 |
| Contract and field validation (`validation/`) | Reuse | High | Add physical and cross-field invariants | E01, E02 |
| Relationship and quarantine flow (`ingestion/pipeline.py`, `relationship_rules.py`) | Fix | High | Referential closure and status gate (D-07, D-08) | E01 |
| Manifests, checksums, atomic writes (`ingestion/`, `data_generation/writers.py`) | Reuse | High | Separate run metadata from data content (D-25) | E01 |
| ID hierarchy and seeded generation (`data_generation/network.py`, `identifiers.py`) | Reuse concept | Medium | Map hierarchy onto a real network model | E02, E05 |
| Load, weather, outage, asset generators | Replace | Low for analytics; keep the small `ci` fixture role | D-04, D-05, D-18, D-19; E01 applies minimal correctness fixes only | E01, E02 |
| JSONL event reader and micro-batches (`ingestion/readers.py`) | Defer | Medium later | No streaming need in the flagship | — |

## 2. Analytics

| Capability | Decision | Reuse value | Required before reliance | Milestone |
| --- | --- | --- | --- | --- |
| Chronological split and rolling-origin concept (`forecasting/splitting.py`) | Replace | Concept and tests of intent | Issue-time-aware purge and multi-origin backtest (D-10, D-26) | E03 |
| Feature builder (`forecasting/features.py`, `aggregation.py`) | Replace | Low | Time-indexed lags, delivery-time features, availability times (D-03, D-11) | E03 |
| Persistence baseline and point metrics | Reuse | Medium | Add weekly seasonal naive; pooled metric definitions and explicit units | E03 |
| Ridge and moving-average implementations | Replace | Test oracle only | Maintained numerical library | E03 |
| Residual interval code | Replace | None beyond coverage metric | D-12 | E04 |
| Forecast manifests, metadata, model card | Refactor | Medium-high | Persist reloadable model artefacts | E03, E09 |
| Outage panel, label window, purge (`outage_prediction/panel.py`, `labels.py`, `splitting.py`) | Reuse | Medium-high | Add event-count sufficiency gate | Later |
| Outage features, logistic model, selection | Fix then Defer | Medium | E01 fixes D-16 units and ordering; as-of semantics and data needed before any claim | E01, later |
| Classification metrics | Fix | Medium | PR-AUC and pooling (D-15) | E01 |
| Asset-health components and reason codes (`asset_health/`) | Defer | Medium for explainability | D-23; label as unvalidated heuristic | Later |
| SAIFI, SAIDI, CAIDI formulae and overlap merge (`reliability/kpis.py`) | Fix | Medium-high | Customer population source, invariants, ASAI definition, window accounting (D-04, D-09) | E02 |
| Reliability composite score, benchmarks, trends | Defer | Low-medium | Revalidate after inputs are plausible | Later |

## 3. Operations, assistant and reporting

| Capability | Decision | Reuse value | Required before reliance | Milestone |
| --- | --- | --- | --- | --- |
| Monitoring record, status and alert model (`monitoring/models.py`) | Reuse | High | — | E09 |
| Monitoring checks (`monitoring/checks.py`) | Refactor | Medium | Units, thresholds, all entities, baselines (D-20, D-21) | E01, E09 |
| Run discovery by directory glob (monitoring, reporting, assistant) | Replace | Low | Explicit run registry or lineage manifest | E02 (design), E09 |
| Source registry and allow-list (`genai/source_registry.py`, `discovery.py`) | Reuse | Medium-high | Run scoping | E08 |
| Citation records and content hashes (`genai/citations.py`) | Refactor | Medium | Bind each claim to verified evidence | E08 |
| Phrase-based safety classifier | Replace | None as a control; fixtures become regression cases | D-01; E01 containment | E01, E08 |
| Lexical retrieval and grounding score | Replace | Low | D-02; flagship should read typed results, not retrieve them as text | E08 |
| Provider protocol (`genai/providers.py`) | Defer | Medium | Revisit with agent design | Agentic milestone |
| Prompt-audit and evaluation record shapes | Reuse | Medium | Adversarial and held-out evaluation sets | E08 |
| Surrogate keys and integrity validator (`reporting/tables.py`) | Fix | Medium-high | Fact grain, dimension construction, bridge checks (D-17) | E01 |
| KPI catalogue and DAX text | Refactor | Medium | Hierarchy-level and model/split filters; execute against a real engine | E13 |
| Dashboard specifications and wireframes (`dashboard/`) | Defer | Low-medium | Redesign around flagship decisions | E13 |

## 4. Infrastructure, delivery and documentation

| Capability | Decision | Reuse value | Required before reliance | Milestone |
| --- | --- | --- | --- | --- |
| Python CI workflow | Refactor | High | Semantic assertions, default-profile job, both test orders (D-27) | E01 |
| IaC workflow and blueprint tests | Fix | Medium | Compile parameter files; fail when tooling is missing in CI | E14 |
| Bicep modules and parameters | Fix | Medium; useful module boundaries and secure defaults | D-22; reduce to flagship footprint | E14 |
| Deploy and what-if scripts | Reuse | Medium | Environment guard and approvals | E14 |
| ADRs, Azure and security documentation, threat model | Reuse | Medium | Reconcile with implemented controls (D-29) | E14 |
| Domain and portfolio documentation | Fix | Medium | Correct overstated claims | E01 onwards |
| Repository polish verifier | Reuse | Medium | It checks presence and wording, not correctness; do not cite it as quality evidence | — |
| M1–M12 milestone records | Reuse unchanged | Historical | None | — |

## 5. Credit summary

The expansion does **not** need to rebuild: project scaffolding, quality tooling, shared
configuration patterns, data contracts and validation framework, manifest and checksum
lineage, quarantine design, baseline and metric record shapes, outage label definition,
reliability formulae, monitoring record model, source allow-listing, surrogate-key
validation, Bicep module boundaries or CI skeleton.

It **does** need new work for: credible data, week-ahead forecasting, probabilistic
modelling, network simulation, optimisation, economics, recommendation governance, model
persistence and serving.
