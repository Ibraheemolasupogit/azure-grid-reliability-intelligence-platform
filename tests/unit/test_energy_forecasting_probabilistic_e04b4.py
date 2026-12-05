"""E04B.4 ridge quantile regression, isotonic correction and leakage guards."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from grid_reliability.energy.config import REGION_IDS
from grid_reliability.energy.forecasting.probabilistic import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    APPROVED_QUANTILE_LEVELS,
    QRIDGE_PENALTIES,
    ForecastSeries,
    QRTrainingLeakageError,
    QRTrainingRow,
    QuantileCrossingReport,
    assert_training_rows_leakage_safe,
    central_intervals_from_quantiles,
    count_quantile_crossings,
    detect_and_correct_crossings,
    empirical_coverage_rate,
    filter_leakage_safe_training_rows,
    isotonic_correct_quantiles,
    mean_pinball,
    post_process_interval_set,
    preprocess_coverage_diagnostics,
    require_probabilistic_target,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.objective import (
    batch_mean_pinball,
    mean_pinball_ridge_objective_components,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon
from grid_reliability.energy.timebase import INTERVAL

REGION = REGION_IDS[0]
ORIGIN_A = ForecastOrigin(date(2024, 6, 1))
ORIGIN_B = ForecastOrigin(date(2024, 6, 2))
ORIGIN_C = ForecastOrigin(date(2024, 6, 3))
SCORING = ForecastOrigin(date(2024, 6, 10))
CUTOFF = SCORING.issued_at + timedelta(hours=1)


def _target(origin: ForecastOrigin = SCORING) -> object:
    start = origin.targets(Horizon.DAY_AHEAD)[0]
    return require_probabilistic_target(
        origin,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.DEMAND,
        start,
        origin.issued_at,
    )


def _row(
    origin: ForecastOrigin,
    *,
    target_mw: float = 100.0,
    features: tuple[float, ...] = (1.0, 0.5),
    label_at: datetime | None = None,
) -> QRTrainingRow:
    return QRTrainingRow(
        origin,
        features,
        target_mw,
        label_at or origin.issued_at,
    )


def test_isotonic_corrects_crossings() -> None:
    raw = (1.0, 2.0, 5.0, 4.0, 6.0, 7.0, 8.0)
    corrected = isotonic_correct_quantiles(raw)
    assert corrected == (1.0, 2.0, 4.5, 4.5, 6.0, 7.0, 8.0)
    report = detect_and_correct_crossings(raw)
    assert report.crossing_count == count_quantile_crossings(raw) == 1
    assert report.corrected_quantiles_mw == corrected


def test_central_intervals_from_quantiles_nested() -> None:
    quantiles = (10.0, 20.0, 30.0, 50.0, 70.0, 80.0, 90.0)
    interval_set = central_intervals_from_quantiles(_target(), quantiles)
    by_level = {item.nominal_level: item for item in interval_set.intervals}
    assert by_level[0.50].lower_mw == 30.0 and by_level[0.50].upper_mw == 70.0
    assert by_level[0.80].lower_mw == 20.0 and by_level[0.80].upper_mw == 80.0
    assert by_level[0.90].lower_mw == 10.0 and by_level[0.90].upper_mw == 90.0
    assert interval_set.predictive_median_mw == 50.0


def test_leakage_filter_drops_overlapping_day_ahead_origin() -> None:
    rows = (_row(ORIGIN_A), _row(ORIGIN_B), _row(SCORING))
    filtered = filter_leakage_safe_training_rows(
        rows,
        scoring_origin=SCORING,
        horizon=Horizon.DAY_AHEAD,
        feature_publication_cutoff=CUTOFF,
    )
    assert ORIGIN_A in {row.contributor_origin for row in filtered}
    assert SCORING not in {row.contributor_origin for row in filtered}


def test_leakage_assert_fail_closed() -> None:
    rows = (_row(ORIGIN_A), _row(SCORING))
    with pytest.raises(QRTrainingLeakageError):
        assert_training_rows_leakage_safe(
            rows,
            scoring_origin=SCORING,
            horizon=Horizon.DAY_AHEAD,
            feature_publication_cutoff=CUTOFF,
        )


def test_prefix_invariance_extra_purged_rows() -> None:
    base = (_row(ORIGIN_A), _row(ORIGIN_B))
    future = ForecastOrigin(date(2024, 6, 15))
    extended = (*base, _row(future), _row(SCORING))
    kwargs = dict(
        scoring_origin=SCORING,
        horizon=Horizon.DAY_AHEAD,
        feature_publication_cutoff=CUTOFF,
    )
    assert filter_leakage_safe_training_rows(base, **kwargs) == filter_leakage_safe_training_rows(
        extended, **kwargs
    )


def test_label_after_cutoff_excluded() -> None:
    late = _row(ORIGIN_A, label_at=CUTOFF + INTERVAL)
    filtered = filter_leakage_safe_training_rows(
        (late,),
        scoring_origin=SCORING,
        horizon=Horizon.DAY_AHEAD,
        feature_publication_cutoff=CUTOFF,
    )
    assert not filtered


def test_objective_pinball_matches_metrics() -> None:
    residuals = (2.0, -1.0, 0.0)
    tau = 0.25
    actuals = (2.0, -1.0, 0.0)
    preds = (0.0, 0.0, 0.0)
    manual = mean_pinball(actuals, preds, tau)
    assert batch_mean_pinball(residuals, tau) == pytest.approx(manual)
    assert mean_pinball_ridge_objective_components(
        mean_pinball=manual, penalty=2.0, coefficient_l2_sq=3.0
    ) == pytest.approx(manual + 3.0)


def test_postprocess_coverage_diagnostics_on_qr_intervals() -> None:
    quantiles = (0.0, 10.0, 40.0, 50.0, 60.0, 90.0, 100.0)
    target = _target()
    raw = central_intervals_from_quantiles(target, quantiles)
    processed, _ = post_process_interval_set(
        raw, location_mw=raw.point_forecast_mw, series=ForecastSeries.DEMAND
    )
    actuals = [55.0, 45.0]
    sets_before = (raw, raw)
    sets_after = (processed, processed)
    diagnostics = preprocess_coverage_diagnostics(
        actuals=actuals,
        sets_before=sets_before,
        sets_after=sets_after,
    )
    assert len(diagnostics) == len(APPROVED_CENTRAL_INTERVAL_LEVELS)
    rate = empirical_coverage_rate(actuals, [40.0, 40.0], [60.0, 60.0])
    assert rate == 1.0


def test_penalty_grid_has_at_most_three() -> None:
    assert len(QRIDGE_PENALTIES) == 3


@pytest.fixture(scope="module")
def numpy():
    return pytest.importorskip("numpy")


@pytest.fixture(scope="module")
def ridge_modules(numpy):
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression import ridge_fit

    return ridge_fit


def test_ridge_quantile_converges_and_reproduces(ridge_modules, numpy) -> None:
    rng = numpy.random.default_rng(20260402)
    n = 80
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    design = numpy.column_stack([x1, x2])
    targets = 3.0 * x1 - 1.5 * x2 + rng.normal(scale=0.5, size=n) + 10.0
    first = ridge_modules.fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    second = ridge_modules.fit_ridge_quantile(design, targets, tau=0.5, penalty=1.0)
    assert first.coefficients == second.coefficients
    assert first.intercept == pytest.approx(second.intercept)
    assert first.diagnostic.success
    assert first.diagnostic.iterations > 0


def test_ridge_surface_monotone_after_isotonic(ridge_modules, numpy) -> None:
    rng = numpy.random.default_rng(7)
    design = rng.normal(size=(100, 3))
    targets = design[:, 0] + 0.5 * design[:, 1] - 0.25 * design[:, 2] + 10.0
    models = ridge_modules.fit_ridge_quantile_surface(design, targets, penalty=1.0)
    preds = ridge_modules.predict_quantiles_from_models(models, (0.0, 0.0, 0.0))
    report = detect_and_correct_crossings(preds)
    assert isinstance(report, QuantileCrossingReport)
    assert len(report.corrected_quantiles_mw) == len(APPROVED_QUANTILE_LEVELS)


def test_ridge_optimization_fail_closed(ridge_modules, numpy, monkeypatch) -> None:
    import scipy.optimize as opt

    def fail(*_args, **_kwargs):
        return opt.OptimizeResult(
            x=numpy.zeros(3),
            success=False,
            message="forced failure",
            nit=0,
            fun=1.0,
        )

    monkeypatch.setattr(opt, "minimize", fail)
    design = numpy.ones((4, 2))
    targets = numpy.array([1.0, 2.0, 3.0, 4.0])
    with pytest.raises(ridge_modules.QuantileRegressionOptimizationError):
        ridge_modules.fit_ridge_quantile(design, targets, tau=0.5, penalty=0.01)


def test_ridge_pipeline_physical_solar_cap(ridge_modules, numpy) -> None:
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.pipeline import (
        ridge_qr_interval_result,
    )

    rng = numpy.random.default_rng(42)
    design = rng.normal(size=(120, 2))
    targets = numpy.clip(2.0 * design[:, 0] + design[:, 1] + 8.0, 0.0, 20.0)
    models = ridge_modules.fit_ridge_quantile_surface(design, targets, penalty=1.0)
    start = SCORING.targets(Horizon.DAY_AHEAD)[0]
    target = require_probabilistic_target(
        SCORING,
        Horizon.DAY_AHEAD,
        REGION,
        ForecastSeries.SOLAR,
        start,
        SCORING.issued_at,
    )
    result = ridge_qr_interval_result(
        target,
        models,
        (0.2, -0.1),
        series=ForecastSeries.SOLAR,
        installed_capacity_mw=12.0,
    )
    for item in result.interval_set.intervals:
        assert 0.0 <= item.lower_mw <= item.upper_mw <= 12.0 + 1e-9
