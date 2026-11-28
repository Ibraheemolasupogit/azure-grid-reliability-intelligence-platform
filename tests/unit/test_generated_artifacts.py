"""Generated data must be ignored by Git, and verification must not touch this tree."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT

from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.energy.config import load_energy_config
from grid_reliability.energy.contracts import DATASETS

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))
from verification_workspace import SENTINELS, create_copy, environment, snapshot

ENERGY_FILES = (*(f"{name}.csv" for name in DATASETS), "manifest.json", "quality_report.json")
RUNTIME_PATHS = (
    *(
        f"data/processed/energy/{kind}/{name}"
        for kind in ("benchmark", "ci-fixture")
        for name in ENERGY_FILES
    ),
    # A partly written file left behind by an interrupted atomic write.
    "data/processed/energy/benchmark/tmpab12cd34",
    "data/raw/customer_populations.csv",
    "data/raw/_manifest.json",
    "data/interim/customer_populations.jsonl",
    "data/quarantine/run/customer_populations.jsonl",
    "outputs/run_state/reliability.json",
    "outputs/reliability/run/reliability_kpis.csv",
    "reports/reliability/run/reliability_methodology.md",
)


@pytest.mark.skipif(
    not (REPOSITORY_ROOT / ".git").exists(), reason="needs the repository's Git metadata"
)
def test_generated_data_and_benchmark_files_are_ignored_by_git() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=REPOSITORY_ROOT,
        input="\n".join(RUNTIME_PATHS),
        check=False,
        capture_output=True,
        text=True,
    )
    assert sorted(set(RUNTIME_PATHS) - set(result.stdout.splitlines())) == []


@pytest.mark.parametrize("target", ["docs/energy", "data/processed/energy", "outputs/energy"])
def test_energy_data_cannot_be_written_outside_the_ignored_directory(target: str) -> None:
    with pytest.raises(ConfigurationError, match=r"output_root|benchmark"):
        load_energy_config(
            "configs/energy_data_ci.yaml", project_root=REPOSITORY_ROOT, output_root=target
        )


@pytest.mark.parametrize(
    "command",
    [
        ("scripts/verify_default_profile.py",),
        ("scripts/verify_pipeline_integrity.py", "--profile", "ci"),
    ],
)
def test_verification_scripts_leave_the_tree_they_are_run_from_unchanged(
    command: tuple[str, ...], tmp_path: Path
) -> None:
    """Run each script from a stand-in owner tree seeded with runtime files."""

    owner = create_copy(tmp_path / "owner")
    for relative in SENTINELS:
        path = owner / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"sentinel:{relative}\n", encoding="utf-8")
    before = snapshot(owner)

    result = subprocess.run(
        [sys.executable, *command],
        cwd=owner,
        env=environment(owner),
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "disposable copy" in result.stdout
    assert snapshot(owner) == before
