# Known Limitations

State after E01. **The default profile is blocked:** outage prediction and reliability exit 7,
and the assistant and reporting are refused. The CI profile completes with affected results
withheld. Defect IDs refer to the
[E00 audit](audits/energy-platform-e00-baseline.md). **A pipeline that completes is not
evidence that its results are valid.** All data is synthetic.

| Area | Do not rely on | Defects | Planned fix |
| --- | --- | --- | --- |
| Forecast skill | Any accuracy claim; data covers at most 48 hours. Only one-step-ahead is available | D-13, D-26 | E02, E03 |
| Multi-step forecasting | Blocked. Week-ahead forecasting does not exist | D-03, D-10, D-11 | E03 |
| Prediction intervals | Uncalibrated (`UNCALIBRATED_NOT_VALID`) | D-12 | E04 |
| Reliability | Withheld where inputs are impossible. Published values still use observed meters as customers; entity ASAI disagrees with SAIDI; outages outside the assessment window are excluded (now counted) | D-04, D-09 | E02 |
| Synthetic physics | Load and meter energy are not consistent; there is no network model | D-18 | E02, E05 |
| Daylight saving | Generator mishandles clock changes; keep synthetic ranges clear of them | D-19 | E02 |
| Outage risk | Not validated or evaluable. PR-AUC is wrong; voltage-deviation bounds are wrong; maintenance features are not as-of | D-14, D-15, D-16 (part) | E16 |
| Asset health | Unvalidated heuristic with little scenario diversity | D-23 | E16 |
| Monitoring | No drift baselines; forecast and outage checks read only the first entity | D-20 (part), D-21 | E09 |
| Assistant | Not operationally validated; unverified quotes only | D-01, D-02 (contained, not solved) | E08, E12 |
| Reporting | DAX has never been executed; only the Python reference is tested. System ASAI is blank | D-17 (part) | E13 |
| Azure | Bicep not compiled locally (`make validate-iac` exits 3) and not deployable as designed | D-22 | E14 |
