"""Failed-fit detection for frozen models.

The prediction checks read forecasts, forecast weather, solar geometry and frozen training
statistics only. They take no actual value, so whether an evaluation is stopped cannot
depend on how accurate it turned out to be.

Solar zeros at night are legitimate: zero rules apply to *productive* half-hours only.
All thresholds were fixed before the reserved year was opened. They are judgement, not
statistics, and they cannot detect every kind of bad forecast.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.features import INDEX, FloatArray
from grid_reliability.energy.forecasting.models import RidgeModel

BLOCK_STEPS = 48
# A raw forecast whose range over one 48-step block is at most this is constant.
CONSTANT_TOLERANCE_MW = 1e-9
# A clipped renewable forecast at or below this is zero.
ZERO_TOLERANCE_MW = 1e-6
# Sun at least 10 degrees up at the middle of the half-hour.
SOLAR_MINIMUM_SIN_ELEVATION = math.sin(math.radians(10.0))
# Productive also needs forecast irradiance (solar) or forecast wind speed (wind) at or above
# this quantile of the training values; for solar, of values with the sun high enough.
PRODUCTIVE_DRIVER_QUANTILE = 0.25
# A block is judged only if it has at least this many productive half-hours.
MINIMUM_PRODUCTIVE_STEPS = 6
# Largest share of all productive half-hours that may be forecast as zero.
MAXIMUM_PRODUCTIVE_ZERO_SHARE = 0.05
# Raw (unclipped) plausibility limits, as multiples of installed capacity or of the
# regional demand normaliser. Deliberately wide: ordinary ridge overshoot passes.
RENEWABLE_RAW_LIMITS = (-1.0, 2.0)
DEMAND_RAW_LIMITS = (0.0, 5.0)

DRIVER_COLUMNS = {"solar": "irradiance", "wind": "wind_speed"}


def thresholds_record() -> dict[str, Any]:
    return {
        "block_steps": BLOCK_STEPS,
        "constant_tolerance_mw": CONSTANT_TOLERANCE_MW,
        "zero_tolerance_mw": ZERO_TOLERANCE_MW,
        "solar_minimum_sin_elevation": SOLAR_MINIMUM_SIN_ELEVATION,
        "productive_driver_quantile": PRODUCTIVE_DRIVER_QUANTILE,
        "productive_driver_columns": DRIVER_COLUMNS,
        "minimum_productive_steps": MINIMUM_PRODUCTIVE_STEPS,
        "maximum_productive_zero_share": MAXIMUM_PRODUCTIVE_ZERO_SHARE,
        "renewable_raw_limits_in_capacity": list(RENEWABLE_RAW_LIMITS),
        "demand_raw_limits_in_normalisers": list(DEMAND_RAW_LIMITS),
    }


def _eligible(technology: str, features: FloatArray) -> NDArray[np.bool_]:
    if technology == "solar":
        return np.asarray(
            features[..., INDEX["sin_solar_elevation"]] >= SOLAR_MINIMUM_SIN_ELEVATION
        )
    return np.ones(features.shape[:-1], dtype=bool)


def productive_threshold(technology: str, training_features: FloatArray) -> float:
    """From one region's training features only. Called at fit time and then frozen."""

    values = training_features[..., INDEX[DRIVER_COLUMNS[technology]]]
    chosen = values[_eligible(technology, training_features)]
    if not chosen.size or not np.isfinite(chosen).all():
        raise ValueError("A productive-period threshold cannot be determined.")
    return float(np.quantile(chosen, PRODUCTIVE_DRIVER_QUANTILE))


def productive_mask(technology: str, features: FloatArray, threshold: float) -> NDArray[np.bool_]:
    driver = features[..., INDEX[DRIVER_COLUMNS[technology]]]
    return np.asarray(_eligible(technology, features) & (driver >= threshold))


def _failure(code: str, region: str | None, count: int, first: object = None) -> dict[str, Any]:
    return {"code": code, "region": region, "count": count, "first_origin": first}


def check_predictions(
    technology: str,
    regions: Sequence[str],
    expected_origins: Sequence[str],
    predicted_origins: Sequence[str],
    raw: FloatArray,
    features: FloatArray,
    *,
    steps: int,
    capacity_mw: FloatArray,
    normalisers: FloatArray,
    thresholds: Sequence[float] | None,
) -> dict[str, Any]:
    """Check raw MW forecasts of shape ``(regions, origins, steps)``.

    ``features`` has shape ``(regions, origins, at least steps, columns)``. NaN marks a
    value that was never written (or computed as NaN); infinities are reported apart.
    """

    failures: list[dict[str, Any]] = []
    report: dict[str, Any] = {"passed": False, "failures": failures, "regions": {}}
    shape = (len(regions), len(expected_origins), steps)
    if list(predicted_origins) != list(expected_origins) or raw.shape != shape:
        absent = sorted(set(expected_origins) - set(predicted_origins))
        failures.append(
            _failure("MISSING_PREDICTIONS", None, len(absent), absent[0] if absent else None)
        )
        return report
    for r, region in enumerate(regions):
        values = raw[r]
        for code, bad in (
            ("MISSING_OR_NAN_PREDICTIONS", np.isnan(values)),
            ("NON_FINITE_PREDICTIONS", np.isinf(values)),
        ):
            if bad.any():
                origin = expected_origins[int(np.argmax(bad.any(axis=1)))]
                failures.append(_failure(code, region, int(bad.sum()), origin))
    if failures:
        return report

    def blocks(array: np.ndarray) -> np.ndarray:
        return array.reshape(len(expected_origins), steps // BLOCK_STEPS, BLOCK_STEPS)

    def add(code: str, region: str, flagged_by_origin: NDArray[np.bool_], count: int) -> None:
        if count:
            origin = expected_origins[int(np.argmax(flagged_by_origin))]
            failures.append(_failure(code, region, count, origin))

    for r, region in enumerate(regions):
        values = raw[r]
        constant = np.ptp(blocks(values), axis=2) <= CONSTANT_TOLERANCE_MW
        add("CONSTANT_FORECAST_BLOCK", region, constant.any(axis=1), int(constant.sum()))
        repeated = np.zeros(len(expected_origins), dtype=bool)
        repeated[1:] = (values[1:] == values[:-1]).all(axis=1)
        add("IDENTICAL_TO_PREVIOUS_ORIGIN", region, repeated, int(repeated.sum()))

        if technology == "demand":
            low, high = (limit * float(normalisers[r]) for limit in DEMAND_RAW_LIMITS)
        else:
            low, high = (limit * float(capacity_mw[r]) for limit in RENEWABLE_RAW_LIMITS)
        outside = (values < low) | (values > high)
        add("IMPLAUSIBLE_MAGNITUDE", region, outside.any(axis=1), int(outside.sum()))

        if technology == "demand":
            report["regions"][region] = {"points": int(values.size)}
            continue
        if thresholds is None:
            raise ValueError("Renewable checks need frozen productive-period thresholds.")
        region_features = features[r, :, :steps]
        productive = productive_mask(technology, region_features, thresholds[r])
        zero = np.clip(values, 0.0, capacity_mw[r]) <= ZERO_TOLERANCE_MW
        judged = blocks(productive).sum(axis=2) >= MINIMUM_PRODUCTIVE_STEPS
        all_zero = judged & (blocks(zero | ~productive).all(axis=2))
        add("ALL_ZERO_IN_PRODUCTIVE_PERIOD", region, all_zero.any(axis=1), int(all_zero.sum()))
        total, zeros = int(productive.sum()), int((zero & productive).sum())
        entry: dict[str, Any] = {
            "points": int(values.size),
            "productive_points": total,
            "productive_zero_points": zeros,
            "zero_points_outside_productive_periods": int((zero & ~productive).sum()),
        }
        if technology == "solar":
            night = region_features[..., INDEX["sin_solar_elevation"]] <= 0
            entry["night_points"] = int(night.sum())
            # Legitimate: reported, never a failure.
            entry["night_zero_points"] = int((zero & night).sum())
        report["regions"][region] = entry
        if total == 0:
            # Without a productive half-hour the zero rules prove nothing.
            failures.append(_failure("NO_PRODUCTIVE_PERIOD_TO_CHECK", region, 0))
        elif zeros / total > MAXIMUM_PRODUCTIVE_ZERO_SHARE:
            flagged = (zero & productive).any(axis=1)
            add("EXCESS_ZEROS_IN_PRODUCTIVE_PERIODS", region, flagged, zeros)
    report["passed"] = not failures
    return report


def check_fit(
    model: RidgeModel,
    *,
    training_rows: int,
    columns: int,
    training_error: float,
    constant_error: float,
) -> list[str]:
    """Training-time failure codes. Errors are normalised in-sample MAE on training rows.

    ``constant_error`` is that of the training median. A model no better than a constant
    has not learned, which is how the E03B boosting failure presented.
    """

    parameters = (
        model.coefficients,
        model.standardiser.mean,
        model.standardiser.scale,
        np.array([model.intercept]),
    )
    codes = []
    if not all(np.isfinite(p).all() for p in parameters):
        return ["NON_FINITE_PARAMETERS"]
    if not (model.standardiser.scale > 0).all():
        codes.append("NON_POSITIVE_FEATURE_SCALE")
    if len(model.coefficients) != columns:
        codes.append("COEFFICIENT_COUNT_MISMATCH")
    if not np.any(model.coefficients != 0):
        codes.append("ALL_COEFFICIENTS_ZERO")
    if training_rows <= columns:
        codes.append("TOO_FEW_TRAINING_ROWS")
    if not (math.isfinite(training_error) and training_error < constant_error):
        codes.append("NO_BETTER_THAN_CONSTANT")
    return codes
