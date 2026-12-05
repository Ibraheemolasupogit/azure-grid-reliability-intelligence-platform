"""End-to-end ridge QR intervals on one probabilistic target."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from grid_reliability.energy.forecasting.probabilistic.contracts import (
    ForecastSeries,
    PredictionIntervalSet,
    ProbabilisticTarget,
    QuantileForecast,
)
from grid_reliability.energy.forecasting.probabilistic.postprocess import (
    PostProcessReport,
    post_process_interval_set,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.crossing import (
    QuantileCrossingReport,
    detect_and_correct_crossings,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.intervals import (
    central_intervals_from_quantiles,
)
from grid_reliability.energy.forecasting.probabilistic.schema import validate_quantile_forecast

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
        RidgeQuantileModel,
    )


@dataclass(frozen=True)
class RidgeQRResult:
    quantile_forecast: QuantileForecast
    interval_set_raw: PredictionIntervalSet
    interval_set: PredictionIntervalSet  # after physical post-processing
    crossing_report: QuantileCrossingReport
    post_process_report: PostProcessReport


def quantile_forecast_from_values(
    target: ProbabilisticTarget,
    quantiles_mw: Sequence[float],
    *,
    apply_isotonic: bool = True,
) -> tuple[QuantileForecast, QuantileCrossingReport]:
    report = detect_and_correct_crossings(quantiles_mw)
    if apply_isotonic:
        values = report.corrected_quantiles_mw
    else:
        values = tuple(float(value) for value in quantiles_mw)
    forecast = QuantileForecast(target, values)
    validate_quantile_forecast(forecast)
    return forecast, report


def ridge_qr_interval_result(
    target: ProbabilisticTarget,
    models: Sequence[RidgeQuantileModel],
    scoring_features: Sequence[float],
    *,
    series: ForecastSeries,
    installed_capacity_mw: float | None = None,
) -> RidgeQRResult:
    """Build validated quantiles, central intervals, and physical post-processing."""

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
        predict_quantiles_from_models,
    )

    raw_quantiles = predict_quantiles_from_models(models, scoring_features)
    forecast, crossing = quantile_forecast_from_values(target, raw_quantiles)
    raw_intervals = central_intervals_from_quantiles(target, forecast.quantiles_mw)
    processed, pp_report = post_process_interval_set(
        raw_intervals,
        location_mw=raw_intervals.point_forecast_mw,
        series=series,
        installed_capacity_mw=installed_capacity_mw,
    )
    return RidgeQRResult(forecast, raw_intervals, processed, crossing, pp_report)


def fit_and_score_training_matrix(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    penalty: float,
) -> tuple[tuple[RidgeQuantileModel, ...], dict[float, float]]:
    """Fit all τ at one explicit penalty; pinball reported for runner scoring (E04B.6)."""

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
        evaluate_surface_pinball,
        fit_ridge_quantile_surface,
    )

    models = fit_ridge_quantile_surface(design, targets, penalty=penalty)
    metrics = evaluate_surface_pinball(models, design, targets)
    return models, metrics
