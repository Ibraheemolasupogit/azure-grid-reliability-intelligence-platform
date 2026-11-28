"""Persistent record of holdout attempts, outside every run directory. Standard library.

Layout under the ledger root::

    <mode>/<benchmark key>/lock
    <mode>/<benchmark key>/<protocol sha256>/<number>/claim.json, outcome.json

Entries are keyed by benchmark and protocol. Numbers run across **all** protocols of one
benchmark, so that a new protocol version cannot silently restart the count. One operating
system lock per benchmark is held for the whole of an attempt. The system releases it if
the process dies, so a claim without an outcome and without a held lock was interrupted.

**Trust limits.** These are ordinary local files owned by the user who runs the evaluation.
Deleting or editing them, another user account or machine, or edited code defeats the
record. It prevents accidental repetition and is not evidence against deliberate
repetition. Advisory locks are not reliable on network file systems. POSIX only.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pwd
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from grid_reliability.common.clock import utc_now
from grid_reliability.energy.timebase import format_utc

STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED_CHECKS = "FAILED_PREDICTION_CHECKS"
STATUS_ERROR = "ERROR"
STATUS_INTERRUPTED = "INTERRUPTED"
STATUS_IN_PROGRESS = "IN_PROGRESS"
STATUS_UNREADABLE = "UNREADABLE"
_SHA256 = re.compile(r"[0-9a-f]{64}")
_NUMBER = re.compile(r"[0-9]{3}")


class LedgerError(PermissionError):
    """Raised when an attempt cannot be recorded safely. Access stays closed."""


def ledger_root() -> Path:
    """One fixed per-user location.

    Taken from the account database, not ``HOME``, so that a changed environment does not
    start an empty ledger. There is deliberately no option or variable to move it.
    """

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return home / ".grid-reliability" / "holdout-ledger"


def benchmark_key(dataset_sha256: Mapping[str, str]) -> str:
    """From the dataset checksums only.

    The manifest and quality report are excluded: regenerating the same benchmark changes
    their timestamps, which must not start a new count.
    """

    text = json.dumps(dict(dataset_sha256), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def now_utc() -> str:
    return format_utc(utc_now().replace(microsecond=0))


def write_new_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Create a file that must not exist, and flush it and its directory to disk."""

    with path.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    _sync_directory(path.parent)


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@dataclass(frozen=True)
class Entry:
    protocol_sha256: str
    number: int
    path: Path

    @property
    def identifier(self) -> str:
        return f"{self.protocol_sha256}/{self.number:03d}"

    def outcome(self) -> dict[str, Any] | None:
        path = self.path / "outcome.json"
        if not path.exists():
            return None
        try:
            payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            str(payload["status"])
        except (OSError, ValueError, KeyError, TypeError):
            return {"status": STATUS_UNREADABLE}
        return payload


def _visible(path: Path) -> list[Path]:
    # Hidden files such as .DS_Store are not entries.
    return sorted(p for p in path.iterdir() if not p.name.startswith("."))


class BenchmarkLedger:
    """All attempts against one benchmark in one access mode."""

    def __init__(self, mode: str, key: str) -> None:
        if not _SHA256.fullmatch(key):
            raise LedgerError("A benchmark key must be a SHA-256.")
        self.directory = ledger_root() / mode / key

    def entries(self) -> list[Entry]:
        """Oldest first. Anything unexpected closes access instead of being skipped."""

        if not self.directory.exists():
            return []
        found = []
        for protocol in _visible(self.directory):
            if protocol.name == "lock":
                continue
            if not (protocol.is_dir() and _SHA256.fullmatch(protocol.name)):
                raise LedgerError(f"Unexpected item in the attempt ledger: {protocol}.")
            for item in _visible(protocol):
                if not (item.is_dir() and _NUMBER.fullmatch(item.name)):
                    raise LedgerError(f"Unexpected item in the attempt ledger: {item}.")
                found.append(Entry(protocol.name, int(item.name), item))
        found.sort(key=lambda entry: entry.number)
        if [entry.number for entry in found] != list(range(1, len(found) + 1)):
            raise LedgerError(
                f"The attempt ledger at {self.directory} has missing or repeated numbers."
            )
        return found

    def lock(self) -> int:
        """Take the benchmark's lock without waiting; return the descriptor holding it."""

        self.directory.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.directory / "lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(descriptor)
            raise LedgerError(
                "Another holdout attempt on this benchmark is in progress, or its lock "
                "cannot be taken."
            ) from exc
        return descriptor

    @staticmethod
    def unlock(descriptor: int) -> None:
        # Closing the only descriptor releases the lock.
        os.close(descriptor)

    @contextmanager
    def locked(self) -> Iterator[None]:
        descriptor = self.lock()
        try:
            yield
        finally:
            self.unlock(descriptor)

    def record_interrupted(self) -> None:
        """Call only while holding the lock: no claim without an outcome can be running."""

        for entry in self.entries():
            if entry.outcome() is None:
                write_new_json(
                    entry.path / "outcome.json",
                    {
                        "status": STATUS_INTERRUPTED,
                        "recorded_at_utc": now_utc(),
                        "recorded_by": "later reconciliation; no outcome had been written",
                    },
                )

    def create_entry(self, protocol_sha256: str, number: int, claim: Mapping[str, Any]) -> Entry:
        """The directory alone consumes the attempt, even if writing the claim fails."""

        if not _SHA256.fullmatch(protocol_sha256):
            raise LedgerError("A protocol checksum must be a SHA-256.")
        parent = self.directory / protocol_sha256
        parent.mkdir(exist_ok=True)
        path = parent / f"{number:03d}"
        path.mkdir()
        for directory in (parent, self.directory):
            _sync_directory(directory)
        write_new_json(path / "claim.json", claim)
        return Entry(protocol_sha256, number, path)

    def history(self) -> list[dict[str, Any]]:
        """Every attempt and its status. Writes nothing."""

        entries = self.entries()
        if not entries:
            return []
        try:
            with self.locked():
                running = False
        except LedgerError:
            running = True
        result = []
        for entry in entries:
            outcome = entry.outcome()
            if outcome is None:
                latest = entry.number == len(entries)
                status = STATUS_IN_PROGRESS if running and latest else STATUS_INTERRUPTED
            else:
                status = str(outcome["status"])
            result.append(
                {
                    "id": entry.identifier,
                    "number": entry.number,
                    "protocol_sha256": entry.protocol_sha256,
                    "status": status,
                }
            )
        return result
