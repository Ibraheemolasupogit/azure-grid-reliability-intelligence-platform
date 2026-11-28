"""Run every test alone, in a copy that already holds CI runtime data.

Seeding the copy reproduces the state in which an order-dependent test failed during
the E00 audit: normal generated data present in the repository.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from verification_workspace import create_copy, environment

SEED_STAGES = (
    ("data_generation", "configs/synthetic_data_ci.yaml"),
    ("ingestion", "configs/ingestion_ci.yaml"),
)
PYTEST = (sys.executable, "-m", "pytest", "-p", "no:cacheprovider")


def main() -> int:
    with tempfile.TemporaryDirectory() as temporary:
        copy = create_copy(Path(temporary) / "repository")
        env = environment(copy, GRID_ISOLATION_NESTED="0")
        for stage, config in SEED_STAGES:
            subprocess.run(
                [sys.executable, "-m", f"grid_reliability.{stage}.pipeline", "--config", config],
                cwd=copy,
                env=env,
                check=True,
                capture_output=True,
            )
        collected = subprocess.run(
            [*PYTEST, "--collect-only", "-q"],
            cwd=copy,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.splitlines()
        node_ids = [line for line in collected if "::" in line]

        def run_alone(node_id: str) -> str | None:
            result = subprocess.run(
                [*PYTEST, "-q", node_id],
                cwd=copy,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            return None if result.returncode == 0 else node_id

        with ThreadPoolExecutor(max_workers=4) as pool:
            failures = [name for name in pool.map(run_alone, node_ids) if name]
    for name in failures:
        print(f"FAILED alone: {name}")
    print(f"Independence: {len(node_ids)} tests run individually, {len(failures)} failed.")
    return 1 if failures or not node_ids else 0


if __name__ == "__main__":
    raise SystemExit(main())
