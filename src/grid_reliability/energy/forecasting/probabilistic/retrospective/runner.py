"""Chronological retrospective probabilistic benchmark orchestration (E04B.6)."""

from __future__ import annotations

import json
import math
import resource
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from grid_reliability.energy.forecasting.benchmark import (
    DevelopmentData,
    SeriesKey,
    load_development_data,
)
from grid_reliability.energy.forecasting.features import INDEX
from grid_reliability.energy.forecasting.holdout_protocol import FROZEN_MODELS
from grid_reliability.energy.forecasting.pointintime import PointInTimeView
from grid_reliability.energy.forecasting.prepare import TechnologyData, prepare_technology
from grid_reliability.energy.forecasting.probabilistic.baselines import (
    INTERVAL_BASELINE_KINDS,
    interval_baseline_point,
)
from grid_reliability.energy.forecasting.probabilistic.conformal import (
    E04B6_SELECTION_PINBALL_TAUS,
    build_conformal_intervals,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_QUANTILE_LEVELS,
    ForecastSeries,
    PredictionIntervalSet,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    EvidenceClass,
    RetrospectivePartition,
    assert_e04b_origins,
    calibration_contributor_exclusions,
    classify_origin,
    partition_origins,
)
from grid_reliability.energy.forecasting.probabilistic.metrics import mean_winkler, pinball_loss
from grid_reliability.energy.forecasting.probabilistic.postprocess import (
    post_process_interval_set,
    preprocess_coverage_diagnostics,
)
from grid_reliability.energy.forecasting.probabilistic.purging import chronologically_before
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
    QuantileRegressionOptimizationError,
)
from grid_reliability.energy.forecasting.probabilistic.rbi import build_rbi_intervals
from grid_reliability.energy.forecasting.probabilistic.residuals import (
    ForecastProvenance,
    OriginForecastError,
    collect_origin_errors,
    extract_origin_forecast_error,
    receiving_calibration_cutoff,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.checkpoint import (
    CHECKPOINT_NAME,
    CHECKPOINT_SCHEMA,
    load_checkpoint,
    write_checkpoint,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.high_demand import (
    high_demand_threshold_mw,
    is_high_demand_point,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.location import (
    expanding_training_rows,
    fit_predict_rolling_ridge,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.qr_training import (
    cap_training_rows,
    fit_and_score_selection_matrix,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.selection import (
    MethodMetricSlice,
    MethodSelectionOutcome,
    select_frozen_uncertainty_method,
    select_qr_penalties_per_tau,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import SCENARIO_COUNT
from grid_reliability.energy.forecasting.probabilistic.scenarios.diagnostics import (
    scenario_batch_stability,
    spearman_distance_diagnostic,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.estimation import (
    estimate_copula_dependence,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.generation import (
    StepMarginalQuantiles,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.streaming import (
    stream_scenarios_by_origin,
)
from grid_reliability.energy.forecasting.probabilistic.schema import ProbabilisticSchemaError
from grid_reliability.energy.forecasting.probabilistic.temporal import require_probabilistic_target
from grid_reliability.energy.forecasting.splits import (
    FIRST_TRAINING_ORIGIN,
    LAST_DEVELOPMENT_ORIGIN,
    Fold,
    ForecastOrigin,
    Horizon,
    ReservedDataError,
    require_development_interval,
    require_development_origin,
)
from grid_reliability.energy.forecasting.supervisor_budget import MEMORY_TARGET_BYTES
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import format_utc, parse_utc

_SERIES = {
    "demand": ForecastSeries.DEMAND,
    "solar": ForecastSeries.SOLAR,
    "wind": ForecastSeries.WIND,
}
_HORIZON_TASKS = (
    ("demand", Horizon.DAY_AHEAD),
    ("demand", Horizon.WEEK_AHEAD),
    ("solar", Horizon.DAY_AHEAD),
    ("solar", Horizon.WEEK_AHEAD),
    ("wind", Horizon.DAY_AHEAD),
    ("wind", Horizon.WEEK_AHEAD),
)


@dataclass(frozen=True)
class RetrospectiveRunConfig:
    run_dir: Path
    benchmark_root: Path
    origins: tuple[ForecastOrigin, ...]
    enable_scenarios: bool = True
    # Penalty scoring runs on these horizons only; week-ahead rows may still be audited.
    qr_penalty_horizons: tuple[Horizon, ...] = (Horizon.DAY_AHEAD, Horizon.WEEK_AHEAD)
    qr_audit_week_ahead_rows: bool = True
    # 0 = score every region on **D**; preflight may use 1 for bounded runtime.
    qr_penalty_max_regions: int = 0


@dataclass
class RetrospectiveRunSummary:
    seconds: float
    peak_rss_bytes: int
    origins_scored: int
    contributor_errors: int
    qr_solver_rejections: int
    qr_solver_attempts: int
    method_selection: MethodSelectionOutcome
    qr_penalties: dict[float, float]
    metrics_by_partition: dict[str, Any]
    scenario_diagnostics: dict[str, Any] = field(default_factory=dict)
    projected_full_runtime_hours: float | None = None
    projected_storage_bytes: int | None = None
    memory_target_bytes: int = MEMORY_TARGET_BYTES


def _task_key(technology: str, horizon: Horizon) -> str:
    return f"{technology}/{horizon.name.lower()}"


def _cache_ridge_steps(
    cache: dict[tuple[date, str, int, int], float],
    *,
    origin: ForecastOrigin,
    technology: str,
    region_index: int,
    forecast_mw: Sequence[float],
) -> None:
    for step, value in enumerate(forecast_mw):
        cache[(origin.day, technology, region_index, step)] = float(value)


def _peak_rss_bytes() -> int:
    rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if sys.platform == "darwin":
        return rss
    return rss * 1024


def protocol_sha256() -> str:
    from grid_reliability.energy.forecasting import experiment

    return experiment.protocol_hash()


def prepare_retrospective_arrays(
    dev: DevelopmentData,
    origins: Sequence[ForecastOrigin],
) -> dict[str, TechnologyData]:
    fold = Fold("retrospective-expanding", tuple(origins))
    return {
        tech: prepare_technology(dev, tech, [fold], origins) for tech in ("demand", "solar", "wind")
    }


def _training_partition_origin_days() -> frozenset[date]:
    return frozenset(o.day for o in partition_origins(RetrospectivePartition.TRAINING))


def _last_origin_day_in_bundled_development(dev: DevelopmentData) -> date:
    """Latest origin day whose horizons fit inside bundled actuals (may be before protocol max)."""

    sample = dev.actuals[next(iter(dev.actuals))]
    cap = min(LAST_DEVELOPMENT_ORIGIN, sample.last_start.date())
    day = cap
    while day >= FIRST_TRAINING_ORIGIN:
        origin = ForecastOrigin(day)
        try:
            require_development_origin(origin)
            require_development_interval(origin.targets(Horizon.WEEK_AHEAD)[-1])
            return day
        except (ReservedDataError, TemporalIntegrityError):
            day -= timedelta(days=1)
    raise ValueError("Bundled development data has no eligible training origins.")


_QR_TRAINING_CALENDAR_CACHE: dict[int, tuple[ForecastOrigin, ...]] = {}


def _qr_training_origin_calendar(dev: DevelopmentData) -> tuple[ForecastOrigin, ...]:
    """**T** partition days present in ``dev`` with point-in-time weather coverage."""

    cached = _QR_TRAINING_CALENDAR_CACHE.get(id(dev))
    if cached is not None:
        return cached
    last_day = _last_origin_day_in_bundled_development(dev)
    probe = ForecastOrigin(last_day)
    while last_day >= FIRST_TRAINING_ORIGIN:
        try:
            prepare_technology(dev, "demand", [Fold("qr-training-probe", (probe,))], (probe,))
            origins = tuple(
                origin
                for origin in partition_origins(RetrospectivePartition.TRAINING)
                if origin.day <= last_day
            )
            _QR_TRAINING_CALENDAR_CACHE[id(dev)] = origins
            return origins
        except TemporalIntegrityError:
            last_day -= timedelta(days=7)
            probe = ForecastOrigin(last_day)
    raise ValueError("Could not materialise QR training calendar from bundled development data.")


def resolve_qr_penalty_training_arrays(
    dev: DevelopmentData,
    scoring_prepared: Mapping[str, TechnologyData],
    scoring_origins: Sequence[ForecastOrigin],
) -> dict[str, TechnologyData]:
    """Full **T** expanding history for partition-D QR penalty fits (E04A §4.2).

    Bounded preflight passes a short ``scoring_origins`` list; penalty selection must still
    train on every chronologically eligible row through ``fit_cutoff``, not only origins present
    in the scoring fold. When the run already spans all of **T**, reuse ``scoring_prepared``.
    """

    training_days = _training_partition_origin_days()
    scoring_days = {origin.day for origin in scoring_origins}
    if training_days <= scoring_days:
        return dict(scoring_prepared)
    return prepare_retrospective_arrays(dev, _qr_training_origin_calendar(dev))


def _contributor_forecasts_path(run_dir: Path) -> Path:
    return run_dir / "contributor_forecasts.jsonl"


def _index_contributor_locations(
    records: Sequence[dict[str, object]],
) -> dict[tuple[str, str, str, str, str], float]:
    indexed: dict[tuple[str, str, str, str, str], float] = {}
    for item in records:
        key = (
            str(item["contributor_day"]),
            str(item["series"]),
            str(item["region"]),
            str(item["horizon"]),
            str(item["target_start"]),
        )
        indexed[key] = float(str(item["forecast_mw"]))
    return indexed


def _contributor_location_mw(
    indexed: Mapping[tuple[str, str, str, str, str], float],
    *,
    origin: ForecastOrigin,
    technology: str,
    region_id: str,
    horizon: Horizon,
    step: int,
) -> float | None:
    target_start = format_utc(origin.targets(horizon)[step])
    key = (str(origin.day), technology, region_id, horizon.name, target_start)
    value = indexed.get(key)
    if value is None or not math.isfinite(value):
        return None
    return value


def _append_forecast_records(path: Path, rows: Sequence[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")


def _collect_contributor_forecasts(
    *,
    dev: DevelopmentData,
    prepared: dict[str, TechnologyData],
    origin: ForecastOrigin,
    position: int,
) -> list[dict[str, object]]:
    stored: list[dict[str, object]] = []
    for technology, horizon in _HORIZON_TASKS:
        config = FROZEN_MODELS[_task_key(technology, horizon)]
        data = prepared[technology]
        for region_index, region_id in enumerate(data.regions):
            prediction = fit_predict_rolling_ridge(
                prepared=data,
                dev=dev,
                region_index=region_index,
                scoring_position=position,
                scoring_origin=origin,
                config=config,
                horizon=horizon,
            )
            for step in range(horizon.value):
                forecast_mw = float(prediction.forecast_mw[step])
                actual_mw = float(data.scoring[region_index, position, step])
                if not math.isfinite(forecast_mw) or not math.isfinite(actual_mw):
                    continue
                stored.append(
                    {
                        "contributor_day": str(origin.day),
                        "horizon": horizon.name,
                        "region": region_id,
                        "series": technology,
                        "target_start": format_utc(origin.targets(horizon)[step]),
                        "actual_mw": actual_mw,
                        "forecast_mw": forecast_mw,
                    }
                )
    return stored


def _calibration_pool(
    records: Sequence[dict[str, object]],
    *,
    dev: DevelopmentData,
    scoring_origin: ForecastOrigin,
) -> tuple[OriginForecastError, ...]:
    from datetime import date

    rows: list[OriginForecastError] = []
    receiver = receiving_calibration_cutoff(scoring_origin)
    for item in records:
        contributor = ForecastOrigin(date.fromisoformat(str(item["contributor_day"])))
        if not chronologically_before(contributor, scoring_origin):
            continue
        horizon = Horizon[str(item["horizon"])]
        technology = str(item["series"])
        region_id = str(item["region"])
        target_start = parse_utc(str(item["target_start"]))
        try:
            rows.append(
                extract_origin_forecast_error(
                    contributor_origin=contributor,
                    horizon=horizon,
                    region_id=region_id,
                    series=_SERIES[technology],
                    target_start=target_start,
                    actual_series=dev.actuals[SeriesKey(technology, region_id)],
                    forecast_mw=float(str(item["forecast_mw"])),
                    provenance=ForecastProvenance.ORIGIN_OUT_OF_SAMPLE,
                    receiving_calibration_cutoff_at=receiver,
                )
            )
        except ValueError:
            continue
    return collect_origin_errors(rows)


def _quantiles_from_interval_set(
    interval_set: PredictionIntervalSet, location_mw: float
) -> dict[float, float]:
    by = {item.nominal_level: item for item in interval_set.intervals}
    median = interval_set.predictive_median_mw
    return {
        0.1: by[0.80].lower_mw,
        0.5: median,
        0.9: by[0.80].upper_mw,
    }


def _quantiles_from_rbi_offsets(
    location_mw: float, offsets: tuple[float, ...]
) -> dict[float, float]:
    index = {tau: idx for idx, tau in enumerate(APPROVED_QUANTILE_LEVELS)}
    return {tau: location_mw + offsets[index[tau]] for tau in E04B6_SELECTION_PINBALL_TAUS}


def _score_target_intervals(
    *,
    actual: float,
    raw: PredictionIntervalSet,
    processed: PredictionIntervalSet,
    quantiles_by_tau: dict[float, float],
    store_pinball: dict[float, list[float]],
    store_winkler: list[float],
) -> int:
    shifts = preprocess_coverage_diagnostics(
        actuals=[actual],
        sets_before=[raw],
        sets_after=[processed],
    )
    shift_flags = sum(1 for item in shifts if item.flagged)
    by = {item.nominal_level: item for item in processed.intervals}
    store_winkler.append(
        mean_winkler(
            [actual],
            [by[0.80].lower_mw],
            [by[0.80].upper_mw],
            nominal_level=0.80,
        )
    )
    for tau in E04B6_SELECTION_PINBALL_TAUS:
        store_pinball.setdefault(tau, []).append(pinball_loss(actual, quantiles_by_tau[tau], tau))
    return shift_flags


def _marginal_supplier(
    prepared: dict[str, TechnologyData],
    dev: DevelopmentData,
    records: Sequence[dict[str, object]],
    *,
    location_cache: dict[tuple[date, str, int, int], float] | None = None,
) -> Callable[[ForecastOrigin, Horizon], Sequence[StepMarginalQuantiles]]:
    cache = location_cache if location_cache is not None else {}

    def supplier(origin: ForecastOrigin, horizon: Horizon) -> Sequence[StepMarginalQuantiles]:
        exclusions = calibration_contributor_exclusions(origin)
        pool = _calibration_pool(records, dev=dev, scoring_origin=origin)
        steps: list[StepMarginalQuantiles] = []
        for step_idx in range(horizon.value):
            target_start = origin.targets(horizon)[step_idx]
            demand_q = solar_q = wind_q = (0.0,) * len(APPROVED_QUANTILE_LEVELS)
            sin_solar = None
            solar_cap = wind_cap = None
            for technology, series_enum in (
                ("demand", ForecastSeries.DEMAND),
                ("solar", ForecastSeries.SOLAR),
                ("wind", ForecastSeries.WIND),
            ):
                data = prepared[technology]
                pos = data.origin_position(origin)
                for region_index, region_id in enumerate(data.regions):
                    cache_key = (origin.day, technology, region_index, step_idx)
                    if cache_key in cache:
                        loc = cache[cache_key]
                    else:
                        loc = float(
                            fit_predict_rolling_ridge(
                                prepared=data,
                                dev=dev,
                                region_index=region_index,
                                scoring_position=pos,
                                scoring_origin=origin,
                                config=FROZEN_MODELS[_task_key(technology, horizon)],
                                horizon=horizon,
                            ).forecast_mw[step_idx]
                        )
                        cache[cache_key] = loc
                    target = require_probabilistic_target(
                        origin,
                        horizon,
                        region_id,
                        series_enum,
                        target_start,
                        receiving_calibration_cutoff(origin),
                    )
                    rbi = build_rbi_intervals(
                        scoring_origin=origin,
                        target=target,
                        location_mw=loc,
                        calibration_errors=pool,
                        exclude_contributor_partitions=exclusions,
                    )
                    if rbi.quantile_offsets is None:
                        continue
                    quantiles = tuple(loc + offset for offset in rbi.quantile_offsets)
                    if technology == "demand":
                        demand_q = quantiles
                    elif technology == "solar":
                        solar_q = quantiles
                        sin_solar = float(
                            data.features[region_index, pos, step_idx, INDEX["sin_solar_elevation"]]
                        )
                        solar_cap = dev.installed_capacity_mw[SeriesKey("solar", region_id)]
                    else:
                        wind_q = quantiles
                        wind_cap = dev.installed_capacity_mw[SeriesKey("wind", region_id)]
            steps.append(
                StepMarginalQuantiles(
                    target_start,
                    demand_q,
                    solar_q,
                    wind_q,
                    sin_solar_elevation_mid=sin_solar,
                    solar_capacity_mw=solar_cap,
                    wind_capacity_mw=wind_cap,
                )
            )
        return steps

    return supplier


def run_retrospective_benchmark(config: RetrospectiveRunConfig) -> RetrospectiveRunSummary:
    started = time.monotonic()
    assert_e04b_origins(config.origins)
    origins = sorted(config.origins)
    forecasts_path = _contributor_forecasts_path(config.run_dir)
    checkpoint_path = config.run_dir / CHECKPOINT_NAME
    checkpoint = load_checkpoint(checkpoint_path)
    current_protocol = protocol_sha256()
    if checkpoint.stage != "fresh":
        if checkpoint.schema != CHECKPOINT_SCHEMA:
            raise ValueError(f"Unsupported checkpoint schema {checkpoint.schema!r}.")
        if checkpoint.protocol_sha256 and checkpoint.protocol_sha256 != current_protocol:
            raise ValueError("Checkpoint protocol_sha256 does not match current protocol.")
    dev = load_development_data(config.benchmark_root)
    prepared = prepare_retrospective_arrays(dev, config.origins)
    qr_prepared: dict[str, TechnologyData] | None = None

    def _qr_prepared() -> dict[str, TechnologyData]:
        nonlocal qr_prepared
        if qr_prepared is None:
            qr_prepared = resolve_qr_penalty_training_arrays(dev, prepared, origins)
        return qr_prepared

    start_at = 0
    if checkpoint.last_completed_origin_day:
        from datetime import date

        resume = date.fromisoformat(checkpoint.last_completed_origin_day)
        days = {o.day: index for index, o in enumerate(origins)}
        if resume in days:
            start_at = days[resume] + 1

    forecast_records: list[dict[str, object]] = []
    if forecasts_path.is_file() and start_at > 0:
        forecast_records = [
            json.loads(line)
            for line in forecasts_path.read_text(encoding="utf-8").splitlines()
            if line
        ]
    qr_rejections = int(checkpoint.extra.get("qr_solver_rejections", 0))
    qr_attempts = int(checkpoint.extra.get("qr_solver_attempts", 0))

    for position in range(start_at, len(origins)):
        origin = origins[position]
        forecast_batch = _collect_contributor_forecasts(
            dev=dev, prepared=prepared, origin=origin, position=position
        )
        forecast_records.extend(forecast_batch)
        _append_forecast_records(forecasts_path, forecast_batch)
        write_checkpoint(
            checkpoint_path,
            {
                "schema": CHECKPOINT_SCHEMA,
                "protocol_sha256": current_protocol,
                "last_completed_origin_day": str(origin.day),
                "contributor_error_count": len(forecast_records),
                "stage": "contributors",
                "extra": {
                    "qr_solver_rejections": qr_rejections,
                    "qr_solver_attempts": qr_attempts,
                },
            },
        )

    selection_days = frozenset(o.day for o in partition_origins(RetrospectivePartition.SELECTION))
    rbi_pinballs: dict[float, list[float]] = defaultdict(list)
    conformal_pinballs: dict[float, list[float]] = defaultdict(list)
    rbi_winkler: list[float] = []
    conformal_winkler: list[float] = []
    penalty_pinball_samples: dict[tuple[float, float], list[float]] = defaultdict(list)
    baseline_pinballs: dict[str, dict[float, list[float]]] = defaultdict(lambda: defaultdict(list))
    strata_pinballs: dict[str, dict[float, list[float]]] = defaultdict(lambda: defaultdict(list))
    pp_shift_flags = 0
    high_demand_pinballs: dict[float, list[float]] = defaultdict(list)
    qr_training_row_totals: list[int] = []
    qr_training_subsampled = 0
    ridge_location_cache: dict[tuple[date, str, int, int], float] = {}
    contributor_locations = _index_contributor_locations(forecast_records)

    for origin in origins:
        pool = _calibration_pool(forecast_records, dev=dev, scoring_origin=origin)
        exclusions = calibration_contributor_exclusions(origin)
        on_selection = origin.day in selection_days
        for technology, horizon in _HORIZON_TASKS:
            config_model = FROZEN_MODELS[_task_key(technology, horizon)]
            data = prepared[technology]
            pos = data.origin_position(origin)
            for region_index, region_id in enumerate(data.regions):
                capacity = (
                    float(dev.installed_capacity_mw[SeriesKey(technology, region_id)])
                    if technology != "demand"
                    else None
                )
                demand_threshold = high_demand_threshold_mw(
                    dev.actuals[SeriesKey("demand", region_id)],
                    publication_cutoff=origin.issued_at,
                )
                if on_selection:
                    audits_week_rows = (
                        horizon is Horizon.WEEK_AHEAD
                        and horizon not in config.qr_penalty_horizons
                        and config.qr_audit_week_ahead_rows
                    )
                    scores_penalties = horizon in config.qr_penalty_horizons and (
                        config.qr_penalty_max_regions == 0
                        or region_index < config.qr_penalty_max_regions
                    )
                    if audits_week_rows or scores_penalties:
                        qr_data = _qr_prepared()[technology]
                        qr_pos = qr_data.origin_position(origin)
                        rows = expanding_training_rows(
                            qr_data, dev, region_index, qr_pos, origin, horizon
                        )
                    if (audits_week_rows or scores_penalties) and rows.target.size >= 30:
                        design = rows.raw
                        y = rows.target * rows.norm
                        seed_material = f"{origin.day}/{technology}/{region_id}/{horizon.name}"
                        if audits_week_rows:
                            sample = cap_training_rows(
                                design,
                                y,
                                horizon=horizon,
                                seed_material=seed_material,
                            )
                            qr_training_row_totals.append(sample.rows_total)
                            if sample.subsampled:
                                qr_training_subsampled += 1
                        elif scores_penalties:
                            for penalty in QRIDGE_PENALTIES:
                                qr_attempts += 1
                                try:
                                    pinballs, sample = fit_and_score_selection_matrix(
                                        design,
                                        y,
                                        penalty=float(penalty),
                                        horizon=horizon,
                                        seed_material=seed_material,
                                    )
                                except (ValueError, QuantileRegressionOptimizationError):
                                    qr_rejections += 1
                                    continue
                                qr_training_row_totals.append(sample.rows_total)
                                if sample.subsampled:
                                    qr_training_subsampled += 1
                                for tau, pb in pinballs.items():
                                    penalty_pinball_samples[(tau, float(penalty))].append(pb)
                for step in range(horizon.value):
                    actual = float(data.scoring[region_index, pos, step])
                    if not math.isfinite(actual):
                        continue
                    loc = _contributor_location_mw(
                        contributor_locations,
                        origin=origin,
                        technology=technology,
                        region_id=region_id,
                        horizon=horizon,
                        step=step,
                    )
                    if loc is None:
                        prediction = fit_predict_rolling_ridge(
                            prepared=data,
                            dev=dev,
                            region_index=region_index,
                            scoring_position=pos,
                            scoring_origin=origin,
                            config=config_model,
                            horizon=horizon,
                        )
                        loc = float(prediction.forecast_mw[step])
                    ridge_location_cache[(origin.day, technology, region_index, step)] = loc
                    target = require_probabilistic_target(
                        origin,
                        horizon,
                        region_id,
                        _SERIES[technology],
                        origin.targets(horizon)[step],
                        receiving_calibration_cutoff(origin),
                    )
                    sin_solar = None
                    if technology == "solar":
                        sin_solar = float(
                            data.features[region_index, pos, step, INDEX["sin_solar_elevation"]]
                        )
                    rbi = build_rbi_intervals(
                        scoring_origin=origin,
                        target=target,
                        location_mw=loc,
                        calibration_errors=pool,
                        exclude_contributor_partitions=exclusions,
                    )
                    conformal = build_conformal_intervals(
                        scoring_origin=origin,
                        target=target,
                        location_mw=loc,
                        calibration_errors=pool,
                        exclude_contributor_partitions=exclusions,
                    )
                    for method, result in (("rbi", rbi), ("conformal", conformal)):
                        if result.intervals is None:
                            continue
                        raw = result.intervals
                        try:
                            processed, _ = post_process_interval_set(
                                raw,
                                location_mw=loc,
                                series=_SERIES[technology],
                                sin_solar_elevation_mid=sin_solar,
                                installed_capacity_mw=capacity,
                            )
                        except ProbabilisticSchemaError:
                            continue
                        if method == "rbi" and rbi.quantile_offsets is not None:
                            qmap = _quantiles_from_rbi_offsets(loc, rbi.quantile_offsets)
                        else:
                            qmap = _quantiles_from_interval_set(processed, loc)
                        bucket_pinball = rbi_pinballs if method == "rbi" else conformal_pinballs
                        bucket_winkler = rbi_winkler if method == "rbi" else conformal_winkler
                        if on_selection:
                            pp_shift_flags += _score_target_intervals(
                                actual=actual,
                                raw=raw,
                                processed=processed,
                                quantiles_by_tau=qmap,
                                store_pinball=bucket_pinball,
                                store_winkler=bucket_winkler,
                            )
                            if method == "rbi" and rbi.quantile_offsets is not None:
                                strata_key = _task_key(technology, horizon)
                                if technology == "demand" and is_high_demand_point(
                                    actual_demand_mw=actual, threshold_mw=demand_threshold
                                ):
                                    strata_key = f"{strata_key}/high_demand"
                                for tau in E04B6_SELECTION_PINBALL_TAUS:
                                    strata_pinballs[strata_key][tau].append(
                                        pinball_loss(actual, qmap[tau], tau)
                                    )
                    if on_selection:
                        target_start = origin.targets(horizon)[step]
                        series = dev.actuals[SeriesKey(technology, region_id)]
                        view = PointInTimeView(origin, series, dev.weather[region_id])
                        for kind in INTERVAL_BASELINE_KINDS:
                            try:
                                baseline_loc = interval_baseline_point(kind, view, target_start)
                            except ValueError:
                                continue
                            baseline_rbi = build_rbi_intervals(
                                scoring_origin=origin,
                                target=target,
                                location_mw=baseline_loc,
                                calibration_errors=pool,
                                exclude_contributor_partitions=exclusions,
                            )
                            if (
                                baseline_rbi.quantile_offsets is None
                                or baseline_rbi.intervals is None
                            ):
                                continue
                            baseline_qmap = _quantiles_from_rbi_offsets(
                                baseline_loc, baseline_rbi.quantile_offsets
                            )
                            for tau in E04B6_SELECTION_PINBALL_TAUS:
                                baseline_pinballs[kind.value][tau].append(
                                    pinball_loss(actual, baseline_qmap[tau], tau)
                                )
                    if (
                        technology == "demand"
                        and on_selection
                        and rbi.quantile_offsets is not None
                        and is_high_demand_point(
                            actual_demand_mw=actual, threshold_mw=demand_threshold
                        )
                    ):
                        qmap = _quantiles_from_rbi_offsets(loc, rbi.quantile_offsets)
                        for tau in E04B6_SELECTION_PINBALL_TAUS:
                            high_demand_pinballs[tau].append(pinball_loss(actual, qmap[tau], tau))

    penalty_means = {
        key: sum(values) / len(values) for key, values in penalty_pinball_samples.items() if values
    }
    qr_penalties = select_qr_penalties_per_tau(penalty_means)

    def _slice(pinballs: dict[float, list[float]], winklers: list[float]) -> MethodMetricSlice:
        if not winklers:
            from grid_reliability.energy.forecasting.probabilistic.retrospective.selection import (
                MethodSelectionError,
            )

            raise MethodSelectionError(
                "Partition D has no scored interval observations for method selection."
            )
        for tau in E04B6_SELECTION_PINBALL_TAUS:
            if not pinballs[tau]:
                raise MethodSelectionError(
                    f"Partition D has no pinball observations at τ={tau} for method selection."
                )
        return MethodMetricSlice(
            {tau: float(np.mean(pinballs[tau])) for tau in E04B6_SELECTION_PINBALL_TAUS},
            float(np.mean(winklers)),
        )

    def _baseline_means() -> dict[str, dict[str, float]]:
        return {
            kind: {str(tau): float(np.mean(values)) for tau, values in taus.items() if values}
            for kind, taus in baseline_pinballs.items()
        }

    def _best_baseline_by_tau() -> dict[str, float]:
        means = _baseline_means()
        best: dict[str, float] = {}
        for tau in E04B6_SELECTION_PINBALL_TAUS:
            candidates = [
                values[str(tau)]
                for values in means.values()
                if str(tau) in values and math.isfinite(values[str(tau)])
            ]
            if candidates:
                best[str(tau)] = min(candidates)
        return best

    method_selection = select_frozen_uncertainty_method(
        _slice(rbi_pinballs, rbi_winkler), _slice(conformal_pinballs, conformal_winkler)
    )

    scenario_diag: dict[str, Any] = {}
    if config.enable_scenarios:
        calib_pool = _calibration_pool(
            forecast_records,
            dev=dev,
            scoring_origin=origins[-1],
        )
        calib_errors = [
            row
            for row in calib_pool
            if classify_origin(row.contributor_origin) is EvidenceClass.RETROSPECTIVE_CALIBRATION
        ]
        supplier = _marginal_supplier(
            prepared, dev, forecast_records, location_cache=ridge_location_cache
        )
        stability: list[float] = []
        spearman: list[float] = []
        preferred_region = prepared["demand"].regions[0]
        for origin in origins:
            if classify_origin(origin) is not EvidenceClass.RETROSPECTIVE_CALIBRATION:
                continue
            for horizon in (Horizon.DAY_AHEAD, Horizon.WEEK_AHEAD):
                dep = estimate_copula_dependence(
                    calib_errors,
                    scoring_origin=origin,
                    horizon=horizon,
                    restrict_partition=RetrospectivePartition.CALIBRATION,
                )
                for scenario_batch in stream_scenarios_by_origin(
                    [origin], horizon, dependence=dep, marginal_supplier=supplier
                ):
                    if not scenario_batch.scenarios:
                        continue
                    by_region = scenario_batch.scenarios[0].steps[-1].by_region
                    region_id = (
                        preferred_region if preferred_region in by_region else next(iter(by_region))
                    )
                    stab = scenario_batch_stability(scenario_batch, region_id=region_id)
                    stability.append(stab.ratio)
                    diag = spearman_distance_diagnostic(
                        region_id=region_id,
                        lead_day=1,
                        calibration_matrix=dep.matrix_for(region_id, 1),
                        scenario_draws=scenario_batch.scenarios,
                    )
                    spearman.append(diag.frobenius_distance)
        scenario_diag = {
            "scenario_count": SCENARIO_COUNT,
            "batch_stability_range_over_median": stability,
            "spearman_frobenius_gaps": spearman,
        }

    best_baseline = _best_baseline_by_tau()
    ridge_rbi_pinball = {str(k): float(np.mean(v)) for k, v in rbi_pinballs.items()}
    metrics_summary = {
        "selection_rbi_pinball": ridge_rbi_pinball,
        "selection_conformal_pinball": {
            str(k): float(np.mean(v)) for k, v in conformal_pinballs.items()
        },
        "interval_baseline_pinball": _baseline_means(),
        "best_interval_baseline_pinball": best_baseline,
        "ridge_rbi_minus_best_baseline_pinball": {
            tau: ridge_rbi_pinball[tau] - best_baseline[tau]
            for tau in best_baseline
            if tau in ridge_rbi_pinball
        },
        "conditional_strata_pinball": {
            strata: {str(tau): float(np.mean(vals)) for tau, vals in taus.items() if vals}
            for strata, taus in strata_pinballs.items()
        },
        "high_demand_pinball": {str(k): float(np.mean(v)) for k, v in high_demand_pinballs.items()},
        "preprocess_coverage_shift_flags": pp_shift_flags,
        "qr_solver_rejection_rate": (qr_rejections / qr_attempts if qr_attempts else 0.0),
        "qr_solver_attempts": qr_attempts,
        "qr_solver_rejections": qr_rejections,
        "qr_training_row_count": {
            "samples": len(qr_training_row_totals),
            "max": max(qr_training_row_totals) if qr_training_row_totals else 0,
            "median": float(np.median(qr_training_row_totals)) if qr_training_row_totals else 0.0,
            "subsampled_fits": qr_training_subsampled,
        },
    }

    elapsed = time.monotonic() - started
    full_origin_count = len(partition_origins(RetrospectivePartition.TRAINING))
    projected_hours = elapsed / max(len(origins), 1) * full_origin_count / 3600.0
    storage = (
        forecasts_path.stat().st_size * full_origin_count // max(len(origins), 1)
        if forecasts_path.is_file()
        else 0
    )

    return RetrospectiveRunSummary(
        seconds=elapsed,
        peak_rss_bytes=_peak_rss_bytes(),
        origins_scored=len(origins),
        contributor_errors=len(forecast_records),
        qr_solver_rejections=qr_rejections,
        qr_solver_attempts=qr_attempts,
        method_selection=method_selection,
        qr_penalties=qr_penalties,
        metrics_by_partition=metrics_summary,
        scenario_diagnostics=scenario_diag,
        projected_full_runtime_hours=projected_hours,
        projected_storage_bytes=storage,
    )
