"""Allocate national demand onto the fictional network, labelled as allocated."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

ALLOCATION_METHOD = "static_share_of_scaled_national_demand"


def allocate_national_demand(
    national_rows: Sequence[Mapping[str, Any]],
    feeder_shares: Mapping[str, float],
    *,
    source_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Split national demand into feeder series and return them with their lineage.

    Shares are fractions of national demand, so a small fictional network takes a small
    total share. The result is ``ALLOCATED``: it is not feeder-level observation, and a
    static share gives every feeder the same shape, which carries no local information.
    """

    if any(row["geography_level"] != "national" for row in national_rows):
        raise ValueError("Only national demand can be allocated.")
    if not feeder_shares or any(share <= 0 for share in feeder_shares.values()):
        raise ValueError("Feeder shares must be positive.")
    if sum(feeder_shares.values()) > 1 + 1e-9:
        raise ValueError("Feeder shares cannot exceed all national demand.")
    allocated = [
        {
            **row,
            "geography_level": "feeder",
            "geography_id": feeder_id,
            "demand_mw": round(float(row["demand_mw"]) * share, 6),
            "data_origin": "ALLOCATED",
            "source_id": source_id,
        }
        for feeder_id, share in sorted(feeder_shares.items())
        for row in national_rows
    ]
    lineage = {
        "step": ALLOCATION_METHOD,
        "input_source_ids": sorted({str(row["source_id"]) for row in national_rows}),
        "input_data_origins": sorted({str(row["data_origin"]) for row in national_rows}),
        "feeder_shares": dict(sorted(feeder_shares.items())),
    }
    return allocated, lineage
