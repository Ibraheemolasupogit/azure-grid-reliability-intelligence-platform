"""Prove that running tests leaves pre-existing runtime files byte-for-byte unchanged.

The suite runs in a disposable copy seeded with sentinel runtime files, with the
in-process write guard disabled so the result depends only on what is left on disk.
Arguments are passed to pytest; with none, the whole suite runs.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from verification_workspace import SENTINELS, create_copy, environment, snapshot


def main(argv: list[str]) -> int:
    with tempfile.TemporaryDirectory() as temporary:
        copy = create_copy(Path(temporary) / "repository")
        for relative in SENTINELS:
            path = copy / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"sentinel:{relative}\n", encoding="utf-8")
        before = snapshot(copy)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *argv],
            cwd=copy,
            env=environment(copy, GRID_DISABLE_WRITE_GUARD="1", GRID_ISOLATION_NESTED="1"),
            check=False,
            capture_output=True,
            text=True,
        )
        after = snapshot(copy)
    changes = sorted(
        name for name in before.keys() | after.keys() if before.get(name) != after.get(name)
    )
    if changes:
        print("Tests modified repository runtime files:")
        for name in changes:
            print(f"- {name}")
        return 1
    if result.returncode != 0:
        print(result.stdout + result.stderr)
        return result.returncode
    print(f"Isolation verified: {len(before)} runtime files unchanged.")
    print(result.stdout.strip().splitlines()[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
