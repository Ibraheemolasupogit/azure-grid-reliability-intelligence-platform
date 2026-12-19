"""QR penalty training-window scope and bounded preflight diagnostics (E04B.6)."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest
from forecasting_support import require_forecasting_libraries

pytest.importorskip("numpy")

from grid_reliability.energy.forecasting.benchmark import load_development_data
from grid_reliability.energy.forecasting.pointintime import training_label
from grid_reliability.energy.forecasting.probabilistic.evidence import SELECTION_ORIGIN_END
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
    QuantileRegressionOptimizationError,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.location import (
    expanding_training_rows,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.preflight import (
    miniature_origins,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.qr_training import (
    WEEK_AHEAD_QR_TRAINING_ROW_CAP,
    cap_training_rows,
    fit_and_score_selection_matrix,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.runner import (
    _qr_training_origin_calendar,
    prepare_retrospective_arrays,
    resolve_qr_penalty_training_arrays,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

_PINNED_BENCHMARK_MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "processed"
    / "energy"
    / "benchmark"
    / "manifest.json"
)


@pytest.fixture(scope="module", autouse=True)
def _require_forecasting_stack() -> None:
    require_forecasting_libraries()


def test_qr_penalty_training_uses_full_t_when_scoring_fold_is_miniature() -> None:
    from forecasting_support import tiny_data

    dev = tiny_data(days=700)
    scoring_origins = (
        ForecastOrigin(date(2023, 12, 15)),
        ForecastOrigin(date(2024, 2, 1)),
        ForecastOrigin(date(2024, 3, 1)),
    )
    scoring_prepared = prepare_retrospective_arrays(dev, scoring_origins)
    qr_prepared = resolve_qr_penalty_training_arrays(dev, scoring_prepared, scoring_origins)
    assert len(qr_prepared["demand"].origins()) > len(scoring_prepared["demand"].origins())
    selection_origin = ForecastOrigin(date(2024, 3, 1))
    scoring_pos = scoring_prepared["demand"].origin_position(selection_origin)
    qr_pos = qr_prepared["demand"].origin_position(selection_origin)
    assert qr_pos > scoring_pos
    fold_rows = expanding_training_rows(
        scoring_prepared["demand"],
        dev,
        0,
        scoring_pos,
        selection_origin,
        Horizon.DAY_AHEAD,
    )
    full_rows = expanding_training_rows(
        qr_prepared["demand"],
        dev,
        0,
        qr_pos,
        selection_origin,
        Horizon.DAY_AHEAD,
    )
    assert full_rows.target.size > fold_rows.target.size


def test_qr_expanding_rows_do_not_call_training_label_beyond_cutoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from forecasting_support import tiny_data

    dev = tiny_data(days=700)
    scoring_origins = (ForecastOrigin(date(2024, 3, 1)),)
    qr_prepared = resolve_qr_penalty_training_arrays(
        dev, prepare_retrospective_arrays(dev, scoring_origins), scoring_origins
    )
    scoring_origin = scoring_origins[0]
    cutoff = scoring_origin.issued_at
    real_training_label: Callable[..., object] = training_label

    def guarded_training_label(series, origin, target, fit_cutoff):
        from grid_reliability.energy.timebase import require_aware

        limit = require_aware(fit_cutoff)
        assert limit <= cutoff
        assert origin.issued_at < limit
        return real_training_label(series, origin, target, fit_cutoff)

    monkeypatch.setattr(
        "grid_reliability.energy.forecasting.probabilistic.retrospective.location.training_label",
        guarded_training_label,
    )
    pos = qr_prepared["demand"].origin_position(scoring_origin)
    rows = expanding_training_rows(
        qr_prepared["demand"], dev, 0, pos, scoring_origin, Horizon.DAY_AHEAD
    )
    assert rows.target.size >= 30


def test_contributor_scoring_fold_remains_bounded_separate_from_qr_history() -> None:
    from forecasting_support import tiny_data

    dev = tiny_data(days=700)
    scoring_origins = miniature_origins()[:4]
    scoring_prepared = prepare_retrospective_arrays(dev, scoring_origins)
    qr_prepared = resolve_qr_penalty_training_arrays(dev, scoring_prepared, scoring_origins)
    assert len(scoring_prepared["demand"].origins()) < len(qr_prepared["demand"].origins())


def test_resolve_qr_reuses_scoring_arrays_when_fold_covers_training_partition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from forecasting_support import tiny_data

    dev = tiny_data(days=700)
    scoring_origins = (ForecastOrigin(date(2024, 1, 1)), ForecastOrigin(date(2024, 1, 2)))
    scoring_prepared = prepare_retrospective_arrays(dev, scoring_origins)
    monkeypatch.setattr(
        "grid_reliability.energy.forecasting.probabilistic.retrospective.runner._training_partition_origin_days",
        lambda: frozenset(o.day for o in scoring_origins),
    )
    reused = resolve_qr_penalty_training_arrays(dev, scoring_prepared, scoring_origins)
    assert reused == scoring_prepared


@pytest.mark.skipif(
    not _PINNED_BENCHMARK_MANIFEST.is_file() or os.environ.get("GRID_QR_BENCHMARK_DIAG") != "1",
    reason="set GRID_QR_BENCHMARK_DIAG=1 with pinned benchmark",
)
def test_week_ahead_cap_pinball_sensitivity_against_uncapped_sample() -> None:
    import numpy as np

    from grid_reliability.energy.forecasting.probabilistic.metrics import mean_pinball
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
        fit_ridge_quantile,
    )

    dev = load_development_data(_PINNED_BENCHMARK_MANIFEST.parent)
    training = prepare_retrospective_arrays(dev, _qr_training_origin_calendar(dev))
    origin = ForecastOrigin(SELECTION_ORIGIN_END)
    data = training["demand"]
    pos = data.origin_position(origin)
    rows = expanding_training_rows(data, dev, 0, pos, origin, Horizon.WEEK_AHEAD)
    design = rows.raw
    targets = rows.target * rows.norm
    assert rows.target.size > WEEK_AHEAD_QR_TRAINING_ROW_CAP
    capped = cap_training_rows(
        design, targets, horizon=Horizon.WEEK_AHEAD, seed_material="sensitivity/audit"
    )
    tau = 0.5
    penalty = 1.0
    full_model = fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
    cap_model = fit_ridge_quantile(capped.design, capped.targets, tau=tau, penalty=penalty)
    preds_full = np.array([full_model.predict_one(row) for row in design], dtype=np.float64)
    preds_cap = np.array([cap_model.predict_one(row) for row in design], dtype=np.float64)
    pinball_full = mean_pinball(targets.tolist(), preds_full.tolist(), tau)
    pinball_cap = mean_pinball(targets.tolist(), preds_cap.tolist(), tau)
    rel = abs(pinball_cap - pinball_full) / max(pinball_full, 1e-9)
    assert rel < 0.15, f"week-ahead cap sensitivity rel_error={rel:.4f}"


@pytest.mark.skipif(
    not _PINNED_BENCHMARK_MANIFEST.is_file() or os.environ.get("GRID_QR_BENCHMARK_DIAG") != "1",
    reason="set GRID_QR_BENCHMARK_DIAG=1 with pinned benchmark",
)
def test_bounded_preflight_qr_penalty_cell_rejection_rate() -> None:
    """27 cells matching preflight: late D x 3 tech x 3 penalties, day-ahead, full **T**."""

    dev = load_development_data(_PINNED_BENCHMARK_MANIFEST.parent)
    qr_prepared = prepare_retrospective_arrays(dev, _qr_training_origin_calendar(dev))
    selection_origins = tuple(
        ForecastOrigin(SELECTION_ORIGIN_END - timedelta(days=offset)) for offset in (6, 3, 0)
    )
    attempts = 0
    rejections = 0
    profile: dict[str, float] = {}
    t0 = time.perf_counter()
    for technology in ("demand", "solar", "wind"):
        data = qr_prepared[technology]
        for origin in selection_origins:
            pos = data.origin_position(origin)
            rows = expanding_training_rows(data, dev, 0, pos, origin, Horizon.DAY_AHEAD)
            if rows.target.size < 30:
                continue
            design = rows.raw
            y = rows.target * rows.norm
            for penalty in QRIDGE_PENALTIES:
                attempts += 1
                try:
                    fit_and_score_selection_matrix(
                        design,
                        y,
                        penalty=float(penalty),
                        horizon=Horizon.DAY_AHEAD,
                        seed_material=f"{origin.day}/{technology}",
                    )
                except (QuantileRegressionOptimizationError, ValueError):
                    rejections += 1
    profile["cells_seconds"] = time.perf_counter() - t0
    rate = rejections / attempts if attempts else 0.0
    assert attempts == 27
    assert rate <= 0.5, json.dumps(
        {"attempts": attempts, "rejections": rejections, "rate": rate, **profile}
    )


def test_day_ahead_penalty_selection_does_not_apply_week_ahead_row_cap() -> None:
    import numpy as np

    over_cap = WEEK_AHEAD_QR_TRAINING_ROW_CAP + 100
    design = np.ones((over_cap, 3), dtype=np.float64)
    targets = np.arange(over_cap, dtype=np.float64)
    sample = cap_training_rows(
        design, targets, horizon=Horizon.DAY_AHEAD, seed_material="day_ahead/audit"
    )
    assert not sample.subsampled
    assert sample.rows_used == over_cap
