"""QR training subsampling guards (E04B.6 / R-57)."""

from __future__ import annotations

import pytest
from forecasting_support import require_forecasting_libraries

pytest.importorskip("numpy")

from grid_reliability.energy.forecasting.probabilistic.retrospective.qr_training import (
    WEEK_AHEAD_QR_TRAINING_ROW_CAP,
    cap_training_rows,
)
from grid_reliability.energy.forecasting.splits import Horizon


@pytest.fixture(scope="module", autouse=True)
def _require_forecasting_stack() -> None:
    require_forecasting_libraries()


def test_week_ahead_subsample_is_deterministic_and_capped() -> None:
    import numpy as np

    design = np.ones((WEEK_AHEAD_QR_TRAINING_ROW_CAP + 50, 4), dtype=np.float64)
    targets = np.linspace(0.0, 1.0, design.shape[0], dtype=np.float64)
    first = cap_training_rows(design, targets, horizon=Horizon.WEEK_AHEAD, seed_material="origin/a")
    second = cap_training_rows(
        design, targets, horizon=Horizon.WEEK_AHEAD, seed_material="origin/a"
    )
    assert first.subsampled and first.rows_used == WEEK_AHEAD_QR_TRAINING_ROW_CAP
    assert np.array_equal(first.design, second.design)
    assert np.array_equal(first.targets, second.targets)
