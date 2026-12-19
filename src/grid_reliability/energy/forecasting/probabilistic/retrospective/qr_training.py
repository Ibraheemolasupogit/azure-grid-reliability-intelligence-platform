"""Week-ahead QR training subsampling for retrospective selection (E04B.6, R-57)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.splits import Horizon

# Certified fits use the same SLSQP / stationarity gates; subsampling applies only to
# partition-D penalty scoring, not production QR intervals on E04C.
#
# Week-ahead cap (R-57): E04A §4.2 requires the full expanding **T** window at each cutoff.
# Week-ahead expanding matrices exceed memory targets (~160k+ rows x p); partition-**D** penalty
# selection therefore draws a deterministic SHA-256 subsample of at most
# ``WEEK_AHEAD_QR_TRAINING_ROW_CAP`` rows. Day-ahead selection uses a separate higher cap
# (``DAY_AHEAD_QR_TRAINING_ROW_CAP``); production E04C ridge QR is uncapped.
WEEK_AHEAD_QR_TRAINING_ROW_CAP = 8_192
DAY_AHEAD_QR_TRAINING_ROW_CAP = 32_768


@dataclass(frozen=True)
class QRTrainingSample:
    design: NDArray[np.float64]
    targets: NDArray[np.float64]
    rows_total: int
    rows_used: int
    subsampled: bool


def _deterministic_subsample_indices(
    *, total: int, cap: int, seed_material: str
) -> NDArray[np.int64]:
    digest = hashlib.sha256(seed_material.encode()).digest()
    seed = int.from_bytes(digest[:8], "big", signed=False) % (2**32 - 1)
    rng = np.random.default_rng(seed)
    chosen = rng.choice(total, size=cap, replace=False)
    return np.sort(chosen.astype(np.int64))


def cap_training_rows(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    horizon: Horizon,
    seed_material: str,
) -> QRTrainingSample:
    """Reduce week-ahead design rows before ridge QR fits while keeping reproducibility."""

    total = int(design.shape[0])
    cap = (
        WEEK_AHEAD_QR_TRAINING_ROW_CAP
        if horizon is Horizon.WEEK_AHEAD
        else DAY_AHEAD_QR_TRAINING_ROW_CAP
    )
    if total <= cap:
        return QRTrainingSample(design, targets, total, total, False)
    idx = _deterministic_subsample_indices(total=total, cap=cap, seed_material=seed_material)
    return QRTrainingSample(design[idx], targets[idx], total, cap, True)


def fit_and_score_selection_matrix(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    penalty: float,
    horizon: Horizon,
    seed_material: str,
) -> tuple[dict[float, float], QRTrainingSample]:
    """Fit ridge QR at one penalty; return pinballs and sampling audit."""

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.pipeline import (
        fit_and_score_training_matrix,
    )

    sample = cap_training_rows(design, targets, horizon=horizon, seed_material=seed_material)
    _, pinballs = fit_and_score_training_matrix(sample.design, sample.targets, penalty=penalty)
    return pinballs, sample
