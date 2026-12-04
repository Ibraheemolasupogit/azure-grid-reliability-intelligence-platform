"""The run receipt: what the frozen fit was made from, checked again before evaluation.

The owner authorises the receipt's SHA-256, so every item recorded here is part of what is
authorised.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from grid_reliability.common.clock import utc_now
from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.forecasting import evaluation, experiment, models
from grid_reliability.energy.forecasting.holdout_access import DatasetIdentity, Schedule
from grid_reliability.energy.forecasting.supervisor_budget import (
    MEMORY_LIMIT_BYTES,
    MEMORY_TARGET_BYTES,
)
from grid_reliability.energy.provenance import ProvenanceError
from grid_reliability.energy.timebase import format_utc

RECEIPT_NAME = "receipt.json"
SCHEMA = "e03c-receipt-1"
_PACKAGE_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS = Path(__file__).resolve().parents[4] / "scripts"
SUPERVISOR_SCRIPTS = ("run_energy_forecasting.py", "run_holdout_evaluation.py")
# Environment items that must be unchanged between the fit and the evaluation.
ENVIRONMENT_KEYS = ("python", "platform", "machine", "packages", "thread_environment")


def code_hashes() -> dict[str, str]:
    """Every source file of the package, and the two supervisor scripts."""

    hashes = {
        path.relative_to(_PACKAGE_ROOT).as_posix(): sha256_file(path)
        for path in sorted(_PACKAGE_ROOT.rglob("*.py"))
    }
    hashes |= {f"scripts/{name}": sha256_file(_SCRIPTS / name) for name in SUPERVISOR_SCRIPTS}
    return hashes


def frozen_hashes(run: Path) -> dict[str, str]:
    return {
        path.relative_to(run).as_posix(): sha256_file(path)
        for path in sorted((run / "frozen").rglob("*"))
        if path.is_file()
    }


def require_pinned_packages(packages: Mapping[str, str], required: Mapping[str, str]) -> None:
    wrong = sorted(name for name, version in required.items() if packages.get(name) != version)
    if wrong:
        raise RuntimeError("Dependency versions differ from the protocol: " + ", ".join(wrong))


def build_receipt(
    run: Path,
    *,
    protocol: Mapping[str, Any],
    protocol_sha256: str,
    identity: DatasetIdentity,
    schedule: Schedule,
    declared_commit: str,
    fit_health_passed: bool,
) -> dict[str, Any]:
    environment = experiment.environment_record()
    require_pinned_packages(environment["packages"], protocol["packages"])
    return {
        "schema": SCHEMA,
        "run_id": uuid.uuid4().hex,
        "created_at_utc": format_utc(utc_now().replace(microsecond=0)),
        "mode": identity.mode,
        "protocol_sha256": protocol_sha256,
        "declared_commit": declared_commit,
        "code_sha256": code_hashes(),
        "environment": environment,
        "benchmark": {
            **identity.record(),
            "seed": protocol["benchmark"]["seed"],
            "generator_version": protocol["benchmark"]["generator_version"],
        },
        "seeds": {
            "bootstrap": evaluation.BOOTSTRAP_SEED,
            "ridge": "deterministic solver; no seed",
            "unused_boosting_random_state": models.RANDOM_STATE,
        },
        "execution_settings": {
            "worker_processes": 1,
            "thread_environment": environment["thread_environment"],
            "memory_target_bytes": MEMORY_TARGET_BYTES,
            "memory_limit_bytes": MEMORY_LIMIT_BYTES,
            "memory_limit_enforced_by": "scripts/run_holdout_evaluation.py",
            "bootstrap_resamples": evaluation.BOOTSTRAP_RESAMPLES,
        },
        "schedule": schedule.record(),
        "frozen_sha256": frozen_hashes(run),
        "fit_health_passed": fit_health_passed,
    }


def verify_receipt(
    run: Path,
    *,
    protocol: Mapping[str, Any],
    protocol_sha256: str,
    identity: DatasetIdentity,
) -> tuple[dict[str, Any], str]:
    """Refuse to evaluate if anything differs from what the fit recorded."""

    path = run / RECEIPT_NAME
    if not path.is_file():
        raise ProvenanceError("No run receipt: the frozen fit has not completed.")
    digest = sha256_file(path)
    receipt: dict[str, Any] = experiment.read_json(path)
    environment = experiment.environment_record()
    require_pinned_packages(environment["packages"], protocol["packages"])
    recorded_benchmark = {
        key: receipt["benchmark"][key]
        for key in ("manifest_sha256", "quality_report_sha256", "dataset_sha256")
    }
    checks = {
        "schema": receipt["schema"] == SCHEMA,
        "protocol": receipt["protocol_sha256"] == protocol_sha256,
        "mode": receipt["mode"] == identity.mode,
        "code": receipt["code_sha256"] == code_hashes(),
        "environment and dependencies": all(
            receipt["environment"][key] == environment[key] for key in ENVIRONMENT_KEYS
        ),
        "benchmark manifest, quality report and data": recorded_benchmark == identity.record(),
        "frozen models and statistics": receipt["frozen_sha256"] == frozen_hashes(run),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ProvenanceError("Receipt verification failed: " + "; ".join(failed) + ".")
    return receipt, digest
