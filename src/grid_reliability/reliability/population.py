"""Customer denominators from the registered customer population."""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from grid_reliability.reliability.config import ReliabilityConfig
from grid_reliability.reliability.models import (
    AggregationLevel,
    PopulationRecord,
    ReliabilityEntity,
    ReliabilityError,
)


def segment_customer_counts(
    datasets: dict[str, list[dict[str, Any]]], config: ReliabilityConfig
) -> dict[tuple[str, str], int]:
    """Registered customers per feeder and segment for the whole assessment window.

    If any row of a feeder starts after the window begins, the whole feeder is left
    out: using only its other segments would silently shrink the denominator. Version
    2.0.0 registers hold one count per feeder and segment.
    """

    counts: dict[tuple[str, str], int] = {}
    not_effective: set[str] = set()
    for row in datasets["customer_populations"]:
        key = (str(row["feeder_id"]), str(row["customer_segment"]))
        if key in counts:
            raise ReliabilityError(f"Duplicate customer population for {key}.")
        counts[key] = int(row["customer_count"])
        if date.fromisoformat(str(row["effective_from"])) > config.assessment_start.date():
            not_effective.add(key[0])
    return {key: value for key, value in counts.items() if key[0] not in not_effective}


def feeder_customer_counts(
    datasets: dict[str, list[dict[str, Any]]], config: ReliabilityConfig
) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for (feeder_id, _), customers in segment_customer_counts(datasets, config).items():
        counts[feeder_id] += customers
    return dict(counts)


def feeder_meter_counts(datasets: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Observed meters per feeder. Telemetry never contributes to a denominator."""

    return dict(Counter(feeder for feeder, _ in _segment_meters(datasets).elements()))


def _segment_meters(datasets: dict[str, list[dict[str, Any]]]) -> Counter[tuple[str, str]]:
    meters = {
        (str(row["meter_id"]), str(row["feeder_id"]), str(row["customer_segment"]))
        for row in datasets.get("smart_meter_events", [])
    }
    return Counter((feeder, segment) for _, feeder, segment in meters)


def build_population(
    datasets: dict[str, list[dict[str, Any]]],
    config: ReliabilityConfig,
) -> list[PopulationRecord]:
    """One denominator per entity, summed over its feeders in the asset inventory.

    A feeder is complete only when it has a registered population and no segment has
    more observed meters than registered customers. An entity with any incomplete
    feeder has a completeness ratio below one and publishes no KPI. A segment absent
    from the register and from telemetry cannot be detected.
    """

    inventory = datasets["asset_inventory"]
    customers = feeder_customer_counts(datasets, config)
    registered = segment_customer_counts(datasets, config)
    meters = feeder_meter_counts(datasets)
    inconsistent = {
        key[0]
        for key, observed in _segment_meters(datasets).items()
        if observed > registered.get(key, 0)
    }
    members: dict[tuple[AggregationLevel, str], set[str]] = {}
    for row in inventory:
        if row["asset_type"] != "feeder":
            continue
        feeder_id = str(row["feeder_id"])
        for level, entity_id in (
            (AggregationLevel.GRID_REGION, str(row["grid_region"])),
            (AggregationLevel.SUBSTATION, str(row["substation_id"])),
            (AggregationLevel.FEEDER, feeder_id),
        ):
            members.setdefault((level, entity_id), set()).add(feeder_id)
    records: list[PopulationRecord] = []
    for entity in _entities(inventory, config):
        feeders = members.get((entity.entity_type, entity.entity_id), set())
        complete = {
            feeder
            for feeder in feeders
            if customers.get(feeder, 0) > 0 and feeder not in inconsistent
        }
        records.append(
            PopulationRecord(
                entity=entity,
                observed_meter_count=sum(meters.get(feeder, 0) for feeder in feeders),
                customer_population=sum(customers.get(feeder, 0) for feeder in feeders),
                population_method=config.customer_population_method,
                population_completeness_ratio=len(complete) / len(feeders) if feeders else 0.0,
            )
        )
    return sorted(records, key=lambda item: (item.entity.entity_type.value, item.entity.entity_id))


def _entities(
    inventory: list[dict[str, Any]],
    config: ReliabilityConfig,
) -> list[ReliabilityEntity]:
    entities: dict[tuple[AggregationLevel, str], ReliabilityEntity] = {}
    for row in inventory:
        region = str(row["grid_region"])
        substation_id = str(row["substation_id"])
        feeder = str(row.get("feeder_id") or "")
        if AggregationLevel.GRID_REGION in config.aggregation_levels:
            entities[(AggregationLevel.GRID_REGION, region)] = ReliabilityEntity(
                AggregationLevel.GRID_REGION,
                region,
                region,
            )
        if AggregationLevel.SUBSTATION in config.aggregation_levels:
            entities[(AggregationLevel.SUBSTATION, substation_id)] = ReliabilityEntity(
                AggregationLevel.SUBSTATION,
                substation_id,
                region,
                substation_id,
            )
        if AggregationLevel.FEEDER in config.aggregation_levels and row["asset_type"] == "feeder":
            entities[(AggregationLevel.FEEDER, feeder)] = ReliabilityEntity(
                AggregationLevel.FEEDER,
                feeder,
                region,
                substation_id,
                feeder,
            )
    selected = list(entities.values())
    if config.entity_id:
        selected = [entity for entity in selected if entity.entity_id == config.entity_id]
    return selected
