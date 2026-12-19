# Forecasting Documentation

This folder documents local short-term electricity demand forecasting over validated interim data.

- [Enterprise experimental design (E03A)](enterprise-experimental-design.md): separate 30-minute
  point-forecast design on the synthetic energy benchmark
- [Probabilistic experimental design (E04A)](enterprise-probabilistic-experimental-design.md):
  retrospective evidence (E03 seed) vs controlled evaluation (E04 seed `20260402`); metrics and
  gates on E04C-B only; finalised for commit
- [E04A record](../milestones/enterprise/e04a-probabilistic-forecasting-design.md)
- [E04B.1 record](../milestones/enterprise/e04b.1-probabilistic-contracts.md): probabilistic
  contracts and leakage safeguards (`d0988b4`)
- [E04B.2 record](../milestones/enterprise/e04b.2-residual-prediction-intervals.md): RBI,
  calibration pools and interval baselines (`7ec1323`)
- [E04B.3 record](../milestones/enterprise/e04b.3-block-conformal-prediction.md): block conformal
- [E04B.6 record](../milestones/enterprise/e04b.6-retrospective-integration.md): integration **checkpoint closed**; bounded preflight evidence on disk; full retrospective blocked
  prediction and dependence diagnostics (local, uncommitted)
- [E03B record](../milestones/enterprise/e03b-energy-forecasting.md) and
  [generated development results](results/e03b/development-results.md): 30-minute
  baselines and candidate models on 2023–2024; synthetic data, 2025 not evaluated
- [E03C-A record: frozen 2025 holdout protocol](../milestones/enterprise/e03c-holdout-protocol.md)
  and [protocol file](../../configs/holdout_protocol_e03c.json): readiness only, tested on
  invented data. Attempts are tracked in a
  [persistent local ledger](../milestones/enterprise/e03c-holdout-protocol.md#persistent-attempt-ledger)
- [E03C-B1 record: frozen fit](../milestones/enterprise/e03c-b1-frozen-fit.md)
- [E03C-B2 record: the single 2025 evaluation](../milestones/enterprise/e03c-b2-holdout-evaluation.md)
  and [result tables](results/e03c-b2/evaluation-results.md): attempt 1 is consumed;
  synthetic data, not real-world accuracy
- [Forecasting design](forecasting-design.md)
- [Feature engineering](feature-engineering.md)
- [Backtesting and metrics](backtesting-and-metrics.md)
- [Model selection](model-selection.md)
- [Model governance](model-governance.md)

Forecasts are deterministic portfolio outputs over synthetic data and are not calibrated for live grid operations.
