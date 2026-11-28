"""Suite-wide isolation: tests run in temporary workspaces, never in the repository."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

from grid_reliability.energy.forecasting import holdout_ledger

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
# The user's persistent holdout-attempt ledger is protected like the runtime trees.
PROTECTED_TREES = (
    *(str(REPOSITORY_ROOT / name) for name in ("data", "outputs", "reports", "dashboard")),
    str(holdout_ledger.ledger_root().parent),
)
# scripts/verify_test_isolation.py disables the guard so that it can judge isolation
# purely by comparing files before and after the run.
GUARD_DISABLED = os.environ.get("GRID_DISABLE_WRITE_GUARD") == "1"

# Audit event -> (path argument, matching dir_fd argument or None).
_PATH_ARGUMENTS: dict[str, tuple[tuple[int, int | None], ...]] = {
    "os.mkdir": ((0, 2),),
    "os.remove": ((0, 1),),
    "os.rmdir": ((0, 1),),
    "os.rename": ((0, 2), (1, 3)),
    "shutil.rmtree": ((0, 1),),
    "shutil.copyfile": ((1, None),),
}


class RepositoryWriteError(RuntimeError):
    """Raised when a test tries to modify repository runtime files."""


def _is_protected(value: object) -> bool:
    if not isinstance(value, str | os.PathLike):
        return False
    path = os.path.abspath(os.fsdecode(value))
    return any(path == tree or path.startswith(tree + os.sep) for tree in PROTECTED_TREES)


def _relative_to_descriptor(args: tuple[Any, ...], path_index: int, fd_index: int | None) -> bool:
    """A relative path with a dir_fd is not relative to the working directory.

    pytest removes old temporary trees this way. The enclosing ``shutil.rmtree`` call
    is still checked with its full path.
    """

    if fd_index is None or fd_index >= len(args) or args[fd_index] in (None, -1):
        return False
    path = args[path_index]
    return isinstance(path, str | os.PathLike) and not os.path.isabs(os.fsdecode(path))


def _guard(event: str, args: tuple[Any, ...]) -> None:
    if event == "open":
        path, mode = args[0], args[1]
        writes = isinstance(mode, str) and any(flag in mode for flag in "wax+")
        targets = [path] if writes else []
    else:
        targets = [
            args[path_index]
            for path_index, fd_index in _PATH_ARGUMENTS.get(event, ())
            if path_index < len(args) and not _relative_to_descriptor(args, path_index, fd_index)
        ]
    for target in targets:
        if _is_protected(target):
            raise RepositoryWriteError(f"Test attempted to modify repository path: {target}")


if not GUARD_DISABLED:
    sys.addaudithook(_guard)


@pytest.fixture(autouse=True)
def _isolated_holdout_ledger(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every test gets its own empty attempt ledger."""

    root = tmp_path_factory.mktemp("holdout-ledger")
    monkeypatch.setattr(holdout_ledger, "ledger_root", lambda: root)


@pytest.fixture(autouse=True)
def _isolated_working_directory(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Make any implicit project-root lookup resolve to an empty temporary workspace."""

    workspace = tmp_path_factory.mktemp("cwd")
    (workspace / "pyproject.toml").write_text("[project]\nname='isolated'\n", encoding="utf-8")
    monkeypatch.chdir(workspace)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--reverse-order",
        action="store_true",
        help="Run tests in reverse collection order to expose order dependencies.",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--reverse-order"):
        items.reverse()
