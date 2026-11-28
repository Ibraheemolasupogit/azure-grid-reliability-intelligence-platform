# Synthetic Data Design

Milestone 2 models a fictional UK-style distribution network for local analytics development. It does not describe a real utility, customer, address, postcode, coordinate, substation, feeder, or critical-infrastructure asset.

## Network Topology

```mermaid
erDiagram
    WEATHER_REGION ||--|| GRID_REGION : "describes conditions for"
    GRID_REGION ||--o{ SUBSTATION : contains
    SUBSTATION ||--o{ FEEDER : supplies
    FEEDER ||--o{ SMART_METER : serves
    SUBSTATION ||--o{ ASSET : owns
    FEEDER ||--o{ ASSET : owns
    ASSET ||--o{ MAINTENANCE_EVENT : receives
    FEEDER ||--o{ OUTAGE_INCIDENT : experiences
    ASSET ||--o{ OUTAGE_INCIDENT : primary_asset
```

Regions use fictional identifiers: `GRID-NORTH`, `GRID-SOUTH`, `GRID-EAST`, `GRID-WEST`, and `GRID-CENTRAL`.

## Generation Assumptions

- Smart meter demand follows daily, weekly, seasonal, and weather-sensitive patterns.
- Commercial and public-service loads are higher during working hours.
- Residential load has evening peaks.
- Industrial load is steadier on weekdays.
- Substation utilisation responds to feeder capacity, weekday patterns, and ambient temperature.
- Transformer and oil temperatures respond to load and weather.
- Maintenance activity varies by asset type and synthetic status.
- Outages reference valid fictional feeders and assets but do not calculate SAIDI, SAIFI, CAIDI, or other reliability aggregates.
- Each feeder has a registered customer population, sized from its capacity. Customers interrupted never exceed it, including across simultaneous outages (E02). An outage that would find nobody left on supply is dropped.
- Time steps are taken in UTC, so clock changes neither repeat nor skip intervals (E02). Wall-clock configuration times that are ambiguous or nonexistent are refused.

This is the legacy hourly generator. Its meter, feeder-load and weather series are still not
physically consistent with each other. The coherent 30-minute data is described in
[energy data contracts](energy-data-contracts.md).

## Reproducibility

Dataset records are deterministic for a fixed configuration and seed. The manifest includes a generation timestamp, so the manifest is expected to change between runs even when dataset checksums remain stable.

