"""Shared checks that keep configuration behaviour explicit."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from grid_reliability.common.exceptions import ConfigurationError


def reject_unknown_keys(raw: Mapping[str, object], allowed: Iterable[str], label: str) -> None:
    """Fail on settings the component would otherwise silently ignore."""

    unknown = sorted(str(key) for key in set(raw) - set(allowed))
    if unknown:
        raise ConfigurationError(f"Unsupported {label} setting(s): {', '.join(unknown)}.")


FAIL = "fail"
WITHHOLD = "withhold"
WITHHOLD_PROFILE = "ci"


def blocker_policy(raw: Mapping[str, object]) -> str:
    """Return how a stage treats an unresolved analytical blocker; fail closed by default.

    ``withhold`` lets the CI fixture exercise pipeline mechanics with the affected
    results withheld and labelled. No other profile may use it.
    """

    value = raw.get("analytical_blocker_policy", FAIL)
    if value not in (FAIL, WITHHOLD):
        raise ConfigurationError("analytical_blocker_policy must be 'fail' or 'withhold'.")
    if value == WITHHOLD and raw.get("profile") != WITHHOLD_PROFILE:
        raise ConfigurationError("analytical_blocker_policy 'withhold' is allowed only for ci.")
    return str(value)


def require_only(value: object, supported: object, key: str) -> None:
    """Fail unless a setting has the single value the implementation supports."""

    if value != supported:
        raise ConfigurationError(f"{key} supports only {supported!r}; got {value!r}.")
