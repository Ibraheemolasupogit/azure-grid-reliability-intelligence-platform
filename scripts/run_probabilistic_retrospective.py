"""Supervise E04B.6 retrospective stages under memory limits (2 GB target, 4 GB hard)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from run_energy_forecasting import EXIT_MEMORY_LIMIT, supervise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("stage", choices=("preflight", "full", "verify"))
    args = parser.parse_args(argv)
    if not 1 <= args.threads <= (os.cpu_count() or 1):
        parser.error("invalid thread count")
    command = [
        sys.executable,
        "-m",
        "grid_reliability.energy.forecasting.probabilistic_experiment",
        args.stage,
        "--run",
        str(args.run),
        "--benchmark",
        str(args.benchmark),
    ]
    record = supervise(command, threads=args.threads)
    args.run.mkdir(parents=True, exist_ok=True)
    resources = args.run / "resources"
    resources.mkdir(parents=True, exist_ok=True)
    name = f"{time.strftime('%Y%m%dT%H%M%S')}-{args.stage}.json"
    (resources / name).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    exit_code = int(str(record["exit_code"]))
    print(
        f"stage {args.stage}: exit {exit_code}, {record['seconds']} s, "
        f"peak tree RSS {int(str(record['peak_tree_rss_bytes'])) / 1e9:.2f} GB"
        + (" STOPPED: 4 GB LIMIT" if record["stopped_for_memory"] else "")
    )
    return EXIT_MEMORY_LIMIT if record["stopped_for_memory"] else exit_code


if __name__ == "__main__":
    raise SystemExit(main())
