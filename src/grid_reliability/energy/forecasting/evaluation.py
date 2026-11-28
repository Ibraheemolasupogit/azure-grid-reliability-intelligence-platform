"""Post-processing, physical-bound checks, metrics, strata and block bootstrap.

``predictions`` always has shape ``(regions, validation origins, steps)`` in MW, with the
origins in the order of the concatenated fold validation sets.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.baselines import BASELINES
from grid_reliability.energy.forecasting.features import FloatArray, daylight_mask, is_rest_day
from grid_reliability.energy.forecasting.metrics import Ratio, mean_of_defined, point_errors, ratio
from grid_reliability.energy.forecasting.prepare import TechnologyData
from grid_reliability.energy.forecasting.selection import Scores
from grid_reliability.energy.forecasting.splits import Fold, ForecastOrigin, Horizon

BOOTSTRAP_BLOCK_ORIGINS = 14
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20260201
_LONDON = ZoneInfo("Europe/London")
_SEASONS = {
    12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
    6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON",
}  # fmt: skip


@dataclass(frozen=True)
class Window:
    """Everything fixed about one task's validation points."""

    origins: tuple[ForecastOrigin, ...]
    fold_of_origin: NDArray[np.int64]  # position within ``folds``
    fold_indices: tuple[int, ...]  # position within the prepared statistics
    fold_names: tuple[str, ...]
    positions: tuple[int, ...]
    horizon: Horizon
    actual: FloatArray  # R, V, H
    scales: FloatArray  # R, V: the owning fold's MASE scale
    baselines: FloatArray  # B, R, V, H


def window(
    data: TechnologyData, folds: Sequence[Fold], fold_indices: Sequence[int], horizon: Horizon
) -> Window:
    origins = tuple(o for fold in folds for o in fold.validation)
    owner = np.array([n for n, fold in enumerate(folds) for _ in fold.validation], dtype=np.int64)
    positions = tuple(data.origin_position(o) for o in origins)
    actual = data.scoring[:, list(positions), : horizon.value]
    scales = data.mase_scales[np.array(fold_indices)[owner]].T
    if not np.isfinite(actual).all():
        raise ValueError("Every validation target needs an actual.")
    if not (np.isfinite(scales) & (scales > 0)).all():
        raise ValueError("A fold has an undefined MASE scale; selection cannot proceed.")
    return Window(
        origins,
        owner,
        tuple(fold_indices),
        tuple(fold.name for fold in folds),
        positions,
        horizon,
        actual,
        scales,
        data.baselines[:, :, list(positions), : horizon.value],
    )


# Physical bounds -------------------------------------------------------------


def bounds(data: TechnologyData) -> tuple[float, FloatArray]:
    """Lower bound and per-region upper bound. Demand has no registered upper bound."""

    upper = np.where(np.isfinite(data.capacity_mw), data.capacity_mw, np.inf)
    return 0.0, upper


def post_process(data: TechnologyData, raw: FloatArray) -> FloatArray:
    if not np.isfinite(raw).all():
        raise ValueError("Predictions must cover every point with a finite value.")
    lower, upper = bounds(data)
    return np.clip(raw, lower, upper[:, None, None])


def bound_report(data: TechnologyData, view: Window, raw: FloatArray) -> dict[str, Any]:
    """Violations of the raw predictions, before clipping."""

    _, upper = bounds(data)
    above = raw - upper[:, None, None]
    report: dict[str, Any] = {
        "points": int(raw.size),
        "below_zero": int((raw < 0).sum()),
        "largest_below_zero_mw": float(max(0.0, -raw.min())),
        "above_capacity": int((above > 0).sum()),
        "largest_above_capacity_mw": float(max(0.0, above.max())),
        "post_processing": "clip to [0, installed capacity]"
        if data.technology != "demand"
        else "clip to [0, infinity)",
    }
    if data.technology == "demand":
        # Diagnostic only: no clipping and no registered bound.
        report["above_summed_feeder_firm_capacity"] = int(
            (raw > data.firm_capacity_mw[:, None, None]).sum()
        )
    if data.technology == "solar":
        # Diagnostic only: the registered post-processing does not force night to zero.
        night = ~_daylight(data, view)
        values = raw[night]
        report["night_points"] = int(night.sum())
        report["night_above_zero"] = int((values > 1e-9).sum())
        report["largest_night_mw"] = float(max(0.0, values.max())) if values.size else 0.0
    return report


# Scores ----------------------------------------------------------------------


def fold_scores(name: str, data: TechnologyData, view: Window, predictions: FloatArray) -> Scores:
    """MASE per fold and region, from the E03A metric definitions."""

    folds = []
    for number, index in enumerate(view.fold_indices):
        chosen = view.fold_of_origin == number
        values = {}
        for r, region in enumerate(data.regions):
            errors = point_errors(
                view.actual[r, chosen].ravel().tolist(),
                predictions[r, chosen].ravel().tolist(),
            )
            value = ratio(errors.mae, float(data.mase_scales[index, r])).value
            if value is None:
                raise ValueError("Undefined MASE; selection cannot proceed.")
            values[region] = value
        folds.append(values)
    return Scores(name, tuple(folds))


def baseline_scores(data: TechnologyData, view: Window) -> list[Scores]:
    return [fold_scores(name, data, view, view.baselines[b]) for b, name in enumerate(BASELINES)]


def pooled_mae(view: Window, predictions: FloatArray) -> FloatArray:
    return np.asarray(np.abs(predictions - view.actual).mean(axis=(1, 2)))


# Detailed tables -------------------------------------------------------------


def _targets(view: Window) -> list[list[datetime]]:
    return [list(origin.targets(view.horizon)) for origin in view.origins]


def _daylight(data: TechnologyData, view: Window) -> NDArray[np.bool_]:
    targets = [t for row in _targets(view) for t in row]
    shape = (len(view.origins), view.horizon.value)
    return np.array(
        [
            np.array(daylight_mask(targets, (float(lat), float(lon)))).reshape(shape)
            for lat, lon in data.coordinates
        ]
    )


def strata_masks(data: TechnologyData, view: Window) -> dict[str, NDArray[np.bool_]]:
    """Boolean (R, V, H) masks. Peaks depend on outcomes and are diagnostic only."""

    targets = _targets(view)
    shape = view.actual.shape
    season = np.array([[_SEASONS[t.month] for t in row] for row in targets])
    rest = np.array([[is_rest_day(t.astimezone(_LONDON).date()) for t in row] for row in targets])
    changes = np.array(
        [len({t.astimezone(_LONDON).utcoffset() for t in row}) > 1 for row in targets]
    )
    masks = {name: season == name for name in ("DJF", "MAM", "JJA", "SON")}
    masks |= {
        "rest_day": rest,
        "working_day": ~rest,
        "window_with_clock_change": np.repeat(changes[:, None], view.horizon.value, axis=1),
    }
    result = {name: np.broadcast_to(mask, shape) for name, mask in masks.items()}
    if data.technology == "solar":
        daylight = _daylight(data, view)
        result |= {"daylight": daylight, "night": ~daylight}
    if data.technology == "demand":
        thresholds = data.peak_thresholds[np.array(view.fold_indices)[view.fold_of_origin]].T
        result["actual_above_training_p90"] = view.actual > thresholds[:, :, None]
    return result


def _summary(
    view: Window, predictions: FloatArray, reference: FloatArray, mask: NDArray[np.bool_]
) -> list[dict[str, Any]]:
    """Per region, pooled over the selected points."""

    result: list[dict[str, Any]] = []
    for r in range(view.actual.shape[0]):
        chosen = mask[r]
        if not chosen.any():
            result.append({"count": 0, "mae": None, "rmse": None, "bias": None,
                           "scaled_mae": None, "rmae_vs_best_baseline": None})  # fmt: skip
            continue
        error = (predictions[r] - view.actual[r])[chosen]
        scale = np.broadcast_to(view.scales[r][:, None], chosen.shape)[chosen]
        base = np.abs(reference[r] - view.actual[r])[chosen].mean()
        mae = float(np.abs(error).mean())
        result.append(
            {
                "count": int(chosen.sum()),
                "mae": mae,
                "rmse": float(np.sqrt((error**2).mean())),
                "bias": float(error.mean()),
                "scaled_mae": float((np.abs(error) / scale).mean()),
                "rmae_vs_best_baseline": ratio(mae, float(base)).value,
            }
        )
    return result


def _lead_table(
    view: Window, predictions: FloatArray, reference: FloatArray, size: int
) -> list[dict[str, Any]]:
    """Consecutive lead groups of ``size`` half-hours, averaged over regions."""

    table = []
    for group in range(view.horizon.value // size):
        part = slice(group * size, (group + 1) * size)
        error = predictions[:, :, part] - view.actual[:, :, part]
        mae = np.abs(error).mean(axis=(1, 2))
        base = np.abs(reference[:, :, part] - view.actual[:, :, part]).mean(axis=(1, 2))
        relative = [ratio(float(m), float(b)) for m, b in zip(mae, base, strict=True)]
        table.append(
            {
                "lead": group + 1,
                "mae_mw_by_region": mae.tolist(),
                "rmse_mw_by_region": np.sqrt((error**2).mean(axis=(1, 2))).tolist(),
                "bias_mw_by_region": error.mean(axis=(1, 2)).tolist(),
                "mean_scaled_mae": float(
                    (np.abs(error) / view.scales[:, :, None]).mean(axis=(1, 2)).mean()
                ),
                "mean_rmae_vs_best_baseline": mean_of_defined(relative).value,
            }
        )
    return table


def describe(
    data: TechnologyData,
    view: Window,
    predictions: FloatArray,
    scores: Scores,
    best_baseline: str,
    *,
    curves: bool,
) -> dict[str, Any]:
    reference = view.baselines[BASELINES.index(best_baseline)]
    regions: dict[str, Any] = {}
    relative: dict[str, list[Ratio]] = {name: [] for name in BASELINES}
    for r, region in enumerate(data.regions):
        actual = view.actual[r].ravel()
        errors = point_errors(actual.tolist(), predictions[r].ravel().tolist())
        entry: dict[str, Any] = {
            "mae_mw": errors.mae,
            "rmse_mw": errors.rmse,
            "bias_mw": errors.bias,
            "count": errors.count,
            "mase": scores.region(region),
        }
        for b, name in enumerate(BASELINES):
            base = float(np.abs(view.baselines[b, r] - view.actual[r]).mean())
            value = ratio(errors.mae, base)
            relative[name].append(value)
            entry[f"rmae_vs_{name}"] = value.value
        if data.technology == "demand":
            entry["mean_normalised_mae"] = ratio(errors.mae, float(np.abs(actual).mean())).value
        else:
            entry["capacity_normalised_mae"] = ratio(errors.mae, float(data.capacity_mw[r])).value
        regions[region] = entry
    result: dict[str, Any] = {
        "primary_mase": scores.primary,
        "fold_mase": dict(zip(view.fold_names, scores.fold_scores, strict=True)),
        "mean_rmae": {k: mean_of_defined(v).value for k, v in relative.items()},
        "regions": regions,
        "strata": {
            name: dict(zip(data.regions, _summary(view, predictions, reference, mask), strict=True))
            for name, mask in strata_masks(data, view).items()
        },
    }
    if view.horizon is Horizon.DAY_AHEAD:
        result["by_lead_half_hour"] = _lead_table(view, predictions, reference, 1)
    else:
        result["by_lead_day"] = _lead_table(view, predictions, reference, 48)
        if curves:
            result["by_lead_half_hour"] = _lead_table(view, predictions, reference, 1)
    return result


# Uncertainty -----------------------------------------------------------------


def block_bootstrap(
    per_origin: FloatArray,
    *,
    block: int = BOOTSTRAP_BLOCK_ORIGINS,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float, float]:
    """Mean and 95% percentile interval from a moving-block bootstrap over origins."""

    count = len(per_origin)
    if count < block:
        raise ValueError("Fewer origins than one block.")
    rng = np.random.default_rng(seed)
    blocks = math.ceil(count / block)
    means = np.empty(resamples)
    offsets = np.arange(block)
    for i in range(resamples):
        starts = rng.integers(0, count - block + 1, size=blocks)
        index = (starts[:, None] + offsets).ravel()[:count]
        means[i] = per_origin[index].mean()
    low, high = np.quantile(means, (0.025, 0.975))
    return float(per_origin.mean()), float(low), float(high)


def paired_difference(
    data: TechnologyData, view: Window, first: FloatArray, second: FloatArray
) -> dict[str, Any]:
    """``|error of first| - |error of second|``; negative favours ``first``."""

    per_origin = (np.abs(first - view.actual) - np.abs(second - view.actual)).mean(axis=2)
    scaled = (per_origin / view.scales).mean(axis=0)
    result: dict[str, Any] = {
        "mean_scaled": dict(zip(("mean", "low", "high"), block_bootstrap(scaled), strict=True)),
        "mw_by_region": {},
    }
    for r, region in enumerate(data.regions):
        result["mw_by_region"][region] = dict(
            zip(("mean", "low", "high"), block_bootstrap(per_origin[r]), strict=True)
        )
    return result
