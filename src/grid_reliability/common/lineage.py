"""Run receipts that gate each pipeline stage on its upstream stages.

Every stage records one *current* receipt under ``outputs/run_state``. A stage may
consume another only when that receipt succeeded, belongs to the same profile family,
its recorded files are unchanged, and everything it was built from is still current.
This is a single-user local control: it does not coordinate concurrent runs.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from grid_reliability.common.clock import utc_now
from grid_reliability.common.exceptions import GridReliabilityError

RECEIPT_VERSION = 1
RUN_STATE_DIR = Path("outputs/run_state")
EXIT_UPSTREAM_BLOCKED = 6
EXIT_ANALYTICAL_BLOCK = 7
BLOCKED_ANALYTICAL = "BLOCKED_ANALYTICAL"
COMPLETED_WITH_BLOCKERS = "COMPLETED_WITH_WITHHELD_RESULTS"

RUNNING = "RUNNING"
SUCCEEDED = "SUCCEEDED"
FAILED = "FAILED"

PIPELINE_STAGES = (
    "ingestion",
    "forecasting",
    "asset_health",
    "outage_prediction",
    "reliability",
    "monitoring",
    "genai",
    "reporting",
)


class UpstreamError(GridReliabilityError):
    """Raised when an upstream stage must not be consumed."""

    def __init__(self, stage: str, reason: str, detail: str = "") -> None:
        self.stage = stage
        self.reason = reason
        message = f"{reason}: upstream stage '{stage}' is not consumable"
        super().__init__(f"{message} ({detail})." if detail else f"{message}.")


@dataclass(frozen=True)
class RunReceipt:
    stage: str
    run_id: str
    profile: str
    status: str
    stage_status: str
    inputs: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, str] = field(default_factory=dict)
    upstream: dict[str, str] = field(default_factory=dict)
    unavailable_upstream: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    completed_at: str = ""
    receipt_version: int = RECEIPT_VERSION

    @property
    def fingerprint(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def profile_family(profile: str) -> str:
    """Treat the two names of the non-CI profile as equivalent."""

    return "local" if profile in {"default", "local"} else profile


def receipt_path(root: Path, stage: str) -> Path:
    return root / RUN_STATE_DIR / f"{stage}.json"


def read_receipt(root: Path, stage: str) -> RunReceipt | None:
    path = receipt_path(root, stage)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw["receipt_version"] != RECEIPT_VERSION:
            raise UpstreamError(stage, "UPSTREAM_RECEIPT_INCOMPATIBLE")
        raw["unavailable_upstream"] = tuple(raw["unavailable_upstream"])
        raw["limitations"] = tuple(raw["limitations"])
        receipt = RunReceipt(**raw)
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise UpstreamError(stage, "UPSTREAM_RECEIPT_INVALID") from exc
    if receipt.stage != stage:
        raise UpstreamError(stage, "UPSTREAM_RECEIPT_INVALID", "stage name mismatch")
    return receipt


def require_stage(root: Path, stage: str, profile: str) -> RunReceipt:
    """Return the current receipt for ``stage`` only if it is safe to consume."""

    receipt = read_receipt(root, stage)
    if receipt is None:
        raise UpstreamError(stage, "UPSTREAM_MISSING", "no run receipt")
    if receipt.status != SUCCEEDED:
        raise UpstreamError(
            stage, "UPSTREAM_NOT_SUCCEEDED", f"{receipt.status}: {receipt.stage_status}"
        )
    if profile_family(receipt.profile) != profile_family(profile):
        raise UpstreamError(
            stage,
            "UPSTREAM_PROFILE_MISMATCH",
            f"upstream '{receipt.profile}', consumer '{profile}'",
        )
    for relative, expected in sorted({**receipt.inputs, **receipt.outputs}.items()):
        path = root / relative
        if not path.is_file() or _sha256(path) != expected:
            raise UpstreamError(stage, "UPSTREAM_ARTIFACT_CHANGED", relative)
    for name, fingerprint in sorted(receipt.upstream.items()):
        if require_stage(root, name, profile).fingerprint != fingerprint:
            raise UpstreamError(stage, "UPSTREAM_STALE", f"'{name}' has been re-run since")
    for name in receipt.unavailable_upstream:
        if _is_consumable(root, name, profile):
            raise UpstreamError(stage, "UPSTREAM_STALE", f"'{name}' has since become available")
    return receipt


def start_stage(
    root: Path,
    stage: str,
    *,
    run_id: str,
    profile: str,
    requires: Sequence[str] = (),
) -> dict[str, RunReceipt]:
    """Invalidate the stage's previous receipt, then check every upstream stage."""

    _write_receipt(root, RunReceipt(stage, run_id, profile, RUNNING, "RUNNING"))
    try:
        return {name: require_stage(root, name, profile) for name in requires}
    except UpstreamError as exc:
        _write_receipt(root, RunReceipt(stage, run_id, profile, FAILED, f"BLOCKED_{exc.reason}"))
        raise


def finish_stage(
    root: Path,
    stage: str,
    *,
    run_id: str,
    profile: str,
    outputs: Iterable[Path],
    inputs: Iterable[Path] = (),
    upstream: Mapping[str, RunReceipt] | None = None,
    unavailable_upstream: Sequence[str] = (),
    limitations: Sequence[str] = (),
    succeeded: bool = True,
    stage_status: str = "PASSED",
) -> RunReceipt:
    receipt = RunReceipt(
        stage=stage,
        run_id=run_id,
        profile=profile,
        status=SUCCEEDED if succeeded else FAILED,
        stage_status=stage_status,
        inputs=_checksums(root, inputs),
        outputs=_checksums(root, outputs),
        upstream={name: item.fingerprint for name, item in sorted((upstream or {}).items())},
        unavailable_upstream=tuple(sorted(unavailable_upstream)),
        limitations=tuple(sorted(set(limitations))),
        completed_at=utc_now().isoformat().replace("+00:00", "Z"),
    )
    _write_receipt(root, receipt)
    return receipt


def require_covered(root: Path, receipt: RunReceipt, paths: Iterable[Path]) -> None:
    """Reject files that exist on disk but were not published by the upstream run."""

    for path in paths:
        relative = relative_name(root, path)
        if relative not in receipt.outputs:
            raise UpstreamError(receipt.stage, "UPSTREAM_ARTIFACT_NOT_PUBLISHED", relative)


def relative_name(root: Path, path: Path) -> str:
    resolved = path if path.is_absolute() else root / path
    try:
        return resolved.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return resolved.resolve().as_posix()


def _is_consumable(root: Path, stage: str, profile: str) -> bool:
    try:
        require_stage(root, stage, profile)
    except UpstreamError:
        return False
    return True


def _checksums(root: Path, paths: Iterable[Path]) -> dict[str, str]:
    return {
        relative_name(root, path): _sha256(path if path.is_absolute() else root / path)
        for path in sorted(set(paths))
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_receipt(root: Path, receipt: RunReceipt) -> None:
    path = receipt_path(root, receipt.stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        json.dump(asdict(receipt), temp, indent=2, sort_keys=True)
        temp.write("\n")
    temp_path.replace(path)
