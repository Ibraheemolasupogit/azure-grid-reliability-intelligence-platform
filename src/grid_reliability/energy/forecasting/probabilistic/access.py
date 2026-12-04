"""Fail-closed access rules for E04B development and E04C corpora (D-E04-08)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from grid_reliability.energy.forecasting.splits import RESERVED_START, require_development_interval
from grid_reliability.energy.timebase import require_aware

# E04A §4.4 — accepted seed; bytes are not built in E04B.
E04_EVAL_BENCHMARK_SEED = 20260402
E04_EVAL_DATA_SEGMENT = "e04_eval"

AUTHORISATION_SCHEMA_GENERATION = "e04c-generation-authorisation-1"
AUTHORISATION_SCHEMA_EVALUATION = "e04c-evaluation-authorisation-1"
AUTHORISATION_DECISION_GENERATION = "AUTHORISE_E04C_CORPUS_GENERATION"
AUTHORISATION_DECISION_EVALUATION = "AUTHORISE_E04C_SCORED_EVALUATION"


class EvalCorpusAccessError(PermissionError):
    """Raised when the E04C corpus is touched without the matching owner authorisation."""


@dataclass(frozen=True)
class GenerationGrant:
    """In-memory token for authorised E04C corpus generation (ledger lives in E04C-A)."""

    protocol_sha256: str
    authorised_at_utc: datetime
    kind: str = "generation"


@dataclass(frozen=True)
class EvaluationGrant:
    """In-memory token for authorised E04C scored evaluation."""

    protocol_sha256: str
    authorised_at_utc: datetime
    kind: str = "evaluation"


def _path_has_eval_segment(path: Path) -> bool:
    """True when any path component names the E04C corpus directory (case-insensitive)."""

    token = E04_EVAL_DATA_SEGMENT.casefold()
    return any(part.casefold() == token for part in path.parts)


def assert_e04b_readable_path(path: Path) -> Path:
    """E04B code must not open paths under the E04C corpus directory segment.

    Checks both the caller path and its resolved form so relative paths, ``..`` segments
    and symlinks that reach ``e04_eval`` are refused. Renamed corpora without that segment
    are out of scope until E04C-A pins an identifier in the loader.
    """

    candidate = path.expanduser()
    if _path_has_eval_segment(candidate):
        raise EvalCorpusAccessError(
            f"E04B cannot read the controlled evaluation corpus at {candidate}."
        )
    resolved = candidate.resolve()
    if _path_has_eval_segment(resolved):
        raise EvalCorpusAccessError(
            f"E04B cannot read the controlled evaluation corpus at {resolved}."
        )
    return resolved


def forbid_reserved_year_interval(start: datetime) -> datetime:
    """Reserved 2025 intervals are forbidden on every E04B probabilistic path."""

    return require_development_interval(start)


def require_e04c_eval_grant(
    grant: object,
    *,
    operation: str,
    protocol_sha256: str,
) -> EvaluationGrant:
    """Evaluation reads need an active evaluation grant bound to the pinned protocol."""

    if not isinstance(grant, EvaluationGrant):
        raise EvalCorpusAccessError(f"E04C {operation} requires an evaluation authorisation grant.")
    if grant.protocol_sha256 != protocol_sha256:
        raise EvalCorpusAccessError("Grant protocol pin does not match this run.")
    if grant.authorised_at_utc.tzinfo is None:
        raise EvalCorpusAccessError("Grant timestamp must be timezone-aware UTC.")
    return grant


def require_e04c_generation_grant(
    grant: object,
    *,
    protocol_sha256: str,
) -> GenerationGrant:
    if not isinstance(grant, GenerationGrant):
        raise EvalCorpusAccessError("E04C corpus generation requires a generation grant.")
    if grant.protocol_sha256 != protocol_sha256:
        raise EvalCorpusAccessError("Grant protocol pin does not match this protocol.")
    return grant


def assert_no_reserved_year_instant(instant: datetime, *, context: str) -> datetime:
    """Additional guard for callers that bypass path-based loaders."""

    value = require_aware(instant)
    if value >= RESERVED_START:
        raise EvalCorpusAccessError(f"{context} cannot use reserved-year instant {value}.")
    return value
