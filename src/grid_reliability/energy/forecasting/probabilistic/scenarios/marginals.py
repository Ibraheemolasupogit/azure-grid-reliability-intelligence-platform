"""Inverse marginal sampling from approved quantile grids (E04A §8)."""

from __future__ import annotations

import math
from collections.abc import Sequence

from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS


class MarginalSamplingError(ValueError):
    """Raised when probability or quantile grids are invalid."""


def inverse_marginal_quantile(
    quantiles_mw: Sequence[float],
    probability: float,
    *,
    levels: Sequence[float] = APPROVED_QUANTILE_LEVELS,
) -> float:
    """Map a uniform draw to MW with linear interpolation and documented tail rules.

    Tail conventions (``levels`` equals :data:`APPROVED_QUANTILE_LEVELS`):
    - ``p`` in ``[τ_min, τ_max]``: linear interpolation between adjacent grid points.
    - ``p < τ_min``: linear **extrapolation** along the slope of the first segment
      ``(τ_min, q_min) → (τ_{2}, q_{2})`` (left tail, unbounded below).
    - ``p > τ_max``: linear extrapolation along the slope of the last segment
      ``(τ_{n-1}, q_{n-1}) → (τ_max, q_max)`` (right tail, unbounded above).
    - ``p`` outside ``[0, 1]`` is rejected; physical clipping is applied separately.
    """

    if len(quantiles_mw) != len(levels):
        raise MarginalSamplingError("quantiles_mw must align with probability levels.")
    if not 0.0 <= probability <= 1.0:
        raise MarginalSamplingError("probability must lie in [0, 1].")
    if not all(math.isfinite(value) for value in quantiles_mw):
        raise MarginalSamplingError("Quantile values must be finite.")
    tau_min = levels[0]
    tau_max = levels[-1]
    if probability <= tau_min:
        return _extrapolate_left(probability, levels, quantiles_mw)
    if probability >= tau_max:
        return _extrapolate_right(probability, levels, quantiles_mw)
    for left_tau, left_val, right_tau, right_val in zip(
        levels, quantiles_mw, levels[1:], quantiles_mw[1:], strict=False
    ):
        if left_tau <= probability <= right_tau:
            if right_tau == left_tau:
                return float(left_val)
            weight = (probability - left_tau) / (right_tau - left_tau)
            return float(left_val + weight * (right_val - left_val))
    raise MarginalSamplingError(f"probability {probability} outside grid.")


def _extrapolate_left(
    probability: float,
    levels: Sequence[float],
    values: Sequence[float],
) -> float:
    tau_min, tau_next = levels[0], levels[1]
    q_min, q_next = values[0], values[1]
    if tau_next == tau_min:
        return float(q_min)
    slope = (q_next - q_min) / (tau_next - tau_min)
    return float(q_min + slope * (probability - tau_min))


def _extrapolate_right(
    probability: float,
    levels: Sequence[float],
    values: Sequence[float],
) -> float:
    tau_prev, tau_max = levels[-2], levels[-1]
    q_prev, q_max = values[-2], values[-1]
    if tau_max == tau_prev:
        return float(q_max)
    slope = (q_max - q_prev) / (tau_max - tau_prev)
    return float(q_max + slope * (probability - tau_max))
