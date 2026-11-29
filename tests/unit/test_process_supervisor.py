"""E03-M1: process-group termination by the memory supervisor (standard library only)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))
import run_energy_forecasting as supervisor

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX process groups")

SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]
# Starts a long-lived child, writes its PID, then stays or exits as told.
PARENT = (
    "import pathlib, subprocess, sys, time\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
    "pathlib.Path(sys.argv[1]).write_text(str(child.pid))\n"
    "time.sleep(float(sys.argv[2]))\n"
    "sys.exit(int(sys.argv[3]))\n"
)


@pytest.fixture
def sleeper() -> Iterator[subprocess.Popen[bytes]]:
    process = subprocess.Popen(SLEEP, start_new_session=True)
    yield process
    process.kill()
    process.wait()


def assert_gone(pid: int) -> None:
    """The process has exited; an orphan may stay a zombie until init reaps it."""

    deadline = time.monotonic() + 5
    while True:
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False
        ).stdout.strip()
        if not state or state.startswith("Z"):
            return
        assert time.monotonic() < deadline, f"process {pid} is still running: {state}"
        time.sleep(0.05)


def refuse(group: int, signal_number: int) -> None:
    raise PermissionError(1, "Operation not permitted")


@pytest.mark.parametrize("code", [0, 3])
def test_a_normal_exit_keeps_its_code_and_resource_record(code: int) -> None:
    record = supervisor.supervise(
        [sys.executable, "-c", f"import time; time.sleep(0.6); raise SystemExit({code})"],
        threads=1,
    )
    assert record["exit_code"] == code
    assert not record["stopped_for_memory"]
    assert int(str(record["memory_samples"])) > 0
    assert int(str(record["peak_tree_rss_bytes"])) > 0


def test_repeated_memory_stops_always_return_a_record() -> None:
    # The unfixed supervisor failed intermittently here; the mocked tests below are the
    # deterministic coverage.
    for _ in range(20):
        record = supervisor.supervise(SLEEP, threads=1, limit=1)
        assert record["exit_code"] == supervisor.EXIT_MEMORY_LIMIT
        assert record["stopped_for_memory"]


def test_a_memory_stop_kills_descendants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pidfile = tmp_path / "child.pid"
    measure = supervisor.tree_rss_bytes

    def over_limit_once_the_child_exists(root: int, listing: str) -> int:
        used = measure(root, listing)
        return used if pidfile.is_file() and pidfile.read_text() else 0

    monkeypatch.setattr(supervisor, "tree_rss_bytes", over_limit_once_the_child_exists)
    record = supervisor.supervise(
        [sys.executable, "-c", PARENT, str(pidfile), "30", "0"], threads=1, limit=1
    )
    assert record["exit_code"] == supervisor.EXIT_MEMORY_LIMIT
    assert_gone(int(pidfile.read_text()))


@pytest.mark.parametrize("code", [0, 3])
def test_descendants_of_an_exited_stage_are_stopped(tmp_path: Path, code: int) -> None:
    pidfile = tmp_path / "child.pid"
    record = supervisor.supervise(
        [sys.executable, "-c", PARENT, str(pidfile), "0", str(code)], threads=1
    )
    assert record["exit_code"] == code
    assert_gone(int(pidfile.read_text()))


def test_a_group_holding_only_a_zombie_counts_as_stopped() -> None:
    # The real race, unmocked: on macOS killpg raises PermissionError here.
    process = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while supervisor.live_group_members(process.pid):
            assert time.monotonic() < deadline
            time.sleep(0.05)
        supervisor.stop_process_group(process.pid)
    finally:
        process.wait()
    supervisor.stop_process_group(process.pid)  # Reaped: the group no longer exists.


def test_a_refusal_while_the_group_is_exiting_is_not_an_error(
    sleeper: subprocess.Popen[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse_while_exiting(group: int, signal_number: int) -> None:
        sleeper.kill()
        refuse(group, signal_number)

    monkeypatch.setattr(supervisor.os, "killpg", refuse_while_exiting)
    supervisor.stop_process_group(sleeper.pid)
    assert sleeper.wait(timeout=5) == -signal.SIGKILL


def test_a_refusal_with_a_live_member_is_raised(
    sleeper: subprocess.Popen[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervisor.os, "killpg", refuse)
    with pytest.raises(PermissionError):
        supervisor.stop_process_group(sleeper.pid, grace=0.3)
    assert sleeper.poll() is None


def test_a_survivor_of_a_delivered_signal_is_an_error(
    sleeper: subprocess.Popen[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervisor.os, "killpg", lambda group, signal_number: None)
    with pytest.raises(RuntimeError, match="survived SIGKILL"):
        supervisor.stop_process_group(sleeper.pid, grace=0.3)


def test_supervise_raises_a_genuine_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    real_killpg, real_stop = os.killpg, supervisor.stop_process_group
    groups: list[int] = []

    def short_grace(group: int) -> None:
        groups.append(group)
        real_stop(group, grace=0.3)

    monkeypatch.setattr(supervisor.os, "killpg", refuse)
    monkeypatch.setattr(supervisor, "stop_process_group", short_grace)
    try:
        with pytest.raises(PermissionError):
            supervisor.supervise(SLEEP, threads=1, limit=1)
    finally:
        for group in groups:
            real_killpg(group, signal.SIGKILL)
            os.waitpid(group, 0)


MONITORING = "pid=,ppid=,rss="
VERIFICATION = "pid=,pgid=,stat="


def break_ps(monkeypatch: pytest.MonkeyPatch, *columns: str) -> None:
    """Make only the supervisor's ``ps`` calls for these columns fail."""

    run = subprocess.run

    def failing(command: list[str], **options: object) -> object:
        if command[0] == "ps" and command[-1] in columns:
            raise subprocess.CalledProcessError(1, command)
        return run(command, **options)  # type: ignore[call-overload]

    monkeypatch.setattr(supervisor.subprocess, "run", failing)


@pytest.fixture
def stages(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[subprocess.Popen[bytes]]]:
    """The processes ``supervise`` hands to cleanup; any left behind are removed."""

    seen: list[subprocess.Popen[bytes]] = []
    stop_and_reap = supervisor.stop_and_reap

    def record(process: subprocess.Popen[bytes]) -> None:
        seen.append(process)
        stop_and_reap(process)

    monkeypatch.setattr(supervisor, "stop_and_reap", record)
    yield seen
    for process in seen:
        process.kill()
        process.wait()


def test_a_monitoring_failure_stops_the_group_and_keeps_its_error(
    monkeypatch: pytest.MonkeyPatch, stages: list[subprocess.Popen[bytes]]
) -> None:
    break_ps(monkeypatch, MONITORING)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        supervisor.supervise(SLEEP, threads=1)
    assert caught.value.cmd[-1] == MONITORING
    assert stages[0].returncode == -signal.SIGKILL


def test_a_total_ps_failure_reports_both_errors_after_killing_the_group(
    monkeypatch: pytest.MonkeyPatch, stages: list[subprocess.Popen[bytes]]
) -> None:
    break_ps(monkeypatch, MONITORING, VERIFICATION)
    with pytest.raises(ExceptionGroup) as caught:
        supervisor.supervise(SLEEP, threads=1)
    original, cleanup = caught.value.exceptions
    assert isinstance(original, subprocess.CalledProcessError)
    assert original.cmd[-1] == MONITORING
    assert isinstance(cleanup, supervisor.CleanupError)
    assert "unverified: SIGKILL was sent" in str(cleanup)
    assert isinstance(cleanup.__cause__, subprocess.CalledProcessError)
    assert stages[0].returncode == -signal.SIGKILL


def test_unverified_cleanup_of_a_memory_stop_returns_no_record(
    monkeypatch: pytest.MonkeyPatch, stages: list[subprocess.Popen[bytes]]
) -> None:
    break_ps(monkeypatch, VERIFICATION)
    with pytest.raises(supervisor.CleanupError, match="unverified") as caught:
        supervisor.supervise(SLEEP, threads=1, limit=1)
    assert "exceeding 1 bytes" in caught.value.__notes__[0]
    assert stages[0].returncode == -signal.SIGKILL


def test_a_refusal_survives_a_verification_failure(
    sleeper: subprocess.Popen[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervisor.os, "killpg", refuse)
    break_ps(monkeypatch, VERIFICATION)
    with pytest.raises(supervisor.CleanupError, match="SIGKILL was refused") as caught:
        supervisor.stop_process_group(sleeper.pid)
    assert caught.value.__cause__ is not None
    assert isinstance(caught.value.__cause__.__context__, PermissionError)
    assert sleeper.poll() is None


@pytest.mark.parametrize(
    ("broken", "cleanup_type"),
    [((MONITORING,), PermissionError), ((MONITORING, VERIFICATION), supervisor.CleanupError)],
)
def test_a_refused_cleanup_after_a_monitoring_failure_is_reported(
    broken: tuple[str, ...],
    cleanup_type: type[Exception],
    monkeypatch: pytest.MonkeyPatch,
    stages: list[subprocess.Popen[bytes]],
) -> None:
    monkeypatch.setattr(supervisor, "STOP_GRACE_SECONDS", 0.3)
    monkeypatch.setattr(supervisor, "FAILED_CLEANUP_REAP_SECONDS", 0.1)
    monkeypatch.setattr(supervisor.os, "killpg", refuse)
    break_ps(monkeypatch, *broken)
    with pytest.raises(ExceptionGroup) as caught:
        supervisor.supervise(SLEEP, threads=1)  # Must return although the stage still runs.
    original, cleanup = caught.value.exceptions
    assert isinstance(original, subprocess.CalledProcessError)
    assert isinstance(cleanup, cleanup_type)
    assert stages[0].poll() is None
