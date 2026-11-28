"""Source register, external retrieval records and dataset manifests."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from grid_reliability.common.exceptions import ConfigurationError, GridReliabilityError
from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.timebase import require_aware

SOURCE_REGISTER = Path("configs/data_sources.yaml")
MANIFEST_NAME = "manifest.json"
# Only APPROVED permits retrieval. APPROVED_IN_PRINCIPLE still needs the exact licence
# confirmed and the download separately authorised.
APPROVAL_STATUSES = frozenset(
    {"INTERNAL", "PENDING_OWNER_APPROVAL", "APPROVED_IN_PRINCIPLE", "APPROVED", "DEFERRED"}
)
PURPOSES = frozenset({"ci_fixture", "analytical_benchmark"})
_REQUIRED_SOURCE_KEYS = (
    "source_id",
    "name",
    "publisher",
    "documentation_url",
    "licence_name",
    "licence_url",
    "attribution",
    "approval_status",
    "data_accessed",
)


class ProvenanceError(GridReliabilityError):
    """Raised when data cannot be traced to an approved, unchanged source."""


def load_source_register(path: Path) -> dict[str, dict[str, Any]]:
    if not path.is_file():
        raise ConfigurationError(f"Source register not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources: dict[str, dict[str, Any]] = {}
    for item in raw.get("sources", []):
        missing = [key for key in _REQUIRED_SOURCE_KEYS if item.get(key) in (None, "")]
        if missing:
            raise ConfigurationError(f"Source entry is missing: {', '.join(missing)}.")
        if item["approval_status"] not in APPROVAL_STATUSES:
            raise ConfigurationError(f"Unknown approval status: {item['approval_status']}.")
        if item["source_id"] in sources:
            raise ConfigurationError(f"Duplicate source_id: {item['source_id']}.")
        sources[item["source_id"]] = item
    return sources


@dataclass(frozen=True)
class ExternalRetrieval:
    """Evidence required for every file obtained from an external publisher."""

    source_id: str
    url: str
    retrieved_at: datetime
    sha256: str
    licence_name: str
    attribution: str


def check_retrieval(
    retrieval: ExternalRetrieval, register: Mapping[str, Mapping[str, Any]]
) -> None:
    """Refuse a retrieval record for a source that the owner has not approved."""

    source = register.get(retrieval.source_id)
    if source is None:
        raise ProvenanceError(f"Source is not registered: {retrieval.source_id}.")
    if source["approval_status"] != "APPROVED":
        raise ProvenanceError(
            f"Source {retrieval.source_id} is {source['approval_status']}, not APPROVED."
        )
    require_aware(retrieval.retrieved_at)
    if not re.fullmatch(r"[0-9a-f]{64}", retrieval.sha256):
        raise ProvenanceError("A SHA-256 checksum of the retrieved bytes is required.")
    if retrieval.licence_name != source["licence_name"]:
        raise ProvenanceError("Licence differs from the registered, approved licence.")
    if retrieval.attribution != source["attribution"] or not retrieval.url:
        raise ProvenanceError("Registered attribution and a retrieval URL are required.")


def load_manifest(root: Path, *, require_purpose: str) -> dict[str, Any]:
    """Load a dataset manifest for one purpose and verify every file is unchanged.

    The purpose is mandatory so that a CI fixture cannot be consumed as a benchmark.
    """

    if require_purpose not in PURPOSES:
        raise ProvenanceError(f"Unknown dataset purpose: {require_purpose}.")
    path = root / MANIFEST_NAME
    if not path.is_file():
        raise ProvenanceError(f"No dataset manifest in {root}.")
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("purpose") != require_purpose:
        raise ProvenanceError(
            f"Dataset purpose is {manifest.get('purpose')}, not {require_purpose}."
        )
    for name, entry in manifest["datasets"].items():
        data = root / entry["filename"]
        if not data.is_file() or sha256_file(data) != entry["sha256"]:
            raise ProvenanceError(f"Dataset {name} is missing or its checksum has changed.")
    return manifest
