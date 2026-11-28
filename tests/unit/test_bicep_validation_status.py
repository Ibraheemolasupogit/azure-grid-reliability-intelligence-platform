"""A Bicep compilation that did not run must never look like one that passed."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT


def _validate(tmp_path: Path, az_exit_code: int | None) -> subprocess.CompletedProcess[str]:
    scripts = tmp_path / "repository/scripts/azure"
    scripts.mkdir(parents=True)
    existing = tmp_path / "repository/infra/bicep/main.json"
    existing.parent.mkdir(parents=True)
    existing.write_text("pre-existing file", encoding="utf-8")
    shutil.copy(REPOSITORY_ROOT / "scripts/azure/validate_bicep.sh", scripts)
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("bash", "dirname", "rm"):
        found = shutil.which(name)
        assert found
        (tools / name).symlink_to(found)
    if az_exit_code is not None:
        fake = tools / "az"
        fake.write_text(f"#!/usr/bin/env bash\nexit {az_exit_code}\n", encoding="utf-8")
        fake.chmod(0o755)
    return subprocess.run(
        [str(tools / "bash"), str(scripts / "validate_bicep.sh")],
        env={**os.environ, "PATH": str(tools)},
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    ("az_exit_code", "expected_exit", "status"),
    [
        (None, 3, "SKIPPED_TOOL_UNAVAILABLE"),
        (1, 1, "FAILED"),
        (0, 0, "MAIN_TEMPLATE_COMPILED_AND_LINTED"),
    ],
)
def test_validation_status_is_reported_honestly(
    tmp_path: Path, az_exit_code: int | None, expected_exit: int, status: str
) -> None:
    result = _validate(tmp_path, az_exit_code)
    kept = tmp_path / "repository/infra/bicep/main.json"
    assert kept.read_text(encoding="utf-8") == "pre-existing file"
    assert result.returncode == expected_exit, result.stdout + result.stderr
    statuses = [line for line in result.stdout.splitlines() if "VALIDATION_STATUS=" in line]
    assert statuses == [f"BICEP_VALIDATION_STATUS={status}"]
