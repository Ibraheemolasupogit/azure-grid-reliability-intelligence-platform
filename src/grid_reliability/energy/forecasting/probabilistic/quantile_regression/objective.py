"""Mathematical objective for ridge quantile regression (E04A §7.3, E04B.4).

For training rows :math:`(x_i, y_i)`, τ ∈ (0,1), and ridge penalty λ > 0:

**Pinball loss**

.. math::

   \\rho_\\tau(u) = u\\,(\\tau - \\mathbb{1}_{u < 0})

**Objective** (coefficients :math:`w`, intercept :math:`b`, *intercept not penalised*)

.. math::

   \\mathcal{L}(w, b) = \\frac{1}{n}\\sum_i \\rho_\\tau(y_i - x_i^\\top w - b)
                     + \\frac{\\lambda}{2}\\|w\\|_2^2

Features are column-standardised to zero mean and unit variance on the training
matrix before optimisation; penalties apply in scaled space. The intercept is fit
on the original target scale after undoing location shifts from standardisation.

**Solver:** SciPy ``L-BFGS-B`` on the joint vector ``[w; b]`` (forecasting extra only).
**Regularisation:** L2 ridge on ``w`` only — not L1 and not sklearn ``QuantileRegressor``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def mean_pinball_ridge_objective_components(
    *,
    mean_pinball: float,
    penalty: float,
    coefficient_l2_sq: float,
) -> float:
    """Combine mean pinball with ``(λ/2)‖w‖²`` for diagnostics."""

    if penalty < 0.0 or not math.isfinite(penalty):
        raise ValueError("penalty must be a finite non-negative scalar.")
    return mean_pinball + (penalty / 2.0) * coefficient_l2_sq


def batch_mean_pinball(
    residuals: Sequence[float],
    tau: float,
) -> float:
    """Mean pinball loss from precomputed residuals ``y - ŷ``."""

    if not residuals:
        raise ValueError("residuals must be non-empty.")
    total = 0.0
    for residual in residuals:
        value = float(residual)
        total += value * tau if value >= 0.0 else -value * (1.0 - tau)
    return total / len(residuals)
