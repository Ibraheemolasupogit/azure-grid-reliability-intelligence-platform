"""The frozen-evaluation stages. Run the fit, receipt and evaluation through
``scripts/run_holdout_evaluation.py``.

``check-protocol``  verify the pinned protocol against code and evidence; no data
``fit``             fit the 18 frozen models once on 2023-2024 and write the run receipt
``receipt``         verify the receipt and print the checksum an authorisation must name
``evaluate``        open 2025 once, check the predictions, and only then score them
``attempts``        show the persistent attempt ledger and record interrupted attempts

``fit`` and ``receipt`` use development access only. ``evaluate`` needs owner authorisation
for the real benchmark. All results describe synthetic data.
"""

from __future__ import annotations

import argparse
import math
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.forecasting import (
    evaluation,
    holdout_checks,
    holdout_data,
    holdout_receipt,
    holdout_scoring,
    models,
    training,
)
from grid_reliability.energy.forecasting.baselines import BASELINES
from grid_reliability.energy.forecasting.benchmark import (
    TARGETS,
    DevelopmentData,
    load_development_data,
    read_development_data,
)
from grid_reliability.energy.forecasting.experiment import (
    TASKS,
    environment_record,
    read_json,
    write_arrays,
    write_json,
)
from grid_reliability.energy.forecasting.features import FloatArray
from grid_reliability.energy.forecasting.holdout_access import (
    MODE_REAL,
    HoldoutGrant,
    Schedule,
    identify_dataset,
    open_attempt,
    registered_schedule,
)
from grid_reliability.energy.forecasting.holdout_ledger import (
    STATUS_COMPLETED,
    STATUS_ERROR,
    STATUS_FAILED_CHECKS,
    STATUS_INTERRUPTED,
    BenchmarkLedger,
    benchmark_key,
    ledger_root,
    now_utc,
)
from grid_reliability.energy.forecasting.holdout_protocol import (
    FROZEN_ARM,
    FROZEN_METHOD,
    FROZEN_MODELS,
    PRIMARY_COMPARATORS,
    load_protocol,
    verify_protocol,
)
from grid_reliability.energy.forecasting.metrics import mean_of_defined, point_errors, ratio
from grid_reliability.energy.forecasting.prepare import (
    TechnologyData,
    net_demand_scales,
    prepare_technology,
)
from grid_reliability.energy.forecasting.splits import ForecastOrigin
from grid_reliability.energy.timebase import format_utc, parse_utc

EXIT_CHECKS_FAILED = 2
SYNTHETIC_NOTE = "Synthetic data with built-in skill. Not real-world forecasting accuracy."


def _model_name(technology: str, task: str) -> str:
    return f"{technology}__{task}"


def _predict(
    data: TechnologyData,
    fitted: Mapping[int, models.RidgeModel],
    task: str,
) -> FloatArray:
    """Raw MW for every region and prepared origin. Unwritten values stay NaN."""

    horizon = TASKS[task]
    config = FROZEN_MODELS[f"{data.technology}/{task}"]
    positions = list(range(len(data.origin_days)))
    output = np.full((len(data.regions), len(positions), horizon.value), np.nan)
    for r in range(len(data.regions)):
        if r in fitted:
            output[r] = training.predict(data, config, fitted[r], 0, (r,), positions, horizon)[0]
    return output


def _check(
    data: TechnologyData,
    expected: Sequence[ForecastOrigin],
    statistics: Mapping[str, Any],
    task: str,
    raw: FloatArray,
) -> dict[str, Any]:
    """``expected`` comes from the schedule, not from what happened to be prepared."""

    return holdout_checks.check_predictions(
        data.technology,
        data.regions,
        [str(o.day) for o in expected],
        [str(o.day) for o in data.origins()],
        raw,
        data.features,
        steps=TASKS[task].value,
        capacity_mw=data.capacity_mw,
        normalisers=data.normalisers[0],
        thresholds=statistics.get("productive_thresholds"),
    )


# fit -------------------------------------------------------------------------


def _frozen_statistics(data: TechnologyData) -> dict[str, Any]:
    if not (np.isfinite(data.mase_scales) & (data.mase_scales > 0)).all():
        raise ValueError(f"{data.technology}: a frozen MASE scale is undefined.")
    record: dict[str, Any] = {
        "regions": list(data.regions),
        "normalisers": data.normalisers[0].tolist(),
        "mase_scales": data.mase_scales[0].tolist(),
        "peak_thresholds": data.peak_thresholds[0].tolist(),
        "capacity_mw": [None if np.isnan(v) else float(v) for v in data.capacity_mw],
    }
    if data.technology != "demand":
        record["productive_thresholds"] = [
            holdout_checks.productive_threshold(data.technology, data.features[r])
            for r in range(len(data.regions))
        ]
    return record


def _finite_or_none(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _fit_task(
    run: Path,
    data: TechnologyData,
    origins: Sequence[ForecastOrigin],
    statistics: Mapping[str, Any],
    task: str,
) -> dict[str, Any]:
    """Fit once per region, then check the fit and its training-origin predictions."""

    technology, horizon = data.technology, TASKS[task]
    config = FROZEN_MODELS[f"{technology}/{task}"]
    fitted: dict[int, models.RidgeModel] = {}
    health: dict[str, Any] = {"regions": {}}
    for r, region in enumerate(data.regions):
        item = training.fit(data, [config], 0, (r,), horizon)[0]
        model = item.model
        assert isinstance(model, models.RidgeModel)
        rows = training.training_rows(data, 0, (r,), horizon)
        matrix, columns, _ = models.design_matrix(
            config, rows.raw, rows.norm, rows.region, technology=technology, pooled=False
        )
        error = float(np.abs(model.predict(matrix) - rows.target).mean())
        constant = float(np.abs(rows.target - np.median(rows.target)).mean())
        del matrix
        codes = holdout_checks.check_fit(
            model,
            training_rows=item.training_rows,
            columns=len(columns),
            training_error=error,
            constant_error=constant,
        )
        health["regions"][region] = {
            "training_rows": item.training_rows,
            "columns": len(columns),
            "in_sample_normalised_mae": _finite_or_none(error),
            "constant_normalised_mae": _finite_or_none(constant),
            "failures": codes,
        }
        models.save_model(
            run / "frozen" / "models" / _model_name(technology, task),
            region,
            model,
            {
                "technology": technology,
                "task": task,
                "arm": FROZEN_ARM,
                "config": config.as_dict(),
                "fit_cutoff_utc": statistics["fit_cutoff_utc"],
                "columns": columns,
                "training_rows": item.training_rows,
                "normaliser": float(data.normalisers[0, r]),
            },
        )
        fitted[r] = model
    health["training_origin_predictions"] = _check(
        data, origins, statistics, task, _predict(data, fitted, task)
    )
    health["passed"] = health["training_origin_predictions"]["passed"] and not any(
        entry["failures"] for entry in health["regions"].values()
    )
    return health


def fit_stage(
    run: Path,
    benchmark: Path,
    *,
    declared_commit: str = "unrecorded",
    schedule: Schedule | None = None,
) -> int:
    """The single frozen fit. Uses development access, which refuses the reserved year."""

    protocol, protocol_sha256 = verify_protocol()
    if (run / "frozen").exists() or (run / holdout_receipt.RECEIPT_NAME).exists():
        raise RuntimeError(f"{run} already holds a fit. The frozen fit is made once.")
    holdout_receipt.require_pinned_packages(environment_record()["packages"], protocol["packages"])
    identity = identify_dataset(benchmark, protocol["benchmark"]["dataset_sha256"])
    registered = registered_schedule()
    if schedule is None:
        schedule = registered
    if identity.mode == MODE_REAL:
        if schedule != registered:
            raise RuntimeError("The real benchmark uses the registered schedule only.")
        data: DevelopmentData = load_development_data(benchmark)
    else:
        data = read_development_data(benchmark)
    (run / "frozen").mkdir(parents=True)
    fold = schedule.fit_fold
    cutoff = format_utc(fold.fit_cutoff)
    statistics: dict[str, Any] = {"fit_cutoff_utc": cutoff, "technologies": {}}
    health: dict[str, Any] = {"tasks": {}, "lineage": {}}
    for technology in TARGETS:
        began = time.time()
        prepared = prepare_technology(data, technology, [fold], list(schedule.training_origins))
        record = _frozen_statistics(prepared)
        statistics["technologies"][technology] = record
        health["lineage"][technology] = vars(prepared.lineage)
        for task in TASKS:
            health["tasks"][f"{technology}/{task}"] = _fit_task(
                run,
                prepared,
                schedule.training_origins,
                {**record, "fit_cutoff_utc": cutoff},
                task,
            )
        del prepared
        print(f"fitted {technology} in {time.time() - began:.0f} s", flush=True)
    scales = net_demand_scales(data, [fold])[0]
    if not (np.isfinite(scales) & (scales > 0)).all():
        raise ValueError("A frozen net-demand scale is undefined.")
    statistics["net_demand_mase_scales"] = scales.tolist()
    health["passed"] = all(item["passed"] for item in health["tasks"].values())
    write_json(run / "frozen" / "statistics.json", statistics)
    write_json(run / "frozen" / "fit_health.json", health)
    write_json(
        run / holdout_receipt.RECEIPT_NAME,
        holdout_receipt.build_receipt(
            run,
            protocol=protocol,
            protocol_sha256=protocol_sha256,
            identity=identity,
            schedule=schedule,
            declared_commit=declared_commit,
            fit_health_passed=health["passed"],
        ),
    )
    print(f"fit health: {'PASSED' if health['passed'] else 'FAILED'}")
    print(f"receipt sha256: {sha256_file(run / holdout_receipt.RECEIPT_NAME)}")
    return 0 if health["passed"] else EXIT_CHECKS_FAILED


def receipt_stage(run: Path, benchmark: Path) -> tuple[dict[str, Any], str]:
    """Every pre-access check. Reads no reserved value."""

    protocol, protocol_sha256 = verify_protocol()
    identity = identify_dataset(benchmark, protocol["benchmark"]["dataset_sha256"])
    receipt, digest = holdout_receipt.verify_receipt(
        run, protocol=protocol, protocol_sha256=protocol_sha256, identity=identity
    )
    health = read_json(run / "frozen" / "fit_health.json")
    if not (receipt["fit_health_passed"] and health["passed"]):
        raise RuntimeError("The frozen fit failed its checks; the holdout stays closed.")
    if identity.mode == MODE_REAL and Schedule.from_record(receipt["schedule"]) != (
        registered_schedule()
    ):
        raise RuntimeError("The receipt does not use the registered schedule.")
    return receipt, digest


# evaluate --------------------------------------------------------------------


def _load_frozen_models(
    run: Path, technology: str, task: str, regions: Sequence[str]
) -> dict[int, models.RidgeModel]:
    directory = run / "frozen" / "models" / _model_name(technology, task)
    loaded: dict[int, models.RidgeModel] = {}
    for r, region in enumerate(regions):
        path = directory / f"{region}.json"
        # Checksums were verified against the receipt; ridge JSON runs no code on load.
        model = models.load_model(directory, {"file": path.name, "sha256": sha256_file(path)})
        assert isinstance(model, models.RidgeModel)
        loaded[r] = model
    return loaded


def _score_task(
    inputs: TechnologyData, schedule: Schedule, task: str, raw: FloatArray
) -> tuple[dict[str, Any], dict[str, FloatArray], evaluation.Window]:
    groups = schedule.evaluation_groups
    view = evaluation.window(inputs, groups, [0] * len(groups), TASKS[task])
    comparator = PRIMARY_COMPARATORS[f"{inputs.technology}/{task}"]
    forecasts = {name: view.baselines[b] for b, name in enumerate(BASELINES)}
    forecasts[FROZEN_METHOD] = evaluation.post_process(inputs, raw)
    methods = {}
    for name, values in forecasts.items():
        scores = evaluation.fold_scores(name, inputs, view, values)
        methods[name] = evaluation.describe(
            inputs, view, values, scores, comparator,
            curves=name in (comparator, FROZEN_METHOD),
        )  # fmt: skip
    methods[FROZEN_METHOD]["bounds"] = evaluation.bound_report(inputs, view, raw)
    methods[FROZEN_METHOD]["primary_mase_without_clipping"] = evaluation.fold_scores(
        FROZEN_METHOD, inputs, view, raw
    ).primary
    result = {
        "selected": FROZEN_METHOD,
        "config": FROZEN_MODELS[f"{inputs.technology}/{task}"].as_dict(),
        "primary_comparator": comparator,
        "origins": len(view.origins),
        "points_per_region": int(view.actual[0].size),
        "methods": methods,
        # All three baselines are always reported, whatever the outcome.
        "comparisons": {
            name: holdout_scoring.paired_comparison(
                inputs, view, forecasts[FROZEN_METHOD], forecasts[name]
            )
            for name in BASELINES
        },
    }
    return result, forecasts, view


def _net_demand(
    forecasts: Mapping[str, Mapping[str, FloatArray]],
    views: Mapping[str, evaluation.Window],
    regions: Sequence[str],
    scales: Sequence[float],
) -> dict[str, Any]:
    def combine(values: Mapping[str, FloatArray]) -> FloatArray:
        return np.asarray(values["demand"] - values["solar"] - values["wind"])

    actual = combine({t: views[t].actual for t in TARGETS})
    owner = views["demand"].fold_of_origin
    result: dict[str, Any] = {"note": "Derived series; no model of its own; not clipped."}
    for name in (FROZEN_METHOD, *BASELINES):
        predictions = combine({t: forecasts[t][name] for t in TARGETS})
        entry: dict[str, Any] = {}
        mases = []
        for r, region in enumerate(regions):
            errors = point_errors(actual[r].ravel().tolist(), predictions[r].ravel().tolist())
            by_group = [
                ratio(
                    float(np.abs(predictions[r, owner == g] - actual[r, owner == g]).mean()),
                    float(scales[r]),
                )
                for g in range(len(views["demand"].fold_names))
            ]
            mase = mean_of_defined(by_group)
            mases.append(mase)
            entry[region] = {
                "mae_mw": errors.mae,
                "rmse_mw": errors.rmse,
                "bias_mw": errors.bias,
                "mase": mase.value,
            }
        result[name] = {"regions": entry, "mean_mase": mean_of_defined(mases).value}
    return result


def _run_attempt(
    run: Path, benchmark: Path, grant: HoldoutGrant, schedule: Schedule
) -> dict[str, Any]:
    """Return the outcome; the caller records it."""

    attempt = grant.attempt
    statistics = read_json(run / "frozen" / "statistics.json")
    origins = schedule.evaluation_origins
    data = holdout_data.read_holdout_data(benchmark, grant, origins)
    inputs: dict[str, TechnologyData] = {}
    raw: dict[tuple[str, str], FloatArray] = {}
    checks: dict[str, Any] = {}
    for technology in TARGETS:
        record = statistics["technologies"][technology]
        inputs[technology] = holdout_data.build_inputs(data, technology, origins, record)
        for task in TASKS:
            fitted = _load_frozen_models(run, technology, task, inputs[technology].regions)
            values = _predict(inputs[technology], fitted, task)
            raw[(technology, task)] = values
            write_arrays(
                attempt / "predictions" / f"{_model_name(technology, task)}.npz",
                {"raw_mw": values},
            )
            checks[f"{technology}/{task}"] = _check(
                inputs[technology], origins, record, task, values
            )
    passed = all(item["passed"] for item in checks.values())
    write_json(
        attempt / "prediction_checks.json",
        {
            "passed": passed,
            "tasks": checks,
            "lineage": {t: vars(item.lineage) for t, item in inputs.items()},
        },
    )
    if not passed:
        # Every task is checked first, and no outcome is attached if any task failed.
        print("prediction checks FAILED; nothing was scored")
        return {"status": STATUS_FAILED_CHECKS, "scored": False}

    scored = {t: holdout_data.with_scoring(item, data) for t, item in inputs.items()}
    results: dict[str, Any] = {
        "note": SYNTHETIC_NOTE,
        "mode": grant.mode,
        "tasks": {},
        "net_demand": {},
    }
    for task in TASKS:
        forecasts, views = {}, {}
        for technology in TARGETS:
            result, forecasts[technology], views[technology] = _score_task(
                scored[technology], schedule, task, raw[(technology, task)]
            )
            results["tasks"][f"{technology}/{task}"] = result
        results["net_demand"][task] = _net_demand(
            forecasts, views, scored["demand"].regions, statistics["net_demand_mase_scales"]
        )
    write_json(attempt / "results.json", results)
    print(f"evaluation completed: {attempt / 'results.json'}")
    return {
        "status": STATUS_COMPLETED,
        "scored": True,
        "results_sha256": sha256_file(attempt / "results.json"),
    }


def _finish(grant: HoldoutGrant, outcome: dict[str, Any]) -> None:
    """The persistent ledger first, then the run directory's copy."""

    grant.finish(outcome)
    write_json(grant.attempt / "outcome.json", {**outcome, "finished_at_utc": now_utc()})


def evaluate_stage(run: Path, benchmark: Path, authorisation: Path | None = None) -> int:
    receipt, digest = receipt_stage(run, benchmark)
    protocol_sha256 = receipt["protocol_sha256"]
    schedule = Schedule.from_record(receipt["schedule"])
    # The claim is written before any reserved value is parsed.
    grant = open_attempt(
        run,
        receipt["mode"],
        dataset_sha256=receipt["benchmark"]["dataset_sha256"],
        authorisation=authorisation,
        protocol_sha256=protocol_sha256,
        receipt_sha256=digest,
        receipt_created_at=parse_utc(receipt["created_at_utc"]),
    )
    try:
        outcome = _run_attempt(run, benchmark, grant, schedule)
    except BaseException as exc:
        interrupted = isinstance(exc, KeyboardInterrupt | SystemExit)
        _finish(
            grant,
            {
                "status": STATUS_INTERRUPTED if interrupted else STATUS_ERROR,
                "error": type(exc).__name__,
            },
        )
        raise
    _finish(grant, outcome)
    return 0 if outcome["status"] == STATUS_COMPLETED else EXIT_CHECKS_FAILED


def attempts_stage(benchmark: Path, *, record: bool = False) -> list[dict[str, Any]]:
    """The persistent history for this benchmark. Reads no reserved value.

    ``record`` writes an INTERRUPTED outcome for any claim whose process died. It is
    refused while an attempt is running.
    """

    protocol, _ = load_protocol()
    identity = identify_dataset(benchmark, protocol["benchmark"]["dataset_sha256"])
    ledger = BenchmarkLedger(identity.mode, benchmark_key(identity.dataset_sha256))
    if record and ledger.entries():
        with ledger.locked():
            ledger.record_interrupted()
    return ledger.history()


def _print_attempts(history: Sequence[Mapping[str, Any]]) -> None:
    print(f"persistent ledger: {ledger_root()}")
    print(f"previous attempts on this benchmark: {len(history) or 'none'}")
    for item in history:
        print(f"  {item['id']}  {item['status']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E03C frozen 2025 evaluation (synthetic data).")
    parser.add_argument(
        "stage", choices=("check-protocol", "fit", "receipt", "evaluate", "attempts")
    )
    parser.add_argument("--run", type=Path)
    parser.add_argument("--benchmark", type=Path)
    parser.add_argument("--declared-commit", default="unrecorded")
    parser.add_argument("--authorisation", type=Path, help="owner record; evaluate only")
    args = parser.parse_args(argv)
    if args.stage == "check-protocol":
        _, digest = verify_protocol()
        print(f"protocol verified: {digest}")
        return 0
    if args.stage == "attempts":
        if args.benchmark is None:
            parser.error("attempts needs --benchmark")
        _print_attempts(attempts_stage(args.benchmark, record=True))
        return 0
    if args.run is None or args.benchmark is None:
        parser.error(f"{args.stage} needs --run and --benchmark")
    if args.authorisation is not None and args.stage != "evaluate":
        parser.error("--authorisation applies to evaluate only")
    if args.stage == "fit":
        return fit_stage(args.run, args.benchmark, declared_commit=args.declared_commit)
    if args.stage == "receipt":
        _, digest = receipt_stage(args.run, args.benchmark)
        print(f"receipt verified: {digest}")
        _print_attempts(attempts_stage(args.benchmark))
        return 0
    return evaluate_stage(args.run, args.benchmark, args.authorisation)


if __name__ == "__main__":
    raise SystemExit(main())
