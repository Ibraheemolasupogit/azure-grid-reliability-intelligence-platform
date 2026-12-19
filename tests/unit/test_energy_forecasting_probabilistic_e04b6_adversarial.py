"""Adversarial leakage and failure-path checks for E04B.6."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from grid_reliability.energy.forecasting.probabilistic.calibration import (
    eligible_calibration_errors,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    RetrospectivePartition,
)
from grid_reliability.energy.forecasting.probabilistic.residuals import (
    ForecastProvenance,
    OriginForecastError,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.checkpoint import (
    load_checkpoint,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.receipt import (
    ReceiptError,
    verify_retrospective_receipt,
)
from grid_reliability.energy.forecasting.probabilistic.temporal import require_probabilistic_target
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon


def _row(scoring_day: date, contributor_day: date) -> OriginForecastError:
    from grid_reliability.energy.config import REGION_IDS

    region = REGION_IDS[0]
    contributor = ForecastOrigin(contributor_day)
    scoring = ForecastOrigin(scoring_day)
    target_start = contributor.targets(Horizon.DAY_AHEAD)[0]
    target = require_probabilistic_target(
        contributor,
        Horizon.DAY_AHEAD,
        region,
        __import__(
            "grid_reliability.energy.forecasting.probabilistic.contracts",
            fromlist=["ForecastSeries"],
        ).ForecastSeries.DEMAND,
        target_start,
        scoring.issued_at,
    )
    return OriginForecastError(
        contributor,
        target,
        10.0,
        9.0,
        ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,
    )


def test_calibration_pool_excludes_c_partition_contributors() -> None:
    scoring = ForecastOrigin(date(2024, 9, 1))
    rows = (
        _row(date(2024, 9, 1), date(2024, 1, 10)),
        _row(date(2024, 9, 1), date(2024, 7, 10)),
    )
    eligible = eligible_calibration_errors(
        rows,
        scoring,
        Horizon.DAY_AHEAD,
        exclude_contributor_partitions=frozenset({RetrospectivePartition.CALIBRATION}),
    )
    assert len(eligible) == 1
    assert eligible[0].contributor_origin.day == date(2024, 1, 10)


def test_missing_receipt_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(ReceiptError, match="Missing"):
        verify_retrospective_receipt(
            tmp_path / "missing.json", expected_protocol_sha256="a", expected_code_sha256="b"
        )


def test_fresh_checkpoint_stage(tmp_path: Path) -> None:
    state = load_checkpoint(tmp_path / "checkpoint.json")
    assert state.stage == "fresh"


def test_checkpoint_protocol_mismatch_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from forecasting_support import require_forecasting_libraries, tiny_data

    require_forecasting_libraries()
    from grid_reliability.energy.forecasting.probabilistic.retrospective.checkpoint import (
        CHECKPOINT_SCHEMA,
        write_checkpoint,
    )
    from grid_reliability.energy.forecasting.probabilistic.retrospective.runner import (
        RetrospectiveRunConfig,
        run_retrospective_benchmark,
    )

    run_dir = tmp_path / "run"
    path = run_dir / "checkpoint.json"
    write_checkpoint(
        path,
        {
            "schema": CHECKPOINT_SCHEMA,
            "protocol_sha256": "deadbeef",
            "last_completed_origin_day": "2024-01-15",
            "contributor_error_count": 1,
            "stage": "contributors",
            "extra": {},
        },
    )
    (run_dir / "contributor_forecasts.jsonl").write_text("", encoding="utf-8")
    origins = (ForecastOrigin(date(2024, 1, 16)),)
    dev = tiny_data(days=90)
    from grid_reliability.energy.forecasting.probabilistic import retrospective as retro_pkg

    monkeypatch.setattr(retro_pkg.runner, "load_development_data", lambda _root: dev)
    with pytest.raises(ValueError, match="protocol"):
        run_retrospective_benchmark(
            RetrospectiveRunConfig(
                run_dir,
                tmp_path / "benchmark",
                origins,
                enable_scenarios=False,
            )
        )
