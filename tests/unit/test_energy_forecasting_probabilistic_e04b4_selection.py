"""Certified-candidate selection and reference-grid certification (E04B.4)."""

from __future__ import annotations

import pytest
from forecasting_support import require_forecasting_libraries

numpy = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (  # noqa: E402
    QuantileRegressionOptimizationError,
    certified_candidate_search,
    fit_ridge_quantile,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.selection import (  # noqa: E402
    summarize_reference_fixture_grid,
)


@pytest.fixture(scope="module", autouse=True)
def _require_forecasting_stack() -> None:
    require_forecasting_libraries()


def test_selected_candidate_minimises_objective_among_accepted() -> None:
    rng = numpy.random.default_rng(8)
    design = rng.normal(size=(35, 2))
    targets = design @ numpy.array([0.8, -0.3]) + rng.normal(scale=0.15, size=35)
    model = fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    selected = model.selection_audit.selected()
    assert selected is not None and selected.accepted
    accepted_objectives = [
        item.objective
        for item in model.selection_audit.attempts
        if item.accepted and item.objective is not None
    ]
    assert selected.objective == min(accepted_objectives)
    assert model.diagnostic.selected_solver == selected.solver
    assert model.diagnostic.final_objective == pytest.approx(selected.objective)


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


def test_reference_fixture_grid_certification_counts() -> None:
    summary = summarize_reference_fixture_grid()
    assert summary.total == 63
    assert summary.accepted == 60
    assert summary.rejected_solver_failure == 0
    assert summary.rejected_stationarity_only == 3
    assert summary.rejected_no_certified_candidate == 0
    assert summary.accepted + summary.rejected_stationarity_only == summary.total
