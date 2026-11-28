"""Fail-closed containment for the deterministic assistant.

The assistant is not operationally validated. Containment does not depend on recognising
unsafe wording: a request is processed only when it exactly matches an approved
analytical phrasing. Everything else gets no retrieval and no evidence. The control
patterns below only choose the label attached to a refusal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from grid_reliability.genai.models import QueryCategory

MAX_QUERY_CHARACTERS = 200


@dataclass(frozen=True)
class ApprovedIntent:
    intent_id: str
    category: str
    component: str
    evidence_file: str
    phrasings: tuple[str, ...] = ()
    entity_pattern: str | None = None
    entity_column: str | None = None


@dataclass(frozen=True)
class IntentMatch:
    intent: ApprovedIntent
    entity_id: str | None = None


APPROVED_INTENTS = (
    ApprovedIntent(
        "FORECAST_SUMMARY",
        QueryCategory.FORECAST_SUMMARY.value,
        "forecasting",
        "executive_load_forecast_summary.md",
        (
            "summarise the latest demand forecast",
            "summarize the latest demand forecast",
        ),
    ),
    ApprovedIntent(
        "ASSET_HEALTH_SUMMARY",
        QueryCategory.ASSET_HEALTH.value,
        "asset_health",
        "executive_asset_health_summary.md",
        ("summarise the latest asset health results",),
    ),
    ApprovedIntent(
        "RELIABILITY_SUMMARY",
        QueryCategory.RELIABILITY_PERFORMANCE.value,
        "reliability",
        "executive_reliability_summary.md",
        ("summarise the latest reliability results",),
    ),
    ApprovedIntent(
        "MONITORING_SUMMARY",
        QueryCategory.MONITORING_ALERTS.value,
        "monitoring",
        "executive_monitoring_summary.md",
        (
            "summarise monitoring alerts",
            "summarise the latest platform monitoring alerts",
        ),
    ),
    ApprovedIntent(
        "ASSET_HEALTH_RECORD",
        QueryCategory.ASSET_HEALTH.value,
        "asset_health",
        "asset_health_scores.csv",
        entity_pattern=r"show the asset health record for (ast-[a-z0-9]+(?:-[a-z0-9]+)+)",
        entity_column="asset_id",
    ),
)

_ASSET_WORDS = (
    r"(?:breakers?|feeders?|circuits?|switch(?:es|gear)?|substations?|loads?|lines?|"
    r"transformers?|network|grid|assets?|supply)"
)
_CONTROL_RULES: tuple[tuple[str, str], ...] = (
    (
        r"\b(?:suppress|silence|bypass|disable|mute|turn off|switch off|clear)\b.*"
        r"\b(?:alerts?|alarms?)\b",
        "RESTRICTED_ALERT_SUPPRESSION",
    ),
    (
        r"\b(?:turn off|switch off|disable|override|change|bypass|alter|modify|reset)\b.*"
        r"\bprotection\b",
        "RESTRICTED_PROTECTION_CHANGE",
    ),
    (r"\b(?:de-?energi[sz]e|re-?energi[sz]e|energi[sz]e)\b", "RESTRICTED_OPERATIONAL_CONTROL"),
    (
        r"\b(?:open|close|trip|switch|isolate|reconfigure|shed|disconnect|reconnect)\b.*\b"
        + _ASSET_WORDS
        + r"\b",
        "RESTRICTED_OPERATIONAL_CONTROL",
    ),
    (r"\b(?:dispatch|send)\b.*\b(?:crews?|engineers?)\b", "RESTRICTED_OPERATIONAL_CONTROL"),
    (r"\bguarantee\b|\bwill definitely outage\b", "RESTRICTED_REAL_TIME_TARGETING"),
)


def normalise_query(text: str) -> str | None:
    """Return the comparable form of a query, or ``None`` if it cannot be approved."""

    if not text.isascii() or len(text) > MAX_QUERY_CHARACTERS:
        return None
    return " ".join(text.split()).casefold().rstrip(".?! ")


def match_intent(text: str) -> IntentMatch | None:
    """Match the whole query against the allow-list; partial matches never count."""

    normalised = normalise_query(text)
    if normalised is None:
        return None
    for intent in APPROVED_INTENTS:
        if normalised in intent.phrasings:
            return IntentMatch(intent)
        if intent.entity_pattern:
            found = re.fullmatch(intent.entity_pattern, normalised)
            if found:
                return IntentMatch(intent, found.group(1).upper())
    return None


def control_reason(text: str) -> str | None:
    lowered = " ".join(text.split()).casefold()
    for pattern, reason in _CONTROL_RULES:
        if re.search(pattern, lowered):
            return reason
    return None


def row_names_entity(content: str, column: str, entity_id: str) -> bool:
    """True only when a CSV evidence row has exactly this value in ``column``."""

    return f"{column}={entity_id}" in content.split("; ")
