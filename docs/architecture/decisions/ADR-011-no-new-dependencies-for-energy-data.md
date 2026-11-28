# ADR-011: No New Dependencies For The E02 Energy Data Layer

## Status

Accepted for E02. Revisit at E03.

## Context

E02 asked whether Polars, DuckDB or other dependencies are required. The three-year
synthetic benchmark has about 3.1 million rows (488 MB of CSV).

## Measurement

On the development machine (macOS, CPython 3.12.8), generating **and** validating the
benchmark with the standard library took about 25 seconds and peaked near 340 MB of memory.
This is one machine, not a performance guarantee.

## Decision

Add none. Use `csv`, `json`, `hashlib`, `zoneinfo` and the existing PyYAML.

| Candidate | Why not now | Trigger to reconsider |
| --- | --- | --- |
| Polars | No operation needed a dataframe engine; rows are streamed | E03 feature construction or repeated backtests become the bottleneck |
| DuckDB | No analytical query workload yet | Ad hoc joins over several large real datasets |
| pyarrow / Parquet | CSV is adequate and inspectable at this size | Load time or storage becomes a problem |
| cfgrib / eccodes | Only needed for ERA5 GRIB, which is deferred | ERA5 is approved |
| tzdata | `zoneinfo` used the system database on the platform tested | A target platform without one |

## Consequences

- Reproducibility and licence surface are unchanged (R-18).
- Consumers reading the benchmark with the standard library will need to stream or select.
- E03 is likely to need numerical or modelling libraries. That needs a separate proposal
  and owner approval.
