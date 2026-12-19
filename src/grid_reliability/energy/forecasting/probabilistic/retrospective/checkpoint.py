"""Restart-safe checkpoints for chronological retrospective runs (E04A §13)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

CHECKPOINT_SCHEMA = "e04b6-checkpoint-1"
CHECKPOINT_NAME = "checkpoint.json"


@dataclass(frozen=True)
class CheckpointState:
    schema: str
    protocol_sha256: str
    last_completed_origin_day: str | None
    contributor_error_count: int
    stage: str
    extra: dict[str, Any]


def write_checkpoint(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        json.dump(payload, temp, indent=1, sort_keys=True, allow_nan=False)
        temp.write("\n")
    Path(temp.name).replace(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_checkpoint(path: Path) -> CheckpointState:
    if not path.is_file():
        return CheckpointState(CHECKPOINT_SCHEMA, "", None, 0, "fresh", {})
    body: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return CheckpointState(
        str(body.get("schema", "")),
        str(body.get("protocol_sha256", "")),
        body.get("last_completed_origin_day"),
        int(body.get("contributor_error_count", 0)),
        str(body.get("stage", "unknown")),
        dict(body.get("extra", {})),
    )
