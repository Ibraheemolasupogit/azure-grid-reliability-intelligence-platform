"""Reporting aggregation and key integrity, checked against hand-calculated values.

Fixture: two regions, each one substation with two feeders.

    feeder  region/substation  customers  interruptions  customer-minutes
    F1      R1 / S1                   10              5               300
    F2      R1 / S1                   20              0                 0
    F3      R2 / S2                   30             15              1500
    F4      R2 / S2                   40             20               800
    system                           100             40              2600

    SAIFI = 40/100 = 0.4, SAIDI = 2600/100 = 26 min, CAIDI = 2600/40 = 65 min
"""

from __future__ import annotations

from pathlib import Path

import pytest
from support import copy_workspace, read_csv, run_pipeline, use_default_volume_as_ci

from grid_reliability.reporting.aggregation import (
    GRAINS,
    aggregate_reliability,
    reconciliation_failures,
)
from grid_reliability.reporting.models import (
    ReportingError,
    ReportingTables,
    SourceData,
)
from grid_reliability.reporting.reporting import _dax_definitions
from grid_reliability.reporting.tables import _Context, validate_reporting_tables


def _row(grain: str, entity: str, customers: int, interruptions: int, minutes: int) -> dict:
    return {
        "reliability_fact_id": f"{grain}-{entity}",
        "run_key": "RUN_1",
        "period_start": "2026-01-01T00:00:00Z",
        "entity_type": grain,
        "entity_key": entity,
        "population_denominator": str(customers),
        "outage_count": str(int(interruptions > 0)),
        "planned_outage_count": "0",
        "unplanned_outage_count": str(int(interruptions > 0)),
        "customer_interruptions": str(interruptions),
        "customer_interruption_minutes": str(minutes),
        "kpi_validity": "VALID",
    }


def _hierarchy() -> list[dict]:
    return [
        _row("feeder", "F1", 10, 5, 300),
        _row("feeder", "F2", 20, 0, 0),
        _row("feeder", "F3", 30, 15, 1500),
        _row("feeder", "F4", 40, 20, 800),
        _row("substation", "S1", 30, 5, 300),
        _row("substation", "S2", 70, 35, 2300),
        _row("grid_region", "R1", 30, 5, 300),
        _row("grid_region", "R2", 70, 35, 2300),
    ]


def _with_outage_counts(rows: list[dict]) -> list[dict]:
    counts = {"S1": 1, "R1": 1, "S2": 2, "R2": 2}
    for row in rows:
        if row["entity_key"] in counts:
            row["outage_count"] = row["unplanned_outage_count"] = str(counts[row["entity_key"]])
    return rows


@pytest.mark.parametrize("grain", GRAINS)
def test_every_grain_gives_the_hand_calculated_system_values(grain: str) -> None:
    totals = aggregate_reliability(_with_outage_counts(_hierarchy()), grain)
    assert totals.population_denominator == 100
    assert totals.customer_interruptions == 40
    assert totals.customer_interruption_minutes == 2600
    assert totals.unplanned_outage_count == 3
    assert totals.saifi == pytest.approx(0.4)
    assert totals.saidi_minutes == pytest.approx(26.0)
    assert totals.caidi_minutes == pytest.approx(65.0)


def test_summing_all_rows_would_triple_count() -> None:
    rows = _with_outage_counts(_hierarchy())
    assert sum(float(row["customer_interruptions"]) for row in rows) == 3 * 40
    assert sum(float(row["unplanned_outage_count"]) for row in rows) == 3 * 3
    assert reconciliation_failures(rows) == []


def test_ratios_are_weighted_not_averaged() -> None:
    rows = _with_outage_counts(_hierarchy())
    feeder_average = (
        sum(
            float(r["customer_interruptions"]) / float(r["population_denominator"])
            for r in rows
            if r["entity_type"] == "feeder"
        )
        / 4
    )
    assert feeder_average == pytest.approx(0.375)
    assert aggregate_reliability(rows, "feeder").saifi == pytest.approx(0.4)


def test_grain_disagreement_fails_validation() -> None:
    rows = _with_outage_counts(_hierarchy())
    rows[4]["customer_interruptions"] = "6"
    assert any("customer_interruptions" in item for item in reconciliation_failures(rows))
    tables = ReportingTables({}, {"fact_reliability_kpi": rows}, {}, [], [])
    assert any("reconcile" in item for item in validate_reporting_tables(tables).failures)


def test_withheld_inputs_withhold_aggregate_kpis_but_keep_counts() -> None:
    rows = _with_outage_counts(_hierarchy())
    rows[0]["kpi_validity"] = "WITHHELD"
    totals = aggregate_reliability(rows, "feeder")
    assert totals.kpi_validity == "WITHHELD"
    assert (totals.saifi, totals.saidi_minutes, totals.caidi_minutes) == (None, None, None)
    assert totals.customer_interruptions == 40


def test_mixed_periods_runs_and_duplicate_entities_are_refused() -> None:
    rows = _with_outage_counts(_hierarchy())
    for column, value in (("period_start", "2026-01-02T00:00:00Z"), ("run_key", "RUN_2")):
        mixed = [dict(row) for row in rows]
        mixed[0][column] = value
        with pytest.raises(ReportingError, match="cannot combine"):
            aggregate_reliability(mixed, "feeder")
    with pytest.raises(ReportingError, match="Duplicate entity"):
        aggregate_reliability([*rows, dict(rows[0])], "feeder")


def test_fact_keys_separate_horizons_entity_types_and_source_runs() -> None:
    forecast = {
        "forecast_run_id": "r",
        "entity_type": "grid_region",
        "entity_id": "X",
        "forecast_timestamp": "2026-01-01T05:00:00Z",
        "forecast_horizon_intervals": "1",
        "target_name": "active_energy_kwh",
        "model_name": "persistence",
        "data_split": "test",
    }
    check = {
        "monitoring_run_id": "m",
        "component_name": "ingestion",
        "source_run_id": "local-ci",
        "monitor_type": "data_quality",
        "scope_type": "component",
        "scope_id": "overall",
        "metric_name": "invalid_record_rate",
    }
    data = SourceData(
        csv_tables={
            "forecasting.forecast": [
                forecast,
                {**forecast, "forecast_horizon_intervals": "4"},
                {**forecast, "entity_type": "feeder"},
            ],
            "monitoring.summary": [check, {**check, "source_run_id": "other"}],
        }
    )
    context = _Context(data)
    assert len({r["forecast_fact_id"] for r in context.fact_demand_forecast()}) == 3
    assert len({r["monitoring_check_fact_id"] for r in context.fact_monitoring_check()}) == 2


def test_feeder_and_substation_attributes_come_from_their_own_asset() -> None:
    base = {"grid_region": "R1", "substation_id": "S1"}
    assets = [
        {
            **base,
            "asset_id": "A1",
            "asset_type": "feeder",
            "feeder_id": "F1",
            "rated_capacity": 14.72,
            "operational_status": "active",
        },
        {
            **base,
            "asset_id": "A2",
            "asset_type": "primary_substation",
            "feeder_id": "",
            "criticality_tier": "tier_1",
            "operational_status": "standby",
        },
        {
            **base,
            "asset_id": "Z9",
            "asset_type": "smart_meter",
            "feeder_id": "F1",
            "rated_capacity": 0.1,
            "operational_status": "retired",
            "criticality_tier": "tier_3",
        },
    ]
    context = _Context(SourceData(jsonl_tables={"interim.asset_inventory": assets}))
    feeder = context.dim_feeders()[1]
    substation = context.dim_substations()[1]
    assert (feeder["rated_capacity"], feeder["operational_status"]) == (14.72, "active")
    assert (substation["asset_id"], substation["criticality_tier"]) == ("A2", "tier_1")

    orphaned = _Context(SourceData(jsonl_tables={"interim.asset_inventory": [assets[2]]}))
    assert orphaned.dim_feeders()[1]["rated_capacity"] == ""


def test_dax_text_restricts_grain_and_withholds_asai() -> None:
    """Static check only: no DAX engine is available to execute these measures."""

    dax = _dax_definitions()
    assert "System ASAI = BLANK()" in dax
    assert "AVERAGE('fact_reliability_kpi'" not in dax
    for name in ("System SAIFI", "System SAIDI", "System CAIDI", "Total Unplanned Outages"):
        body = dax.split(f"{name} =", 1)[1].split("RETURN", 1)[0]
        assert "KEEPFILTERS('fact_reliability_kpi'[entity_type] = Grain)" in body
    checked_in = Path(__file__).resolve().parents[2] / "dashboard/dax/measures.dax"
    assert checked_in.read_text(encoding="utf-8") == dax


@pytest.mark.parametrize("volume", ["ci", "default"])
def test_pipeline_builds_unique_reconciled_reporting(tmp_path: Path, volume: str) -> None:
    root = copy_workspace(tmp_path)
    if volume == "default":
        use_default_volume_as_ci(root)
    run_pipeline(root)
    run_id = {"ci": "reporting-ci", "default": "reporting-local"}[volume]
    output = root / "outputs/reporting" / run_id
    for path in output.glob("fact_*.csv"):
        rows = read_csv(path)
        key = next(c for c in rows[0] if c.endswith("_fact_id"))
        assert len({row[key] for row in rows}) == len(rows), path.name
    assert reconciliation_failures(read_csv(output / "fact_reliability_kpi.csv")) == []
    states = {r["component_name"]: r for r in read_csv(output / "dim_component_run.csv")}
    assert "SKILL_NOT_DEMONSTRATED" in states["forecasting"]["limitations"]
    assert "OUTAGE_EVALUATION_NOT_EVALUABLE" in states["outage_prediction"]["limitations"]
    assert "POPULATION_IS_SYNTHETIC_REGISTER" in states["reliability"]["limitations"]
    assert "RELIABILITY_KPIS_WITHHELD" not in states["reliability"]["limitations"]
