"""Expanding chronological rolling ridge location (E04A §4.3, §5)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.benchmark import DevelopmentData, SeriesKey
from grid_reliability.energy.forecasting.models import (
    ModelConfig,
    Standardiser,
    design_matrix,
    fit_ridge_path,
)
from grid_reliability.energy.forecasting.pointintime import training_label
from grid_reliability.energy.forecasting.prepare import TechnologyData
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon
from grid_reliability.energy.forecasting.training import Rows, prediction_rows


@dataclass(frozen=True)
class RollingRidgePrediction:
    forecast_mw: NDArray[np.float64]
    training_rows: int


def regional_normaliser(
    dev: DevelopmentData,
    technology: str,
    region: str,
    scoring_origin: ForecastOrigin,
) -> float:
    series = dev.actuals[SeriesKey(technology, region)]
    if technology == "demand":
        history = series.history_known_at(scoring_origin.issued_at)
        norm = math.fsum(history) / len(history) if history else float("nan")
    else:
        norm = dev.installed_capacity_mw[SeriesKey(technology, region)]
    if not norm > 0:
        raise ValueError(f"Non-positive normaliser for {technology}/{region}.")
    return norm


def expanding_training_rows(
    prepared: TechnologyData,
    dev: DevelopmentData,
    region_index: int,
    scoring_position: int,
    scoring_origin: ForecastOrigin,
    horizon: Horizon,
) -> Rows:
    """Training rows from origins strictly before ``scoring_position`` with labels by cutoff."""

    technology = prepared.technology
    region = prepared.regions[region_index]
    series = dev.actuals[SeriesKey(technology, region)]
    norm = regional_normaliser(dev, technology, region, scoring_origin)
    raws, norms, codes, targets = [], [], [], []
    for train_pos in range(scoring_position):
        origin = prepared.origins()[train_pos]
        for step in range(horizon.value):
            target = origin.targets(horizon)[step]
            value = training_label(series, origin, target, scoring_origin.issued_at)
            if value is None:
                continue
            raws.append(prepared.features[region_index, train_pos, step])
            norms.append(norm)
            codes.append(region_index)
            targets.append(value / norm)
    if not targets:
        return Rows(
            np.empty((0, prepared.features.shape[-1])),
            np.empty(0),
            np.empty(0, dtype=np.int64),
            np.empty(0),
        )
    return Rows(
        np.vstack(raws),
        np.asarray(norms, dtype=np.float64),
        np.asarray(codes, dtype=np.int64),
        np.asarray(targets, dtype=np.float64),
    )


def fit_predict_rolling_ridge(
    *,
    prepared: TechnologyData,
    dev: DevelopmentData,
    region_index: int,
    scoring_position: int,
    scoring_origin: ForecastOrigin,
    config: ModelConfig,
    horizon: Horizon,
) -> RollingRidgePrediction:
    """One regional ridge refit at ``scoring_origin`` and prediction for that origin only."""

    rows = expanding_training_rows(
        prepared, dev, region_index, scoring_position, scoring_origin, horizon
    )
    if rows.target.size == 0:
        return RollingRidgePrediction(
            np.full(horizon.value, np.nan, dtype=np.float64),
            0,
        )
    matrix, _, _ = design_matrix(
        config,
        rows.raw,
        rows.norm,
        rows.region,
        technology=prepared.technology,
        pooled=False,
    )
    standardiser = Standardiser.fit(matrix)
    standardiser.apply_in_place(matrix)
    model = fit_ridge_path(matrix, rows.target, standardiser, [config.penalty or 0.0])[0]
    norm = regional_normaliser(
        dev, prepared.technology, prepared.regions[region_index], scoring_origin
    )
    prows = prediction_rows(prepared, 0, (region_index,), [scoring_position], horizon)
    pmatrix, _, _ = design_matrix(
        config,
        prows.raw,
        np.full(len(prows.raw), norm),
        prows.region,
        technology=prepared.technology,
        pooled=False,
    )
    standardiser.apply_in_place(pmatrix)
    forecast_norm = model.predict(pmatrix)
    return RollingRidgePrediction(forecast_norm * norm, int(rows.target.size))
