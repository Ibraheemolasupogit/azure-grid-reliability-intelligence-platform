"""E04B retrospective evidence receipt (E03 benchmark only; no E04C bytes)."""

from __future__ import annotations

import hashlib
import json
import platform
from importlib import metadata
from pathlib import Path
from typing import Any

from grid_reliability.common.clock import utc_now
from grid_reliability.energy.forecasting.probabilistic.retrospective.selection import (
    MethodSelectionOutcome,
)

RECEIPT_SCHEMA = "e04b6-retrospective-1"
RECEIPT_NAME = "receipt.json"
PACKAGES = ("numpy", "scikit-learn", "scipy", "joblib", "threadpoolctl", "PyYAML")


class ReceiptError(RuntimeError):
    """Raised when a retrospective receipt fails verification."""


def environment_record() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": {name: metadata.version(name) for name in PACKAGES},
    }


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_retrospective_receipt(
    *,
    benchmark: dict[str, Any],
    protocol_sha256: str,
    code_sha256: str,
    partitions: dict[str, Any],
    method_selection: MethodSelectionOutcome | dict[str, Any],
    metrics_summary: dict[str, Any],
    preflight: dict[str, Any] | None = None,
    qr_penalties: dict[str, float] | None = None,
    dependency_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    selection_payload: dict[str, Any]
    if isinstance(method_selection, MethodSelectionOutcome):
        selection_payload = {
            "frozen_method": method_selection.frozen_method.value,
            "conformal_eligible": method_selection.conformal_eligible,
            "negative_conformal_disclosure": method_selection.negative_conformal_disclosure,
            "selection_partition": method_selection.selection_partition,
        }
    else:
        selection_payload = method_selection
    env = environment_record()
    if dependency_versions:
        env["pinned_packages"] = dependency_versions
    return {
        "schema": RECEIPT_SCHEMA,
        "created_at_utc": utc_now().isoformat(),
        "evidence_class": "RETROSPECTIVE_DEVELOPMENT_EVIDENCE",
        "exit_claim_permitted": False,
        "protocol_sha256": protocol_sha256,
        "code_sha256": code_sha256,
        "benchmark": benchmark,
        "environment": env,
        "partitions": partitions,
        "method_freeze": selection_payload,
        "qr_penalties_per_tau": qr_penalties or {},
        "metrics_summary": metrics_summary,
        "preflight": preflight,
        "e04c_corpus_present": False,
    }


def verify_retrospective_receipt(
    path: Path,
    *,
    expected_protocol_sha256: str,
    expected_code_sha256: str,
) -> tuple[dict[str, Any], str]:
    if not path.is_file():
        raise ReceiptError("Missing retrospective receipt.")
    digest = sha256_file(path)
    receipt: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    checks = {
        "schema": receipt.get("schema") == RECEIPT_SCHEMA,
        "protocol": receipt.get("protocol_sha256") == expected_protocol_sha256,
        "code": receipt.get("code_sha256") == expected_code_sha256,
        "no_exit": receipt.get("exit_claim_permitted") is False,
        "no_e04c": receipt.get("e04c_corpus_present") is False,
    }
    if not all(checks.values()):
        raise ReceiptError(f"Receipt verification failed: {checks}")
    return receipt, digest
