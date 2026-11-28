"""Assemble one fold's training and prediction rows, fit, and predict in MW."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TypeAlias

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingRegressor

from grid_reliability.energy.forecasting.features import FloatArray
from grid_reliability.energy.forecasting.models import (
    ModelConfig,
    RidgeModel,
    Standardiser,
    design_matrix,
    fit_boosting,
    fit_ridge_path,
)
from grid_reliability.energy.forecasting.prepare import TechnologyData
from grid_reliability.energy.forecasting.splits import Fold, Horizon

Model: TypeAlias = "RidgeModel | HistGradientBoostingRegressor"


@dataclass(frozen=True)
class Rows:
    raw: FloatArray
    norm: FloatArray
    region: NDArray[np.int64]
    # Normalised training target; empty for prediction rows.
    target: FloatArray


def groups(data: TechnologyData, arm: str) -> list[tuple[int, ...]]:
    """Region index sets that each get one fitted model."""

    every = tuple(range(len(data.regions)))
    if arm == "global":
        return [every]
    if arm == "regional":
        return [(r,) for r in every]
    raise ValueError(f"Unknown arm: {arm}.")


def training_rows(data: TechnologyData, fold: int, group: Sequence[int], horizon: Horizon) -> Rows:
    raws, norms, codes, targets = [], [], [], []
    for r in group:
        labels = data.labels[fold, r, :, : horizon.value]
        usable = np.isfinite(labels)
        norm = data.normalisers[fold, r]
        raws.append(data.features[r, :, : horizon.value][usable])
        norms.append(np.full(int(usable.sum()), norm))
        codes.append(np.full(int(usable.sum()), r, dtype=np.int64))
        targets.append(labels[usable] / norm)
    return Rows(
        np.concatenate(raws), np.concatenate(norms), np.concatenate(codes), np.concatenate(targets)
    )


def prediction_rows(
    data: TechnologyData,
    fold: int,
    group: Sequence[int],
    positions: Sequence[int],
    horizon: Horizon,
) -> Rows:
    count = len(positions) * horizon.value
    raw = np.concatenate(
        [data.features[r, list(positions), : horizon.value].reshape(count, -1) for r in group]
    )
    norm = np.concatenate([np.full(count, data.normalisers[fold, r]) for r in group])
    region = np.concatenate([np.full(count, r, dtype=np.int64) for r in group])
    return Rows(raw, norm, region, np.empty(0))


@dataclass(frozen=True)
class Fitted:
    model: Model
    columns: list[str]
    training_rows: int


def fit(
    data: TechnologyData,
    configs: Sequence[ModelConfig],
    fold: int,
    group: Sequence[int],
    horizon: Horizon,
    *,
    weather: bool = True,
) -> list[Fitted]:
    """Fit ``configs`` on one fold.

    Several configurations are accepted only for ridge penalties that share one design
    matrix. Every statistic used here comes from this fold's training rows or cutoff.
    """

    first = configs[0]
    if len(configs) > 1 and (
        first.family != "ridge"
        or len({(c.family, c.temperature_window_hours) for c in configs}) != 1
    ):
        raise ValueError("Only ridge penalties can share a design matrix.")
    rows = training_rows(data, fold, group, horizon)
    matrix, columns, categorical = design_matrix(
        first,
        rows.raw,
        rows.norm,
        rows.region,
        technology=data.technology,
        pooled=len(group) > 1,
        weather=weather,
    )
    if first.family == "ridge":
        standardiser = Standardiser.fit(matrix)
        standardiser.apply_in_place(matrix)
        models: list[Model] = list(
            fit_ridge_path(matrix, rows.target, standardiser, [c.penalty or 0.0 for c in configs])
        )
    else:
        models = [fit_boosting(first, matrix, rows.target, categorical)]
    return [Fitted(model, columns, len(rows.target)) for model in models]


def predict(
    data: TechnologyData,
    config: ModelConfig,
    model: Model,
    fold: int,
    group: Sequence[int],
    positions: Sequence[int],
    horizon: Horizon,
    *,
    weather: bool = True,
) -> FloatArray:
    """Raw, unclipped predictions in MW with shape ``(regions in group, origins, steps)``."""

    rows = prediction_rows(data, fold, group, positions, horizon)
    matrix, _, _ = design_matrix(
        config,
        rows.raw,
        rows.norm,
        rows.region,
        technology=data.technology,
        pooled=len(group) > 1,
        weather=weather,
    )
    values = np.asarray(model.predict(matrix), dtype=float) * rows.norm
    return values.reshape(len(group), len(positions), horizon.value)


def run_folds(
    data: TechnologyData,
    configs: Sequence[ModelConfig],
    arm: str,
    folds: Sequence[Fold],
    horizon: Horizon,
    *,
    fold_indices: Sequence[int] | None = None,
    weather: bool = True,
) -> tuple[list[FloatArray], list[int]]:
    """Predictions over the concatenated validation origins of ``folds``.

    ``fold_indices`` locates each fold's statistics and labels in ``data``.
    """

    indices = list(fold_indices) if fold_indices is not None else list(range(len(folds)))
    for fold, index in zip(folds, indices, strict=True):
        if data.fold_names[index] != fold.name:
            raise ValueError("Fold statistics do not belong to this fold.")
    total = sum(len(fold.validation) for fold in folds)
    outputs = [np.full((len(data.regions), total, horizon.value), np.nan) for _ in configs]
    rows_used = [0] * len(folds)
    offset = 0
    for number, (fold, index) in enumerate(zip(folds, indices, strict=True)):
        positions = [data.origin_position(origin) for origin in fold.validation]
        for group in groups(data, arm):
            fitted = fit(data, configs, index, group, horizon, weather=weather)
            rows_used[number] += fitted[0].training_rows
            for c, (config, item) in enumerate(zip(configs, fitted, strict=True)):
                outputs[c][list(group), offset : offset + len(positions)] = predict(
                    data,
                    config,
                    item.model,
                    index,
                    group,
                    positions,
                    horizon,
                    weather=weather,
                )
        offset += len(positions)
    return outputs, rows_used
