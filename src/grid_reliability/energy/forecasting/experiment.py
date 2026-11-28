"""E03B development evaluation on 2023-2024: resumable, checkpointed stages.

Stages, each a separate process (run them through ``scripts/run_energy_forecasting.py``):

``prepare``  load the pinned benchmark once, build arrays and run the leakage gate
``probe``    time the heaviest fits, without computing any error
``search``   every predeclared configuration on the 12 development folds
``finalize`` selection, R-07 investigation, diagnostics, artefacts and result tables
``verify``   reload artefacts and refit them, in a fresh process or another environment

Nothing here can read or score the reserved year. All results describe synthetic data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta
from importlib import metadata
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
from threadpoolctl import threadpool_info

from grid_reliability.common.clock import utc_now
from grid_reliability.energy.forecasting import evaluation, models, selection, training
from grid_reliability.energy.forecasting.baselines import BASELINES
from grid_reliability.energy.forecasting.benchmark import (
    TARGETS,
    DevelopmentData,
    load_development_data,
    require_pinned_benchmark,
)
from grid_reliability.energy.forecasting.features import FloatArray
from grid_reliability.energy.forecasting.metrics import mean_of_defined, point_errors, ratio
from grid_reliability.energy.forecasting.models import ARMS, FAMILIES, ModelConfig, configurations
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    WeatherForecasts,
)
from grid_reliability.energy.forecasting.prepare import (
    TechnologyData,
    arrays_of,
    from_arrays,
    net_demand_scales,
    origins_for,
    prepare_technology,
)
from grid_reliability.energy.forecasting.splits import (
    LAST_DEVELOPMENT_ORIGIN,
    Fold,
    Horizon,
    development_folds,
    frozen_diagnostic_fold,
)
from grid_reliability.energy.timebase import format_utc

RUN_SCHEMA = "e03b-1"
TASKS = {"day_ahead": Horizon.DAY_AHEAD, "week_ahead": Horizon.WEEK_AHEAD}
MONTHLY = development_folds()
ALL_FOLDS = (*MONTHLY, frozen_diagnostic_fold())
FROZEN_INDEX = len(MONTHLY)
# Folds whose features and fitted preprocessing are rebuilt on poisoned data.
GATE_FOLDS = (0, 6)
PACKAGES = ("numpy", "scikit-learn", "scipy", "joblib", "threadpoolctl", "PyYAML")


# Run records -----------------------------------------------------------------


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Sources that determine arrays and predictions. A change makes checkpoints stale.
PREDICTION_SOURCES = (
    "baselines.py",
    "benchmark.py",
    "features.py",
    "metrics.py",
    "models.py",
    "pointintime.py",
    "prepare.py",
    "splits.py",
    "training.py",
    "../temporal.py",
    "../timebase.py",
)
# Sources that score and choose. Recorded before the search and again at finalisation, so
# that any change made after results existed is visible.
DECISION_SOURCES = ("evaluation.py", "experiment.py", "selection.py")


def source_hashes(names: Sequence[str]) -> dict[str, str]:
    package = Path(__file__).parent
    return {name: _sha256(package / name) for name in names}


def protocol_hash() -> str:
    hashes = source_hashes(PREDICTION_SOURCES)
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def environment_record() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "packages": {name: metadata.version(name) for name in PACKAGES},
        "thread_environment": {
            name: os.environ.get(name)
            for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
        },
        "threadpools": [
            {k: item.get(k) for k in ("user_api", "internal_api", "num_threads", "version")}
            for item in threadpool_info()
        ],
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        json.dump(payload, temp, indent=1, sort_keys=True, allow_nan=False)
        temp.write("\n")
    Path(temp.name).replace(path)


def write_arrays(path: Path, arrays: dict[str, np.ndarray]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("wb", dir=path.parent, delete=False, suffix=".npz") as temp:
        np.savez(temp, **arrays)  # type: ignore[arg-type]
    Path(temp.name).replace(path)
    return _sha256(path)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def require_same_protocol(run: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = read_json(run / "run.json")
    if manifest["protocol_sha256"] != protocol_hash():
        raise RuntimeError("Prediction source changed since this run was prepared.")
    return manifest


def load_technology(run: Path, technology: str) -> TechnologyData:
    meta = read_json(run / "prepared" / f"{technology}.json")
    path = run / "prepared" / f"{technology}.npz"
    if _sha256(path) != meta["sha256"]:
        raise RuntimeError(f"Prepared arrays for {technology} have changed.")
    with np.load(path, allow_pickle=False) as stored:
        arrays = {name: stored[name] for name in stored.files}
    return from_arrays(technology, meta["regions"], meta["fold_names"], arrays)


# Checkpoints -----------------------------------------------------------------


def unit_key(technology: str, task: str, arm: str, config: ModelConfig, suffix: str = "") -> str:
    return "__".join(p for p in (technology, task, arm, config.name, suffix) if p)


def completed(run: Path, key: str, protocol: str) -> bool:
    record = run / "units" / f"{key}.json"
    if not record.is_file():
        return False
    payload = read_json(record)
    arrays = run / "units" / f"{key}.npz"
    return bool(payload["protocol_sha256"] == protocol and _sha256(arrays) == payload["sha256"])


def store_unit(
    run: Path, key: str, protocol: str, predictions: FloatArray, details: dict[str, Any]
) -> None:
    digest = write_arrays(run / "units" / f"{key}.npz", {"predictions": predictions})
    # The JSON record is written last and marks the unit complete.
    write_json(
        run / "units" / f"{key}.json",
        {"protocol_sha256": protocol, "sha256": digest, **details},
    )


def load_unit(run: Path, key: str, protocol: str) -> FloatArray:
    if not completed(run, key, protocol):
        raise RuntimeError(f"Missing or stale unit: {key}.")
    with np.load(run / "units" / f"{key}.npz", allow_pickle=False) as stored:
        return np.asarray(stored["predictions"])


# prepare ---------------------------------------------------------------------


def poisoned_copy(data: DevelopmentData, technology: str, cutoff_fold: Fold) -> DevelopmentData:
    """Change everything for one technology that was unknown at the fold's fit cutoff.

    Unpublished actuals get an absurd value, every earlier interval gains a later revision,
    and every weather vintage issued after the cutoff's own day is replaced.
    """

    cutoff = cutoff_fold.fit_cutoff
    vintage = cutoff_fold.validation[0].vintage_issued_at
    actuals = dict(data.actuals)
    for key, series in data.actuals.items():
        if key.target != technology:
            continue
        rows = [
            item if item.available_at <= cutoff else replace(item, value_mw=1e9)
            for item in series.observations()
        ]
        rows += [
            Observation(item.start, -1e9, cutoff + timedelta(days=1, minutes=1))
            for item in series.observations()
            if item.start < cutoff and item.available_at != cutoff + timedelta(days=1, minutes=1)
        ]
        actuals[key] = ActualSeries(rows)
    weather = {
        region: WeatherForecasts(
            record
            if record.issued_at <= vintage
            else replace(record, temperature_c=1e6, wind_speed_mps=1e6, solar_irradiance_wm2=1e6)
            for record in forecasts.records()
        )
        for region, forecasts in data.weather.items()
    }
    return replace(data, actuals=actuals, weather=weather)


def leakage_gate(
    data: DevelopmentData,
    prepared: TechnologyData,
    fold_index: int,
    folds: Sequence[Fold] = ALL_FOLDS,
) -> dict[str, Any]:
    """Rebuild one fold on poisoned data; features, preprocessing, fits and the first
    validation origin's predictions must be bit-identical."""

    fold = folds[fold_index]
    technology = prepared.technology
    first = fold.validation[0]
    origins = [o for o in origins_for([fold]) if o <= first]
    poisoned = prepare_technology(
        poisoned_copy(data, technology, fold), technology, [fold], origins
    )
    positions = [prepared.origin_position(o) for o in origins]
    identical = {
        "features": np.array_equal(poisoned.features, prepared.features[:, positions]),
        "baselines": np.array_equal(poisoned.baselines, prepared.baselines[:, :, positions]),
        "labels": np.array_equal(
            poisoned.labels[0], prepared.labels[fold_index][:, positions], equal_nan=True
        ),
        "normalisers": np.array_equal(poisoned.normalisers[0], prepared.normalisers[fold_index]),
        "mase_scales": np.array_equal(poisoned.mase_scales[0], prepared.mase_scales[fold_index]),
        "peak_thresholds": np.array_equal(
            poisoned.peak_thresholds[0], prepared.peak_thresholds[fold_index]
        ),
    }
    # The poisoned side really differs where it should.
    differs_elsewhere = not np.array_equal(
        poisoned.scoring, prepared.scoring[:, positions], equal_nan=True
    )
    clean = replace_fold(prepared, fold_index, positions)
    window_value = 24 if technology == "demand" else None
    checks = (
        ModelConfig("ridge", penalty=1.0, temperature_window_hours=window_value),
        ModelConfig("boosting", learning_rate=0.1, max_leaf_nodes=15, min_samples_leaf=500),
    )
    position = [len(origins) - 1]
    fits = []
    for config in checks:
        for arm in ARMS:
            for group in training.groups(clean, arm):
                outputs = []
                for source in (clean, poisoned):
                    item = training.fit(source, [config], 0, group, Horizon.WEEK_AHEAD)[0]
                    outputs.append(
                        (
                            item,
                            training.predict(
                                source, config, item.model, 0, group, position,
                                Horizon.WEEK_AHEAD,
                            ),
                        )
                    )  # fmt: skip
                (a, prediction_a), (b, prediction_b) = outputs
                same = np.array_equal(prediction_a, prediction_b)
                if isinstance(a.model, models.RidgeModel):
                    assert isinstance(b.model, models.RidgeModel)
                    same = same and all(
                        np.array_equal(x, y)
                        for x, y in (
                            (a.model.standardiser.mean, b.model.standardiser.mean),
                            (a.model.standardiser.scale, b.model.standardiser.scale),
                            (a.model.coefficients, b.model.coefficients),
                        )
                    )
                fits.append(
                    {
                        "config": config.name,
                        "arm": arm,
                        "regions": [prepared.regions[r] for r in group],
                        "training_rows": a.training_rows,
                        "identical": bool(same and a.training_rows == b.training_rows),
                    }
                )
    passed = all(identical.values()) and differs_elsewhere and all(f["identical"] for f in fits)
    return {
        "fold": fold.name,
        "technology": technology,
        "origins_rebuilt": len(origins),
        "identical_arrays": identical,
        "poisoning_changed_unknown_values": differs_elsewhere,
        "model_checks": fits,
        "passed": passed,
    }


def replace_fold(data: TechnologyData, fold_index: int, positions: Sequence[int]) -> TechnologyData:
    """The prepared data restricted to one fold and some origins."""

    keep = list(positions)
    return replace(
        data,
        fold_names=(data.fold_names[fold_index],),
        origin_days=data.origin_days[keep],
        features=data.features[:, keep],
        labels=data.labels[fold_index : fold_index + 1][:, :, keep],
        baselines=data.baselines[:, :, keep],
        scoring=data.scoring[:, keep],
        normalisers=data.normalisers[fold_index : fold_index + 1],
        mase_scales=data.mase_scales[fold_index : fold_index + 1],
        peak_thresholds=data.peak_thresholds[fold_index : fold_index + 1],
    )


def stage_prepare(run: Path, benchmark: Path, base_commit: str) -> None:
    if (run / "run.json").exists():
        raise RuntimeError(f"{run} already holds a run; choose a new directory.")
    checksums = require_pinned_benchmark(benchmark)
    started = time.time()
    data = load_development_data(benchmark)
    write_json(
        run / "run.json",
        {
            "schema": RUN_SCHEMA,
            "purpose": "E03B development evaluation, 2023-2024 only, synthetic data",
            "created_at_utc": format_utc(utc_now().replace(microsecond=0)),
            "base_commit": base_commit,
            "protocol_sha256": protocol_hash(),
            "prediction_source_sha256": source_hashes(PREDICTION_SOURCES),
            "decision_source_sha256_at_prepare": source_hashes(DECISION_SOURCES),
            "benchmark": {"seed": 20260201, "sha256": checksums},
            "folds": [
                {
                    "name": fold.name,
                    "fit_cutoff_utc": format_utc(fold.fit_cutoff),
                    "first_training_origin": str(fold.training[0].day),
                    "last_training_origin": str(fold.training[-1].day),
                    "first_validation_origin": str(fold.validation[0].day),
                    "last_validation_origin": str(fold.validation[-1].day),
                }
                for fold in ALL_FOLDS
            ],
            "last_development_origin": str(LAST_DEVELOPMENT_ORIGIN),
            "grids": {
                family: {
                    technology: [c.as_dict() for c in configurations(family, technology)]
                    for technology in TARGETS
                }
                for family in FAMILIES
            },
            "fixed_settings": {
                "boosting_iterations": models.BOOSTING_ITERATIONS,
                "boosting_loss": "absolute_error",
                "early_stopping": False,
                "random_state": models.RANDOM_STATE,
                "bootstrap": {
                    "block_origins": evaluation.BOOTSTRAP_BLOCK_ORIGINS,
                    "resamples": evaluation.BOOTSTRAP_RESAMPLES,
                    "seed": evaluation.BOOTSTRAP_SEED,
                },
                "selection": {
                    "minimum_improvement": selection.MINIMUM_IMPROVEMENT,
                    "minimum_fold_wins": selection.MINIMUM_FOLD_WINS,
                    "maximum_region_degradation": selection.MAXIMUM_REGION_DEGRADATION,
                    "investigation_ratio": selection.INVESTIGATION_RATIO,
                },
            },
            "environment": environment_record(),
        },
    )
    gates: list[dict[str, Any]] = []
    lineage = {}
    for technology in TARGETS:
        began = time.time()
        prepared = prepare_technology(data, technology, ALL_FOLDS)
        digest = write_arrays(run / "prepared" / f"{technology}.npz", arrays_of(prepared))
        write_json(
            run / "prepared" / f"{technology}.json",
            {
                "sha256": digest,
                "regions": list(prepared.regions),
                "fold_names": list(prepared.fold_names),
                "origins": len(prepared.origin_days),
            },
        )
        lineage[technology] = vars(prepared.lineage)
        print(f"prepared {technology} in {time.time() - began:.0f} s", flush=True)
        for fold_index in GATE_FOLDS:
            began = time.time()
            result = leakage_gate(data, prepared, fold_index, ALL_FOLDS)
            gates.append(result)
            print(
                f"leakage gate {technology} {result['fold']}: "
                f"{'PASSED' if result['passed'] else 'FAILED'} ({time.time() - began:.0f} s)",
                flush=True,
            )
        del prepared
    scales = net_demand_scales(data, ALL_FOLDS)
    write_arrays(run / "prepared" / "net.npz", {"mase_scales": scales})
    passed = all(item["passed"] for item in gates)
    write_json(
        run / "leakage_gate.json",
        {
            "passed": passed,
            "gates": gates,
            "lineage": lineage,
            "seconds": round(time.time() - started),
        },
    )
    if not passed:
        raise RuntimeError("The leakage gate failed; no model may be evaluated.")


# probe and search ------------------------------------------------------------


def require_gate(run: Path) -> None:
    if not read_json(run / "leakage_gate.json")["passed"]:
        raise RuntimeError("The leakage gate has not passed.")


def stage_probe(run: Path) -> None:
    """Time the largest fits. No error is computed and no prediction is kept."""

    require_same_protocol(run)
    require_gate(run)
    data = load_technology(run, "demand")
    last = len(MONTHLY) - 1
    records = []
    probes = (
        [ModelConfig("ridge", penalty=p, temperature_window_hours=24) for p in (0.01, 1.0)],
        [ModelConfig("boosting", learning_rate=0.03, max_leaf_nodes=63, min_samples_leaf=100)],
        [ModelConfig("boosting", learning_rate=0.1, max_leaf_nodes=15, min_samples_leaf=500)],
    )
    for configs in probes:
        for arm, task in (("global", "week_ahead"), ("regional", "week_ahead"),
                          ("global", "day_ahead")):  # fmt: skip
            group = training.groups(data, arm)[0]
            began = time.time()
            fitted = training.fit(data, configs, last, group, TASKS[task])
            fit_seconds = time.time() - began
            positions = [data.origin_position(o) for o in MONTHLY[last].validation]
            began = time.time()
            training.predict(data, configs[0], fitted[0].model, last, group, positions, TASKS[task])
            records.append(
                {
                    "configs": [c.name for c in configs],
                    "arm": arm,
                    "task": task,
                    "training_rows": fitted[0].training_rows,
                    "columns": len(fitted[0].columns),
                    "fit_seconds": round(fit_seconds, 2),
                    "predict_seconds": round(time.time() - began, 2),
                }
            )
            print(records[-1], flush=True)
    write_json(run / "probe.json", records)


def stage_search(run: Path, families: Sequence[str]) -> None:
    protocol = require_same_protocol(run)["protocol_sha256"]
    require_gate(run)
    for family in families:
        for technology in TARGETS:
            data = load_technology(run, technology)
            grid = configurations(family, technology)
            # Ridge penalties sharing a design matrix are fitted together.
            batches: dict[Any, list[ModelConfig]] = {}
            for config in grid:
                shared = config.temperature_window_hours if family == "ridge" else config.name
                batches.setdefault(shared, []).append(config)
            for task, horizon in TASKS.items():
                for arm in ARMS:
                    for batch in batches.values():
                        keys = [unit_key(technology, task, arm, c) for c in batch]
                        if all(completed(run, k, protocol) for k in keys):
                            continue
                        began = time.time()
                        outputs, rows = training.run_folds(data, batch, arm, MONTHLY, horizon)
                        seconds = time.time() - began
                        for key, config, predictions in zip(keys, batch, outputs, strict=True):
                            store_unit(
                                run,
                                key,
                                protocol,
                                predictions,
                                {
                                    "technology": technology,
                                    "task": task,
                                    "arm": arm,
                                    "config": config.as_dict(),
                                    "training_rows_by_fold": rows,
                                    "seconds_shared_by_batch": round(seconds, 1),
                                    "batch_size": len(batch),
                                },
                            )
                        print(
                            f"{keys[0]} (+{len(keys) - 1}) {seconds:.0f} s",
                            flush=True,
                        )


# finalize --------------------------------------------------------------------


def fit_one_fold(
    data: TechnologyData,
    config: ModelConfig,
    arm: str,
    fold: Fold,
    fold_index: int,
    horizon: Horizon,
) -> tuple[list[tuple[tuple[int, ...], training.Fitted]], FloatArray]:
    """Fit one fold and keep the models, for artefacts and reproducibility checks."""

    positions = [data.origin_position(o) for o in fold.validation]
    predictions = np.full((len(data.regions), len(positions), horizon.value), np.nan)
    kept = []
    for group in training.groups(data, arm):
        item = training.fit(data, [config], fold_index, group, horizon)[0]
        predictions[list(group)] = training.predict(
            data, config, item.model, fold_index, group, positions, horizon
        )
        kept.append((group, item))
    return kept, predictions


def save_artefacts(
    run: Path,
    key: str,
    data: TechnologyData,
    config: ModelConfig,
    arm: str,
    task: str,
    fold: Fold,
    fold_index: int,
    kept: list[tuple[tuple[int, ...], training.Fitted]],
    predictions: FloatArray,
) -> dict[str, Any]:
    directory = run / "artefacts" / key
    files = []
    for group, item in kept:
        name = "pooled" if arm == "global" else data.regions[group[0]]
        record = models.save_model(
            directory,
            name,
            item.model,
            {
                "technology": data.technology,
                "task": task,
                "arm": arm,
                "config": config.as_dict(),
                "fold": fold.name,
                "fit_cutoff_utc": format_utc(fold.fit_cutoff),
                "columns": item.columns,
                "training_rows": item.training_rows,
                "normalisers": {
                    data.regions[r]: float(data.normalisers[fold_index, r]) for r in group
                },
            },
        )
        files.append({"regions": list(group), **record})
    digest = write_arrays(directory / "predictions.npz", {"predictions": predictions})
    return {
        "key": key,
        "technology": data.technology,
        "task": task,
        "arm": arm,
        "config": config.as_dict(),
        "fold": fold.name,
        "fold_index": fold_index,
        "models": files,
        "predictions_sha256": digest,
    }


def evaluate_task(
    run: Path, protocol: str, data: TechnologyData, task: str
) -> tuple[dict[str, Any], dict[str, FloatArray], list[dict[str, Any]]]:
    technology, horizon = data.technology, TASKS[task]
    view = evaluation.window(data, MONTHLY, range(len(MONTHLY)), horizon)
    base_scores = evaluation.baseline_scores(data, view)
    best_baseline = selection.best_of(base_scores).name
    best_index = BASELINES.index(best_baseline)

    table: list[dict[str, Any]] = []
    representatives: dict[tuple[str, str], tuple[ModelConfig, selection.Scores, FloatArray]] = {}
    for family in FAMILIES:
        for arm in ARMS:
            options = []
            for config in configurations(family, technology):
                raw = load_unit(run, unit_key(technology, task, arm, config), protocol)
                processed = evaluation.post_process(data, raw)
                scores = evaluation.fold_scores(f"{family}/{arm}", data, view, processed)
                report = evaluation.bound_report(data, view, raw)
                table.append(
                    {
                        "family": family,
                        "arm": arm,
                        "config": config.name,
                        "primary_mase": scores.primary,
                        "below_zero": report["below_zero"],
                        "above_capacity": report["above_capacity"],
                    }
                )
                options.append((config, scores, raw))
            representatives[(family, arm)] = min(options, key=lambda item: item[1].primary)

    candidates = {key: value[1] for key, value in representatives.items()}
    chosen, reference, steps = selection.select(base_scores, candidates)
    assert reference == best_baseline

    result: dict[str, Any] = {
        "best_baseline": best_baseline,
        "selected": chosen,
        "selected_config": None,
        "ladder": [vars(step) for step in steps],
        "configurations": table,
        "validation_origins": len(view.origins),
        "points_per_region": int(view.actual[0].size),
        "methods": {},
        "investigations": [],
        "frozen_diagnostic": {},
        "bootstrap": {},
    }
    processed_by_name: dict[str, FloatArray] = {}
    for b, name in enumerate(BASELINES):
        processed_by_name[name] = view.baselines[b]
        result["methods"][name] = evaluation.describe(
            data, view, view.baselines[b], base_scores[b], best_baseline,
            curves=name in (best_baseline, chosen),
        )  # fmt: skip

    artefacts = []
    frozen_view = evaluation.window(data, MONTHLY, [FROZEN_INDEX] * len(MONTHLY), horizon)
    for b, name in enumerate(BASELINES):
        frozen = evaluation.fold_scores(name, data, frozen_view, frozen_view.baselines[b])
        result["frozen_diagnostic"][name] = {"primary_mase": frozen.primary}
    last = len(MONTHLY) - 1
    for (family, arm), (config, scores, raw) in representatives.items():
        name = f"{family}/{arm}"
        processed = evaluation.post_process(data, raw)
        processed_by_name[name] = processed
        if name == chosen:
            result["selected_config"] = config.as_dict()
        detail = evaluation.describe(
            data, view, processed, scores, best_baseline, curves=name == chosen
        )
        detail["config"] = config.as_dict()
        detail["bounds"] = evaluation.bound_report(data, view, raw)
        detail["primary_mase_without_clipping"] = evaluation.fold_scores(
            name, data, view, raw
        ).primary
        result["methods"][name] = detail

        # R-07: investigate any representative below half the best baseline's MAE.
        model_mae = evaluation.pooled_mae(view, processed)
        base_mae = evaluation.pooled_mae(view, view.baselines[best_index])
        flagged = [
            r
            for r in range(len(data.regions))
            if selection.needs_investigation(float(model_mae[r]), float(base_mae[r]))
        ]
        if flagged:
            key = unit_key(technology, task, arm, config, "ablation")
            if not completed(run, key, protocol):
                began = time.time()
                outputs, _ = training.run_folds(
                    data, [config], arm, MONTHLY, horizon, weather=False
                )
                store_unit(
                    run, key, protocol, outputs[0],
                    {"ablation": "forecast weather removed",
                     "seconds": round(time.time() - began, 1)},
                )  # fmt: skip
                print(f"{key} {time.time() - began:.0f} s", flush=True)
            ablated = evaluation.post_process(data, load_unit(run, key, protocol))
            ablated_mae = evaluation.pooled_mae(view, ablated)
            rows = {
                data.regions[r]: {
                    "model_to_baseline_mae": float(model_mae[r] / base_mae[r]),
                    "without_forecast_weather_to_baseline_mae": float(ablated_mae[r] / base_mae[r]),
                }
                for r in flagged
            }
            attributable = all(
                row["without_forecast_weather_to_baseline_mae"] >= selection.INVESTIGATION_RATIO
                for row in rows.values()
            )
            result["investigations"].append(
                {
                    "method": name,
                    "config": config.name,
                    "regions": rows,
                    "outcome": "SKILL_DEPENDS_ON_FORECAST_WEATHER"
                    if attributable
                    else "LOW_ERROR_PERSISTS_WITHOUT_FORECAST_WEATHER",
                }
            )

        # Reproducibility: refit the last monthly fold and compare with the search.
        kept, again = fit_one_fold(data, config, arm, MONTHLY[last], last, horizon)
        chosen_origins = view.fold_of_origin == last
        stored = raw[:, chosen_origins]
        key = unit_key(technology, task, arm, config, MONTHLY[last].name)
        record = save_artefacts(run, key, data, config, arm, task, MONTHLY[last], last, kept, again)
        record["refit_bit_identical_to_search"] = bool(np.array_equal(again, stored))
        record["refit_max_abs_difference_mw"] = float(np.abs(again - stored).max())
        artefacts.append(record)

        # Frozen diagnostic: one fit for all of 2024. Reported, never used to select.
        frozen_fold = ALL_FOLDS[FROZEN_INDEX]
        kept, frozen_raw = fit_one_fold(data, config, arm, frozen_fold, FROZEN_INDEX, horizon)
        frozen = evaluation.fold_scores(
            name, data, frozen_view, evaluation.post_process(data, frozen_raw)
        )
        result["frozen_diagnostic"][name] = {
            "primary_mase": frozen.primary,
            "region_mase": {r: frozen.region(r) for r in data.regions},
        }
        key = unit_key(technology, task, arm, config, frozen_fold.name)
        artefacts.append(
            save_artefacts(
                run, key, data, config, arm, task, frozen_fold, FROZEN_INDEX, kept, frozen_raw
            )
        )

    pairs = []
    if chosen != best_baseline:
        pairs.append((chosen, best_baseline))
    for family in FAMILIES:
        pairs.append((f"{family}/global", f"{family}/regional"))
        for arm in ARMS:
            if (f"{family}/{arm}", best_baseline) not in pairs:
                pairs.append((f"{family}/{arm}", best_baseline))
    for first, second in pairs:
        result["bootstrap"][f"{first} vs {second}"] = evaluation.paired_difference(
            data, view, processed_by_name[first], processed_by_name[second]
        )
    keep = {name: processed_by_name[name] for name in {chosen, *BASELINES}}
    return result, keep, artefacts


def net_demand(
    run: Path,
    technologies: dict[str, TechnologyData],
    chosen: dict[str, dict[str, FloatArray]],
    selected: dict[str, str],
    task: str,
) -> dict[str, Any]:
    """Demand minus solar minus wind from each technology's selected method."""

    horizon = TASKS[task]
    with np.load(run / "prepared" / "net.npz", allow_pickle=False) as stored:
        scales = np.asarray(stored["mase_scales"])
    views = {
        t: evaluation.window(d, MONTHLY, range(len(MONTHLY)), horizon)
        for t, d in technologies.items()
    }

    def combine(values: dict[str, FloatArray]) -> FloatArray:
        return np.asarray(values["demand"] - values["solar"] - values["wind"])

    actual = combine({t: v.actual for t, v in views.items()})
    methods = {"selected": combine({t: chosen[t][selected[t]] for t in TARGETS})}
    methods |= {name: combine({t: chosen[t][name] for t in TARGETS}) for name in BASELINES}
    owner = views["demand"].fold_of_origin
    regions = technologies["demand"].regions
    result: dict[str, Any] = {
        "components": selected,
        "note": "Derived series; no model of its own; not clipped.",
        "methods": {},
    }
    maes: dict[str, list[float]] = {}
    for name, predictions in methods.items():
        entry: dict[str, Any] = {}
        mases = []
        maes[name] = []
        for r, region in enumerate(regions):
            errors = point_errors(actual[r].ravel().tolist(), predictions[r].ravel().tolist())
            by_fold = []
            for f in range(len(MONTHLY)):
                part = owner == f
                fold_mae = float(np.abs(predictions[r, part] - actual[r, part]).mean())
                by_fold.append(ratio(fold_mae, float(scales[f, r])))
            mase = mean_of_defined(by_fold)
            mases.append(mase)
            maes[name].append(errors.mae)
            entry[region] = {
                "mae_mw": errors.mae,
                "rmse_mw": errors.rmse,
                "bias_mw": errors.bias,
                "mase": mase.value,
            }
        result["methods"][name] = {"regions": entry, "mean_mase": mean_of_defined(mases).value}
    for name in methods:
        result["methods"][name]["mean_rmae_vs_baselines"] = {
            base: mean_of_defined(
                [ratio(a, b) for a, b in zip(maes[name], maes[base], strict=True)]
            ).value
            for base in BASELINES
        }
    return result


def stage_finalize(run: Path) -> None:
    manifest = require_same_protocol(run)
    protocol = manifest["protocol_sha256"]
    require_gate(run)
    decision = source_hashes(DECISION_SOURCES)
    results: dict[str, Any] = {
        "protocol_sha256": protocol,
        "decision_source_sha256_at_finalize": decision,
        "decision_sources_changed_since_prepare": sorted(
            name
            for name, digest in decision.items()
            if manifest["decision_source_sha256_at_prepare"][name] != digest
        ),
        "tasks": {},
        "net_demand": {},
    }
    artefacts: list[dict[str, Any]] = []
    technologies = {t: load_technology(run, t) for t in TARGETS}
    chosen: dict[str, dict[str, dict[str, FloatArray]]] = {task: {} for task in TASKS}
    selected: dict[str, dict[str, str]] = {task: {} for task in TASKS}
    for technology, data in technologies.items():
        for task in TASKS:
            began = time.time()
            result, kept, records = evaluate_task(run, protocol, data, task)
            results["tasks"][f"{technology}/{task}"] = result
            chosen[task][technology] = kept
            selected[task][technology] = result["selected"]
            artefacts += records
            write_json(run / "partial" / f"{technology}__{task}.json", result)
            print(
                f"evaluated {technology} {task}: selected {result['selected']} "
                f"({time.time() - began:.0f} s)",
                flush=True,
            )
    for task in TASKS:
        results["net_demand"][task] = net_demand(
            run, technologies, chosen[task], selected[task], task
        )
    write_json(run / "artefacts.json", artefacts)
    write_json(run / "results.json", results)


# verify ----------------------------------------------------------------------


def stage_verify(run: Path, label: str, refit: bool) -> None:
    """Reload every artefact and compare predictions; optionally refit each as well."""

    manifest = require_same_protocol(run)
    records = read_json(run / "artefacts.json")
    outcomes = []
    cache: dict[str, TechnologyData] = {}
    for record in records:
        technology = record["technology"]
        if technology not in cache:
            cache = {technology: load_technology(run, technology)}
        data = cache[technology]
        horizon = TASKS[record["task"]]
        fold = ALL_FOLDS[record["fold_index"]]
        config = ModelConfig(**record["config"])
        directory = run / "artefacts" / record["key"]
        path = directory / "predictions.npz"
        if _sha256(path) != record["predictions_sha256"]:
            raise RuntimeError(f"Stored predictions changed: {record['key']}.")
        with np.load(path, allow_pickle=False) as stored:
            expected = np.asarray(stored["predictions"])
        positions = [data.origin_position(o) for o in fold.validation]
        reloaded = np.full_like(expected, np.nan)
        for item in record["models"]:
            model = models.load_model(directory, item)
            reloaded[item["regions"]] = training.predict(
                data, config, model, record["fold_index"], item["regions"], positions, horizon
            )
        outcome = {
            "key": record["key"],
            "reload_bit_identical": bool(np.array_equal(reloaded, expected)),
            "reload_max_abs_difference_mw": float(np.abs(reloaded - expected).max()),
        }
        if refit:
            _, again = fit_one_fold(
                data, config, record["arm"], fold, record["fold_index"], horizon
            )
            outcome["refit_bit_identical"] = bool(np.array_equal(again, expected))
            outcome["refit_max_abs_difference_mw"] = float(np.abs(again - expected).max())
        outcomes.append(outcome)
    summary: dict[str, Any] = {"artefacts": len(outcomes)}
    for kind in ("reload", "refit") if refit else ("reload",):
        summary[f"{kind}_bit_identical"] = sum(o[f"{kind}_bit_identical"] for o in outcomes)
        summary[f"{kind}_max_abs_difference_mw"] = max(
            o[f"{kind}_max_abs_difference_mw"] for o in outcomes
        )
    write_json(
        run / f"reproducibility_{label}.json",
        {
            "protocol_sha256": manifest["protocol_sha256"],
            "environment": environment_record(),
            "summary": summary,
            "outcomes": outcomes,
        },
    )
    print(summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E03B development evaluation (2023-2024).")
    parser.add_argument("stage", choices=("prepare", "probe", "search", "finalize", "verify"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path)
    parser.add_argument("--base-commit", default="unrecorded")
    parser.add_argument("--family", choices=FAMILIES, action="append")
    parser.add_argument("--label", default="same-environment")
    parser.add_argument("--no-refit", action="store_true")
    args = parser.parse_args(argv)
    if args.stage == "prepare":
        if args.benchmark is None:
            parser.error("prepare needs --benchmark")
        stage_prepare(args.run, args.benchmark, args.base_commit)
    elif args.stage == "probe":
        stage_probe(args.run)
    elif args.stage == "search":
        stage_search(args.run, args.family or list(FAMILIES))
    elif args.stage == "finalize":
        stage_finalize(args.run)
    else:
        stage_verify(args.run, args.label, not args.no_refit)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports KiB.
    print(f"process peak RSS {peak / (1e9 if sys.platform == 'darwin' else 1e6):.2f} GB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
