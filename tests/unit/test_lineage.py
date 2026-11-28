"""Downstream stages must not consume failed, stale or incompatible upstream runs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from support import copy_workspace, ingest, run_pipeline, run_reporting

from grid_reliability.common.lineage import (
    EXIT_UPSTREAM_BLOCKED,
    UpstreamError,
    finish_stage,
    read_receipt,
    receipt_path,
    require_stage,
    start_stage,
)
from grid_reliability.forecasting.config import load_forecasting_config
from grid_reliability.forecasting.pipeline import main as forecasting_main
from grid_reliability.forecasting.pipeline import run_forecasting
from grid_reliability.ingestion.metrics import RunStatus
from grid_reliability.monitoring.config import load_monitoring_config
from grid_reliability.monitoring.pipeline import run_monitoring
from grid_reliability.reporting.pipeline import main as reporting_main


def _forecast(root: Path, run_id: str | None = None) -> None:
    config = load_forecasting_config(root / "configs/forecasting_ci.yaml", project_root=root)
    run_forecasting(config, project_root=root, run_id=run_id)


def _generate(root: Path) -> None:
    from grid_reliability.data_generation.config import load_generation_config
    from grid_reliability.data_generation.pipeline import generate_datasets

    config = load_generation_config(root / "configs/synthetic_data_ci.yaml", project_root=root)
    generate_datasets(config, project_root=root)


def _corrupt_one_reference(root: Path) -> None:
    path = root / "data/raw/smart_meter_events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["meter_id"] = "MTR-NOTIN-001-01-001"
    path.write_text("\n".join([json.dumps(first), *lines[1:]]) + "\n", encoding="utf-8")
    manifest = root / "data/raw/_manifest.json"
    manifest.unlink()


def _published(root: Path, stage: str, *, upstream: tuple[str, ...] = (), text: str = "a") -> None:
    start_stage(root, stage, run_id="r1", profile="ci")
    output = root / f"outputs/{stage}.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    finish_stage(
        root,
        stage,
        run_id="r1",
        profile="ci",
        outputs=[output],
        upstream={name: require_stage(root, name, "ci") for name in upstream},
    )


def _reason(root: Path, stage: str, profile: str = "ci") -> str:
    with pytest.raises(UpstreamError) as caught:
        require_stage(root, stage, profile)
    return caught.value.reason


def test_missing_incomplete_and_corrupt_receipts_are_rejected(tmp_path: Path) -> None:
    assert _reason(tmp_path, "ingestion") == "UPSTREAM_MISSING"
    start_stage(tmp_path, "ingestion", run_id="r1", profile="ci")
    assert _reason(tmp_path, "ingestion") == "UPSTREAM_NOT_SUCCEEDED"
    receipt_path(tmp_path, "ingestion").write_text("{not json", encoding="utf-8")
    assert _reason(tmp_path, "ingestion") == "UPSTREAM_RECEIPT_INVALID"


def test_incompatible_receipt_version_and_profile_are_rejected(tmp_path: Path) -> None:
    _published(tmp_path, "ingestion")
    assert _reason(tmp_path, "ingestion", "local") == "UPSTREAM_PROFILE_MISMATCH"
    path = receipt_path(tmp_path, "ingestion")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["receipt_version"] = 999
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert _reason(tmp_path, "ingestion") == "UPSTREAM_RECEIPT_INCOMPATIBLE"


def test_changed_artifacts_and_reruns_make_dependants_stale(tmp_path: Path) -> None:
    _published(tmp_path, "ingestion")
    _published(tmp_path, "forecasting", upstream=("ingestion",))
    _published(tmp_path, "reporting", upstream=("forecasting",))
    require_stage(tmp_path, "reporting", "ci")

    _published(tmp_path, "ingestion", text="b")
    assert _reason(tmp_path, "forecasting") == "UPSTREAM_STALE"
    assert _reason(tmp_path, "reporting") == "UPSTREAM_STALE"

    (tmp_path / "outputs/ingestion.txt").write_text("edited", encoding="utf-8")
    assert _reason(tmp_path, "ingestion") == "UPSTREAM_ARTIFACT_CHANGED"


def test_run_built_without_an_upstream_is_stale_once_it_recovers(tmp_path: Path) -> None:
    finish_stage(
        tmp_path,
        "monitoring",
        run_id="r1",
        profile="ci",
        outputs=[],
        unavailable_upstream=("ingestion",),
    )
    require_stage(tmp_path, "monitoring", "ci")
    _published(tmp_path, "ingestion")
    assert _reason(tmp_path, "monitoring") == "UPSTREAM_STALE"


def test_failed_ingestion_propagates_even_after_an_earlier_success(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    run_pipeline(root)

    _corrupt_one_reference(root)
    config = root / "configs/ingestion_ci.yaml"
    config.write_text(
        config.read_text(encoding="utf-8")
        .replace("require_manifest: true", "require_manifest: false")
        .replace("verify_manifest_checksums: true", "verify_manifest_checksums: false")
        .replace("maximum_error_rate: 0.05", "maximum_error_rate: 0.0"),
        encoding="utf-8",
    )
    assert ingest(root).status == RunStatus.FAILED_QUALITY_THRESHOLD

    with pytest.raises(UpstreamError, match="UPSTREAM_NOT_SUCCEEDED"):
        _forecast(root)
    blocked = read_receipt(root, "forecasting")
    assert blocked is not None
    assert blocked.stage_status == "BLOCKED_UPSTREAM_NOT_SUCCEEDED"
    # The forecast files from the earlier success remain on disk but are not consumable.
    with pytest.raises(UpstreamError, match="not consumable"):
        run_reporting(root)

    # Monitoring still runs, and reports the failure rather than the old success.
    monitoring = load_monitoring_config(root / "configs/monitoring_ci.yaml", project_root=root)
    result = run_monitoring(monitoring, project_root=root)
    health = {
        row.component_name: (row.metric_value, row.status.value)
        for row in result.records["pipeline_health"]
    }
    assert health["ingestion"] == ("FAILED_QUALITY_THRESHOLD", "FAILED")
    assert health["forecasting"][1] == "FAILED"
    assert not [
        row
        for row in result.records["model_health"]
        if row.component_name == "forecasting" and row.metric_value is not None
    ]


def test_regenerated_source_data_requires_reingestion(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    _generate(root)
    ingest(root)
    _forecast(root)
    path = root / "data/raw/weather_data.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(UpstreamError, match="UPSTREAM_ARTIFACT_CHANGED"):
        _forecast(root)


def test_command_line_reports_blocked_upstream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = copy_workspace(tmp_path)
    monkeypatch.chdir(root)
    assert forecasting_main(["--config", "configs/forecasting_ci.yaml"]) == EXIT_UPSTREAM_BLOCKED
    assert "BLOCKED_UPSTREAM" in capsys.readouterr().out
    assert reporting_main(["--config", "configs/reporting_ci.yaml"]) == EXIT_UPSTREAM_BLOCKED


def test_reporting_reads_only_current_runs_despite_run_history(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    run_pipeline(root)
    baseline = run_reporting(root).row_counts

    stray = root / "reports/ingestion/cli-invalid"
    stray.mkdir(parents=True)
    (stray / "metrics.json").write_text(
        '{"ingestion_run_id": "cli-invalid", "totals": {"source_records_discovered": 86}}',
        encoding="utf-8",
    )
    older = root / "outputs/forecasting/older-run"
    older.mkdir(parents=True)
    current = root / "outputs/forecasting/forecast-ci"
    for name in ("load_forecast.csv", "metrics.json", "forecast_manifest.json"):
        (older / name).write_bytes((current / name).read_bytes())

    # History that no receipt names changes neither downstream results nor their validity.
    monitoring = load_monitoring_config(root / "configs/monitoring_ci.yaml", project_root=root)
    records = run_monitoring(monitoring, project_root=root).records
    assert {row.source_run_id for row in records["data_quality_trends"]} == {"local-ci"}
    with pytest.raises(UpstreamError, match="UPSTREAM_STALE"):
        run_reporting(root)  # the assistant must be rebuilt on the new monitoring run

    from grid_reliability.genai.config import load_assistant_config
    from grid_reliability.genai.pipeline import run_assistant

    assistant = load_assistant_config(root / "configs/genai_assistant_ci.yaml", project_root=root)
    run_assistant(assistant, project_root=root)
    rebuilt = run_reporting(root)
    assert rebuilt.validation.duplicate_key_count == 0
    assert rebuilt.row_counts["fact_demand_forecast"] == baseline["fact_demand_forecast"]
    assert rebuilt.row_counts["fact_monitoring_check"] == baseline["fact_monitoring_check"]
