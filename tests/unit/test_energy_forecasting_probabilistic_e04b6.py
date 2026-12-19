"""E04B.6 retrospective integration, selection and leakage guards."""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from grid_reliability.energy.forecasting.probabilistic.conformal import (
    E04B6_PINBALL_TOLERANCE_FACTOR,
    E04B6_SELECTION_PINBALL_TAUS,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    SELECTION_ORIGIN_START,
    RetrospectivePartition,
    calibration_contributor_exclusions,
    classify_origin,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.checkpoint import (
    CHECKPOINT_SCHEMA,
    load_checkpoint,
    write_checkpoint,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.selection import (
    FrozenUncertaintyMethod,
    MethodMetricSlice,
    MethodSelectionError,
    require_selection_metrics,
    select_frozen_uncertainty_method,
    select_qr_penalties_per_tau,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin


def test_calibration_excludes_c_on_selection_origin() -> None:
    origin = ForecastOrigin(date(2024, 3, 1))
    assert classify_origin(origin).value == "RETROSPECTIVE_SELECTION"
    assert RetrospectivePartition.CALIBRATION in calibration_contributor_exclusions(origin)


def test_method_selection_prefers_conformal_when_within_tolerance() -> None:
    rbi = MethodMetricSlice({tau: 1.0 for tau in E04B6_SELECTION_PINBALL_TAUS}, 10.0)
    conformal = MethodMetricSlice(
        {tau: 1.0 * E04B6_PINBALL_TOLERANCE_FACTOR for tau in E04B6_SELECTION_PINBALL_TAUS},
        9.5,
    )
    outcome = select_frozen_uncertainty_method(rbi, conformal)
    assert outcome.frozen_method is FrozenUncertaintyMethod.CONFORMAL
    assert outcome.conformal_eligible is True


def test_method_selection_fails_closed_on_incomplete_pinball() -> None:
    rbi = MethodMetricSlice({0.5: 1.0}, 10.0)
    conformal = MethodMetricSlice({0.1: 1.0, 0.5: 1.0, 0.9: 1.0}, 9.0)
    with pytest.raises(MethodSelectionError, match="RBI pinball incomplete"):
        select_frozen_uncertainty_method(rbi, conformal)


def test_require_selection_metrics_rejects_nonfinite_winkler() -> None:
    slice_ = MethodMetricSlice({tau: 1.0 for tau in E04B6_SELECTION_PINBALL_TAUS}, math.inf)
    with pytest.raises(MethodSelectionError, match="Winkler"):
        require_selection_metrics(slice_, label="RBI")


def test_method_selection_falls_back_to_rbi_and_discloses() -> None:
    rbi = MethodMetricSlice({0.1: 1.0, 0.5: 1.0, 0.9: 1.0}, 10.0)
    conformal = MethodMetricSlice({0.1: 2.0, 0.5: 1.0, 0.9: 1.0}, 11.0)
    outcome = select_frozen_uncertainty_method(rbi, conformal)
    assert outcome.frozen_method is FrozenUncertaintyMethod.RBI
    assert outcome.negative_conformal_disclosure is not None


def test_qr_penalty_selection_picks_lowest_pinball() -> None:
    chosen = select_qr_penalties_per_tau(
        {
            (0.5, 0.01): 0.9,
            (0.5, 1.0): 0.8,
            (0.5, 10.0): 0.85,
        }
    )
    assert chosen[0.5] == 1.0


def test_checkpoint_restart_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "checkpoint.json"
    write_checkpoint(
        path,
        {
            "schema": CHECKPOINT_SCHEMA,
            "protocol_sha256": "abc",
            "last_completed_origin_day": "2024-01-15",
            "contributor_error_count": 3,
            "stage": "contributors",
            "extra": {},
        },
    )
    state = load_checkpoint(path)
    assert state.last_completed_origin_day == "2024-01-15"


def test_miniature_retrospective_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from forecasting_support import require_forecasting_libraries, tiny_data

    require_forecasting_libraries()
    from grid_reliability.energy.forecasting.probabilistic.retrospective.runner import (
        RetrospectiveRunConfig,
        prepare_retrospective_arrays,
        run_retrospective_benchmark,
    )

    dev = tiny_data(days=700)
    origins = (
        ForecastOrigin(date(2023, 12, 15)),
        ForecastOrigin(SELECTION_ORIGIN_START + timedelta(days=14)),
        ForecastOrigin(SELECTION_ORIGIN_START + timedelta(days=21)),
        ForecastOrigin(date(2024, 10, 25)),
    )
    prepared = prepare_retrospective_arrays(dev, origins)
    assert set(prepared) == {"demand", "solar", "wind"}
    benchmark_root = tmp_path / "benchmark"
    benchmark_root.mkdir()

    from grid_reliability.energy.forecasting.probabilistic import retrospective as retro_pkg
    from grid_reliability.energy.forecasting.probabilistic import temporal as temporal_pkg

    monkeypatch.setattr(
        retro_pkg.runner,
        "load_development_data",
        lambda _root: dev,
    )
    monkeypatch.setattr(
        temporal_pkg,
        "FORECASTING_REGION_IDS",
        frozenset(prepared["demand"].regions),
    )
    summary = run_retrospective_benchmark(
        RetrospectiveRunConfig(
            tmp_path / "run",
            benchmark_root,
            origins,
            # Scenarios on tiny_data are exercised in e04b5 tests; keep this path bounded.
            enable_scenarios=False,
            qr_penalty_horizons=(),
            qr_audit_week_ahead_rows=False,
        )
    )
    assert summary.contributor_errors > 0
    assert summary.method_selection.frozen_method
    assert summary.origins_scored == len(origins)
    assert summary.metrics_by_partition.get("interval_baseline_pinball")
    assert summary.metrics_by_partition.get("conditional_strata_pinball")
