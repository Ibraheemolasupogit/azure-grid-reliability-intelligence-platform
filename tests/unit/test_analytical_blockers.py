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
    (reliability_main, "reliability", EXIT_ANALYTICAL_BLOCK),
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
    assert health["outage_prediction"] == health["reliability"] == "FAILED"
    assert health["forecasting"].startswith("HEALTHY")
    for group, component in (
        ("model_health", "outage_prediction"),
        ("analytical_health", "reliability"),
    ):
        rows = [r for r in result.records[group] if r.component_name == component]
        assert [(r.reason_code, r.status.value, r.metric_value) for r in rows] == [
            ("RUN_NOT_CONSUMABLE", "NOT_AVAILABLE", None)
        ]

    assert assistant_main(["--config", "configs/genai_assistant.yaml"]) == EXIT_UPSTREAM_BLOCKED
    assert reporting_main(["--config", "configs/reporting.yaml"]) == EXIT_UPSTREAM_BLOCKED
    assert not list(root.glob("outputs/reporting/*/*"))

    require_stage(root, "forecasting", "local")
    for stage in ("outage_prediction", "reliability"):
        receipt = read_receipt(root, stage)
        assert receipt is not None
        assert receipt.stage_status.startswith("BLOCKED_ANALYTICAL_")
        with pytest.raises(UpstreamError, match="UPSTREAM_NOT_SUCCEEDED"):
            require_stage(root, stage, "local")
