"""Authorisation, attempts, dataset identity and the registered schedule.

Standard library only, so these safeguards are tested without the forecasting extra.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from holdout_support import tiny_schedule, write_tiny_fixture
from support import REPOSITORY_ROOT

from grid_reliability.energy.forecasting import holdout_access as access
from grid_reliability.energy.forecasting import holdout_ledger as ledger_module
from grid_reliability.energy.forecasting.splits import (
    LAST_DEVELOPMENT_ORIGIN,
    Fold,
    ForecastOrigin,
    final_test_origins,
)
from grid_reliability.energy.provenance import ProvenanceError
from grid_reliability.energy.timebase import parse_utc

PROTOCOL, RECEIPT = "a" * 64, "b" * 64
CREATED = parse_utc("2026-01-01T00:00:00Z")
# Invented checksums standing for one benchmark.
BENCHMARK = {"demand": "1" * 64, "network_topology": "2" * 64}
# Captured before any test replaces it.
DEFAULT_LEDGER_ROOT = ledger_module.ledger_root
# Pinned checksums that match no fixture file.
UNRELATED = {name: "0" * 64 for name in ("network_topology", "demand")}


def _record(**changes: Any) -> dict[str, Any]:
    """An invented authorisation for tests. It authorises nothing real."""

    return {
        "schema": access.AUTHORISATION_SCHEMA,
        "decision": access.AUTHORISATION_DECISION,
        "authorised_by": "TEST FIXTURE ONLY",
        "authorised_at_utc": "2026-01-02T00:00:00Z",
        "protocol_sha256": PROTOCOL,
        "receipt_sha256": RECEIPT,
        "attempt": 1,
        "prior_attempts_disclosed": [],
        "rerun_reason": None,
        **changes,
    }


def _write(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _open(
    run: Path,
    authorisation: Path | None,
    mode: str = access.MODE_REAL,
    *,
    dataset: dict[str, str] = BENCHMARK,
    protocol: str = PROTOCOL,
) -> Any:
    return access.open_attempt(
        run,
        mode,
        dataset_sha256=dataset,
        authorisation=authorisation,
        protocol_sha256=protocol,
        receipt_sha256=RECEIPT,
        receipt_created_at=CREATED,
    )


def _ledger(
    mode: str = access.MODE_REAL, dataset: dict[str, str] = BENCHMARK
) -> ledger_module.BenchmarkLedger:
    return ledger_module.BenchmarkLedger(mode, ledger_module.benchmark_key(dataset))


def _statuses(mode: str = access.MODE_REAL) -> list[str]:
    return [item["status"] for item in _ledger(mode).history()]


def test_the_registered_schedule_matches_the_frozen_boundaries() -> None:
    schedule = access.registered_schedule()
    training = schedule.training_origins
    assert (training[0].day, training[-1].day) == (date(2023, 1, 29), LAST_DEVELOPMENT_ORIGIN)
    assert len(training) == 696
    assert schedule.evaluation_origins == final_test_origins()
    assert len(schedule.evaluation_origins) == 358
    assert [g.name for g in schedule.evaluation_groups] == [f"2025-{m:02d}" for m in range(1, 13)]
    fold = schedule.fit_fold
    assert fold.fit_cutoff == parse_utc("2024-12-31T06:00:00Z")
    # The six origins after the last development origin are deliberately not trained on.
    assert fold.training == training
    assert access.Schedule.from_record(schedule.record()) == schedule


@pytest.mark.parametrize("day", [date(2024, 12, 25), date(2025, 1, 1), date(2023, 1, 28)])
def test_a_schedule_cannot_train_outside_eligible_development_origins(day: date) -> None:
    good = tiny_schedule()
    with pytest.raises(access.HoldoutAccessError, match="eligible development"):
        access.Schedule((*good.training_origins, ForecastOrigin(day)), good.evaluation_groups)


def test_a_schedule_cannot_evaluate_a_development_origin() -> None:
    good = tiny_schedule()
    bad = Fold("tiny-00", (ForecastOrigin(date(2024, 12, 1)),))
    with pytest.raises(access.HoldoutAccessError, match="registered origins"):
        access.Schedule(good.training_origins, (bad, *good.evaluation_groups[1:]))


def test_a_grant_cannot_be_constructed_directly() -> None:
    with pytest.raises(access.HoldoutAccessError, match="only by open_attempt"):
        access.HoldoutGrant(
            object(),
            access.MODE_REAL,
            Path("x"),
            "0" * 64,
            _ledger(),
            None,
            0,  # type: ignore[arg-type]
        )
    for value in (None, True, object()):
        with pytest.raises(access.HoldoutAccessError, match="active holdout grant"):
            access.require_grant(value)


def test_a_finished_grant_opens_nothing(tmp_path: Path) -> None:
    grant = _open(tmp_path, None, access.MODE_REHEARSAL)
    assert access.require_grant(grant) is grant
    grant.finish({"status": ledger_module.STATUS_COMPLETED})
    with pytest.raises(access.HoldoutAccessError, match="active holdout grant"):
        access.require_grant(grant)
    with pytest.raises(access.HoldoutAccessError, match="already finished"):
        grant.finish({"status": ledger_module.STATUS_ERROR})
    assert _statuses(access.MODE_REHEARSAL) == ["COMPLETED"]


def test_the_real_holdout_is_closed_without_authorisation(tmp_path: Path) -> None:
    with pytest.raises(access.HoldoutAccessError, match="explicit owner authorisation"):
        _open(tmp_path, None)
    with pytest.raises(access.HoldoutAccessError, match="No authorisation record"):
        _open(tmp_path, tmp_path / "absent.json")
    assert _ledger().entries() == []
    assert not (tmp_path / "attempts").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"schema": "other"},
        {"decision": "yes"},
        {"authorised_by": "  "},
        {"authorised_by": None},
        {"authorised_at_utc": "tomorrow"},
        {"authorised_at_utc": "2025-12-31T23:59:59Z"},
        {"protocol_sha256": "c" * 64},
        {"receipt_sha256": "c" * 64},
        {"attempt": 2},
        {"attempt": True},
        {"prior_attempts_disclosed": ["001"]},
        {"rerun_reason": "first attempts need none"},
        {"unexpected": 1},
    ],
)
def test_any_mismatched_authorisation_is_refused(tmp_path: Path, changes: dict[str, Any]) -> None:
    path = _write(tmp_path / "auth.json", _record(**changes))
    with pytest.raises(access.HoldoutAccessError):
        _open(tmp_path / "run", path)
    # A refused request is not an attempt, and does not leave the benchmark locked.
    assert _ledger().entries() == []
    _open(tmp_path / "run", _write(tmp_path / "good.json", _record()))


@pytest.mark.parametrize("payload", ["{not json", "[]", json.dumps({"decision": "x"})])
def test_malformed_authorisation_files_are_refused(tmp_path: Path, payload: str) -> None:
    path = tmp_path / "auth.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(access.HoldoutAccessError):
        _open(tmp_path / "run", path)


def test_an_authorisation_is_good_for_one_attempt_and_reruns_are_disclosed(
    tmp_path: Path,
) -> None:
    run = tmp_path / "run"
    first = _write(tmp_path / "first.json", _record())
    grant = _open(run, first)
    claim = json.loads((grant.attempt / "claim.json").read_text())
    assert claim["authorisation"]["authorised_by"] == "TEST FIXTURE ONLY"
    assert claim["receipt_sha256"] == RECEIPT
    assert claim == json.loads((grant.ledger_entry.path / "claim.json").read_text())
    grant.finish({"status": ledger_module.STATUS_FAILED_CHECKS})
    # A failed attempt is consumed.
    with pytest.raises(access.HoldoutAccessError, match="'attempt'"):
        _open(run, first)
    disclosed = [f"{PROTOCOL}/001"]
    silent = _record(attempt=2, prior_attempts_disclosed=disclosed)
    with pytest.raises(access.HoldoutAccessError, match="stated reason"):
        _open(run, _write(tmp_path / "silent.json", silent))
    undisclosed = _record(attempt=2, rerun_reason="defect")
    with pytest.raises(access.HoldoutAccessError, match="prior_attempts_disclosed"):
        _open(run, _write(tmp_path / "undisclosed.json", undisclosed))
    _open(run, _write(tmp_path / "second.json", {**silent, "rerun_reason": "defect"})).finish(
        {"status": ledger_module.STATUS_COMPLETED}
    )
    assert _statuses() == ["FAILED_PREDICTION_CHECKS", "COMPLETED"]


def test_a_rehearsal_runs_once_and_takes_no_authorisation(tmp_path: Path) -> None:
    with pytest.raises(access.HoldoutAccessError, match="takes no authorisation"):
        _open(tmp_path, _write(tmp_path / "a.json", _record()), access.MODE_REHEARSAL)
    _open(tmp_path, None, access.MODE_REHEARSAL).finish({"status": "COMPLETED"})
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        _open(tmp_path, None, access.MODE_REHEARSAL)
    with pytest.raises(access.HoldoutAccessError, match="Unknown access mode"):
        _open(tmp_path / "other", None, "development")


# Persistent attempt ledger ---------------------------------------------------


def test_the_ledger_lives_outside_the_repository_and_ignores_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    default = DEFAULT_LEDGER_ROOT()
    assert default.is_absolute() and default.name == "holdout-ledger"
    assert not default.is_relative_to(REPOSITORY_ROOT)
    monkeypatch.setenv("HOME", "/nonexistent/other-home")
    assert DEFAULT_LEDGER_ROOT() == default


def test_entries_are_keyed_by_benchmark_then_protocol(tmp_path: Path) -> None:
    grant = _open(tmp_path / "run", _write(tmp_path / "a.json", _record()))
    relative = grant.ledger_entry.path.relative_to(ledger_module.ledger_root())
    assert relative.parts == ("real", ledger_module.benchmark_key(BENCHMARK), PROTOCOL, "001")
    assert not grant.ledger_entry.path.is_relative_to(tmp_path / "run")
    # Order of the checksums does not matter; the values do.
    assert ledger_module.benchmark_key(dict(reversed(BENCHMARK.items()))) == grant.benchmark_key
    assert ledger_module.benchmark_key({**BENCHMARK, "demand": "3" * 64}) != grant.benchmark_key


@pytest.mark.parametrize("mode", [access.MODE_REAL, access.MODE_REHEARSAL])
def test_a_new_run_directory_cannot_repeat_an_attempt(tmp_path: Path, mode: str) -> None:
    authorisation = _write(tmp_path / "a.json", _record()) if mode == access.MODE_REAL else None
    _open(tmp_path / "first", authorisation, mode).finish({"status": "COMPLETED"})
    with pytest.raises(access.HoldoutAccessError):
        _open(tmp_path / "second", authorisation, mode)
    assert not (tmp_path / "second" / "attempts").exists()
    assert len(_ledger(mode).entries()) == 1


def test_a_new_protocol_version_does_not_restart_the_count(tmp_path: Path) -> None:
    first = _write(tmp_path / "a.json", _record())
    _open(tmp_path / "first", first).finish({"status": "FAILED_PREDICTION_CHECKS"})
    other = "c" * 64
    fresh = _write(tmp_path / "fresh.json", _record(protocol_sha256=other))
    with pytest.raises(access.HoldoutAccessError, match="'attempt'"):
        _open(tmp_path / "second", fresh, protocol=other)
    disclosed = _record(
        protocol_sha256=other,
        attempt=2,
        prior_attempts_disclosed=[f"{PROTOCOL}/001"],
        rerun_reason="new protocol version",
    )
    grant = _open(tmp_path / "second", _write(tmp_path / "b.json", disclosed), protocol=other)
    assert grant.ledger_entry.identifier == f"{other}/002"


def test_a_rehearsal_is_not_repeatable_under_a_new_protocol(tmp_path: Path) -> None:
    _open(tmp_path / "a", None, access.MODE_REHEARSAL).finish({"status": "COMPLETED"})
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        _open(tmp_path / "b", None, access.MODE_REHEARSAL, protocol="c" * 64)


def test_other_benchmarks_and_modes_are_counted_separately(tmp_path: Path) -> None:
    _open(tmp_path / "a", None, access.MODE_REHEARSAL).finish({"status": "COMPLETED"})
    _open(tmp_path / "b", None, access.MODE_REHEARSAL, dataset={"demand": "9" * 64})
    _open(tmp_path / "c", _write(tmp_path / "a.json", _record()))


# One process that claims an attempt on the real route, reports, then waits to be told to
# finish. Invented checksums and a test-only ledger and authorisation.
_CHILD = """
import json, sys, time
from pathlib import Path
from grid_reliability.energy.forecasting import holdout_access as access
from grid_reliability.energy.forecasting import holdout_ledger
from grid_reliability.energy.timebase import parse_utc

ledger, run, authorisation, signals, name = map(str, sys.argv[1:6])
dataset = json.loads(sys.argv[6])
holdout_ledger.ledger_root = lambda: Path(ledger)
signals = Path(signals)
(signals / f"ready-{name}").touch()
while not (signals / "go").exists():
    time.sleep(0.005)
try:
    grant = access.open_attempt(
        Path(run), access.MODE_REAL, dataset_sha256=dataset,
        authorisation=Path(authorisation), protocol_sha256="a" * 64,
        receipt_sha256="b" * 64, receipt_created_at=parse_utc("2026-01-01T00:00:00Z"))
except PermissionError as exc:
    print(f"REFUSED {exc}", flush=True)
else:
    print("CLAIMED", flush=True)
    while not (signals / "finish").exists():
        time.sleep(0.01)
    grant.finish({"status": "COMPLETED"})
"""


@pytest.fixture
def spawn(tmp_path: Path) -> Iterator[Any]:
    signals = tmp_path / "signals"
    signals.mkdir()
    authorisation = _write(tmp_path / "shared.json", _record())
    processes: list[subprocess.Popen[str]] = []

    def start(name: str) -> subprocess.Popen[str]:
        arguments = [ledger_module.ledger_root(), tmp_path / f"run-{name}", authorisation]
        process = subprocess.Popen(
            [sys.executable, "-c", _CHILD, *map(str, arguments), str(signals), name,
             json.dumps(BENCHMARK)],
            env={**os.environ, "PYTHONPATH": str(REPOSITORY_ROOT / "src")},
            stdout=subprocess.PIPE,
            text=True,
        )  # fmt: skip
        processes.append(process)
        deadline = time.monotonic() + 30
        while not (signals / f"ready-{name}").exists():
            assert process.poll() is None and time.monotonic() < deadline
            time.sleep(0.01)
        return process

    yield start, signals
    for process in processes:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=30)


def _first_line(process: subprocess.Popen[str]) -> str:
    assert process.stdout is not None
    return process.stdout.readline().strip()


def test_concurrent_attempts_give_exactly_one_claim(spawn: Any) -> None:
    start, signals = spawn
    processes = [start(str(n)) for n in range(6)]
    (signals / "go").touch()  # All six are waiting; release them together.
    lines = [_first_line(p) for p in processes]
    assert sum(line == "CLAIMED" for line in lines) == 1, lines
    assert sum(line.startswith("REFUSED") for line in lines) == 5, lines
    assert _statuses() == ["IN_PROGRESS"]
    (signals / "finish").touch()
    for process in processes:
        assert process.wait(timeout=30) == 0
    assert _statuses() == ["COMPLETED"]


def test_a_running_attempt_blocks_even_a_correctly_numbered_rerun(
    tmp_path: Path, spawn: Any
) -> None:
    start, signals = spawn
    process = start("holder")
    (signals / "go").touch()
    assert _first_line(process) == "CLAIMED"
    rerun = _record(
        attempt=2, prior_attempts_disclosed=[f"{PROTOCOL}/001"], rerun_reason="impatience"
    )
    with pytest.raises(PermissionError, match="in progress"):
        _open(tmp_path / "second", _write(tmp_path / "rerun.json", rerun))
    assert len(_ledger().entries()) == 1


def test_a_killed_attempt_is_recorded_as_interrupted_and_stays_consumed(
    tmp_path: Path, spawn: Any
) -> None:
    start, signals = spawn
    process = start("victim")
    (signals / "go").touch()
    assert _first_line(process) == "CLAIMED"
    os.kill(process.pid, signal.SIGKILL)  # As the memory supervisor would: no cleanup runs.
    process.wait(timeout=30)
    (entry,) = _ledger().entries()
    assert entry.outcome() is None
    assert _statuses() == ["INTERRUPTED"]
    assert entry.outcome() is None  # Reading the history writes nothing.
    with pytest.raises(access.HoldoutAccessError, match="'attempt'"):
        _open(tmp_path / "again", _write(tmp_path / "again.json", _record()))
    # The next request records the interruption, even though it was itself refused.
    outcome = entry.outcome()
    assert outcome is not None and outcome["status"] == "INTERRUPTED"
    rerun = _record(attempt=2, prior_attempts_disclosed=[entry.identifier], rerun_reason="killed")
    _open(tmp_path / "again", _write(tmp_path / "rerun.json", rerun))


def _consume(tmp_path: Path) -> ledger_module.Entry:
    grant = _open(tmp_path / "run", None, access.MODE_REHEARSAL)
    grant.finish({"status": "COMPLETED"})
    entry: ledger_module.Entry = grant.ledger_entry
    return entry


def test_a_claim_lost_in_a_crash_still_consumes_the_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*args: object) -> None:
        raise OSError("power")

    with monkeypatch.context() as broken:
        broken.setattr(ledger_module, "write_new_json", crash)
        with pytest.raises(OSError, match="power"):
            _open(tmp_path / "run", None, access.MODE_REHEARSAL)
    assert _statuses(access.MODE_REHEARSAL) == ["INTERRUPTED"]
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        _open(tmp_path / "next", None, access.MODE_REHEARSAL)


def test_a_failure_after_the_claim_is_recorded_as_an_error(tmp_path: Path) -> None:
    not_a_directory = tmp_path / "run"
    not_a_directory.write_text("", encoding="utf-8")
    with pytest.raises(OSError):
        _open(not_a_directory, None, access.MODE_REHEARSAL)
    assert _statuses(access.MODE_REHEARSAL) == ["ERROR"]


def test_an_unreadable_outcome_still_counts(tmp_path: Path) -> None:
    (_consume(tmp_path).path / "outcome.json").write_text("{", encoding="utf-8")
    assert _statuses(access.MODE_REHEARSAL) == ["UNREADABLE"]
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        _open(tmp_path / "next", None, access.MODE_REHEARSAL)


@pytest.mark.parametrize("stray", ["notes.txt", "a" * 64 + "/extra"])
def test_unexpected_ledger_content_closes_access(tmp_path: Path, stray: str) -> None:
    directory = _consume(tmp_path).path.parents[1]
    (directory / ".DS_Store").write_text("", encoding="utf-8")  # Hidden files are ignored.
    assert len(_ledger(access.MODE_REHEARSAL).entries()) == 1
    (directory / stray).write_text("", encoding="utf-8")
    with pytest.raises(ledger_module.LedgerError, match="Unexpected item"):
        _open(tmp_path / "next", None, access.MODE_REHEARSAL)


def test_a_removed_entry_closes_access(tmp_path: Path) -> None:
    path = _consume(tmp_path).path
    path.rename(path.with_name("002"))
    with pytest.raises(ledger_module.LedgerError, match="missing or repeated"):
        _open(tmp_path / "next", None, access.MODE_REHEARSAL)


def test_a_run_directory_that_remembers_a_lost_attempt_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _consume(tmp_path)
    monkeypatch.setattr(ledger_module, "ledger_root", lambda: tmp_path / "emptied-ledger")
    with pytest.raises(access.HoldoutAccessError, match="persistent ledger does not"):
        _open(tmp_path / "run", None, access.MODE_REHEARSAL)


def test_an_unusable_ledger_keeps_access_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setattr(ledger_module, "ledger_root", lambda: blocked)
    with pytest.raises(OSError):
        _open(tmp_path / "run", None, access.MODE_REHEARSAL)
    assert not (tmp_path / "run" / "attempts").exists()


def test_a_benchmark_without_attempts_has_an_empty_history_and_no_files() -> None:
    assert _ledger().history() == []
    assert not _ledger().directory.exists()
    with pytest.raises(ledger_module.LedgerError, match="SHA-256"):
        ledger_module.BenchmarkLedger(access.MODE_REAL, "../elsewhere")


@pytest.fixture(scope="module")
def fixture_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_tiny_fixture(tmp_path_factory.mktemp("identity"))


def test_a_marked_invented_fixture_is_a_rehearsal(fixture_root: Path) -> None:
    identity = access.identify_dataset(fixture_root, UNRELATED)
    assert identity.mode == access.MODE_REHEARSAL
    assert len(identity.dataset_sha256) == 4


def test_a_pinned_file_cannot_be_relabelled_as_a_fixture(fixture_root: Path) -> None:
    actual = access.identify_dataset(fixture_root, UNRELATED).dataset_sha256
    # One shared file is enough, so that editing the others does not avoid authorisation.
    pinned = {**UNRELATED, "demand": actual["demand"]}
    with pytest.raises(access.HoldoutAccessError, match="cannot be used in a rehearsal"):
        access.identify_dataset(fixture_root, pinned)


def test_other_datasets_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ProvenanceError, match="both required"):
        access.identify_dataset(tmp_path, UNRELATED)
    _write(tmp_path / "manifest.json", {"purpose": "analytical_benchmark"})
    _write(tmp_path / "quality_report.json", {"status": "PASSED"})
    # Even a dataset that passes the E03B pin must match the protocol's checksums.
    monkeypatch.setattr(access, "require_pinned_benchmark", lambda root: {"demand": "1" * 64})
    with pytest.raises(ProvenanceError, match="differ from the frozen protocol"):
        access.identify_dataset(tmp_path, UNRELATED)
    monkeypatch.setattr(access, "require_pinned_benchmark", lambda root: dict(UNRELATED))
    assert access.identify_dataset(tmp_path, UNRELATED).mode == access.MODE_REAL


def test_a_changed_fixture_is_refused(tmp_path: Path) -> None:
    root = write_tiny_fixture(tmp_path / "changed")
    with (root / "demand.csv").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    with pytest.raises(ProvenanceError, match="has changed"):
        access.identify_dataset(root, UNRELATED)


def test_timestamps_compare_as_instants() -> None:
    assert isinstance(CREATED, datetime) and CREATED.tzinfo is not None
