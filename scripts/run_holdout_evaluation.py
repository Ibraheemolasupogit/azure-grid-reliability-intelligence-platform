"""Run one frozen-evaluation stage under the 4 GB process-tree limit and record resources.

Uses the E03B supervisor unchanged (target 2 GB, hard limit 4 GB, sampled with ``ps``).
Run from a disposable copy of the repository. ``evaluate`` on the real benchmark needs an
owner authorisation record; see ``docs/milestones/enterprise/e03c-holdout-protocol.md``.

    python scripts/run_holdout_evaluation.py --run DIR -- fit --benchmark DIR
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_energy_forecasting import supervise

STAGES = ("fit", "receipt", "evaluate")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("stage", nargs=argparse.REMAINDER, help="-- STAGE [stage options]")
    args = parser.parse_args(argv)
    stage = args.stage[1:] if args.stage[:1] == ["--"] else args.stage
    if not stage or stage[0] not in STAGES or not 1 <= args.threads <= (os.cpu_count() or 1):
        parser.error(f"give one of {', '.join(STAGES)} after -- and a valid thread count")
    command = [
        sys.executable,
        "-m",
        "grid_reliability.energy.forecasting.holdout",
        stage[0],
        "--run",
        str(args.run),
        *stage[1:],
    ]
    record = supervise(command, threads=args.threads)
    directory = args.run / "resources"
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{time.strftime('%Y%m%dT%H%M%S')}-{stage[0]}.json"
    (directory / name).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(
        f"stage {stage[0]}: exit {record['exit_code']}, {record['seconds']} s, "
        f"peak tree RSS {int(str(record['peak_tree_rss_bytes'])) / 1e9:.2f} GB"
        + (" STOPPED: 4 GB LIMIT" if record["stopped_for_memory"] else "")
    )
    return int(str(record["exit_code"]))


if __name__ == "__main__":
    raise SystemExit(main())
