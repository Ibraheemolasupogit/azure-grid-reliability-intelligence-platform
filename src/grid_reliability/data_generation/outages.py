"""Synthetic outage history generation."""

from __future__ import annotations

import random
from collections import Counter
from datetime import datetime, timedelta

from grid_reliability.data_generation.config import SyntheticDataConfig
from grid_reliability.data_generation.identifiers import stable_id
from grid_reliability.data_generation.models import Feeder, Network, Record
from grid_reliability.data_generation.time import iso_timestamp
from grid_reliability.energy.physics import customers_still_on_supply
from grid_reliability.energy.timebase import elapsed, require_aware, shift

CAUSES = (
    "equipment_failure",
    "severe_weather",
    "vegetation",
    "third-party_damage",
    "protection_operation",
    "overload",
    "planned_maintenance",
    "unknown",
)


def generate_outage_history(
    config: SyntheticDataConfig,
    network: Network,
    assets: list[Record],
    populations: list[Record],
    rng: random.Random,
) -> list[Record]:
    records: list[Record] = []
    feeder_assets = [
        asset
        for asset in assets
        if asset["asset_type"] in {"feeder", "transformer", "circuit_breaker"}
    ]
    minutes_total = max(
        1, int(elapsed(config.start_timestamp, config.end_timestamp).total_seconds() // 60)
    )
    served: Counter[str] = Counter()
    for population in populations:
        served[population["feeder_id"]] += population["customer_count"]
    # Per outage: feeder, start, end, drawn share of the feeder, load intensity.
    impacts: list[tuple[Feeder, datetime, datetime, float, float]] = []
    severity_upper = max(24, config.meters_per_feeder * 35)
    outage_count = max(2, len(network.feeders) // 2)
    for index in range(outage_count):
        feeder = rng.choice(network.feeders)
        candidate_assets = [
            asset for asset in feeder_assets if asset["feeder_id"] == feeder.feeder_id
        ]
        asset = rng.choice(candidate_assets)
        start = shift(config.start_timestamp, timedelta(minutes=rng.randint(0, minutes_total - 1)))
        duration = rng.choice((30, 45, 60, 90, 120, 180, 240))
        cause = rng.choice(CAUSES)
        planned = cause == "planned_maintenance"
        # These two draws keep their historical place in the random stream, so outage
        # timing, location and cause do not change with the customer-impact model.
        severity_draw = (rng.randint(12, severity_upper) - 12) / (severity_upper - 12)
        intensity = rng.random()
        impacts.append(
            (
                feeder,
                start,
                shift(start, timedelta(minutes=duration)),
                # Mostly partial-feeder events; a whole feeder only at the extreme.
                0.005 + 0.995 * severity_draw**3,
                intensity,
            )
        )
        records.append(
            {
                "outage_id": stable_id("OUT", feeder.feeder_id, index, config.random_seed),
                "outage_start": iso_timestamp(start),
                "restoration_time": iso_timestamp(shift(start, timedelta(minutes=duration))),
                "duration_minutes": duration,
                "grid_region": feeder.grid_region,
                "substation_id": feeder.substation_id,
                "feeder_id": feeder.feeder_id,
                "primary_asset_id": asset["asset_id"],
                "outage_type": "planned" if planned else "unplanned",
                "cause_category": cause,
                # Filled below from the registered population of the feeder.
                "customers_interrupted": 0,
                "estimated_load_lost_mw": 0.0,
                "planned_flag": planned,
                "severe_weather_related": cause == "severe_weather",
                "protection_operated": cause
                in {"protection_operation", "overload", "equipment_failure"},
                "restoration_method": rng.choice(
                    (
                        "remote_switching",
                        "field_repair",
                        "planned_switching",
                        "auto_reclose",
                    )
                ),
                "incident_severity": rng.choice(("low", "medium", "high")),
                "data_quality_flag": "UNKNOWN_CAUSE" if cause == "unknown" else "GOOD",
                "schema_version": config.schema_version,
            }
        )
    return _bound_customer_impacts(records, impacts, served)


def _bound_customer_impacts(
    records: list[Record],
    impacts: list[tuple[Feeder, datetime, datetime, float, float]],
    served: Counter[str],
) -> list[Record]:
    """Never take more customers off supply at once than the feeder serves.

    An event that would find every customer already off supply is dropped.
    """

    accepted: dict[str, list[tuple[datetime, datetime, int]]] = {}
    kept: set[int] = set()
    for index in sorted(range(len(records)), key=lambda i: (require_aware(impacts[i][1]), i)):
        feeder, start, end, share, intensity = impacts[index]
        population = served[feeder.feeder_id]
        window = (require_aware(start), require_aware(end))
        available = customers_still_on_supply(
            accepted.get(feeder.feeder_id, []), *window, population
        )
        customers = min(available, max(1, round(share * population)))
        if customers < 1:
            continue
        accepted.setdefault(feeder.feeder_id, []).append((*window, customers))
        records[index]["customers_interrupted"] = customers
        records[index]["estimated_load_lost_mw"] = round(
            customers / population * feeder.capacity_mva * (0.35 + 0.4 * intensity), 3
        )
        kept.add(index)
    return [record for index, record in enumerate(records) if index in kept]
