"""Running tests must leave existing repository runtime files untouched."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import GUARD_DISABLED, REPOSITORY_ROOT, RepositoryWriteError


@pytest.mark.skipif(GUARD_DISABLED, reason="guard is disabled for outcome-based verification")
@pytest.mark.parametrize("tree", ["data", "outputs", "reports", "dashboard"])
def test_writing_into_repository_runtime_trees_is_blocked(tree: str) -> None:
    target = REPOSITORY_ROOT / tree / "isolation-probe.txt"
    with pytest.raises(RepositoryWriteError):
        target.write_text("must not be written", encoding="utf-8")
    assert not target.exists()


def test_descriptor_relative_cleanup_of_a_temporary_tree_is_not_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "data").mkdir()
    monkeypatch.chdir(REPOSITORY_ROOT)
    descriptor = os.open(tmp_path, os.O_RDONLY)
    try:
        os.rmdir("data", dir_fd=descriptor)
    finally:
        os.close(descriptor)
    assert not (tmp_path / "data").exists()


@pytest.mark.skipif(
    os.environ.get("GRID_ISOLATION_NESTED") == "1", reason="already inside the verification run"
)
def test_formerly_destructive_tests_leave_seeded_runtime_files_unchanged() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(REPOSITORY_ROOT / "scripts/verify_test_isolation.py"),
            "tests/unit/test_data_generation.py",
            "tests/unit/test_ingestion.py",
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
