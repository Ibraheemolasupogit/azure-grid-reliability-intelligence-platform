"""Ingestion integrity, deterministic execution and the reliability plausibility gate."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT, copy_workspace, ingest, run_pipeline

from grid_reliability.data_generation.config import load_generation_config
from grid_reliability.data_generation.pipeline import build_dataset_bundle, generate_datasets
from grid_reliability.outage_prediction.data import _record_order
from grid_reliability.reliability.config import load_reliability_config
from grid_reliability.reliability.outage_classification import classify_outages
from grid_reliability.reliability.plausibility import implausible_outage_ids


@pytest.mark.parametrize("profile", ["synthetic_data", "synthetic_data_ci"])
@pytest.mark.parametrize("seed", [1, 123, 20260201, 987654])
def test_assets_are_never_inspected_before_commissioning(profile: str, seed: int) -> None:
    config = load_generation_config(
        f"configs/{profile}.yaml", project_root=REPOSITORY_ROOT, seed=seed
    )
    for asset in build_dataset_bundle(config).asset_inventory:
        commissioned = date.fromisoformat(asset["commissioned_date"])
        inspected = date.fromisoformat(asset["last_inspection_date"])
        assert commissioned <= inspected <= config.start_timestamp.date()


def test_default_profile_ingests_without_invalid_records(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    config = load_generation_config(root / "configs/synthetic_data.yaml", project_root=root)
    generate_datasets(config, project_root=root)
    result = ingest(root, profile="local")
    assert result.metrics.total_metrics().invalid_records == 0
    assert result.status.value.startswith("PASSED")


def test_rejecting_an_asset_also_rejects_every_record_that_references_it(
    tmp_path: Path,
) -> None:
    root = copy_workspace(tmp_path)
    config = load_generation_config(root / "configs/synthetic_data_ci.yaml", project_root=root)
    generate_datasets(config, project_root=root)

    inventory = root / "data/raw/asset_inventory.csv"
    lines = inventory.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    target = next(i for i, line in enumerate(lines) if ",smart_meter," in line)
    fields = lines[target].split(",")
    meter_id = fields[header.index("asset_id")].removeprefix("AST-")
    fields[header.index("last_inspection_date")] = "1990-01-01"  # violates chronology
    lines[target] = ",".join(fields)
    inventory.write_text("\n".join(lines) + "\n", encoding="utf-8")
    config_path = root / "configs/ingestion_ci.yaml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8")
        .replace("require_manifest: true", "require_manifest: false")
        .replace("verify_manifest_checksums: true", "verify_manifest_checksums: false"),
        encoding="utf-8",
    )
    (root / "data/raw/_manifest.json").unlink()

    ingest(root)
    accepted = (root / "data/interim/smart_meter_events.jsonl").read_text(encoding="utf-8")
    assert meter_id not in {json.loads(line)["meter_id"] for line in accepted.splitlines()}
    quarantined = list((root / "data/quarantine").rglob("smart_meter_events.jsonl"))
    assert quarantined and meter_id in quarantined[0].read_text(encoding="utf-8")


def test_only_counts_above_the_feeder_population_are_implausible() -> None:
    config = load_reliability_config("configs/reliability_ci.yaml", project_root=REPOSITORY_ROOT)

    def outage(outage_id: str, customers: int) -> dict[str, object]:
        return {
            "outage_id": outage_id,
            "outage_type": "unplanned",
            "outage_start": "2026-01-01T00:00:00Z",
            "restoration_time": "2026-01-01T01:00:00Z",
            "duration_minutes": 60,
            "grid_region": "R",
            "substation_id": "S",
            "feeder_id": "F",
            "primary_asset_id": "A",
            "cause_category": "unknown",
            "customers_interrupted": customers,
            "estimated_load_lost_mw": 0.1,
            "planned_flag": False,
            "severe_weather_related": False,
        }

    outages, _ = classify_outages([outage("AT", 8), outage("ABOVE", 9)], config)
    assert implausible_outage_ids(outages, {"F": 8}) == {"ABOVE"}
    assert implausible_outage_ids(outages, {}) == {"AT", "ABOVE"}


def test_outage_record_order_ignores_ingestion_metadata() -> None:
    early = {"event_timestamp": "2026-01-01T00:00:00Z", "_ingestion": {"ingested_at": "9"}}
    late = {"event_timestamp": "2026-01-01T01:00:00Z", "_ingestion": {"ingested_at": "1"}}
    assert sorted([late, early], key=_record_order) == [early, late]


def test_pinned_clock_makes_analytical_data_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767312000")
    roots = [copy_workspace(tmp_path / name) for name in ("first", "second")]
    for root in roots:
        run_pipeline(root)

    def data_files(root: Path) -> dict[str, bytes]:
        # Ingestion metrics hold elapsed timings, so run reports are not compared.
        paths = [
            *root.glob("data/**/*.json*"),
            *root.glob("data/**/*.csv"),
            *root.glob("outputs/**/*.csv"),
            *root.glob("outputs/genai/*.jsonl"),
        ]
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in paths}

    first, second = (data_files(root) for root in roots)
    assert len(first) > 50
    assert first.keys() == second.keys()
    assert [name for name in first if first[name] != second[name]] == []
