"""Horizon-overlap purging for calibration pools (E04A §4.3)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

# Conservative default when disjointness has not been proved (design §4.3).
WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS = 7


def chronologically_before(
    earlier: ForecastOrigin, later: ForecastOrigin, *, strict: bool = True
) -> bool:
    """True when ``earlier`` precedes ``later`` on the origin calendar."""

    if strict:
        return earlier.day < later.day
    return earlier.day <= later.day


def filter_chronological_pool(
    pool: Sequence[ForecastOrigin], scoring: ForecastOrigin
) -> tuple[ForecastOrigin, ...]:
    """Keep only origins strictly before the scoring origin."""

    return tuple(origin for origin in pool if chronologically_before(origin, scoring))


def _target_set(origin: ForecastOrigin, horizon: Horizon) -> frozenset[object]:
    return frozenset(origin.targets(horizon))


def week_ahead_targets_overlap(left: ForecastOrigin, right: ForecastOrigin) -> bool:
    """True when week-ahead half-hour sets intersect."""

    return bool(_target_set(left, Horizon.WEEK_AHEAD) & _target_set(right, Horizon.WEEK_AHEAD))


def day_ahead_targets_overlap(left: ForecastOrigin, right: ForecastOrigin) -> bool:
    """True when day-ahead half-hour sets intersect."""

    return bool(_target_set(left, Horizon.DAY_AHEAD) & _target_set(right, Horizon.DAY_AHEAD))


def origin_pair_requires_purge(
    contributor: ForecastOrigin,
    scoring: ForecastOrigin,
    horizon: Horizon,
    *,
    enforce_conservative_week_gap: bool = False,
) -> bool:
    """Whether ``contributor`` must be excluded from pools that calibrate ``scoring``."""

    if not chronologically_before(contributor, scoring):
        return True
    if horizon is Horizon.WEEK_AHEAD:
        if week_ahead_targets_overlap(contributor, scoring):
            return True
        if enforce_conservative_week_gap:
            gap = (scoring.day - contributor.day).days
            if 0 < gap <= WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS:
                return True
        return False
    return day_ahead_targets_overlap(contributor, scoring)


def purged_calibration_origins(
    candidates: Iterable[ForecastOrigin],
    scoring: ForecastOrigin,
    horizon: Horizon,
    *,
    enforce_conservative_week_gap: bool = False,
) -> tuple[ForecastOrigin, ...]:
    """Origins eligible to supply scores for ``scoring`` after overlap purging."""

    kept: list[ForecastOrigin] = []
    for origin in candidates:
        if origin_pair_requires_purge(
            origin,
            scoring,
            horizon,
            enforce_conservative_week_gap=enforce_conservative_week_gap,
        ):
            continue
        kept.append(origin)
    return tuple(kept)
