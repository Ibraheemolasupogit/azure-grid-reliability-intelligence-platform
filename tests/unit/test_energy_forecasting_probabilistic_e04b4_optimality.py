"""Numerical optimality verification for E04B.4.

Brute grids are independent references; ``verification_reference_slsqp_ridge_qr`` uses the
same SciPy SLSQP family as a production certified candidate and must not be treated as
independent validation.
"""

from __future__ import annotations

import pytest

from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
    QRIDGE_REFERENCE_OBJECTIVE_GAP_ATOL,
    QRIDGE_STATIONARITY_ATOL,
)

numpy = pytest.importorskip("numpy")
from grid_reliability.energy.forecasting.probabilistic.quantile_regression import (  # noqa: E402
    optimality,
    ridge_fit,
)


def test_pinball_bounds_open_at_zero_closed_near_zero() -> None:
    tau = 0.4
    tol = optimality._residual_kink_tolerance(numpy.array([1.0, -1.0]))
    lowers_k, uppers_k = optimality.pinball_subgradient_bounds(numpy.array([0.0]), tau)
    assert lowers_k[0] == tau - 1.0 and uppers_k[0] == tau
    lowers_a, uppers_a = optimality.pinball_subgradient_bounds(numpy.array([tol * 10.0]), tau)
    assert lowers_a[0] == uppers_a[0] == tau
    below = optimality.pinball_subgradient_bounds(numpy.array([-tol * 10.0]), tau)
    assert below[0][0] == below[1][0] == tau - 1.0


def test_intercept_optimum_stationarity_near_zero() -> None:
    y = numpy.array([4.0, 6.0, 6.0, 8.0, 10.0, 10.0, 12.0])
    design = numpy.zeros((len(y), 0))
    best_b, _ = optimality.best_intercept_pinball(y, tau=0.5)
    diag = optimality.stationarity_diagnostic(
        numpy.array([best_b]), design, y, tau=0.5, penalty=0.0
    )
    assert diag.stationarity_norm < 1e-9
    assert diag.intercept_subgradient_violation < 1e-9


def test_half_residuals_at_kink_admissible_subgradient() -> None:
    tau = 0.5
    intercept = 5.0
    y = numpy.array([4.0, 5.0, 5.0, 6.0, 10.0])
    design = numpy.zeros((len(y), 0))
    params = numpy.array([intercept])
    diag = optimality.stationarity_diagnostic(params, design, y, tau=tau, penalty=0.0)
    assert diag.subgradient_fit_residual < 1e-10


def test_stationarity_norm_scales_with_ridge_on_coefficients_only() -> None:
    rng = numpy.random.default_rng(3)
    x = rng.normal(size=(40, 1))
    w_true = 2.0
    y = w_true * x[:, 0] + rng.normal(scale=0.1, size=40)
    design = x.reshape(-1, 1)
    model = ridge_fit.fit_ridge_quantile(design, y, tau=0.5, penalty=1.0)
    params = numpy.array([model.coefficients[0], model.intercept])
    diag = optimality.stationarity_diagnostic(params, design, y, tau=0.5, penalty=1.0)
    assert diag.coefficient_subgradient_norm <= diag.stationarity_norm + 1e-12


def _reference_objective_gap(
    design: numpy.ndarray,
    targets: numpy.ndarray,
    *,
    tau: float,
    penalty: float,
) -> tuple[float, float, float, str]:
    prod = ridge_fit.fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
    _, ref_obj, ref_ok, ref_msg = optimality.reference_slsqp_ridge_qr(
        design, targets, tau=tau, penalty=penalty
    )
    prod_obj = prod.diagnostic.final_objective
    gap = abs(prod_obj - ref_obj)
    return prod.diagnostic.stationarity_norm, gap, prod_obj, ref_msg if not ref_ok else "ok"


@pytest.mark.parametrize("fixture_id", ("linear_2d", "skew_1d", "moderate_2d"))
def test_all_tau_penalty_vs_slsqp_reference(fixture_id: str) -> None:
    rng = numpy.random.default_rng({"linear_2d": 1, "skew_1d": 2, "moderate_2d": 4}[fixture_id])
    if fixture_id == "linear_2d":
        design = rng.normal(size=(50, 2))
        targets = 1.5 * design[:, 0] - 0.75 * design[:, 1] + rng.normal(scale=0.2, size=50) + 3.0
    elif fixture_id == "skew_1d":
        design = rng.normal(size=(60, 1)) * 0.5
        targets = rng.exponential(scale=2.0, size=60) + 0.3 * design[:, 0]
    else:
        design = rng.normal(size=(70, 2))
        targets = design[:, 0] + 0.5 * design[:, 1] + rng.normal(scale=0.35, size=70) + 1.0

    worst_gap = 0.0
    worst_stationarity = 0.0
    failures: list[str] = []
    uncertifiable: list[str] = []
    false_rejections = 0

    for tau in APPROVED_QUANTILE_LEVELS:
        for penalty in QRIDGE_PENALTIES:
            ref_params, ref_obj, _, _ = optimality.reference_slsqp_ridge_qr(
                design, targets, tau=tau, penalty=penalty
            )
            ref_diag = optimality.stationarity_diagnostic(
                ref_params, design, targets, tau=tau, penalty=penalty
            )
            if ref_diag.stationarity_norm > QRIDGE_STATIONARITY_ATOL:
                uncertifiable.append(
                    f"tau={tau} λ={penalty}: same-family SLSQP ‖g‖={ref_diag.stationarity_norm:.3e}"
                )
                continue
            try:
                prod = ridge_fit.fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
            except ridge_fit.QuantileRegressionOptimizationError:
                false_rejections += 1
                failures.append(f"tau={tau} λ={penalty}: production false rejection")
                continue
            gap = abs(prod.diagnostic.final_objective - ref_obj)
            stationarity = prod.diagnostic.stationarity_norm
            worst_gap = max(worst_gap, gap)
            worst_stationarity = max(worst_stationarity, stationarity)
            if gap > QRIDGE_REFERENCE_OBJECTIVE_GAP_ATOL:
                failures.append(f"tau={tau} λ={penalty}: objective gap {gap:.3e}")
            if stationarity > QRIDGE_STATIONARITY_ATOL:
                failures.append(f"tau={tau} λ={penalty}: stationarity {stationarity:.3e}")

    assert false_rejections == 0, failures
    assert worst_gap <= QRIDGE_REFERENCE_OBJECTIVE_GAP_ATOL, failures
    assert worst_stationarity <= QRIDGE_STATIONARITY_ATOL, failures
    if fixture_id == "linear_2d":
        assert uncertifiable, "expected at least one cell with no point at provisional atol"


def test_two_feature_brute_force_agrees_with_production() -> None:
    tau = 0.65
    penalty = 1.0
    design = numpy.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [-1.0, 0.5], [0.5, -1.0]] * 6)
    targets = numpy.array([2.0, 1.0, 3.0, 0.5, 1.5] * 6)
    grid = numpy.linspace(-2.5, 3.5, 81)
    _, brute_obj = optimality.brute_force_ridge_qr_two_features(
        design, targets, tau=tau, penalty=penalty, grid=grid
    )
    model = ridge_fit.fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
    _, ref_obj, _, _ = optimality.reference_slsqp_ridge_qr(
        design, targets, tau=tau, penalty=penalty
    )
    assert model.diagnostic.final_objective <= brute_obj + 1e-6
    assert min(model.diagnostic.final_objective, ref_obj) == pytest.approx(
        min(brute_obj, ref_obj), abs=5e-4
    )
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL


def test_slsqp_and_lbfgs_objectives_match_on_fixture() -> None:
    rng = numpy.random.default_rng(8)
    design = rng.normal(size=(35, 2))
    targets = design @ numpy.array([0.8, -0.3]) + rng.normal(scale=0.15, size=35)
    for tau in (0.05, 0.5, 0.95):
        for penalty in QRIDGE_PENALTIES:
            ref_params, ref_obj, _, _ = optimality.reference_slsqp_ridge_qr(
                design, targets, tau=tau, penalty=penalty
            )
            ref_diag = optimality.stationarity_diagnostic(
                ref_params, design, targets, tau=tau, penalty=penalty
            )
            if ref_diag.stationarity_norm > QRIDGE_STATIONARITY_ATOL:
                continue
            prod = ridge_fit.fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
            gap = abs(prod.diagnostic.final_objective - ref_obj)
            assert gap <= QRIDGE_REFERENCE_OBJECTIVE_GAP_ATOL
