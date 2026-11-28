"""Run one forecasting stage under a process-tree memory limit and record resources.

Standard library only. Memory is the sum of resident sizes over the child's process tree,
sampled with ``ps``; a spike shorter than the sampling interval can be missed, and shared
pages are counted once per process. Run from a disposable copy of the repository.

Where macOS ``caffeinate`` exists, idle sleep is prevented only while the stage runs.
``seconds`` is elapsed wall-clock time; ``awake_seconds`` uses the monotonic clock, which
on macOS does not advance while the machine sleeps (closing the lid still sleeps it).

    python scripts/run_energy_forecasting.py --run DIR -- search --family ridge
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

LIMIT_BYTES = 4_000_000_000
TARGET_BYTES = 2_000_000_000
SAMPLE_SECONDS = 0.25
EXIT_MEMORY_LIMIT = 9
THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def tree_rss_bytes(root: int, listing: str) -> int:
    """Total RSS of ``root`` and its descendants from ``ps -o pid=,ppid=,rss=`` output."""

    children: dict[int, list[int]] = {}
    resident: dict[int, int] = {}
    for line in listing.split("\n"):
        parts = line.split()
        if len(parts) != 3:
            continue
        pid, parent, kilobytes = (int(value) for value in parts)
        children.setdefault(parent, []).append(pid)
        resident[pid] = kilobytes * 1024
    total, pending = 0, [root]
    while pending:
        pid = pending.pop()
        total += resident.get(pid, 0)
        pending.extend(children.get(pid, []))
    return total


def supervise(command: list[str], *, threads: int, limit: int = LIMIT_BYTES) -> dict[str, object]:
    environment = {**os.environ, **{name: str(threads) for name in THREAD_VARIABLES}}
    started, awake_started = time.time(), time.monotonic()
    # A new session, so the whole tree can be stopped together.
    process = subprocess.Popen(command, env=environment, start_new_session=True)
    caffeinate = shutil.which("caffeinate")
    if caffeinate:
        # Exits by itself when the stage does.
        subprocess.Popen([caffeinate, "-i", "-w", str(process.pid)])
    peak, samples, exceeded = 0, 0, False
    try:
        while process.poll() is None:
            listing = subprocess.run(
                ["ps", "-A", "-o", "pid=,ppid=,rss="], capture_output=True, text=True, check=True
            ).stdout
            used = tree_rss_bytes(process.pid, listing)
            peak, samples = max(peak, used), samples + 1
            if used > limit:
                exceeded = True
                os.killpg(process.pid, signal.SIGKILL)
                break
            time.sleep(SAMPLE_SECONDS)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
    return {
        "command": command,
        "seconds": round(time.time() - started, 1),
        "awake_seconds": round(time.monotonic() - awake_started, 1),
        "idle_sleep_prevented": caffeinate is not None,
        "peak_tree_rss_bytes": peak,
        "memory_samples": samples,
        "limit_bytes": limit,
        "above_target": peak > TARGET_BYTES,
        "stopped_for_memory": exceeded,
        "threads": threads,
        "worker_processes": 1,
        "exit_code": EXIT_MEMORY_LIMIT if exceeded else process.returncode,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("stage", nargs=argparse.REMAINDER, help="-- STAGE [stage options]")
    args = parser.parse_args(argv)
    stage = args.stage[1:] if args.stage[:1] == ["--"] else args.stage
    if not stage or not 1 <= args.threads <= (os.cpu_count() or 1):
        parser.error("give a stage after -- and a valid thread count")
    command = [
        sys.executable,
        "-m",
        "grid_reliability.energy.forecasting.experiment",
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
