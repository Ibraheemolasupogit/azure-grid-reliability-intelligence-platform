"""Build a disposable copy of the repository's checked-in inputs for verification."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_TREES = ("data", "outputs", "reports", "dashboard")
RUNTIME_ONLY = {"data", "outputs", "reports"}
SKIPPED = {
    ".git",
    ".venv",
    "venv",
    ".env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}
SENTINELS = (
    "data/raw/smart_meter_events.jsonl",
    "data/raw/_manifest.json",
    "data/interim/smart_meter_events.jsonl",
    "data/quarantine/cli-invalid/asset_inventory.jsonl",
    "outputs/run_state/ingestion.json",
    "outputs/forecasting/forecast-ci/load_forecast.csv",
    "reports/ingestion/cli-invalid/metrics.json",
)


def create_copy(destination: Path) -> Path:
    """Copy source, tests and configuration, but none of the local runtime data."""

    def ignore(directory: str, names: list[str]) -> set[str]:
        relative = Path(directory).resolve().relative_to(ROOT)
        if relative.parts and relative.parts[0] in RUNTIME_ONLY:
            return {n for n in names if n != ".gitkeep" and not (Path(directory) / n).is_dir()}
        return {n for n in names if n in SKIPPED or n.endswith(".egg-info")}

    shutil.copytree(ROOT, destination, ignore=ignore)
    # The repository checker asks git which files are tracked, so give the copy an index.
    for command in (("git", "init", "-q"), ("git", "add", "-A")):
        subprocess.run(command, cwd=destination, check=True, capture_output=True)
    return destination


def environment(copy: Path, **extra: str) -> dict[str, str]:
    # A disposable copy must not join the caller's coverage measurement: its source files
    # would be counted as additional, mostly unexecuted, code.
    inherited = {
        k: v for k, v in os.environ.items() if not k.startswith(("COV_CORE_", "COVERAGE_"))
    }
    return {
        **inherited,
        "PYTHONPATH": str(copy / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        **extra,
    }


def snapshot(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for tree in RUNTIME_TREES
        for path in sorted((root / tree).rglob("*"))
        if path.is_file()
    }
