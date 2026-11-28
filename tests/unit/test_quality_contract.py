"""The dependency contract of the quality commands, and unchanged coverage enforcement."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from importlib import metadata

import pytest
from support import REPOSITORY_ROOT

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))
import verify_forecasting_install


def _dry_run(target: str) -> list[str]:
    """The commands ``make target`` would run, without running them."""

    result = subprocess.run(
        ["make", "-n", "--no-print-directory", target],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line and not line.startswith("echo")]


def test_the_quality_gate_checks_dependencies_first_and_measures_full_coverage() -> None:
    commands = _dry_run("quality")
    assert "verify_forecasting_install.py" in commands[0]
    assert any("ruff check" in c for c in commands)
    assert any("mypy src" in c for c in commands)
    (coverage,) = [c for c in commands if "pytest" in c]
    # Forecasting tests may not skip, and nothing narrows what is measured or run.
    assert (
        coverage == "GRID_REQUIRE_FORECASTING=1 python3 -m pytest --cov --cov-report=term-missing"
    )


def test_the_coverage_command_cannot_be_run_without_the_extra() -> None:
    assert "verify_forecasting_install.py" in _dry_run("test-cov")[0]


def test_the_core_command_claims_neither_types_nor_coverage() -> None:
    commands = _dry_run("quality-core")
    assert any("pytest" in c for c in commands)
    assert not any("--cov" in c or "mypy" in c for c in commands)
    text = (REPOSITORY_ROOT / "Makefile").read_text(encoding="utf-8")
    assert "This is NOT the quality gate" in text


def test_coverage_still_requires_80_percent_of_the_whole_package() -> None:
    settings = tomllib.loads((REPOSITORY_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    coverage = settings["tool"]["coverage"]
    assert coverage["run"] == {"branch": True, "source": ["grid_reliability"]}
    assert coverage["report"] == {"show_missing": True, "skip_covered": True, "fail_under": 80}
    assert not (REPOSITORY_ROOT / ".coveragerc").exists()
    package = REPOSITORY_ROOT / "src/grid_reliability"
    for path in package.rglob("*.py"):
        assert "no cover" not in path.read_text(encoding="utf-8"), path.name


def test_ci_measures_coverage_only_with_forecasting_tests_required() -> None:
    workflow = (REPOSITORY_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    jobs = workflow.split("\n  ci-profile:")
    assert 'GRID_REQUIRE_FORECASTING: "1"' in jobs[0]
    assert '".[dev,forecasting]"' in jobs[0] and "pytest --cov" in jobs[0]
    assert "--cov" not in jobs[1]


def test_a_missing_extra_fails_with_instructions(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(verify_forecasting_install.metadata, "version", missing)
    assert verify_forecasting_install.main() == 1
    output = capsys.readouterr().out
    assert ".[dev,forecasting]" in output and "make quality-core" in output
