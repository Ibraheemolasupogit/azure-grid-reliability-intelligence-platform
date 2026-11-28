# Measure Catalogue

These DAX definitions reference the local CSV semantic model. They are not deployed and
have not been executed against a DAX engine.

| Measure | Format | Description |
| --- | --- | --- |
| System SAIFI | 0.000 | One grain, run and period. Blank if any KPI input is withheld. |
| System SAIDI | 0.0 | One grain, run and period. Blank if any KPI input is withheld. |
| System CAIDI | 0.0 | One grain, run and period. Blank if any KPI input is withheld. |
| System ASAI | 0.0000 | Always blank: no aggregate measure is implemented yet. |
| Forecast MAE | #,##0.00 | Blank unless run, model, split, horizon and target are single-valued. |
| Unverified Response Rate | 0.0% | Assistant responses quoting unverified evidence. |
