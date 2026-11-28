"""Evidence status for assistant responses.

No component verifies that retrieved text supports an answer, so no response is ever
reported as grounded and no confidence or coverage score is published.
"""

from __future__ import annotations

from grid_reliability.genai.models import (
    EvidenceChunk,
    GroundingResult,
    GroundingStatus,
    RetrievalResult,
)


def evaluate_grounding(
    chunks: tuple[EvidenceChunk, ...],
    retrievals: tuple[RetrievalResult, ...],
    *,
    safety_allowed: bool,
    safety_reason_code: str | None,
    missing_evidence_reason: str = "INSUFFICIENT_GROUNDED_EVIDENCE",
) -> GroundingResult:
    if not safety_allowed:
        return _result(GroundingStatus.RESTRICTED_REQUEST, safety_reason_code, None, 0.0, None)
    if not chunks or not retrievals:
        return _result(
            GroundingStatus.INSUFFICIENT_EVIDENCE, missing_evidence_reason, 0.0, 0.0, 0.0
        )
    diversity = min(1.0, len({chunk.source_id for chunk in chunks}) / 3)
    return _result(
        GroundingStatus.RETRIEVED_UNVERIFIED,
        "EVIDENCE_NOT_VERIFIED",
        None,
        round(diversity, 6),
        1.0,
    )


def _result(
    status: GroundingStatus,
    reason: str | None,
    confidence: float | None,
    diversity: float,
    run_consistency: float | None,
) -> GroundingResult:
    return GroundingResult(
        status,
        0.0,
        0.0,
        diversity,
        0.0,
        run_consistency or 0.0,
        confidence,
        reason,
    )
