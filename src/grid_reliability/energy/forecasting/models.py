"""Ridge and histogram gradient boosting with fold-fitted preprocessing.

Nothing here splits data. Boosting runs with ``early_stopping=False``; the penalty and all
other settings come from the predeclared grids and are compared on temporal folds only.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from grid_reliability.energy.forecasting.features import INDEX, FloatArray

RANDOM_STATE = 20260201
BOOSTING_ITERATIONS = 300
RIDGE_PENALTIES = (0.01, 0.1, 1.0, 10.0, 100.0, 1000.0)
TEMPERATURE_WINDOWS_HOURS = (24, 48)
TEMPERATURE_HINGES = tuple(range(3, 25, 3))
WIND_KNOTS = tuple(range(2, 17, 2))
FAMILIES = ("ridge", "boosting")
ARMS = ("regional", "global")
_CHUNK = 50_000
_LAGS = ("lag_daily", "lag_weekly", "latest", "same_slot_mean_7", "mean_last_24h", "mean_last_7d")
_AGES = ("lag_daily_age_days", "lag_weekly_age_days")
_ANNUAL = ("sin_year", "cos_year", "sin_half_year", "cos_half_year")


@dataclass(frozen=True)
class ModelConfig:
    family: str
    penalty: float | None = None
    temperature_window_hours: int | None = None
    learning_rate: float | None = None
    max_leaf_nodes: int | None = None
    min_samples_leaf: int | None = None

    @property
    def name(self) -> str:
        if self.family == "ridge":
            window = self.temperature_window_hours
            return f"ridge-a{self.penalty:g}" + ("" if window is None else f"-t{window}")
        return (
            f"boosting-lr{self.learning_rate:g}-leaf{self.max_leaf_nodes}"
            f"-min{self.min_samples_leaf}"
        )

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


def configurations(family: str, technology: str) -> tuple[ModelConfig, ...]:
    """The predeclared search space: at most 12 per family, technology and task."""

    if family == "ridge":
        windows: tuple[int | None, ...] = (
            TEMPERATURE_WINDOWS_HOURS if technology == "demand" else (None,)
        )
        return tuple(
            ModelConfig("ridge", penalty=penalty, temperature_window_hours=window)
            for window, penalty in product(windows, RIDGE_PENALTIES)
        )
    if family == "boosting":
        return tuple(
            ModelConfig("boosting", learning_rate=rate, max_leaf_nodes=nodes, min_samples_leaf=leaf)
            for rate, nodes, leaf in product((0.03, 0.1), (15, 31, 63), (100, 500))
        )
    raise ValueError(f"Unknown family: {family}.")


# Design matrices -------------------------------------------------------------

Column = tuple[str, FloatArray]


def _scaled(raw: FloatArray, norm: FloatArray, name: str) -> FloatArray:
    """A load column divided by the row's fold-fitted normaliser."""

    return raw[:, INDEX[name]] / norm


def _ridge_columns(
    raw: FloatArray, norm: FloatArray, technology: str, window: int | None, weather: bool
) -> Iterator[Column]:
    lead = raw[:, INDEX["lead_days"]]
    slot = raw[:, INDEX["local_slot"]]
    if technology == "demand":
        rest = raw[:, INDEX["rest_day"]]
        for value, flag in product(range(48), (0, 1)):
            yield f"slot{value}_rest{flag}", ((slot == value) & (rest == flag)).astype(float)
        for day in range(7):
            yield f"weekday{day}", (raw[:, INDEX["local_weekday"]] == day).astype(float)
    else:
        for value in range(48):
            yield f"slot{value}", (slot == value).astype(float)
    for name in (*_ANNUAL, "clock_change", "lead_days"):
        yield name, raw[:, INDEX[name]]
    lags = {name: _scaled(raw, norm, name) for name in _LAGS}
    yield from lags.items()
    for name in _AGES:
        yield name, raw[:, INDEX[name]]
    interactions = {k: lags[k] for k in ("lag_daily", "lag_weekly", "latest", "mean_last_24h")}
    if technology == "demand":
        if weather:
            temperature = raw[:, INDEX["temperature"]]
            trailing = raw[:, INDEX[f"temperature_mean_{window}h"]]
            yield "temperature", temperature
            yield "temperature_trailing", trailing
            for knot in TEMPERATURE_HINGES:
                yield f"temperature_hinge{knot}", np.maximum(0.0, trailing - knot)
            interactions |= {"temperature": temperature, "temperature_trailing": trailing}
    elif technology == "solar":
        elevation = np.maximum(0.0, raw[:, INDEX["sin_solar_elevation"]])
        yield "elevation", elevation
        interactions["elevation"] = elevation
        if weather:
            irradiance = raw[:, INDEX["irradiance"]] / 1000.0
            yield "irradiance", irradiance
            yield "irradiance_x_elevation", irradiance * elevation
            yield "irradiance_squared", irradiance**2
            interactions["irradiance"] = irradiance
    elif technology == "wind":
        if weather:
            speed = raw[:, INDEX["wind_speed"]]
            yield "wind_speed", speed
            for knot in WIND_KNOTS:
                yield f"wind_hinge{knot}", np.maximum(0.0, speed - knot)
            interactions["wind_speed"] = speed
    else:
        raise ValueError(f"Unknown technology: {technology}.")
    for name, values in interactions.items():
        yield f"lead_x_{name}", lead * values


def _boosting_columns(
    raw: FloatArray, norm: FloatArray, technology: str, weather: bool
) -> Iterator[Column]:
    names = ["lead_days", "local_slot", *_ANNUAL]
    if technology == "demand":
        names += ["local_weekday", "rest_day", "clock_change"]
        forecast = ["temperature", "temperature_mean_24h", "temperature_mean_48h"]
    else:
        names += ["clock_change"]
        forecast = ["irradiance"] if technology == "solar" else ["wind_speed"]
        if technology == "solar":
            names += ["sin_solar_elevation"]
    for name in names + (forecast if weather else []) + list(_AGES):
        yield name, raw[:, INDEX[name]]
    for name in _LAGS:
        yield name, _scaled(raw, norm, name)


def design_matrix(
    config: ModelConfig,
    raw: FloatArray,
    norm: FloatArray,
    region: NDArray[np.int64],
    *,
    technology: str,
    pooled: bool,
    weather: bool = True,
) -> tuple[FloatArray, list[str], list[bool]]:
    """Matrix, column names and a categorical mask, built in one preallocated array.

    ``weather=False`` removes forecast weather. It exists only for the R-07 ablation.
    """

    def columns(rows: FloatArray, scale: FloatArray, codes: NDArray[np.int64]) -> Iterator[Column]:
        if config.family == "ridge":
            yield from _ridge_columns(
                rows, scale, technology, config.temperature_window_hours, weather
            )
            if pooled:
                for code in range(3):
                    yield f"region{code}", (codes == code).astype(float)
        else:
            yield from _boosting_columns(rows, scale, technology, weather)
            if pooled:
                yield "region", codes.astype(float)

    names = [name for name, _ in columns(raw[:1], norm[:1], region[:1])]
    matrix = np.empty((len(raw), len(names)))
    # Chunked so that temporary columns stay small beside the final matrix.
    for start in range(0, len(raw), _CHUNK):
        part = slice(start, start + _CHUNK)
        for position, (_, values) in enumerate(columns(raw[part], norm[part], region[part])):
            matrix[part, position] = values
    categorical = [pooled and config.family == "boosting" and name == "region" for name in names]
    return matrix, names, categorical


# Ridge -----------------------------------------------------------------------


@dataclass(frozen=True)
class Standardiser:
    mean: FloatArray
    scale: FloatArray

    @classmethod
    def fit(cls, matrix: FloatArray) -> Standardiser:
        """Training-fold column statistics, accumulated in chunks."""

        count, width = matrix.shape
        total = np.zeros(width)
        for start in range(0, count, _CHUNK):
            total += matrix[start : start + _CHUNK].sum(axis=0)
        mean = total / count
        squares = np.zeros(width)
        for start in range(0, count, _CHUNK):
            squares += ((matrix[start : start + _CHUNK] - mean) ** 2).sum(axis=0)
        scale = np.sqrt(squares / count)
        # A column constant in this fold carries no information; it becomes all zero.
        constant = np.ptp(matrix, axis=0) == 0
        mean[constant] = matrix[0, constant]
        scale[constant] = 1.0
        return cls(mean, scale)

    def apply_in_place(self, matrix: FloatArray) -> None:
        for start in range(0, len(matrix), _CHUNK):
            part = matrix[start : start + _CHUNK]
            part -= self.mean
            part /= self.scale


@dataclass(frozen=True)
class RidgeModel:
    standardiser: Standardiser
    coefficients: FloatArray
    intercept: float

    def predict(self, matrix: FloatArray) -> FloatArray:
        """``matrix`` is unstandardised and is not modified."""

        result = np.empty(len(matrix))
        for start in range(0, len(matrix), _CHUNK):
            part = (matrix[start : start + _CHUNK] - self.standardiser.mean) / (
                self.standardiser.scale
            )
            result[start : start + _CHUNK] = part @ self.coefficients + self.intercept
        return result


def fit_ridge_path(
    standardised: FloatArray,
    target: FloatArray,
    standardiser: Standardiser,
    penalties: Sequence[float],
) -> list[RidgeModel]:
    """One model per penalty from an already standardised training matrix.

    Columns are centred, so the intercept is the target mean and scikit-learn needs no
    intercept step. That also stops it modifying or copying the matrix.
    """

    intercept = float(target.mean())
    centred = target - intercept
    models = []
    for penalty in penalties:
        fitted = Ridge(alpha=penalty, fit_intercept=False, copy_X=False, solver="cholesky")
        fitted.fit(standardised, centred)
        models.append(RidgeModel(standardiser, np.array(fitted.coef_, dtype=float), intercept))
    return models


# Boosting --------------------------------------------------------------------


def fit_boosting(
    config: ModelConfig, matrix: FloatArray, target: FloatArray, categorical: list[bool]
) -> HistGradientBoostingRegressor:
    model = HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=config.learning_rate,
        max_leaf_nodes=config.max_leaf_nodes,
        min_samples_leaf=config.min_samples_leaf,
        max_iter=BOOSTING_ITERATIONS,
        categorical_features=categorical if any(categorical) else None,
        # The default turns on a random validation split for large samples.
        early_stopping=False,
        random_state=RANDOM_STATE,
    )
    model.fit(matrix, target)
    return model


# Artefacts -------------------------------------------------------------------


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_model(
    directory: Path,
    name: str,
    model: RidgeModel | HistGradientBoostingRegressor,
    metadata: dict[str, Any],
) -> dict[str, str]:
    """Ridge is stored as plain JSON; boosting needs joblib, which is pickle-based."""

    directory.mkdir(parents=True, exist_ok=True)
    if isinstance(model, RidgeModel):
        path = directory / f"{name}.json"
        payload = {
            **metadata,
            "mean": model.standardiser.mean.tolist(),
            "scale": model.standardiser.scale.tolist(),
            "coefficients": model.coefficients.tolist(),
            "intercept": model.intercept,
        }
        path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    else:
        path = directory / f"{name}.joblib"
        joblib.dump(model, path)
        (directory / f"{name}.meta.json").write_text(
            json.dumps(metadata, sort_keys=True), encoding="utf-8"
        )
    return {"file": path.name, "sha256": _digest(path)}


def load_model(
    directory: Path, record: dict[str, str]
) -> RidgeModel | HistGradientBoostingRegressor:
    """Verify the recorded checksum first.

    A joblib file can run code when loaded. Load only artefacts you created, with the
    checksum taken from a manifest you trust; a checksum does not make a file safe.
    """

    path = directory / record["file"]
    if _digest(path) != record["sha256"]:
        raise ValueError(f"Artefact checksum mismatch: {path.name}.")
    if path.suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        return RidgeModel(
            Standardiser(np.array(payload["mean"]), np.array(payload["scale"])),
            np.array(payload["coefficients"]),
            float(payload["intercept"]),
        )
    loaded = joblib.load(path)
    if not isinstance(loaded, HistGradientBoostingRegressor):
        raise ValueError(f"Unexpected artefact type: {path.name}.")
    return loaded
