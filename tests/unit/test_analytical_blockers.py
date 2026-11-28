"""Unresolved analytical blockers fail explicitly and stop the stages that consume them."""

from __future__ import annotations

from pathlib import Path

import pytest
from support import REPOSITORY_ROOT, copy_workspace

from grid_reliability.asset_health.pipeline import main as asset_health_main
from grid_reliability.common.config_checks import blocker_policy
from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.common.lineage import (
    EXIT_ANALYTICAL_BLOCK,
    EXIT_UPSTREAM_BLOCKED,
    UpstreamError,
    read_receipt,
    require_stage,
)
from grid_reliability.data_generation.pipeline import main as generation_main
from grid_reliability.forecasting.pipeline import main as forecasting_main
from grid_reliability.genai.pipeline import main as assistant_main
from grid_reliability.ingestion.pipeline import main as ingestion_main
from grid_reliability.monitoring.config import load_monitoring_config
from grid_reliability.monitoring.pipeline import run_monitoring
from grid_reliability.outage_prediction.config import load_outage_prediction_config
from grid_reliability.outage_prediction.pipeline import main as outage_main
from grid_reliability.reliability.config import load_reliability_config
from grid_reliability.reliability.pipeline import main as reliability_main
from grid_reliability.reporting.pipeline import main as reporting_main

DEFAULT_PROFILE = (
    (generation_main, "synthetic_data", 0),
    (ingestion_main, "ingestion", 0),
    (forecasting_main, "forecasting", 0),
    (asset_health_main, "asset_health", 0),
    (outage_main, "outage_prediction", EXIT_ANALYTICAL_BLOCK),
    (reliability_main, "reliability", 0),
)


@pytest.mark.parametrize(
    ("name", "loader"),
    [
        ("outage_prediction", load_outage_prediction_config),
        ("reliability", load_reliability_config),
    ],
)
def test_default_configs_fail_closed_and_only_ci_may_withhold(
    name: str, loader: object, tmp_path: Path
) -> None:
    load = loader  # typed loosely: both loaders share this call shape
    default = load(f"configs/{name}.yaml", project_root=REPOSITORY_ROOT)  # type: ignore[operator]
    ci = load(f"configs/{name}_ci.yaml", project_root=REPOSITORY_ROOT)  # type: ignore[operator]
    assert (default.analytical_blocker_policy, ci.analytical_blocker_policy) == (
        "fail",
        "withhold",
    )
    text = (REPOSITORY_ROOT / f"configs/{name}.yaml").read_text(encoding="utf-8")
    relaxed = tmp_path / "relaxed.yaml"
    relaxed.write_text(
        text.replace("analytical_blocker_policy: fail", "analytical_blocker_policy: withhold"),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="allowed only for ci"):
        load(relaxed, project_root=REPOSITORY_ROOT)  # type: ignore[operator]


def test_policy_defaults_to_fail_and_rejects_other_values() -> None:
    assert blocker_policy({}) == "fail"
    with pytest.raises(ConfigurationError, match="must be"):
        blocker_policy({"profile": "ci", "analytical_blocker_policy": "ignore"})


def test_default_profile_blocks_consumers_but_not_forecasting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = copy_workspace(tmp_path)
    monkeypatch.chdir(root)
    for main, config, expected in DEFAULT_PROFILE:
        assert main(["--config", f"configs/{config}.yaml"]) == expected, config
    assert "blocked_analytical" in capsys.readouterr().out

    monitoring = load_monitoring_config("configs/monitoring.yaml", project_root=root)
    result = run_monitoring(monitoring, project_root=root)
    health = {r.component_name: r.status.value for r in result.records["pipeline_health"]}
    assert health["outage_prediction"] == "FAILED"
    assert health["reliability"].startswith("HEALTHY")
    assert health["forecasting"].startswith("HEALTHY")
    rows = [r for r in result.records["model_health"] if r.component_name == "outage_prediction"]
    assert [(r.reason_code, r.status.value, r.metric_value) for r in rows] == [
        ("RUN_NOT_CONSUMABLE", "NOT_AVAILABLE", None)
    ]

    assert assistant_main(["--config", "configs/genai_assistant.yaml"]) == EXIT_UPSTREAM_BLOCKED
    assert reporting_main(["--config", "configs/reporting.yaml"]) == EXIT_UPSTREAM_BLOCKED
    assert not list(root.glob("outputs/reporting/*/*"))

    require_stage(root, "forecasting", "local")
    require_stage(root, "reliability", "local")
    receipt = read_receipt(root, "outage_prediction")
    assert receipt is not None
    assert receipt.stage_status == "BLOCKED_ANALYTICAL_OUTAGE_NOT_EVALUABLE"
    with pytest.raises(UpstreamError, match="UPSTREAM_NOT_SUCCEEDED"):
        require_stage(root, "outage_prediction", "local")


@pytest.mark.parametrize(
    ("dataset", "column", "value", "blocker"),
    [
        (
            "outage_history",
            "customers_interrupted",
            "100000",
            "RELIABILITY_IMPLAUSIBLE_CUSTOMER_COUNTS",
        ),
        # A population that does not yet apply leaves the feeder without a denominator.
        (
            "customer_populations",
            "effective_from",
            "2027-01-01",
            "RELIABILITY_INCOMPLETE_CUSTOMER_POPULATION",
        ),
    ],
)
def test_bad_reliability_inputs_still_block_the_default_profile(
    dataset: str,
    column: str,
    value: str,
    blocker: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = copy_workspace(tmp_path)
    monkeypatch.chdir(root)
    assert generation_main(["--config", "configs/synthetic_data.yaml"]) == 0
    path = root / f"data/raw/{dataset}.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    fields = lines[1].split(",")
    fields[lines[0].split(",").index(column)] = value
    lines[1] = ",".join(fields)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "data/raw/_manifest.json").unlink()
    config = root / "configs/ingestion.yaml"
    config.write_text(
        config.read_text(encoding="utf-8")
        .replace("require_manifest: true", "require_manifest: false")
        .replace("verify_manifest_checksums: true", "verify_manifest_checksums: false"),
        encoding="utf-8",
    )
    assert ingestion_main(["--config", "configs/ingestion.yaml"]) == 0

    assert reliability_main(["--config", "configs/reliability.yaml"]) == EXIT_ANALYTICAL_BLOCK
    receipt = read_receipt(root, "reliability")
    assert receipt is not None
    assert receipt.stage_status == f"BLOCKED_ANALYTICAL_{blocker}"
    with pytest.raises(UpstreamError, match="UPSTREAM_NOT_SUCCEEDED"):
        require_stage(root, "reliability", "local")
