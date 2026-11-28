"""Settings are either honoured or rejected; nothing is silently ignored."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT

from grid_reliability.asset_health.config import load_asset_health_config
from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.data_generation.config import load_generation_config
from grid_reliability.forecasting.config import load_forecasting_config
from grid_reliability.genai.config import load_assistant_config
from grid_reliability.ingestion.config import load_ingestion_config
from grid_reliability.monitoring.checks import _categorical_drift_record
from grid_reliability.monitoring.config import load_monitoring_config
from grid_reliability.outage_prediction.config import load_outage_prediction_config
from grid_reliability.reliability.config import load_reliability_config
from grid_reliability.reporting.config import load_reporting_config

LOADERS: dict[str, Callable[..., object]] = {
    "synthetic_data": load_generation_config,
    "ingestion": load_ingestion_config,
    "forecasting": load_forecasting_config,
    "asset_health": load_asset_health_config,
    "outage_prediction": load_outage_prediction_config,
    "reliability": load_reliability_config,
    "monitoring": load_monitoring_config,
    "genai_assistant": load_assistant_config,
    "reporting": load_reporting_config,
}


def _load(name: str, path: Path) -> object:
    return LOADERS[name](path, project_root=REPOSITORY_ROOT)


@pytest.mark.parametrize("suffix", ["", "_ci"])
@pytest.mark.parametrize("name", sorted(LOADERS))
def test_shipped_configurations_load(name: str, suffix: str) -> None:
    _load(name, REPOSITORY_ROOT / f"configs/{name}{suffix}.yaml")


@pytest.mark.parametrize("name", sorted(LOADERS))
def test_unknown_settings_are_rejected(name: str, tmp_path: Path) -> None:
    original = (REPOSITORY_ROOT / f"configs/{name}_ci.yaml").read_text(encoding="utf-8")
    path = tmp_path / "config.yaml"
    path.write_text(original + "\nnot_a_real_setting: true\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="not_a_real_setting"):
        _load(name, path)


@pytest.mark.parametrize(
    ("name", "old", "new", "message"),
    [
        ("forecasting", "forecast_horizons: [1]", "forecast_horizons: [1, 4]", "E03"),
        ("forecasting", "timezone: UTC", "timezone: Europe/London", "timezone"),
        (
            "monitoring",
            "schema_drift_policy: warn",
            "schema_drift_policy: fail_on_breaking",
            "schema_drift_policy",
        ),
        (
            "monitoring",
            "distribution_drift_method: absolute_mean_shift",
            "distribution_drift_method: standardised_mean_difference",
            "distribution_drift_method",
        ),
        ("monitoring", "comparison_window: 1", "comparison_window: 3", "comparison_window"),
        (
            "genai_assistant",
            "retrieval_method: lexical_idf",
            "retrieval_method: lexical_bm25",
            "retrieval_method",
        ),
        (
            "genai_assistant",
            "citation_required: true",
            "citation_required: false",
            "citation_required",
        ),
        (
            "outage_prediction",
            "include_asset_health_features: false",
            "include_asset_health_features: true",
            "include_asset_health_features",
        ),
        (
            "reliability",
            "benchmark_scope: entity_type",
            "benchmark_scope: system",
            "benchmark_scope",
        ),
        (
            "reporting",
            "reporting_timezone: UTC",
            "reporting_timezone: Europe/London",
            "reporting_timezone",
        ),
        (
            "reporting",
            "minimum_data_completeness: 0.0",
            "minimum_data_completeness: 0.5",
            "minimum_data_completeness",
        ),
    ],
)
def test_unimplemented_setting_values_are_rejected(
    name: str, old: str, new: str, message: str, tmp_path: Path
) -> None:
    original = (REPOSITORY_ROOT / f"configs/{name}_ci.yaml").read_text(encoding="utf-8")
    assert old in original
    path = tmp_path / "config.yaml"
    path.write_text(original.replace(old, new), encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message):
        _load(name, path)


@pytest.mark.parametrize("suffix", ["", "_ci"])
def test_categorical_drift_can_fire_with_shipped_thresholds(suffix: str) -> None:
    config = load_monitoring_config(
        f"configs/monitoring{suffix}.yaml", project_root=REPOSITORY_ROOT
    )
    current = [{"band": "WEAK"}] * 4
    baseline = [{"band": "STRONG"}] * 4
    record = _categorical_drift_record("reliability", "band", current, baseline, config)
    assert record.reason_code == "CATEGORICAL_DISTRIBUTION_DRIFT"


def test_wape_threshold_uses_the_same_unit_as_the_metric() -> None:
    config = load_monitoring_config("configs/monitoring.yaml", project_root=REPOSITORY_ROOT)
    assert config.forecast_wape_threshold_percent == 50.0
