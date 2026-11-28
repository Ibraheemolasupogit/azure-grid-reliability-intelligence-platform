"""Paired baseline comparisons with origin-level uncertainty.

The unit of resampling is the forecast origin, never the half-hour. Adjacent week-ahead
windows share six of their seven target days, so their errors are dependent. Two things
acknowledge this: the registered moving-block bootstrap uses blocks of 14 origins (longer
than the overlap), and week-ahead results are also shown on origins spaced seven days apart,
whose target windows do not overlap. Neither makes origins independent: weather and model
error persist for longer than a window.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from grid_reliability.energy.forecasting import evaluation
from grid_reliability.energy.forecasting.features import FloatArray
from grid_reliability.energy.forecasting.prepare import TechnologyData
from grid_reliability.energy.forecasting.splits import Horizon

SENSITIVITY_BLOCK_ORIGINS = 28
AUTOCORRELATION_LAGS = (1, 6, 7, 14)
NON_OVERLAPPING_SPACING_DAYS = 7


def uncertainty_record() -> dict[str, Any]:
    return {
        "unit": "forecast origin; paired mean absolute-error difference over the window",
        "sign": "model minus baseline; negative favours the model",
        "scaling": "each region divided by its frozen MASE scale, then the 3-region mean",
        "primary_interval": {
            "method": "moving-block bootstrap, 95% percentile",
            "block_origins": evaluation.BOOTSTRAP_BLOCK_ORIGINS,
            "resamples": evaluation.BOOTSTRAP_RESAMPLES,
            "seed": evaluation.BOOTSTRAP_SEED,
        },
        "sensitivity_block_origins": SENSITIVITY_BLOCK_ORIGINS,
        "autocorrelation_lags_origins": list(AUTOCORRELATION_LAGS),
        "week_ahead_non_overlapping_spacing_days": NON_OVERLAPPING_SPACING_DAYS,
        "multiplicity": "no adjustment; intervals are descriptive, not hypothesis tests",
    }


def autocorrelation(values: FloatArray, lag: int) -> float | None:
    """``None`` where undefined: too short, or no variation."""

    if len(values) <= lag + 1:
        return None
    centred = values - values.mean()
    denominator = float((centred**2).sum())
    if denominator <= 1e-18:
        return None
    return float((centred[lag:] * centred[:-lag]).sum() / denominator)


def origin_summary(view: evaluation.Window, scaled: FloatArray) -> dict[str, Any]:
    low, median, high = np.quantile(scaled, (0.1, 0.5, 0.9))
    summary: dict[str, Any] = {
        "origins": len(scaled),
        "mean": float(scaled.mean()),
        "median": float(median),
        "p10": float(low),
        "p90": float(high),
        "share_of_origins_model_better": float((scaled < 0).mean()),
        "autocorrelation": {str(lag): autocorrelation(scaled, lag) for lag in AUTOCORRELATION_LAGS},
    }
    if view.horizon is Horizon.WEEK_AHEAD:
        # Phases are by calendar date, so a gap in origins could not create an overlap.
        phase = np.array([o.day.toordinal() % NON_OVERLAPPING_SPACING_DAYS for o in view.origins])
        subsets = [
            {
                "phase": value,
                "origins": int((phase == value).sum()),
                "mean": float(scaled[phase == value].mean()),
            }
            for value in range(NON_OVERLAPPING_SPACING_DAYS)
            if (phase == value).any()
        ]
        means = [item["mean"] for item in subsets]
        summary["non_overlapping_subsets"] = {
            "subsets": subsets,
            "lowest_mean": min(means),
            "highest_mean": max(means),
        }
    return summary


def paired_comparison(
    data: TechnologyData, view: evaluation.Window, model: FloatArray, baseline: FloatArray
) -> dict[str, Any]:
    """Both forecasts are scored on identical points of the same origins."""

    if model.shape != view.actual.shape or baseline.shape != view.actual.shape:
        raise ValueError("Paired forecasts must cover identical points.")
    per_origin = (np.abs(model - view.actual) - np.abs(baseline - view.actual)).mean(axis=2)
    scaled = (per_origin / view.scales).mean(axis=0)
    mean, low, high = evaluation.block_bootstrap(scaled, block=SENSITIVITY_BLOCK_ORIGINS)
    return {
        "interval": evaluation.paired_difference(data, view, model, baseline),
        "sensitivity_interval": {"mean": mean, "low": low, "high": high},
        "origin_level": origin_summary(view, scaled),
    }
