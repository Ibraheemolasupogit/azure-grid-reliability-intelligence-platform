"""Spearman rank correlation without optional dependencies."""

from __future__ import annotations

import math
from collections.abc import Sequence

from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    MATRIX_SYMMETRY_TOLERANCE,
)


def average_ranks(values: Sequence[float]) -> tuple[float, ...]:
    """Average ranks for ties (1-based)."""

    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    position = 0
    while position < len(indexed):
        start = position
        value = indexed[position][1]
        while position < len(indexed) and indexed[position][1] == value:
            position += 1
        average = (start + 1 + position) / 2.0
        for index in range(start, position):
            ranks[indexed[index][0]] = average
    return tuple(ranks)


def pearson_correlation(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        raise ValueError("Need at least two paired observations for correlation.")
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    cov = 0.0
    var_left = 0.0
    var_right = 0.0
    for a, b in zip(left, right, strict=True):
        delta_left = a - mean_left
        delta_right = b - mean_right
        cov += delta_left * delta_right
        var_left += delta_left * delta_left
        var_right += delta_right * delta_right
    if var_left <= 0.0 or var_right <= 0.0:
        return 0.0
    return float(cov / math.sqrt(var_left * var_right))


def spearman_correlation(left: Sequence[float], right: Sequence[float]) -> float:
    """Spearman rho as Pearson correlation of average ranks."""

    if len(left) != len(right):
        raise ValueError("Paired samples must have equal length.")
    if len(left) < 2:
        return 0.0
    return pearson_correlation(average_ranks(left), average_ranks(right))


def spearman_correlation_matrix(
    samples: Sequence[Sequence[float]],
) -> tuple[tuple[float, ...], ...]:
    """Symmetric Spearman matrix for ``k`` jointly observed variables."""

    if not samples:
        raise ValueError("Sample matrix must be non-empty.")
    width = len(samples[0])
    if width < 1:
        raise ValueError("Variables dimension must be positive.")
    for sample in samples:
        if len(sample) != width:
            raise ValueError("All samples must have the same dimension.")
    ranks = [average_ranks(column) for column in zip(*samples, strict=True)]
    matrix: list[list[float]] = []
    for i in range(width):
        current: list[float] = []
        for j in range(width):
            if i == j:
                current.append(1.0)
            elif j > i:
                rho = pearson_correlation(ranks[i], ranks[j])
                current.append(rho)
            else:
                current.append(matrix[j][i])
        matrix.append(current)
    return tuple(tuple(item for item in current_row) for current_row in matrix)


def frobenius_norm(
    left: Sequence[Sequence[float]],
    right: Sequence[Sequence[float]],
) -> float:
    if len(left) != len(right):
        raise ValueError("Matrices must share order.")
    total = 0.0
    for row_left, row_right in zip(left, right, strict=True):
        if len(row_left) != len(row_right):
            raise ValueError("Matrices must share order.")
        for a, b in zip(row_left, row_right, strict=True):
            delta = a - b
            total += delta * delta
    return math.sqrt(total)


def is_symmetric(
    matrix: Sequence[Sequence[float]],
    *,
    tolerance: float = MATRIX_SYMMETRY_TOLERANCE,
) -> bool:
    size = len(matrix)
    for i in range(size):
        if len(matrix[i]) != size:
            return False
        for j in range(i + 1, size):
            if abs(matrix[i][j] - matrix[j][i]) > tolerance:
                return False
    return True
