"""Synthetic register of connected customers per feeder.

This is the reliability denominator. Smart-meter events are a small telemetry sample and
must never be used to infer how many customers a feeder serves. A separate random
stream is used so that adding the register leaves other generated values unchanged.
"""

from __future__ import annotations

import random
from collections import Counter

from grid_reliability.data_generation.config import SyntheticDataConfig
from grid_reliability.data_generation.models import Network, Record

# Assumed design demand per connected customer, used only to size fictional feeders.
DESIGN_KVA_PER_CUSTOMER = (4.0, 6.0)
SEGMENT_SHARES = {"commercial": 0.075, "industrial": 0.005, "public-service": 0.02}


def generate_customer_populations(config: SyntheticDataConfig, network: Network) -> list[Record]:
    meters = Counter((meter.feeder_id, meter.customer_segment) for meter in network.meters)
    records: list[Record] = []
    for feeder in network.feeders:
        rng = random.Random(f"{config.random_seed}|customers|{feeder.feeder_id}")
        total = round(feeder.capacity_mva * 1000 / rng.uniform(*DESIGN_KVA_PER_CUSTOMER))
        counts = {
            segment: max(1, round(total * share)) for segment, share in SEGMENT_SHARES.items()
        }
        counts["residential"] = max(1, total - sum(counts.values()))
        for segment, count in sorted(counts.items()):
            records.append(
                {
                    "population_id": f"POP-{feeder.feeder_id}-{segment}",
                    "grid_region": feeder.grid_region,
                    "substation_id": feeder.substation_id,
                    "feeder_id": feeder.feeder_id,
                    "customer_segment": segment,
                    # A feeder always serves at least the meters generated on it.
                    "customer_count": max(count, meters[(feeder.feeder_id, segment)]),
                    "effective_from": config.start_timestamp.date().isoformat(),
                    "data_origin": "synthetic",
                    "schema_version": config.schema_version,
                }
            )
    return records
