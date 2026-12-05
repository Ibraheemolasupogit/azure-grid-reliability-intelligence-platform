"""Adversarial numerical verification for E04B.4 ridge quantile regression."""

from __future__ import annotations

from datetime import date

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.probabilistic import (
    APPROVED_QUANTILE_LEVELS,
    ForecastSeries,
    central_intervals_from_quantiles,
    count_quantile_crossings,
    detect_and_correct_crossings,
    isotonic_correct_quantiles,
    require_probabilistic_target,
    validate_quantile_forecast,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
    QRIDGE_STATIONARITY_ATOL,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.objective import (
    mean_pinball_ridge_objective_components,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

REGION = REGION_IDS[0]
SCORING = ForecastOrigin(date(2024, 6, 10))

numpy = pytest.importorskip("numpy")
from grid_reliability.energy.forecasting.probabilistic.quantile_regression import (  # noqa: E402
    optimality,
    ridge_fit,
)


def test_intercept_only_matches_empirical_knot_search() -> None:
    y = numpy.array([5.0, 5.0, 8.0, 10.0, 15.0, 15.0, 22.0])
    tau = 0.5
    ref_b, ref_obj = optimality.best_intercept_pinball(y, tau=tau)
    design = numpy.zeros((len(y), 0))
    model = ridge_fit.fit_ridge_quantile(design, y, tau=tau, penalty=0.0)
    assert model.coefficients == ()
    assert model.intercept == pytest.approx(ref_b, abs=1e-6)
    params = numpy.array([model.intercept])
    fit_obj = optimality.objective_value(params, design, y, tau=tau, penalty=0.0)
    assert fit_obj == pytest.approx(ref_obj, abs=1e-8)
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL


def test_tied_targets_still_stationary() -> None:
    y = numpy.array([10.0] * 6 + [10.0, 11.0, 12.0])
    design = numpy.zeros((len(y), 0))
    model = ridge_fit.fit_ridge_quantile(design, y, tau=0.25, penalty=0.0)
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
    assert model.intercept >= 10.0 and model.intercept <= 12.0


def test_constant_feature_column_fits() -> None:
    y = numpy.linspace(0.0, 9.0, 10)
    design = numpy.ones((10, 1))
    model = ridge_fit.fit_ridge_quantile(design, y, tau=0.5, penalty=1.0)
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
    assert model.feature_stds == (1.0,)


def test_asymmetric_distribution_stationary() -> None:
    rng = numpy.random.default_rng(11)
    y = rng.exponential(scale=4.0, size=60) + 1.0
    design = numpy.zeros((len(y), 0))
    for tau in (0.1, 0.5, 0.9):
        model = ridge_fit.fit_ridge_quantile(design, y, tau=tau, penalty=0.01)
        assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL


def test_brute_force_matches_lbfgs_on_small_1d_problem() -> None:
    tau = 0.35
    penalty = 2.0
    x = numpy.array([-1.0, -0.5, 0.0, 0.5, 1.0, 1.5])
    y = numpy.array([2.0, 2.5, 3.0, 5.0, 6.0, 7.0])
    design = x.reshape(-1, 1)
    model = ridge_fit.fit_ridge_quantile(design, y, tau=tau, penalty=penalty)
    weights = numpy.linspace(-2.0, 4.0, 401)
    intercepts = numpy.linspace(1.0, 8.0, 401)
    brute_params, brute_obj = optimality.brute_force_ridge_qr(
        design, y, tau=tau, penalty=penalty, weight_grid=weights, intercept_grid=intercepts
    )
    fit_obj = model.diagnostic.final_objective
    assert fit_obj == pytest.approx(brute_obj, abs=3e-4)
    params = numpy.array([model.coefficients[0], model.intercept])
    assert params == pytest.approx(brute_params, abs=2e-2)


def test_collinearity_high_penalty_stationarity_or_fail_closed() -> None:
    x = numpy.linspace(-2.0, 2.0, 25)
    design = numpy.column_stack([x, x + 1e-12])
    y = 2.0 * x + numpy.sin(x)
    try:
        model = ridge_fit.fit_ridge_quantile(design, y, tau=0.5, penalty=10.0)
    except ridge_fit.QuantileRegressionOptimizationError:
        return
    assert model.diagnostic.stationarity_norm <= QRIDGE_STATIONARITY_ATOL
    assert model.coefficients[0] == pytest.approx(model.coefficients[1], rel=0.05)


def test_penalty_candidates_no_automatic_selection() -> None:
    rng = numpy.random.default_rng(9)
    design = rng.normal(size=(80, 2))
    targets = 2.0 * design[:, 0] + design[:, 1] + rng.normal(scale=0.3, size=80)
    candidates = ridge_fit.fit_ridge_quantile_penalty_candidates(
        design, targets, tau=0.5, penalties=QRIDGE_PENALTIES
    )
    assert len(candidates) == 3
    penalties = {model.penalty for model in candidates}
    assert penalties == set(QRIDGE_PENALTIES)
    pinballs = [model.diagnostic.training_mean_pinball for model in candidates]
    assert len(set(pinballs)) >= 2


def test_fit_prefix_invariant_to_appended_unused_rows() -> None:
    design = numpy.array([[0.0], [1.0], [2.0], [3.0], [5.0]])
    targets = numpy.array([1.0, 2.0, 4.0, 5.0, 9.0])
    baseline = ridge_fit.fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    extended_design = numpy.vstack([design, numpy.array([[99.0], [100.0]])])
    extended_targets = numpy.concatenate([targets, numpy.array([50.0, 60.0])])
    prefix = ridge_fit.fit_ridge_quantile(
        extended_design[: len(design)], extended_targets[: len(targets)], tau=0.5, penalty=1.0
    )
    again = ridge_fit.fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    assert prefix.coefficients == again.coefficients
    assert prefix.intercept == pytest.approx(again.intercept)
    assert baseline == again
    assert prefix.predict_one((1.5,)) == pytest.approx(baseline.predict_one((1.5,)))
    assert prefix.feature_means == baseline.feature_means


def test_predictions_invariant_when_suffix_not_passed_to_fit() -> None:
    rng = numpy.random.default_rng(0)
    prefix = rng.normal(size=(80, 2))
    suffix = rng.normal(size=(50, 2)) + 10.0
    y_pre = prefix[:, 0] + 2 * prefix[:, 1] + rng.normal(scale=0.2, size=80)
    y_suf = suffix.sum(axis=1) + 100.0
    model_pre = ridge_fit.fit_ridge_quantile_surface(prefix, y_pre, penalty=1.0)
    probe = (0.3, -0.2)
    preds_pre = ridge_fit.predict_quantiles_from_models(model_pre, probe)
    _ = ridge_fit.fit_ridge_quantile_surface(
        numpy.vstack([prefix, suffix]), numpy.concatenate([y_pre, y_suf]), penalty=1.0
    )
    model_pre_again = ridge_fit.fit_ridge_quantile_surface(prefix, y_pre, penalty=1.0)
    preds_again = ridge_fit.predict_quantiles_from_models(model_pre_again, probe)
    assert preds_pre == preds_again


def test_isotonic_pava_hand_examples() -> None:
    monotone = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0)
    assert isotonic_correct_quantiles(monotone) == monotone
    assert count_quantile_crossings(monotone) == 0
    severe = (10.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0)
    assert count_quantile_crossings(severe) == 6
    corrected = isotonic_correct_quantiles(severe)
    assert corrected == (7.0, 7.0, 7.0, 7.0, 7.0, 7.0, 7.0)
    multi = (1.0, 5.0, 4.0, 3.0, 8.0, 7.0, 9.0)
    assert isotonic_correct_quantiles(multi) == (1.0, 4.0, 4.0, 4.0, 7.5, 7.5, 9.0)


def test_predictive_median_aligns_with_tau_50() -> None:
    start = SCORING.targets(Horizon.DAY_AHEAD)[0]
    target = require_probabilistic_target(
        SCORING,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.DEMAND,
        start,
        SCORING.issued_at,
    )
    quantiles = (1.0, 5.0, 9.0, 20.0, 30.0, 40.0, 50.0)
    interval_set = central_intervals_from_quantiles(target, quantiles)
    assert interval_set.predictive_median_mw == 20.0
    assert interval_set.point_forecast_mw == interval_set.predictive_median_mw


def test_quantile_forecast_contract_after_isotonic() -> None:
    start = SCORING.targets(Horizon.DAY_AHEAD)[0]
    target = require_probabilistic_target(
        SCORING,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.WIND,
        start,
        SCORING.issued_at,
    )
    raw = (5.0, 8.0, 12.0, 10.0, 14.0, 16.0, 18.0)
    report = detect_and_correct_crossings(raw)
    assert report.crossing_count == 1
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.pipeline import (
        quantile_forecast_from_values,
    )

    forecast, _ = quantile_forecast_from_values(target, raw)
    validate_quantile_forecast(forecast)
    assert forecast.quantiles_mw[2] == pytest.approx(11.0)
    assert len(forecast.quantiles_mw) == len(APPROVED_QUANTILE_LEVELS)


def test_ridge_penalises_coefficients_not_intercept_objective_algebra() -> None:
    mean_pinball = 1.25
    assert mean_pinball_ridge_objective_components(
        mean_pinball=mean_pinball, penalty=4.0, coefficient_l2_sq=0.25
    ) == pytest.approx(mean_pinball + 0.5)


def test_stationarity_fail_closed_when_solver_lies(monkeypatch) -> None:
    import scipy.optimize as opt

    def lying_success(*_args, **_kwargs):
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
        ridge_fit.QuantileRegressionOptimizationError, match="no certified production candidate"
    ):
        ridge_fit.fit_ridge_quantile(design, targets, tau=0.5, penalty=0.01)


def test_zero_feature_std_handled_without_nan_predictions() -> None:
    design = numpy.array([[2.0], [2.0], [2.0], [2.0]])
    y = numpy.array([4.0, 4.5, 5.0, 5.5])
    model = ridge_fit.fit_ridge_quantile(design, y, tau=0.75, penalty=1.0)
    pred = model.predict_one((2.0,))
    assert numpy.isfinite(pred)
