"""Bounded representative computational preflight (E04B.6)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from grid_reliability.energy.forecasting.benchmark import require_pinned_benchmark
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    CALIBRATION_ORIGIN_END,
    SELECTION_ORIGIN_END,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.receipt import (
    RECEIPT_NAME,
    build_retrospective_receipt,
    sha256_file,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.runner import (
    RetrospectiveRunConfig,
    protocol_sha256,
    run_retrospective_benchmark,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin, Horizon

PREFLIGHT_ORIGIN_COUNT = 7
PREFLIGHT_SCHEMA = "e04b6-preflight-1"


def miniature_origins(*, include_calibration: bool = True) -> tuple[ForecastOrigin, ...]:
    """Seven late representative origins on **T**, **D**, and **C** (all horizons + scenarios)."""

    training_anchor = (ForecastOrigin(date(2023, 12, 15)),)
    late_selection = tuple(
        ForecastOrigin(SELECTION_ORIGIN_END - timedelta(days=offset)) for offset in (6, 3, 0)
    )
    if not include_calibration:
        return training_anchor + late_selection
    late_calibration = tuple(
        ForecastOrigin(CALIBRATION_ORIGIN_END - timedelta(days=offset)) for offset in (6, 3, 0)
    )
    return training_anchor + late_selection + late_calibration


def run_preflight(
    *,
    run_dir: Path,
    benchmark_root: Path,
    code_sha256: str,
) -> dict[str, Any]:
    checksums = require_pinned_benchmark(benchmark_root)
    origins = miniature_origins()
    summary = run_retrospective_benchmark(
        RetrospectiveRunConfig(
            run_dir,
            benchmark_root,
            origins,
            enable_scenarios=True,
            qr_penalty_horizons=(Horizon.DAY_AHEAD,),
            qr_audit_week_ahead_rows=True,
            qr_penalty_max_regions=1,
        )
    )
    rejection_rate = (
        summary.qr_solver_rejections / summary.qr_solver_attempts
        if summary.qr_solver_attempts
        else 0.0
    )
    peak_gb = summary.peak_rss_bytes / 1e9
    feasible = peak_gb <= 4.0 and rejection_rate <= 0.5
    report: dict[str, Any] = {
        "schema": PREFLIGHT_SCHEMA,
        "feasibility": "GO" if feasible else "NO-GO",
        "origins": [str(o.day) for o in origins],
        "forecasting_tasks": [
            "demand/day_ahead",
            "demand/week_ahead",
            "solar/day_ahead",
            "solar/week_ahead",
            "wind/day_ahead",
            "wind/week_ahead",
        ],
        "horizons_exercised": [Horizon.DAY_AHEAD.name, Horizon.WEEK_AHEAD.name],
        "scenario_count": 200,
        "peak_rss_bytes": summary.peak_rss_bytes,
        "peak_rss_gb": round(peak_gb, 3),
        "wall_seconds": round(summary.seconds, 3),
        "qr_solver_rejection_rate": rejection_rate,
        "qr_solver_attempts": summary.qr_solver_attempts,
        "projected_full_runtime_hours": summary.projected_full_runtime_hours,
        "projected_storage_bytes": summary.projected_storage_bytes,
        "method_selection": {
            "frozen_method": summary.method_selection.frozen_method.value,
            "conformal_eligible": summary.method_selection.conformal_eligible,
        },
        "proposed_command": (
            "python scripts/run_probabilistic_retrospective.py --run RUN_DIR "
            "--benchmark BENCHMARK_ROOT full --threads 4"
        ),
    }
    receipt = build_retrospective_receipt(
        benchmark={"checksums": checksums, "root": str(benchmark_root)},
        protocol_sha256=protocol_sha256(),
        code_sha256=code_sha256,
        partitions={"miniature": [str(o.day) for o in origins]},
        method_selection=summary.method_selection,
        metrics_summary=summary.metrics_by_partition,
        preflight=report,
        qr_penalties={str(k): v for k, v in summary.qr_penalties.items()},
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / RECEIPT_NAME
    path.write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    report["receipt_sha256"] = sha256_file(path)
    (run_dir / "preflight.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    return report
