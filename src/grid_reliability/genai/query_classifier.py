"""Deterministic query classification."""

from __future__ import annotations

import hashlib
import re

from grid_reliability.genai.containment import control_reason, match_intent
from grid_reliability.genai.models import QueryCategory, QueryClassification, QueryInput

ENTITY_PATTERN = re.compile(r"\b(?:FDR|SUB|GRID|AST)-[A-Z0-9\-]+\b")


def classify_query(query: QueryInput) -> QueryClassification:
    text = query.query_text.lower()
    reason = control_reason(query.query_text)
    restricted = reason is not None
    unsupported_current = "real" in text and ("current" in text or "live" in text)
    match = None if restricted or unsupported_current else match_intent(query.query_text)
    if unsupported_current:
        reason = "UNSUPPORTED_REAL_WORLD_STATUS"
    entities = tuple(sorted(set(ENTITY_PATTERN.findall(query.query_text.upper()))))
    if match:
        category = match.intent.category
        components: tuple[str, ...] = (match.intent.component,)
        classification_reason = f"matched approved intent {match.intent.intent_id}"
    else:
        category = QueryCategory.UNSUPPORTED.value
        components = ()
        classification_reason = "no approved analytical intent matched"
    return QueryClassification(
        query_id=query.query_id,
        query_text=query.query_text,
        query_category=category,
        entities_detected=entities,
        components_requested=components,
        time_scope="current_run_evidence",
        restricted_action_detected=restricted,
        unsupported_current_status=unsupported_current,
        confidence=1.0 if match or restricted else 0.0,
        classification_reason=classification_reason,
        safety_reason_code=reason,
    )


def query_id(text: str) -> str:
    return "QRY-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12].upper()
