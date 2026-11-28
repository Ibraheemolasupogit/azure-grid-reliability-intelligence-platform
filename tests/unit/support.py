"""Test helpers for building isolated pipeline workspaces."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

from grid_reliability.asset_health.config import load_asset_health_config
from grid_reliability.asset_health.pipeline import run_asset_health
from grid_reliability.common.lineage import RunReceipt, finish_stage, require_stage
from grid_reliability.data_generation.config import load_generation_config
from grid_reliability.data_generation.pipeline import generate_datasets
from grid_reliability.forecasting.config import load_forecasting_config
from grid_reliability.forecasting.pipeline import run_forecasting
from grid_reliability.genai.config import load_assistant_config
from grid_reliability.genai.pipeline import run_assistant
from grid_reliability.ingestion.config import load_ingestion_config
from grid_reliability.ingestion.pipeline import IngestionResult, run_ingestion
from grid_reliability.monitoring.config import load_monitoring_config
from grid_reliability.monitoring.pipeline import run_monitoring
from grid_reliability.outage_prediction.config import load_outage_prediction_config
from grid_reliability.outage_prediction.pipeline import run_outage_prediction
from grid_reliability.reliability.config import load_reliability_config
from grid_reliability.reliability.pipeline import run_reliability
from grid_reliability.reporting.models import ReportingRunResult
from grid_reliability.reporting.pipeline import run_reporting_pipeline

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

STAGE_PATTERNS = {
    "ingestion": ("data/interim/*", "reports/ingestion/*/*"),
    "forecasting": ("outputs/forecasting/*/*", "reports/forecasting/*/*"),
    "asset_health": ("outputs/asset_health/*/*", "reports/asset_health/*/*"),
    "outage_prediction": ("outputs/outage_prediction/*/*", "reports/outage_prediction/*/*"),
    "reliability": ("outputs/reliability/*/*", "reports/reliability/*/*"),
    "monitoring": ("outputs/monitoring/*.csv", "outputs/monitoring/*/*"),
    "genai": ("outputs/genai/*.jsonl", "outputs/genai/*/*"),
}


def publish_stage(
    root: Path,
    stage: str,
    *,
    run_id: str,
    profile: str = "ci",
    upstream: tuple[str, ...] = (),
    succeeded: bool = True,
    stage_status: str = "PASSED",
) -> RunReceipt:
    """Record hand-written fixture files as the current run of a stage."""

    outputs = [
        path
        for pattern in STAGE_PATTERNS[stage]
        for path in sorted(root.glob(pattern))
        if path.is_file()
    ]
    return finish_stage(
        root,
        stage,
        run_id=run_id,
        profile=profile,
        outputs=outputs,
        upstream={name: require_stage(root, name, profile) for name in upstream},
        succeeded=succeeded,
        stage_status=stage_status,
    )


def copy_workspace(destination: Path) -> Path:
    """Copy only the checked-in inputs the pipeline needs into an empty workspace."""

    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPOSITORY_ROOT / "configs", destination / "configs")
    shutil.copytree(REPOSITORY_ROOT / "tests/fixtures", destination / "tests/fixtures")
    shutil.copy(REPOSITORY_ROOT / "pyproject.toml", destination / "pyproject.toml")
    return destination


def use_default_volume_as_ci(root: Path) -> None:
    """Rewrite CI configs to use default data volumes with the CI blocker policy.

    This tests reporting mechanics on more data. It is not a default-profile run: that
    profile is blocked before reporting.
    """

    for local in sorted((root / "configs").glob("*.yaml")):
        target = local.with_name(f"{local.stem}_ci.yaml")
        if local.stem.endswith("_ci") or not target.exists():
            continue
        text = local.read_text(encoding="utf-8")
        text = text.replace("profile: default", "profile: ci").replace(
            "profile: local", "profile: ci"
        )
        text = text.replace(
            "analytical_blocker_policy: fail", "analytical_blocker_policy: withhold"
        )
        target.write_text(text, encoding="utf-8")


def run_pipeline(root: Path, *, profile: str = "ci") -> None:
    """Run all nine stages in order inside an isolated workspace."""

    suffix = "_ci" if profile == "ci" else ""
    configs = root / "configs"
    generate_datasets(
        load_generation_config(configs / f"synthetic_data{suffix}.yaml", project_root=root),
        project_root=root,
    )
    ingest(root, profile=profile)
    run_forecasting(
        load_forecasting_config(configs / f"forecasting{suffix}.yaml", project_root=root),
        project_root=root,
    )
    run_asset_health(
        load_asset_health_config(configs / f"asset_health{suffix}.yaml", project_root=root),
        project_root=root,
    )
    run_outage_prediction(
        load_outage_prediction_config(
            configs / f"outage_prediction{suffix}.yaml", project_root=root
        ),
        project_root=root,
    )
    run_reliability(
        load_reliability_config(configs / f"reliability{suffix}.yaml", project_root=root),
        project_root=root,
    )
    run_monitoring(
        load_monitoring_config(configs / f"monitoring{suffix}.yaml", project_root=root),
        project_root=root,
    )
    run_assistant(
        load_assistant_config(configs / f"genai_assistant{suffix}.yaml", project_root=root),
        project_root=root,
    )
    run_reporting(root, profile=profile)


def ingest(root: Path, *, profile: str = "ci") -> IngestionResult:
    suffix = "_ci" if profile == "ci" else ""
    config = load_ingestion_config(root / f"configs/ingestion{suffix}.yaml", project_root=root)
    return run_ingestion(config, project_root=root)


def run_reporting(root: Path, *, profile: str = "ci") -> ReportingRunResult:
    suffix = "_ci" if profile == "ci" else ""
    return run_reporting_pipeline(
        project_root=root, config_path=root / f"configs/reporting{suffix}.yaml"
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))
