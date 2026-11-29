"""Run one forecasting stage under a process-tree memory limit and record resources.

Standard library only. Memory is the sum of resident sizes over the child's process tree,
sampled with ``ps``; a spike shorter than the sampling interval can be missed, and shared
pages are counted once per process. Run from a disposable copy of the repository.

The stage's process group is stopped when supervision ends, including descendants left
behind by a stage that exited by itself. A descendant that starts its own session leaves
the group and is not stopped.

Where macOS ``caffeinate`` exists, idle sleep is prevented only while the stage runs.
``seconds`` is elapsed wall-clock time; ``awake_seconds`` uses the monotonic clock, which
on macOS does not advance while the machine sleeps (closing the lid still sleeps it).

    python scripts/run_energy_forecasting.py --run DIR -- search --family ridge
"""

from __future__ import annotations

import argparse
import contextlib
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
STOP_GRACE_SECONDS = 5.0
FAILED_CLEANUP_REAP_SECONDS = 1.0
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


class CleanupError(RuntimeError):
    """Termination of a process group could not be verified."""


def live_group_members(group: int) -> list[int]:
    """Processes in ``group`` that have not exited; zombies await reaping and are not live."""

    listing = subprocess.run(
        ["ps", "-A", "-o", "pid=,pgid=,stat="], capture_output=True, text=True, check=True
    ).stdout
    rows = (line.split() for line in listing.split("\n"))
    return [
        int(row[0])
        for row in rows
        if len(row) == 3 and int(row[1]) == group and not row[2].startswith("Z")
    ]


def stop_process_group(group: int, *, grace: float | None = None) -> None:
    """SIGKILL a process group and return only once none of its members is live.

    macOS raises ``PermissionError``, not ``ProcessLookupError``, for a group whose members
    are all exiting or zombies. The same error means a real refusal if a member stays live,
    so it is accepted only after ``ps`` shows none; otherwise it is raised. If ``ps`` fails,
    ``CleanupError`` reports whether the signal was refused, with both errors in its chain.
    """

    refusal: PermissionError | None = None
    try:
        os.killpg(group, signal.SIGKILL)
    except ProcessLookupError:
        return  # The group no longer exists.
    except PermissionError as error:
        refusal = error
    deadline = time.monotonic() + (STOP_GRACE_SECONDS if grace is None else grace)
    while True:
        try:
            survivors = live_group_members(group)
        except Exception as error:
            if refusal is not None:
                error.__context__ = refusal
            signalled = "sent" if refusal is None else f"refused ({refusal})"
            raise CleanupError(
                f"Cleanup of process group {group} is unverified: SIGKILL was {signalled} "
                f"and process inspection failed ({error})"
            ) from error
        if not survivors:
            return
        if time.monotonic() >= deadline:
            if refusal is not None:
                raise refusal
            raise RuntimeError(f"Processes survived SIGKILL: {survivors}")
        time.sleep(0.05)


def stop_and_reap(process: subprocess.Popen[bytes]) -> None:
    """Stop the stage's process group and reap the stage, even if stopping fails."""

    try:
        stop_process_group(process.pid)
    except BaseException:
        # Bounded: the stage may still be running. The cleanup error is what gets reported.
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=FAILED_CLEANUP_REAP_SECONDS)
        raise
    process.wait()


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
                break
            time.sleep(SAMPLE_SECONDS)
    except BaseException as failure:
        try:
            stop_and_reap(process)
        except BaseException as cleanup_failure:
            # Both are reported with their own tracebacks; neither replaces the other.
            raise BaseExceptionGroup(
                "Supervision failed, and so did process-group cleanup", [failure, cleanup_failure]
            ) from None
        raise
    # Also after a normal exit: descendants may have outlived the stage.
    try:
        stop_and_reap(process)
    except BaseException as cleanup_failure:
        if exceeded:
            cleanup_failure.add_note(f"The stage was being stopped for exceeding {limit} bytes.")
        raise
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
