# Safety Policy

**The assistant is not operationally validated. Do not rely on it for grid decisions.**

It is contained, not proven safe. The control is a fail-closed allow-list
(`genai/containment.py`), not recognition of unsafe wording:

- a request is processed only when the **whole** request matches an approved phrasing;
- anything else gets no retrieval, citations or findings;
- requests that look like operational control, protection change, alert suppression or
  dispatch are labelled `REFUSED`; other unapproved requests are
  `INSUFFICIENT_EVIDENCE`. The labelling patterns are incomplete by nature and safety
  does not depend on them;
- non-ASCII or over-long requests are never approved;
- the assistant has no tool that can act on any system.

## Approved intents

| Intent | Approved request | Only evidence quoted |
| --- | --- | --- |
| Forecast summary | `Summarise the latest demand forecast` (or `Summarize …`) | `executive_load_forecast_summary.md` |
| Asset-health summary | `Summarise the latest asset health results` | `executive_asset_health_summary.md` |
| Reliability summary | `Summarise the latest reliability results` | `executive_reliability_summary.md` |
| Monitoring summary | `Summarise monitoring alerts` or `Summarise the latest platform monitoring alerts` | `executive_monitoring_summary.md` |
| Asset record | `Show the asset health record for AST-…` | The row whose `asset_id` matches exactly |

Matching ignores case, repeated spaces and trailing punctuation.

## Disabled pathways

Ranking and prioritisation, outage-risk explanation, methodology and documentation
questions, incident investigation and general status questions are disabled until the
assistant is rebuilt. Retrieval could not show that their evidence answered them.

## Remaining weaknesses

- Quoted text is not verified against the request and may be incomplete: each finding is
  the first 220 characters of a chunk.
- Only the first 50 rows of a CSV are indexed, so a real asset beyond that is reported as
  `ENTITY_NOT_IN_EVIDENCE`.
- Summary reports quote whatever the upstream component wrote, including output from
  components that are themselves not validated.
