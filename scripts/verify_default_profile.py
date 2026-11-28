"""Run the default profile and require the documented result of every stage.

The default profile does not complete: two analytical blockers fail explicitly and the
stages that consume them are refused. This script exits 0 only when that is exactly what
happens, so both a new failure and a silently disappearing blocker are reported.
"""

from __future__ import annotations

import subprocess
import sys

from verification_workspace import ROOT, environment

from grid_reliability.common.lineage import EXIT_ANALYTICAL_BLOCK, EXIT_UPSTREAM_BLOCKED

EXPECTED = (
    ("data_generation", "synthetic_data", 0),
    ("ingestion", "ingestion", 0),
    ("forecasting", "forecasting", 0),
    ("asset_health", "asset_health", 0),
    ("outage_prediction", "outage_prediction", EXIT_ANALYTICAL_BLOCK),
    ("reliability", "reliability", EXIT_ANALYTICAL_BLOCK),
    ("monitoring", "monitoring", 0),
    ("genai", "genai_assistant", EXIT_UPSTREAM_BLOCKED),
    ("reporting", "reporting", EXIT_UPSTREAM_BLOCKED),
)


def main() -> int:
    unexpected = 0
    for stage, config, expected in EXPECTED:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                f"grid_reliability.{stage}.pipeline",
                "--config",
                f"configs/{config}.yaml",
            ],
            cwd=ROOT,
            env=environment(ROOT),
            check=False,
            capture_output=True,
            text=True,
        )
        matched = result.returncode == expected
        unexpected += not matched
        outcome = "SUCCEEDED" if result.returncode == 0 else "BLOCKED/FAILED"
        print(f"{stage:18s} exit={result.returncode} expected={expected} {outcome}")
        if not matched:
            print(result.stdout + result.stderr)
    if unexpected:
        print(f"{unexpected} stage(s) did not behave as documented.")
        return 1
    print("Default profile is BLOCKED as documented. It did not complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
