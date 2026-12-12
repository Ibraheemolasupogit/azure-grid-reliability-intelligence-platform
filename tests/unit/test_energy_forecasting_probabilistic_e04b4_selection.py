"""Certified-candidate selection and reference-grid certification (E04B.4)."""

from __future__ import annotations

import math

import pytest
from forecasting_support import require_forecasting_libraries

numpy = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from grid_reliability.energy.forecasting.probabilistic.quantile_regression import (  # noqa: E402
    optimality,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (  # noqa: E402
    QRIDGE_STATIONARITY_ATOL,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (  # noqa: E402
    QuantileRegressionOptimizationError,
    RidgeQuantileModel,
    certified_candidate_search,
    fit_ridge_quantile,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.selection import (  # noqa: E402
    REFERENCE_FIXTURE_GRID,
    VALID_CANDIDATE_REJECTION_REASONS,
    _fixture_data,
    assert_reference_fixture_grid_contract,
    summarize_reference_fixture_grid,
)


@pytest.fixture(scope="module", autouse=True)
def _require_forecasting_stack() -> None:
    require_forecasting_libraries()


def _assert_min_objective_among_accepted(model: RidgeQuantileModel) -> None:
    selected = model.selection_audit.selected()
    assert selected is not None and selected.accepted and selected.objective is not None
    accepted_objectives = [
        item.objective
        for item in model.selection_audit.attempts
        if item.accepted and item.objective is not None
    ]
    assert selected.objective == min(accepted_objectives)
    assert model.diagnostic.final_objective == pytest.approx(selected.objective)


def test_selected_candidate_minimises_objective_among_accepted() -> None:
    rng = numpy.random.default_rng(8)
    design = rng.normal(size=(35, 2))
    targets = design @ numpy.array([0.8, -0.3]) + rng.normal(scale=0.15, size=35)
    model = fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    _assert_min_objective_among_accepted(model)
    assert model.diagnostic.selected_solver == model.selection_audit.selected().solver


def test_audit_records_rejection_reasons_on_fail_closed_cell() -> None:
    rng = numpy.random.default_rng(1)
    design = rng.normal(size=(50, 2))
    targets = 1.5 * design[:, 0] - 0.75 * design[:, 1] + rng.normal(scale=0.2, size=50) + 3.0
    with pytest.raises(QuantileRegressionOptimizationError):
        fit_ridge_quantile(design, targets, tau=0.05, penalty=1.0)

    _, _, audit = certified_candidate_search(design, targets, tau=0.05, penalty=1.0)
    assert audit.selected_index is None
    assert audit.accepted_count == 0
    assert all(
        item.rejection_reason == "stationarity_exceeds_provisional_atol"
        for item in audit.attempts
        if item.converged
    )


def test_reference_fixture_grid_certification_contract() -> None:
    summary = summarize_reference_fixture_grid()
    assert_reference_fixture_grid_contract(summary)

    for cell in summary.cells:
        seed = next(
            fixture_seed for fid, fixture_seed in REFERENCE_FIXTURE_GRID if fid == cell.fixture_id
        )
        design, targets = _fixture_data(cell.fixture_id, seed)
        _, _, audit = certified_candidate_search(
            design, targets, tau=cell.tau, penalty=cell.penalty
        )
        for attempt in audit.attempts:
            if attempt.accepted:
                assert attempt.rejection_reason is None
                assert attempt.objective is not None
                assert attempt.stationarity_norm is not None
                assert attempt.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
            elif attempt.converged:
                assert attempt.rejection_reason in VALID_CANDIDATE_REJECTION_REASONS
            else:
                assert attempt.rejection_reason in (
                    "solver_did_not_converge",
                    "non_finite_parameters",
                )

        if cell.accepted:
            model = fit_ridge_quantile(design, targets, tau=cell.tau, penalty=cell.penalty)
            assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
            assert math.isfinite(model.diagnostic.final_objective)
            _assert_min_objective_among_accepted(model)
        else:
            with pytest.raises(QuantileRegressionOptimizationError):
                fit_ridge_quantile(design, targets, tau=cell.tau, penalty=cell.penalty)
            assert audit.accepted_count == 0
            assert audit.selected_index is None


def test_brute_reference_accepts_production_on_tiny_grid() -> None:
    tau = 0.65
    penalty = 1.0
    design = numpy.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [-1.0, 0.5], [0.5, -1.0]] * 6)
    targets = numpy.array([2.0, 1.0, 3.0, 0.5, 1.5] * 6)
    grid = numpy.linspace(-2.5, 3.5, 81)
    _, brute_obj = optimality.brute_force_ridge_qr_two_features(
        design, targets, tau=tau, penalty=penalty, grid=grid
    )
    model = fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
    assert model.diagnostic.final_objective <= brute_obj + 1e-6
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
    _assert_min_objective_among_accepted(model)


def test_stationarity_fail_closed_when_solver_lies(monkeypatch: pytest.MonkeyPatch) -> None:
    import scipy.optimize as opt

    def lying_success(*_args: object, **_kwargs: object) -> opt.OptimizeResult:
        return opt.OptimizeResult(
            x=numpy.array([50.0, 50.0]),
            success=True,
            message="lying",
            nit=1,
            fun=1e6,
        )

    monkeypatch.setattr(opt, "minimize", lying_success)
    design = numpy.array([[0.0], [1.0], [2.0]])
    targets = numpy.array([1.0, 2.0, 3.0])
    with pytest.raises(
        QuantileRegressionOptimizationError, match="no certified production candidate"
    ):
        fit_ridge_quantile(design, targets, tau=0.5, penalty=0.01)
