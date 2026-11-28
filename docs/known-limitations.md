# Known Limitations

State after E02, with forecasting rows updated at E03B. **The default profile is still blocked:** outage prediction exits 7, and the
assistant and reporting are refused. Reliability now completes. Defect IDs refer to the
[E00 audit](audits/energy-platform-e00-baseline.md). **A pipeline that completes is not
evidence that its results are valid.** All data is synthetic; no public data has been used.

| Area | Do not rely on | Defects | Planned fix |
| --- | --- | --- | --- |
| Forecast skill | Any accuracy claim. The legacy pipeline still uses hourly data (at most 48 hours). E03B scores use synthetic data with built-in skill, on the same folds used for selection; 2025 is not evaluated (E03C-A prepared the protocol only) | D-13, D-26 | E03 |
| Multi-step forecasting | Blocked in the legacy pipeline. The separate energy layer forecasts day- and week-ahead as an offline experiment only: no serving, and no pipeline stage uses it | D-03, D-10, D-11 | E03 |
| Solar gradient boosting (energy layer) | Some fits predict zero everywhere when over half the training labels are zero. Pooled and week-ahead solar boosting scores reflect this. E03B selected boosting for solar day-ahead, and it is [fragile](milestones/enterprise/e03b-energy-forecasting.md#read-first-solar-boosting-failed-to-train-in-some-folds); the owner [replaced it with regional ridge](milestones/enterprise/e03c-holdout-protocol.md#frozen-configurations) for the 2025 evaluation, after development and before any 2025 evaluation. The failure itself is not fixed | — | Not planned |
| Frozen 2025 evaluation (energy layer) | Not run. The [failed-fit checks](milestones/enterprise/e03c-holdout-protocol.md#failed-fit-safeguards) have been exercised on invented data only, with thresholds set by judgement; they cannot catch every bad forecast. The [authorisation gate](milestones/enterprise/e03c-holdout-protocol.md#controlled-access) and [attempt ledger](milestones/enterprise/e03c-holdout-protocol.md#persistent-attempt-ledger) prevent accidents: they authenticate no one, and the ledger is local files its user can delete. The 5% renewable-zero limit is provisional | — | E03C |
| Prediction intervals | Uncalibrated (`UNCALIBRATED_NOT_VALID`) | D-12 | E04 |
| Reliability | Arithmetic and input bounds are tested, but populations and outages are synthetic, the composite score is unvalidated and there are no customer identifiers. Period CAIDI is not mean interruption duration when downtime crosses a boundary; `monthly` periods are 31-day steps. No regulatory compliance is claimed ([convention](reliability/kpi-definitions.md)) | — | E16, E13 |
| Legacy synthetic physics | Meter energy, feeder load and weather are not consistent with each other | D-18 (part) | E05 |
| Energy datasets | Internally consistent only. Not calibrated to real data; demand is generated from weather, and forecast skill is built in. No losses or power flow | D-18 (part) | E03, E05 |
| Public data | None retrieved. Sources and licences are [assessed](data/public-source-assessment.md) but not approved; file formats are unverified | — | Owner decision |
| Outage risk | Not validated or evaluable. PR-AUC is wrong; voltage-deviation bounds are wrong; maintenance features are not as-of | D-14, D-15, D-16 (part) | E16 |
| Asset health | Unvalidated heuristic with little scenario diversity | D-23 | E16 |
| Monitoring | No drift baselines; forecast and outage checks read only the first entity | D-20 (part), D-21 | E09 |
| Assistant | Not operationally validated; unverified quotes only | D-01, D-02 (contained, not solved) | E08, E12 |
| Reporting | DAX has never been executed; only the Python reference is tested. System ASAI is blank because no aggregate measure is implemented. Partial reporting is not implemented | D-17 (part) | E13 |
| Azure | Bicep not compiled locally (`make validate-iac` exits 3) and not deployable as designed | D-22 | E14 |
