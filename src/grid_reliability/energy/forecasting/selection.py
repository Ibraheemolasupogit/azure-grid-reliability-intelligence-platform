"""The pre-registered selection rule and leakage-investigation trigger.

Fixed before any result existed. Scores are MASE per fold and region; lower is better.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

MINIMUM_IMPROVEMENT = 0.02
MINIMUM_FOLD_WINS = 8
FOLD_COUNT = 12
MAXIMUM_REGION_DEGRADATION = 0.05
# A model MAE below this share of the best baseline's triggers the R-07 investigation.
INVESTIGATION_RATIO = 0.5
# Least complex first.
LADDER = (
    ("ridge", "regional"),
    ("ridge", "global"),
    ("boosting", "regional"),
    ("boosting", "global"),
)


@dataclass(frozen=True)
class Scores:
    """``folds[i][region]`` is the MASE of region ``region`` in fold ``i``."""

    name: str
    folds: tuple[Mapping[str, float], ...]

    def __post_init__(self) -> None:
        if len(self.folds) != FOLD_COUNT:
            raise ValueError(f"{self.name}: selection needs exactly {FOLD_COUNT} folds.")
        regions = set(self.folds[0])
        for fold in self.folds:
            if set(fold) != regions or not all(math.isfinite(v) for v in fold.values()):
                raise ValueError(f"{self.name}: every region needs a defined score in every fold.")

    @property
    def fold_scores(self) -> list[float]:
        return [math.fsum(fold.values()) / len(fold) for fold in self.folds]

    @property
    def primary(self) -> float:
        return math.fsum(self.fold_scores) / FOLD_COUNT

    def region(self, region: str) -> float:
        return math.fsum(fold[region] for fold in self.folds) / FOLD_COUNT


def best_of(candidates: Sequence[Scores]) -> Scores:
    """Lowest primary score; an exact tie keeps the earlier, predeclared entry."""

    return min(candidates, key=lambda item: item.primary)


@dataclass(frozen=True)
class Step:
    candidate: str
    incumbent: str
    candidate_score: float
    incumbent_score: float
    improvement: float
    fold_wins: int
    # Global candidates only: the largest relative worsening of any region.
    worst_region_against_incumbent: float | None
    worst_region_against_regional: float | None
    adopted: bool
    reasons: tuple[str, ...]


def _worst_degradation(candidate: Scores, reference: Scores) -> float:
    return max(candidate.region(r) / reference.region(r) - 1 for r in candidate.folds[0])


def compare(candidate: Scores, incumbent: Scores, regional: Scores | None) -> Step:
    """``regional`` is the same-family regional model when ``candidate`` is global.

    The design did not say what a global model's regional degradation is measured
    against. Both references must pass: the incumbent and the regional counterpart.
    """

    improvement = 1 - candidate.primary / incumbent.primary
    wins = sum(c < i for c, i in zip(candidate.fold_scores, incumbent.fold_scores, strict=True))
    reasons = []
    if candidate.primary > (1 - MINIMUM_IMPROVEMENT) * incumbent.primary:
        reasons.append("IMPROVEMENT_BELOW_2_PERCENT")
    if wins < MINIMUM_FOLD_WINS:
        reasons.append("FEWER_THAN_8_FOLD_WINS")
    against_incumbent = against_regional = None
    if regional is not None:
        against_incumbent = _worst_degradation(candidate, incumbent)
        against_regional = _worst_degradation(candidate, regional)
        if against_incumbent > MAXIMUM_REGION_DEGRADATION:
            reasons.append("REGION_DEGRADED_OVER_5_PERCENT_VS_INCUMBENT")
        if against_regional > MAXIMUM_REGION_DEGRADATION:
            reasons.append("REGION_DEGRADED_OVER_5_PERCENT_VS_REGIONAL")
    return Step(
        candidate.name,
        incumbent.name,
        candidate.primary,
        incumbent.primary,
        improvement,
        wins,
        against_incumbent,
        against_regional,
        not reasons,
        tuple(reasons),
    )


def select(
    baselines: Sequence[Scores], candidates: Mapping[tuple[str, str], Scores]
) -> tuple[str, str, list[Step]]:
    """Return the selected name, the best baseline name and every ladder step.

    The ladder starts at the best baseline, so beating persistence alone promotes nothing.
    """

    reference = best_of(baselines)
    incumbent = reference
    steps = []
    for family, arm in LADDER:
        if (family, arm) not in candidates:
            raise ValueError(f"Missing candidate: {family} {arm}.")
        candidate = candidates[(family, arm)]
        regional = candidates[(family, "regional")] if arm == "global" else None
        step = compare(candidate, incumbent, regional)
        steps.append(step)
        if step.adopted:
            incumbent = candidate
    return incumbent.name, reference.name, steps


def needs_investigation(model_mae: float, best_baseline_mae: float) -> bool:
    return model_mae < INVESTIGATION_RATIO * best_baseline_mae
