# Public Data Source Assessment (E02)

Assessed **2026-11-28** from publisher documentation pages, read through an automated page
fetch tool that reports page content. **No dataset file was downloaded, no data API was
called, no account was created and no terms were accepted.** Row-level facts (actual
columns, formats, gaps, history, quality) are therefore **unverified** until a file is
retrieved under approval. This is not legal advice.

Evidence labels: **Page** = stated on the publisher page read; **Search** = seen only in a
search summary; **Inference** = our reading; **Unverified** = not established.

Machine-readable status is in [`configs/data_sources.yaml`](../../configs/data_sources.yaml).
No external source is authorised for retrieval; see the [owner decisions](#3-owner-decisions-e02-acceptance-2026-11-28).

## 1. NESO demand and embedded generation

### Licence

[National Energy SO Open Data Licence v1.0](https://www.neso.energy/data-portal/neso-open-licence) (**Page**):

- Based on Open Government Licence v3.0 with NESO amendments; worldwide, royalty-free;
  commercial and non-commercial use, adaptation and redistribution allowed.
- Attribution statement: "Supported by National Energy SO Open Data".
- Applies only to datasets explicitly associated with it; excludes third-party rights,
  personal data, logos and other intellectual property; no endorsement; no warranty or
  guaranteed supply.
- **Use indicates acceptance**; NESO may revise it without notice, and continued use
  accepts the change. Rights end automatically on non-compliance.
- Dataset pages link the licence as `/data-portal/ngeso-open-licence`, a different URL from
  the page read. **Unverified** that both serve identical text; check before first use.

### [Historic Demand Data](https://www.neso.energy/data-portal/historic-demand-data)

| Item | Finding | Evidence |
| --- | --- | --- |
| Resolution | Half-hourly settlement periods; period 1 is 00:00–00:30 | Page (2026 resource) |
| Clock change | `SETTLEMENT_DATE` "follows clock change". Handling of 46 and 50 period days is **not stated** | Page; Unverified |
| Time columns | `SETTLEMENT_DATE`, `SETTLEMENT_PERIOD`; no UTC timestamp or publication time documented | Page |
| Demand (MW) | `ND` (described as the GB generation requirement), `TSD` (includes a station-load estimate of 500 MW in BST, 600 MW in GMT), `ENGLAND_WALES_DEMAND` | Page |
| Embedded generation (MW) | `EMBEDDED_WIND_GENERATION` and `EMBEDDED_SOLAR_GENERATION` are **estimates**, with matching capacity columns | Page |
| Flags | `FORECAST_ACTUAL_INDICATOR` (`A` or `F`) | Page |
| Other | Interconnector flows, pumping and non-BM STOR, with stated signs | Page |
| Geography | GB for `ND`; not stated for every column | Page |
| Depth | The listing showed files including 2001–2008, 2025 and 2026 (27 files); resource pages for 2010, 2014, 2018 and 2021 appeared in search. A complete year range was **not** confirmed | Page; Search |
| Latency | "Populated 21 days in arrears". A separate Demand Data Update dataset is reported as daily | Page; Search |
| Revisions | Retrospective corrections to solar capacity and outturn, possibly months later, and possible retrospective demand edits | Page |

**Leakage consequence:** a historical file holds today's revised values, not the values
known at a past decision time. No vintage of actuals was found. Real-data backtests must
declare an assumed publication delay and state that revisions are not reproduced.

**Meaning:** `ND` is national. It is not transmission-connected demand plus embedded
generation, and **no allocation of it is a feeder observation**. `ND` is already net of
embedded generation's effect on the transmission system, which differs from this
repository's gross feeder demand. E03 must choose and document a target definition.

### Forecast archives with issue times

| Dataset | Columns relevant to leakage | Coverage | Resolution | Evidence |
| --- | --- | --- | --- | --- |
| [Day Ahead Demand Forecast, historic](https://www.neso.energy/data-portal/1-day-ahead-demand-forecast/historic_day_ahead_demand_forecasts) | `FORECAST_TIMESTAMP` ("made"; the page says some recovered forecasts carry later timestamps), `TARGETDATE`, `DAYSAHEAD` | "From 2018" | Cardinal points (peaks, troughs, fixed points), with cardinal-point times in UK local time | Page |
| [2–14 Day Ahead Demand Forecast, historic](https://www.neso.energy/data-portal/2-14-days-ahead-national-demand-forecast/historic_2-14_day_ahead_demand_forecasts) | `FORECAST_TIMESTAMP` ("uploaded") | "From 2020" | Cardinal points, with times described as **UTC** | Page |
| [Embedded Wind and Solar Forecasts](https://www.neso.energy/data-portal/embedded-wind-and-solar-forecasts) | `Forecast_Datetime` ("produced"), forecast and capacity columns in MW | Yearly archives titled 2019–2026 | Half-hourly, within day to 14 days, updated hourly | Page |

So the NESO **demand** forecast archives give an official week-ahead benchmark at cardinal
points only, not for all 48 periods. The two datasets describe cardinal-point times
differently, which must be resolved against the files. Page examples for the 2026 embedded
archive carry 2020 and 2022 dates, and one unit label on it looks wrong; the page metadata
should not be trusted without checking data.

## 2. Weather

**Observation, reanalysis and forecast are different things.** Weather that occurred is not
information a forecaster had at the decision time.

| Source | What it is | Licence and access | Coverage and resolution | Assessment |
| --- | --- | --- | --- | --- |
| [MIDAS Open hourly weather, v202607](https://catalogue.ceda.ac.uk/uuid/d04207b551674c07801b7d4e6d883e50/) | **Station observations** | OGL v3; **registered CEDA account required** | Record spans 1875 to end of 2025; hourly; UK mainland Met Office stations; about 34 GB in total; updates "Not Planned" for this version | Preferred observed source. Station count and per-variable completeness unverified. The stated bounding box appears to exclude Northern Ireland and parts of western Scotland (**Inference**). Does not reach 2026 |
| [ERA5 single levels](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels) | **Reanalysis**, not observation | "CC-BY licence"; account and terms acceptance expected (**Unverified** on the tab read) | From 1940; hourly; 0.25°; about 5 days latency; preliminary ERA5T may change | Deferred. The page lists GRIB, which would need a new decoding dependency |
| [Open-Meteo Historical Weather](https://open-meteo.com/en/docs/historical-weather-api) | Reanalysis-based | See below | From 1940 (ERA5); hourly | Not observation |
| [Open-Meteo Historical Forecast](https://open-meteo.com/en/docs/historical-forecast-api) | **Stitched** first hours of successive runs | See below | Starts around 2021–2022, varying by model | **Unsuitable as a forecast vintage:** no lead time of interest is preserved |
| [Open-Meteo Previous Runs](https://open-meteo.com/en/docs/previous-runs-api) | Values at fixed lead-time offsets; no issue-time field | See below | Most models from January 2024; hourly | Partial substitute (`FIXED_LEAD_OFFSET`). The maximum offset available for week-ahead use is **unverified** |
| [Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api) | **Runs selected by initialisation time**; availability is later (page: typically 4–6 hours global) | See below | ECMWF IFS from March 2024; other models from April 2026 | True vintages, but short history for most models |

Open-Meteo [terms](https://open-meteo.com/en/terms) (**Page**): the free API is for
**non-commercial** use only, with daily, hourly and minute limits; data is offered under
CC BY 4.0 with a required link attribution; upstream sources carry their own licences.
The [UK Met Office model page](https://open-meteo.com/en/docs/ukmo-api) states
**CC BY-SA 4.0** (share-alike) for that data and shows short forecast lengths (UKV 2 days,
global 7 days). Whether a public portfolio repository is non-commercial use is an owner
judgement.

### Forecast vintages: conclusion (risk R-08)

No assessed source gives multi-year, issue-timed, week-ahead weather forecasts with the
licence and access position settled. The declared substitutes are:

| `vintage_basis` | Meaning | Permitted claim |
| --- | --- | --- |
| `SYNTHETIC_VINTAGE` | Used by the synthetic data: later weather plus error that grows with lead | Mechanics and leakage tests only; skill is built in by construction |
| `PERFECT_FORESIGHT_ASSUMPTION` | Actual weather used as if forecast | An optimistic upper bound, always labelled |
| `FIXED_LEAD_OFFSET` | Open-Meteo Previous Runs style | Approximate lead-time realism from 2024 |
| `ARCHIVED_ISSUE` | A run with a recorded issue and availability time | Point-in-time backtest |

## 3. Owner decisions (E02 acceptance, 2026-11-28)

| Source | Decision | Register status |
| --- | --- | --- |
| NESO historic demand and the three forecast archives | **Approved in principle** for future ingestion | `APPROVED_IN_PRINCIPLE` |
| MIDAS Open (including CEDA registration) | Deferred | `DEFERRED` |
| Open-Meteo | Deferred | `DEFERRED` |
| ERA5 | Deferred | `DEFERRED` |

Approval in principle **does not authorise a download**. Before any NESO retrieval:

1. **Confirm the exact licence:** read the licence at the URL each dataset page links
   (`/data-portal/ngeso-open-licence`), reconcile it with the page assessed here, and
   record the confirmed name, version, text date and attribution per dataset.
2. **Obtain separate download authorisation** from the owner, naming datasets and years.
3. Only then set those entries to `APPROVED`; retrieval records are refused for any other
   status. Retrieval keeps URL, time, SHA-256, licence and attribution, in ignored local
   files.

No retrieval or parser code for external files exists, because their real format has not
been seen. With weather sources deferred, there is no approved public weather data, so
forecasting continues on the labelled synthetic substitutes.
