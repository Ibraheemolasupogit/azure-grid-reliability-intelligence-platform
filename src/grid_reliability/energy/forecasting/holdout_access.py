"""Controlled access to the reserved year, separate from development access.

Development code is unchanged and still refuses 2025. The only route to 2025 values is a
:class:`HoldoutGrant`, issued by :func:`open_attempt`. For the real benchmark that needs an
owner authorisation record bound to one protocol and one run receipt.

Attempts are counted in a persistent ledger outside the run directory
(:mod:`grid_reliability.energy.forecasting.holdout_ledger`).

**What this is not.** It is a deliberate-action gate that prevents accidents. It does not
authenticate the person who wrote the record, and code can still read the CSV files
directly or construct objects through private names.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.forecasting.benchmark import (
    FORECASTING_DATASETS,
    require_pinned_benchmark,
)
from grid_reliability.energy.forecasting.holdout_ledger import (
    STATUS_ERROR,
    BenchmarkLedger,
    Entry,
    benchmark_key,
    now_utc,
    write_new_json,
)
from grid_reliability.energy.forecasting.splits import (
    BENCHMARK_END,
    FIRST_TRAINING_ORIGIN,
    LAST_DEVELOPMENT_ORIGIN,
    Fold,
    ForecastOrigin,
    final_test_origins,
)
from grid_reliability.energy.provenance import MANIFEST_NAME, ProvenanceError
from grid_reliability.energy.timebase import format_utc, parse_utc

MODE_REAL = "real"
MODE_REHEARSAL = "rehearsal"
# Deliberately not an E02 consumer purpose, so no other loader accepts a fixture.
FIXTURE_PURPOSE = "invented_fixture"
QUALITY_REPORT = "quality_report.json"
AUTHORISATION_SCHEMA = "e03c-authorisation-1"
AUTHORISATION_DECISION = "AUTHORISE_SINGLE_2025_HOLDOUT_EVALUATION"
AUTHORISATION_FIELDS = (
    "schema",
    "decision",
    "authorised_by",
    "authorised_at_utc",
    "protocol_sha256",
    "receipt_sha256",
    "attempt",
    "prior_attempts_disclosed",
    "rerun_reason",
)
REPORTING_GROUPS = 12


class HoldoutAccessError(PermissionError):
    """Raised when the reserved year is requested without a valid route to it."""


# Schedule --------------------------------------------------------------------


@dataclass(frozen=True)
class FrozenFitFold(Fold):
    """One fit at the first evaluation origin, trained on explicitly listed origins."""

    training_origins: tuple[ForecastOrigin, ...] = ()

    @property
    def training(self) -> tuple[ForecastOrigin, ...]:
        return self.training_origins


@dataclass(frozen=True)
class Schedule:
    """Which origins train the single fit, and which are evaluated, grouped for reporting."""

    training_origins: tuple[ForecastOrigin, ...]
    evaluation_groups: tuple[Fold, ...]

    def __post_init__(self) -> None:
        if not self.training_origins or any(
            o.day > LAST_DEVELOPMENT_ORIGIN or o.day < FIRST_TRAINING_ORIGIN
            for o in self.training_origins
        ):
            raise HoldoutAccessError("Training origins must be eligible development origins.")
        evaluation = self.evaluation_origins
        if len(self.evaluation_groups) != REPORTING_GROUPS or any(
            not group.validation for group in self.evaluation_groups
        ):
            raise ValueError("Exactly twelve non-empty reporting groups are required.")
        if list(evaluation) != sorted(set(evaluation)) or not set(evaluation) <= set(
            final_test_origins()
        ):
            raise HoldoutAccessError("Evaluation origins must be ordered, registered origins.")

    @property
    def evaluation_origins(self) -> tuple[ForecastOrigin, ...]:
        return tuple(o for group in self.evaluation_groups for o in group.validation)

    @property
    def fit_fold(self) -> FrozenFitFold:
        return FrozenFitFold("2025-frozen-fit", self.evaluation_origins, self.training_origins)

    def record(self) -> dict[str, Any]:
        training, evaluation = self.training_origins, self.evaluation_origins
        return {
            "training_origins": [str(o.day) for o in training],
            "fit_cutoff_utc": format_utc(self.fit_fold.fit_cutoff),
            "evaluation_groups": {
                group.name: [str(o.day) for o in group.validation]
                for group in self.evaluation_groups
            },
            "training_origin_count": len(training),
            "evaluation_origin_count": len(evaluation),
        }

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> Schedule:
        def origins(days: Sequence[str]) -> tuple[ForecastOrigin, ...]:
            return tuple(ForecastOrigin(date.fromisoformat(day)) for day in days)

        groups = record["evaluation_groups"]
        return cls(
            origins(record["training_origins"]),
            tuple(Fold(name, origins(groups[name])) for name in sorted(groups)),
        )


def registered_schedule() -> Schedule:
    """Train on 2023-01-29 to 2024-12-24; evaluate 358 origins, grouped by target month."""

    count = (LAST_DEVELOPMENT_ORIGIN - FIRST_TRAINING_ORIGIN).days + 1
    training = tuple(
        ForecastOrigin(FIRST_TRAINING_ORIGIN + timedelta(days=i)) for i in range(count)
    )
    final = final_test_origins()
    groups = tuple(
        Fold(
            f"{BENCHMARK_END.year - 1}-{month:02d}",
            tuple(o for o in final if o.target_start.month == month),
        )
        for month in range(1, 13)
    )
    return Schedule(training, groups)


# Dataset identity ------------------------------------------------------------


@dataclass(frozen=True)
class DatasetIdentity:
    mode: str
    manifest_sha256: str
    quality_report_sha256: str
    dataset_sha256: dict[str, str]

    def record(self) -> dict[str, Any]:
        return {
            "manifest_sha256": self.manifest_sha256,
            "quality_report_sha256": self.quality_report_sha256,
            "dataset_sha256": self.dataset_sha256,
        }


def identify_dataset(root: Path, pinned: Mapping[str, str]) -> DatasetIdentity:
    """Classify a directory as the pinned benchmark or a marked invented fixture.

    The mode comes from the data, never from a caller's flag. Checksums read whole files
    and parse no value.
    """

    manifest_path, report_path = root / MANIFEST_NAME, root / QUALITY_REPORT
    if not manifest_path.is_file() or not report_path.is_file():
        raise ProvenanceError("A manifest and a quality report are both required.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("purpose") == FIXTURE_PURPOSE:
        mode = MODE_REHEARSAL
        checksums = {}
        for name, entry in manifest["datasets"].items():
            path = root / entry["filename"]
            digest = sha256_file(path) if path.is_file() else ""
            if digest != entry["sha256"]:
                raise ProvenanceError(f"Fixture file {name} is missing or has changed.")
            checksums[name] = digest
        if not set(FORECASTING_DATASETS) <= set(checksums):
            raise ProvenanceError("The fixture does not declare every forecasting dataset.")
        checksums = {name: checksums[name] for name in FORECASTING_DATASETS}
        # Relabelling the benchmark as a fixture must not avoid authorisation.
        every_file = {sha256_file(path) for path in root.glob("*.csv")}
        if every_file & set(pinned.values()):
            raise HoldoutAccessError("A pinned benchmark file cannot be used in a rehearsal.")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "PASSED" or report.get("manifest_sha256") != sha256_file(
            manifest_path
        ):
            raise ProvenanceError("The fixture quality report does not match its manifest.")
    else:
        mode = MODE_REAL
        checksums = require_pinned_benchmark(root)
        if checksums != dict(pinned):
            raise ProvenanceError("Dataset checksums differ from the frozen protocol.")
    return DatasetIdentity(mode, sha256_file(manifest_path), sha256_file(report_path), checksums)


# Authorisation and attempts --------------------------------------------------


def validate_authorisation(
    path: Path,
    *,
    protocol_sha256: str,
    receipt_sha256: str,
    receipt_created_at: datetime,
    prior_attempts: Sequence[str],
) -> dict[str, Any]:
    """Every field is required and must match this run exactly."""

    if not path.is_file():
        raise HoldoutAccessError(f"No authorisation record at {path}.")
    try:
        record: Any = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HoldoutAccessError("The authorisation record is not valid JSON.") from exc
    if not isinstance(record, dict) or set(record) != set(AUTHORISATION_FIELDS):
        raise HoldoutAccessError(
            "The authorisation record needs exactly: " + ", ".join(AUTHORISATION_FIELDS) + "."
        )
    expected = {
        "schema": AUTHORISATION_SCHEMA,
        "decision": AUTHORISATION_DECISION,
        "protocol_sha256": protocol_sha256,
        "receipt_sha256": receipt_sha256,
        "attempt": len(prior_attempts) + 1,
        "prior_attempts_disclosed": list(prior_attempts),
    }
    for key, value in expected.items():
        if record[key] != value or type(record[key]) is not type(value):
            raise HoldoutAccessError(f"Authorisation field '{key}' does not match this run.")
    owner = record["authorised_by"]
    if not isinstance(owner, str) or not owner.strip():
        raise HoldoutAccessError("The authorisation must name who authorised it.")
    try:
        authorised_at = parse_utc(str(record["authorised_at_utc"]))
    except ValueError as exc:
        raise HoldoutAccessError("authorised_at_utc must be a UTC timestamp.") from exc
    if authorised_at < receipt_created_at:
        raise HoldoutAccessError("An authorisation cannot predate the receipt it approves.")
    reason = record["rerun_reason"]
    if prior_attempts:
        if not isinstance(reason, str) or not reason.strip():
            raise HoldoutAccessError("A rerun needs a stated reason; all attempts are disclosed.")
    elif reason is not None:
        raise HoldoutAccessError("rerun_reason must be null for the first attempt.")
    return record


_ISSUER = object()


class HoldoutGrant:
    """Permission to read one benchmark's reserved values during one recorded attempt.

    The grant holds the benchmark's lock until :meth:`finish` records how the attempt
    ended. A finished grant no longer opens anything.
    """

    def __init__(
        self,
        issuer: object,
        mode: str,
        attempt: Path,
        key: str,
        ledger: BenchmarkLedger,
        entry: Entry,
        descriptor: int,
    ) -> None:
        if issuer is not _ISSUER:
            raise HoldoutAccessError("A holdout grant is issued only by open_attempt.")
        self.mode = mode
        self.attempt = attempt
        self.benchmark_key = key
        self.ledger_entry = entry
        self._ledger = ledger
        self._descriptor: int | None = descriptor

    @property
    def active(self) -> bool:
        return self._descriptor is not None

    def finish(self, outcome: Mapping[str, Any]) -> None:
        """Record the outcome in the persistent ledger, then release the lock."""

        if self._descriptor is None:
            raise HoldoutAccessError("This attempt has already finished.")
        try:
            write_new_json(
                self.ledger_entry.path / "outcome.json",
                {**outcome, "recorded_at_utc": now_utc()},
            )
        finally:
            self._ledger.unlock(self._descriptor)
            self._descriptor = None


def require_grant(grant: object) -> HoldoutGrant:
    if not isinstance(grant, HoldoutGrant) or not grant.active:
        raise HoldoutAccessError("Reserved-year access needs an active holdout grant.")
    return grant


def _require_known_run_attempts(run: Path, known: Sequence[str]) -> None:
    """A run directory that remembers an attempt the ledger lacks means a lost record."""

    directory = run / "attempts"
    if not directory.is_dir():
        return
    for item in sorted(directory.iterdir()):
        if item.name.startswith("."):
            continue
        try:
            claim = json.loads((item / "claim.json").read_text(encoding="utf-8"))
            identifier = claim["ledger_id"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HoldoutAccessError(f"Unreadable attempt in the run directory: {item}.") from exc
        if identifier not in known:
            raise HoldoutAccessError(
                "The run directory records an attempt that the persistent ledger does not."
            )


def open_attempt(
    run: Path,
    mode: str,
    *,
    dataset_sha256: Mapping[str, str],
    authorisation: Path | None,
    protocol_sha256: str,
    receipt_sha256: str,
    receipt_created_at: datetime,
) -> HoldoutGrant:
    """Record the attempt *before* any reserved value is read, then grant access.

    The record is made in the persistent ledger, so a new or copied run directory does not
    restart the count. An attempt is consumed even if it later fails or is interrupted.
    Refused requests (bad or missing authorisation, concurrent use) consume nothing.
    """

    if mode not in (MODE_REAL, MODE_REHEARSAL):
        raise HoldoutAccessError(f"Unknown access mode: {mode}.")
    if mode == MODE_REAL and authorisation is None:
        raise HoldoutAccessError("The real holdout needs explicit owner authorisation.")
    if mode == MODE_REHEARSAL and authorisation is not None:
        raise HoldoutAccessError("A rehearsal takes no authorisation record.")
    key = benchmark_key(dataset_sha256)
    ledger = BenchmarkLedger(mode, key)
    descriptor = ledger.lock()
    try:
        ledger.record_interrupted()
        prior = [entry.identifier for entry in ledger.entries()]
        _require_known_run_attempts(run, prior)
        record: dict[str, Any] | None = None
        if mode == MODE_REAL:
            assert authorisation is not None
            record = validate_authorisation(
                authorisation,
                protocol_sha256=protocol_sha256,
                receipt_sha256=receipt_sha256,
                receipt_created_at=receipt_created_at,
                prior_attempts=prior,
            )
        elif prior:
            raise HoldoutAccessError("This benchmark has already been evaluated once.")
        number = len(prior) + 1
        claim = {
            "attempt": number,
            "ledger_id": f"{protocol_sha256}/{number:03d}",
            "mode": mode,
            "claimed_at_utc": now_utc(),
            "benchmark_key": key,
            "dataset_sha256": dict(dataset_sha256),
            "protocol_sha256": protocol_sha256,
            "receipt_sha256": receipt_sha256,
            "run_directory": str(run.resolve()),
            "process_id": os.getpid(),
            "authorisation": record,
        }
        entry = ledger.create_entry(protocol_sha256, number, claim)
        grant = HoldoutGrant(
            _ISSUER, mode, run / "attempts" / f"{number:03d}", key, ledger, entry, descriptor
        )
    except BaseException:
        ledger.unlock(descriptor)
        raise
    try:
        grant.attempt.parent.mkdir(parents=True, exist_ok=True)
        grant.attempt.mkdir()
        write_new_json(grant.attempt / "claim.json", claim)
    except BaseException as exc:
        grant.finish({"status": STATUS_ERROR, "error": type(exc).__name__})
        raise
    return grant
