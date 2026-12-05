"""Stationarity checks and small reference solutions for ridge QR (E04B.4 verification)."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np
from numpy.typing import NDArray
from scipy import optimize
from scipy.optimize import lsq_linear

from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
    _pinball_ridge_loss,
    _standardise_design,
)

KINK_TOLERANCE = 1e-9


@dataclass(frozen=True)
class QRidgeOptimalityDiagnostic:
    """Stationarity residual after enforcing admissible pinball subgradients.

    ``stationarity_norm`` is ``hypot(|∂L/∂b|, ‖∂L/∂w‖₂)`` on the **column-scaled**
    training design, with intercept **unpenalised** (only ``w`` enters the ridge term).
    """

    stationarity_norm: float
    intercept_subgradient_violation: float
    coefficient_subgradient_norm: float
    brute_force_objective_gap: float | None
    subgradient_fit_residual: float

    def stationarity_ok(self, atol: float = 1e-3) -> bool:
        return self.stationarity_norm <= atol


def _residual_kink_tolerance(residuals: NDArray[np.float64]) -> float:
    """Kink band only for numerically zero residuals (not scale-inflated)."""

    del residuals
    return KINK_TOLERANCE


def pinball_subgradient_bounds(
    residuals: NDArray[np.float64],
    tau: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Per-sample boxes for pinball d rho / d r (admissible subgradients)."""

    tol = _residual_kink_tolerance(residuals)
    lowers = np.empty_like(residuals, dtype=np.float64)
    uppers = np.empty_like(residuals, dtype=np.float64)
    for index, residual in enumerate(residuals):
        value = float(residual)
        if value > tol:
            lowers[index] = uppers[index] = tau
        elif value < -tol:
            lowers[index] = uppers[index] = tau - 1.0
        else:
            lowers[index] = tau - 1.0
            uppers[index] = tau
    return lowers, uppers


def _stationarity_from_subgradients(
    g: NDArray[np.float64],
    x: NDArray[np.float64],
    weights: NDArray[np.float64],
    penalty: float,
) -> tuple[float, float, float]:
    n = len(g)
    grad_b = -float(np.mean(g))
    if x.shape[1]:
        grad_w = -(x.T @ g) / n + penalty * weights
        coef_norm = float(np.linalg.norm(grad_w))
    else:
        coef_norm = 0.0
    combined = float(np.hypot(grad_b, coef_norm))
    return combined, abs(grad_b), coef_norm


def stationarity_diagnostic(
    params: NDArray[np.float64],
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> QRidgeOptimalityDiagnostic:
    """Minimum stationarity residual over pinball subgradients (bounded LS)."""

    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    weights = np.asarray(params[:-1], dtype=np.float64)
    intercept = float(params[-1])
    residuals = y - x @ weights - intercept
    n = len(y)
    p = x.shape[1]
    lowers, uppers = pinball_subgradient_bounds(residuals, tau)
    fixed = np.zeros(n, dtype=np.float64)
    free_indices: list[int] = []
    for index, (lower, upper) in enumerate(zip(lowers, uppers, strict=True)):
        if lower < upper:
            free_indices.append(index)
        else:
            fixed[index] = lower
    fit_cost = 0.0
    if free_indices:
        free_count = len(free_indices)
        rows: list[NDArray[np.float64]] = [np.ones(free_count, dtype=np.float64) / n]
        rhs: list[float] = [-float(np.sum(fixed)) / n]
        for feature in range(p):
            rows.append(x[free_indices, feature] / n)
            rhs.append(float(penalty * weights[feature] - np.dot(x[:, feature], fixed) / n))
        system = np.vstack(rows)
        targets_vec = np.asarray(rhs, dtype=np.float64)
        fit = lsq_linear(
            system,
            targets_vec,
            bounds=(lowers[free_indices], uppers[free_indices]),
            lsmr_tol="auto",
        )
        g = fixed.copy()
        g[free_indices] = fit.x
        fit_cost = float(fit.cost)
    else:
        g = fixed
    combined, intercept_violation, coef_norm = _stationarity_from_subgradients(
        g, x, weights, penalty
    )
    return QRidgeOptimalityDiagnostic(
        combined,
        intercept_violation,
        coef_norm,
        None,
        fit_cost,
    )


def objective_value(
    params: NDArray[np.float64],
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> float:
    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    return _pinball_ridge_loss(params, x, y, tau, penalty)


def verification_reference_slsqp_ridge_qr(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> tuple[NDArray[np.float64], float, bool, str]:
    """Offline SLSQP baseline for regression tests — **not** independent of production SLSQP."""

    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    n_features = x.shape[1]
    if n_features == 0:
        best_b, best_obj = best_intercept_pinball(y, tau=tau)
        params = np.array([best_b], dtype=np.float64)
        return params, best_obj + 0.5 * penalty * 0.0, True, "intercept_only_exact"
    x0 = np.zeros(n_features + 1, dtype=np.float64)
    x0[-1] = float(np.median(y))
    result = optimize.minimize(
        _pinball_ridge_loss,
        x0,
        args=(x, y, tau, penalty),
        method="SLSQP",
        options={"maxiter": 500, "ftol": 1e-12},
    )
    return result.x, float(result.fun), bool(result.success), str(result.message)


def reference_slsqp_ridge_qr(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> tuple[NDArray[np.float64], float, bool, str]:
    """Alias for :func:`verification_reference_slsqp_ridge_qr` (legacy test name)."""

    return verification_reference_slsqp_ridge_qr(design, targets, tau=tau, penalty=penalty)


def brute_force_ridge_qr(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
    weight_grid: NDArray[np.float64],
    intercept_grid: NDArray[np.float64],
) -> tuple[NDArray[np.float64], float]:
    """Exhaustive grid over (w, b) on the scaled design for independent reference fits."""

    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    n_features = x.shape[1]
    if n_features != 1:
        raise ValueError("brute force reference supports one scaled feature only.")
    best_params = np.zeros(2, dtype=np.float64)
    best_obj = float("inf")
    for weight, intercept in product(weight_grid, intercept_grid):
        params = np.array([weight, intercept], dtype=np.float64)
        value = _pinball_ridge_loss(params, x, y, tau, penalty)
        if value < best_obj:
            best_obj = value
            best_params = params
    return best_params, best_obj


def brute_force_ridge_qr_two_features(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
    grid: NDArray[np.float64],
) -> tuple[NDArray[np.float64], float]:
    """Exhaustive grid for two scaled features plus intercept (small verification grids)."""

    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    if x.shape[1] != 2:
        raise ValueError("two-feature brute force requires p=2.")
    best_params = np.zeros(3, dtype=np.float64)
    best_obj = float("inf")
    for w0 in grid:
        for w1 in grid:
            for intercept in grid:
                params = np.array([w0, w1, intercept], dtype=np.float64)
                value = _pinball_ridge_loss(params, x, y, tau, penalty)
                if value < best_obj:
                    best_obj = value
                    best_params = params
    return best_params, best_obj


def intercept_only_pinball_candidates(targets: NDArray[np.float64]) -> tuple[float, ...]:
    """Sorted unique targets and midpoints — pinball minima occur at these knots."""

    y = np.sort(np.unique(np.asarray(targets, dtype=np.float64)))
    if y.size == 1:
        return (float(y[0]),)
    mids = (y[:-1] + y[1:]) / 2.0
    return tuple(float(value) for value in np.concatenate([y, mids]))


def best_intercept_pinball(
    targets: NDArray[np.float64],
    *,
    tau: float,
) -> tuple[float, float]:
    """Exact intercept-only ridge QR (λ=0) by enumerating pinball knot candidates."""

    candidates = intercept_only_pinball_candidates(targets)
    x = np.zeros((len(targets), 0), dtype=np.float64)
    y = np.asarray(targets, dtype=np.float64)
    best_b = candidates[0]
    best_obj = float("inf")
    for candidate in candidates:
        value = _pinball_ridge_loss(np.array([candidate]), x, y, tau, 0.0)
        if value < best_obj:
            best_obj = value
            best_b = candidate
    return best_b, best_obj
