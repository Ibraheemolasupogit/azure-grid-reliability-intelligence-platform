"""Isotonic rearrangement on the approved quantile grid (E04A §6.3)."""

from __future__ import annotations

from collections.abc import Sequence


def pool_adjacent_violators(values: Sequence[float]) -> tuple[float, ...]:
    """Non-decreasing isotonic regression (PAVA), deterministic."""

    if not values:
        return ()
    blocks: list[list[float]] = [[float(value)] for value in values]
    weights: list[float] = [1.0] * len(blocks)
    index = 0
    while index < len(blocks) - 1:
        mean_left = sum(blocks[index]) / weights[index]
        mean_right = sum(blocks[index + 1]) / weights[index + 1]
        if mean_left <= mean_right + 1e-15:
            index += 1
            continue
        merged = blocks[index] + blocks[index + 1]
        merged_weight = weights[index] + weights[index + 1]
        blocks[index] = merged
        weights[index] = merged_weight
        blocks.pop(index + 1)
        weights.pop(index + 1)
        if index:
            index -= 1
    result: list[float] = []
    for block, weight in zip(blocks, weights, strict=True):
        mean = sum(block) / weight
        result.extend([mean] * len(block))
    return tuple(result)


def isotonic_correct_quantiles(quantiles_mw: Sequence[float]) -> tuple[float, ...]:
    """Rearrange marginal quantiles to be non-decreasing across τ order."""

    if len(quantiles_mw) < 2:
        return tuple(float(value) for value in quantiles_mw)
    return pool_adjacent_violators(quantiles_mw)
