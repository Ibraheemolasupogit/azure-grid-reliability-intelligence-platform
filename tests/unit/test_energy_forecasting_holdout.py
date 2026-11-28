"""The frozen protocol, failed-fit rules, isolation and the whole workflow.

Invented fixtures only. Nothing here builds, reads or scores the synthetic benchmark.
"""
# ruff: noqa: E402  (imports must follow the optional-dependency check)

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from forecasting_support import require_forecasting_libraries
from holdout_support import seal, tiny_schedule, write_tiny_fixture
from support import REPOSITORY_ROOT

require_forecasting_libraries()

import numpy as np

from grid_reliability.energy.forecasting import (
    evaluation,
    holdout,
    holdout_checks,
    holdout_data,
    holdout_protocol,
    holdout_receipt,
    holdout_scoring,
    models,
    prepare,
    training,
)
from grid_reliability.energy.forecasting import holdout_access as access
from grid_reliability.energy.forecasting import holdout_ledger as ledger_module
from grid_reliability.energy.forecasting.benchmark import SeriesKey, read_development_data
from grid_reliability.energy.forecasting.features import COLUMNS, INDEX
from grid_reliability.energy.forecasting.pointintime import PointInTimeView, training_label
from grid_reliability.energy.forecasting.splits import (
    RESERVED_START,
    ForecastOrigin,
    Horizon,
    ReservedDataError,
    final_test_origins,
)
from grid_reliability.energy.timebase import format_utc, parse_utc

SCHEDULE = tiny_schedule()
REGIONS = ("A", "B")


# Protocol --------------------------------------------------------------------


def test_the_pinned_protocol_agrees_with_code_and_evidence() -> None:
    protocol, digest = holdout_protocol.verify_protocol()
    assert digest == holdout_protocol.PROTOCOL_SHA256
    assert protocol["hyperparameter_search"] == "none"
    assert protocol["origins"]["evaluation"]["count"] == 358
    assert protocol["boundaries"]["fit_cutoff_utc"] == "2024-12-31T06:00:00Z"


def test_the_frozen_settings_are_exactly_those_approved() -> None:
    expected = {
        "demand/day_ahead": (10.0, 48),
        "demand/week_ahead": (100.0, 48),
        "solar/day_ahead": (10.0, None),
        "solar/week_ahead": (0.01, None),
        "wind/day_ahead": (100.0, None),
        "wind/week_ahead": (0.01, None),
    }
    frozen = holdout_protocol.FROZEN_MODELS
    assert {k: (c.penalty, c.temperature_window_hours) for k, c in frozen.items()} == expected
    assert {c.family for c in frozen.values()} == {"ridge"}


def test_the_override_is_disclosed_and_the_original_selection_preserved() -> None:
    protocol, _ = holdout_protocol.load_protocol()
    original = protocol["e03b"]["original_selection"]
    assert original["solar/day_ahead"]["selected"] == "boosting/regional"
    assert original["solar/day_ahead"]["config"]["learning_rate"] == 0.03
    (override,) = protocol["overrides"]
    assert override["task"] == "solar/day_ahead"
    assert override["timing"].startswith("post-development, pre-holdout")
    assert override["selection_rule_applied"] is False
    for task, record in original.items():
        if task != "solar/day_ahead":
            assert record["config"] == protocol["frozen_models"][task]["config"]


def test_an_edited_protocol_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = tmp_path / "protocol.json"
    changed.write_text(
        holdout_protocol.PROTOCOL_PATH.read_text().replace('"penalty": 10.0', '"penalty": 1.0')
    )
    monkeypatch.setattr(holdout_protocol, "PROTOCOL_PATH", changed)
    with pytest.raises(ValueError, match="pinned checksum"):
        holdout_protocol.verify_protocol()


@pytest.mark.parametrize(
    ("module", "name", "value"),
    [
        (holdout_checks, "MAXIMUM_PRODUCTIVE_ZERO_SHARE", 0.5),
        (holdout_scoring, "SENSITIVITY_BLOCK_ORIGINS", 7),
        (evaluation, "BOOTSTRAP_BLOCK_ORIGINS", 1),
        (prepare, "PEAK_QUANTILE", 0.5),
    ],
)
def test_changed_code_settings_disagree_with_the_protocol(
    monkeypatch: pytest.MonkeyPatch, module: Any, name: str, value: object
) -> None:
    monkeypatch.setattr(module, name, value)
    with pytest.raises(ValueError, match="disagrees with the protocol"):
        holdout_protocol.verify_protocol()


def test_retuning_a_frozen_model_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    changed = {
        **holdout_protocol.FROZEN_MODELS,
        "wind/day_ahead": models.ModelConfig("ridge", penalty=1.0),
    }
    monkeypatch.setattr(holdout_protocol, "FROZEN_MODELS", changed)
    with pytest.raises(ValueError, match="not the E03B regional ridge"):
        holdout_protocol.verify_protocol()


# Failed-fit rules ------------------------------------------------------------


def _features(origins: int = 4, steps: int = 48) -> np.ndarray:
    """Sun up from step 12 to 35; steady irradiance and wind."""

    features = np.zeros((2, origins, steps, len(COLUMNS)))
    slot = np.arange(steps) % 48
    up = (slot >= 12) & (slot < 36)
    features[..., INDEX["sin_solar_elevation"]] = np.where(up, 0.5, -0.5)
    features[..., INDEX["irradiance"]] = np.where(up, 400.0, 0.0)
    features[..., INDEX["wind_speed"]] = 8.0
    return features


def _healthy(technology: str, steps: int = 48) -> np.ndarray:
    values = np.random.default_rng(3).uniform(1.0, 2.0, (2, 4, steps))
    if technology == "solar":
        night = _features(steps=steps)[..., INDEX["sin_solar_elevation"]] < 0
        values[night] = 0.0
        # Night output that varies below zero clips to a legitimate zero.
        values[night] = -np.random.default_rng(4).uniform(0.0, 0.01, int(night.sum()))
    return values


def _run_checks(
    technology: str,
    raw: np.ndarray,
    *,
    features: np.ndarray | None = None,
    predicted: list[str] | None = None,
    steps: int = 48,
) -> dict[str, Any]:
    origins = ["d1", "d2", "d3", "d4"]
    return holdout_checks.check_predictions(
        technology,
        REGIONS,
        origins,
        predicted or origins,
        raw,
        _features(steps=steps) if features is None else features,
        steps=steps,
        capacity_mw=np.array([10.0, 10.0]),
        normalisers=np.array([2.0, 2.0]),
        thresholds=None
        if technology == "demand"
        else [100.0 if technology == "solar" else 5.0] * 2,
    )


def _codes(report: dict[str, Any]) -> set[str]:
    return {item["code"] for item in report["failures"]}


@pytest.mark.parametrize("technology", ["demand", "solar", "wind"])
@pytest.mark.parametrize("steps", [48, 336])
def test_healthy_forecasts_pass(technology: str, steps: int) -> None:
    report = _run_checks(technology, _healthy(technology, steps), steps=steps)
    assert report["passed"], report["failures"]


def test_night_zeros_are_legitimate_and_reported() -> None:
    raw = _healthy("solar")
    raw[:, :, :12] = -np.linspace(0.001, 0.002, 12)
    report = _run_checks("solar", raw)
    assert report["passed"]
    entry = report["regions"]["A"]
    assert entry["night_zero_points"] == entry["night_points"] == 96
    assert entry["productive_zero_points"] == 0


@pytest.mark.parametrize("technology", ["solar", "wind"])
def test_all_zero_output_in_productive_periods_fails(technology: str) -> None:
    raw = _healthy(technology)
    raw[1, 2] = -np.linspace(0.001, 0.002, 48)  # Varies, but clips to zero.
    report = _run_checks(technology, raw)
    failure = next(f for f in report["failures"] if f["code"] == "ALL_ZERO_IN_PRODUCTIVE_PERIOD")
    assert (failure["region"], failure["first_origin"], failure["count"]) == ("B", "d3", 1)
    assert not report["passed"]


def test_the_e03b_failure_shape_is_caught() -> None:
    codes = _codes(_run_checks("solar", np.zeros((2, 4, 48))))
    assert {
        "ALL_ZERO_IN_PRODUCTIVE_PERIOD",
        "EXCESS_ZEROS_IN_PRODUCTIVE_PERIODS",
        "CONSTANT_FORECAST_BLOCK",
        "IDENTICAL_TO_PREVIOUS_ORIGIN",
    } <= codes


def test_one_dead_day_inside_a_week_is_caught() -> None:
    raw = _healthy("wind", 336)
    raw[0, 1, 96:144] = -np.linspace(0.001, 0.002, 48)
    assert "ALL_ZERO_IN_PRODUCTIVE_PERIOD" in _codes(_run_checks("wind", raw, steps=336))


def test_zeros_when_the_forecast_driver_is_weak_pass() -> None:
    features = _features()
    features[1, 2, :, INDEX["wind_speed"]] = 1.0  # A forecast calm day.
    raw = _healthy("wind")
    raw[1, 2] = -np.linspace(0.001, 0.002, 48)
    assert _run_checks("wind", raw, features=features)["passed"]


def test_scattered_zeros_above_the_share_limit_fail() -> None:
    raw = _healthy("wind")
    raw[0, :, ::10] = -0.5
    assert _codes(_run_checks("wind", raw)) == {"EXCESS_ZEROS_IN_PRODUCTIVE_PERIODS"}


def test_a_renewable_with_nothing_productive_cannot_pass() -> None:
    features = _features()
    features[..., INDEX["wind_speed"]] = 0.0
    assert _codes(_run_checks("wind", _healthy("wind"), features=features)) == {
        "NO_PRODUCTIVE_PERIOD_TO_CHECK"
    }


@pytest.mark.parametrize(
    ("value", "code"),
    [(np.nan, "MISSING_OR_NAN_PREDICTIONS"), (np.inf, "NON_FINITE_PREDICTIONS"),
     (-np.inf, "NON_FINITE_PREDICTIONS")],
)  # fmt: skip
def test_missing_and_non_finite_values_fail(value: float, code: str) -> None:
    raw = _healthy("demand")
    raw[1, 3, 7] = value
    assert _codes(_run_checks("demand", raw)) == {code}


def test_missing_origins_and_regions_fail() -> None:
    report = _run_checks("demand", _healthy("demand")[:, :3], predicted=["d1", "d2", "d3"])
    assert report["failures"] == [
        {"code": "MISSING_PREDICTIONS", "region": None, "count": 1, "first_origin": "d4"}
    ]
    assert _codes(_run_checks("demand", _healthy("demand")[:1])) == {"MISSING_PREDICTIONS"}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda raw: raw.__setitem__((0, 1), 1.5), "CONSTANT_FORECAST_BLOCK"),
        (lambda raw: raw.__setitem__((0, 2), raw[0, 1]), "IDENTICAL_TO_PREVIOUS_ORIGIN"),
        (lambda raw: raw.__setitem__((0, 1, 3), 11.0), "IMPLAUSIBLE_MAGNITUDE"),
        (lambda raw: raw.__setitem__((0, 1, 3), -0.5), "IMPLAUSIBLE_MAGNITUDE"),
    ],
)
def test_degenerate_and_implausible_demand_fails(
    change: Callable[[np.ndarray], None], code: str
) -> None:
    raw = _healthy("demand")
    change(raw)
    assert _codes(_run_checks("demand", raw)) == {code}


def test_productive_thresholds_use_sunlit_training_values() -> None:
    features = _features()[0]
    assert holdout_checks.productive_threshold("solar", features) == 400.0
    assert holdout_checks.productive_threshold("wind", features) == 8.0
    features[..., INDEX["sin_solar_elevation"]] = 0.0
    with pytest.raises(ValueError, match="cannot be determined"):
        holdout_checks.productive_threshold("solar", features)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"coefficients": np.zeros(3)}, "ALL_COEFFICIENTS_ZERO"),
        ({"coefficients": np.array([1.0, np.nan, 0.0])}, "NON_FINITE_PARAMETERS"),
        ({"scale": np.array([1.0, 0.0, 1.0])}, "NON_POSITIVE_FEATURE_SCALE"),
        ({"columns": 4}, "COEFFICIENT_COUNT_MISMATCH"),
        ({"training_rows": 3}, "TOO_FEW_TRAINING_ROWS"),
        ({"training_error": 0.5}, "NO_BETTER_THAN_CONSTANT"),
        ({"training_error": float("nan")}, "NO_BETTER_THAN_CONSTANT"),
    ],
)
def test_failed_training_is_detected(changes: dict[str, Any], code: str) -> None:
    settings: dict[str, Any] = {
        "coefficients": np.ones(3),
        "scale": np.ones(3),
        "columns": 3,
        "training_rows": 100,
        "training_error": 0.1,
        **changes,
    }
    model = models.RidgeModel(
        models.Standardiser(np.zeros(3), settings["scale"]), settings["coefficients"], 1.0
    )
    codes = holdout_checks.check_fit(
        model,
        training_rows=settings["training_rows"],
        columns=settings["columns"],
        training_error=settings["training_error"],
        constant_error=0.5,
    )
    assert code in codes


# Uncertainty -----------------------------------------------------------------


def test_autocorrelation_is_undefined_without_variation() -> None:
    assert holdout_scoring.autocorrelation(np.full(30, 1.0), 1) is None
    assert holdout_scoring.autocorrelation(np.arange(3.0), 7) is None
    alternating = np.tile([1.0, -1.0], 20)
    assert holdout_scoring.autocorrelation(alternating, 1) == pytest.approx(-39 / 40)


def test_week_ahead_subsets_never_share_a_target_day() -> None:
    origins = final_test_origins()[:36]
    for phase in range(7):
        chosen = [o for o in origins if o.day.toordinal() % 7 == phase]
        days = [t for o in chosen for t in o.targets(Horizon.WEEK_AHEAD)]
        assert len(days) == len(set(days))


# Workflow on invented data ---------------------------------------------------


@pytest.fixture(scope="module")
def fixture_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_tiny_fixture(tmp_path_factory.mktemp("holdout-data"))


@pytest.fixture(scope="module")
def fitted_run(tmp_path_factory: pytest.TempPathFactory, fixture_root: Path) -> Path:
    """One frozen fit shared by the module. Tests evaluate copies of it."""

    run = tmp_path_factory.mktemp("holdout-run") / "run"
    assert holdout.fit_stage(run, fixture_root, schedule=SCHEDULE) == 0
    return run


@pytest.fixture
def run(tmp_path: Path, fitted_run: Path) -> Path:
    return Path(shutil.copytree(fitted_run, tmp_path / "run"))


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _history(root: Path) -> list[str]:
    """Statuses in the (test) persistent ledger for the dataset at ``root``."""

    return [item["status"] for item in holdout.attempts_stage(root)]


def _forbid(monkeypatch: pytest.MonkeyPatch, target: Any, name: str) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"{name} must not be called")

    monkeypatch.setattr(target, name, refuse)


def test_the_fit_writes_eighteen_models_and_a_complete_receipt(fitted_run: Path) -> None:
    assert len(list((fitted_run / "frozen/models").glob("*/*.json"))) == 18
    assert not list((fitted_run / "frozen").rglob("*.joblib"))
    assert not (fitted_run / "attempts").exists()
    health = _json(fitted_run / "frozen/fit_health.json")
    assert health["passed"] and len(health["tasks"]) == 6
    receipt = _json(fitted_run / "receipt.json")
    assert receipt["mode"] == "rehearsal"
    assert "energy/forecasting/holdout_checks.py" in receipt["code_sha256"]
    assert "scripts/run_holdout_evaluation.py" in receipt["code_sha256"]
    assert receipt["environment"]["packages"]["scikit-learn"] == "1.8.0"
    benchmark = receipt["benchmark"]
    assert len(benchmark["manifest_sha256"]) == len(benchmark["quality_report_sha256"]) == 64
    assert len(benchmark["dataset_sha256"]) == 4
    assert receipt["seeds"]["bootstrap"] == 20260201
    assert receipt["execution_settings"]["memory_limit_bytes"] == 4_000_000_000
    assert receipt["schedule"] == SCHEDULE.record()


def test_the_frozen_fit_is_made_once(fitted_run: Path, fixture_root: Path) -> None:
    with pytest.raises(RuntimeError, match="made once"):
        holdout.fit_stage(fitted_run, fixture_root, schedule=SCHEDULE)


def _poison(source: Path, destination: Path, change: Callable[[dict[str, str]], bool]) -> Path:
    """Copy a fixture and overwrite measured values in every row ``change`` selects."""

    shutil.copytree(source, destination)
    fields = ("demand_mw", "generation_mw", "temperature_c", "wind_speed_mps",
              "solar_irradiance_wm2")  # fmt: skip
    for name in ("demand.csv", "renewable_generation.csv", "weather_forecasts.csv"):
        with (source / name).open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            if change(row):
                row.update({field: "999.0" for field in fields if field in row})
        with (destination / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    seal(destination)
    return destination


def test_no_reserved_value_can_change_the_frozen_fit(
    tmp_path: Path, fitted_run: Path, fixture_root: Path
) -> None:
    reserved = format_utc(RESERVED_START)

    def is_reserved(row: dict[str, str]) -> bool:
        return row.get("interval_start_utc", row.get("valid_start_utc", "")) >= reserved

    poisoned = _poison(fixture_root, tmp_path / "poisoned", is_reserved)
    assert (poisoned / "demand.csv").read_bytes() != (fixture_root / "demand.csv").read_bytes()
    again = tmp_path / "again"
    holdout.fit_stage(again, poisoned, schedule=SCHEDULE)
    # Models, normalisers, scales, thresholds and fit health: all bit-identical.
    assert holdout_receipt.frozen_hashes(again) == holdout_receipt.frozen_hashes(fitted_run)


def test_unpublished_values_cannot_change_a_values_cutoff_statistics(
    tmp_path: Path, fitted_run: Path, fixture_root: Path
) -> None:
    """2024 values not yet published at the 2024-12-31 06:00 cutoff are invisible too."""

    cutoff = format_utc(SCHEDULE.fit_fold.fit_cutoff)
    poisoned = _poison(
        fixture_root,
        tmp_path / "poisoned",
        lambda row: "interval_start_utc" in row and row["available_at_utc"] > cutoff,
    )
    again = tmp_path / "again"
    holdout.fit_stage(again, poisoned, schedule=SCHEDULE)
    assert holdout_receipt.frozen_hashes(again) == holdout_receipt.frozen_hashes(fitted_run)


def _predictions(run: Path) -> dict[str, np.ndarray]:
    result = {}
    for path in sorted((run / "attempts/001/predictions").glob("*.npz")):
        with np.load(path) as stored:
            result[path.stem] = stored["raw_mw"]
    return result


def test_a_forecast_uses_only_what_its_origin_could_know(
    tmp_path: Path, run: Path, fitted_run: Path, fixture_root: Path
) -> None:
    index = 9
    origin = SCHEDULE.evaluation_origins[index]
    issued, vintage = format_utc(origin.issued_at), format_utc(origin.vintage_issued_at)

    def unknown(row: dict[str, str]) -> bool:
        if "issued_at_utc" in row:
            return row["issued_at_utc"] > vintage
        return row["available_at_utc"] > issued

    poisoned = _poison(fixture_root, tmp_path / "later", unknown)
    other = tmp_path / "other"
    holdout.fit_stage(other, poisoned, schedule=SCHEDULE)
    holdout.evaluate_stage(run, fixture_root)
    # The poisoned inputs may well fail the checks; predictions are stored first.
    holdout.evaluate_stage(other, poisoned)
    clean, changed = _predictions(run), _predictions(other)
    assert len(clean) == 6
    for name, values in clean.items():
        assert np.array_equal(values[:, : index + 1], changed[name][:, : index + 1]), name
        assert not np.array_equal(values[:, index + 1 :], changed[name][:, index + 1 :]), name


def test_the_whole_workflow_scores_once_without_fitting(
    run: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for target, name in (
        (training, "fit"),
        (models.Standardiser, "fit"),
        (models, "fit_ridge_path"),
        (models, "fit_boosting"),
        (prepare, "prepare_technology"),
        (holdout, "prepare_technology"),
    ):
        _forbid(monkeypatch, target, name)
    before = holdout_receipt.frozen_hashes(run)
    assert holdout.evaluate_stage(run, fixture_root) == 0
    assert holdout_receipt.frozen_hashes(run) == before
    attempt = run / "attempts/001"
    assert _json(attempt / "outcome.json")["status"] == "COMPLETED"
    checks = _json(attempt / "prediction_checks.json")
    assert checks["passed"]
    for lineage in checks["lineage"].values():
        assert lineage["minimum_actual_slack_seconds"] >= 0
        assert lineage["minimum_weather_slack_seconds"] >= 0
    results = _json(attempt / "results.json")
    assert results["mode"] == "rehearsal"
    assert "Not real-world" in results["note"]
    assert set(results["tasks"]) == set(holdout_protocol.FROZEN_MODELS)
    for name, task in results["tasks"].items():
        assert set(task["methods"]) == {"ridge/regional", *holdout.BASELINES}
        assert set(task["comparisons"]) == set(holdout.BASELINES)
        assert task["primary_comparator"] == holdout_protocol.PRIMARY_COMPARATORS[name]
        assert task["origins"] == 36
        comparison = task["comparisons"][task["primary_comparator"]]
        interval = comparison["interval"]["mean_scaled"]
        assert interval["low"] <= interval["mean"] <= interval["high"]
        assert comparison["origin_level"]["origins"] == 36
        overlapping = name.endswith("week_ahead")
        assert ("non_overlapping_subsets" in comparison["origin_level"]) is overlapping
    for task in results["net_demand"].values():
        assert set(task) == {"note", "ridge/regional", *holdout.BASELINES}
    assert _history(fixture_root) == ["COMPLETED"]
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        holdout.evaluate_stage(run, fixture_root)


def test_a_fresh_copy_of_the_run_cannot_repeat_the_evaluation(
    tmp_path: Path,
    run: Path,
    fitted_run: Path,
    fixture_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    holdout.evaluate_stage(run, fixture_root)
    again = Path(shutil.copytree(fitted_run, tmp_path / "again"))
    _forbid(monkeypatch, holdout_data, "read_holdout_data")
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        holdout.evaluate_stage(again, fixture_root)
    assert not (again / "attempts").exists()
    # A regenerated manifest (new bytes, same data) does not start a new count.
    regenerated = Path(shutil.copytree(fixture_root, tmp_path / "regenerated"))
    manifest = regenerated / "manifest.json"
    manifest.write_text(manifest.read_text() + "\n", encoding="utf-8")
    report = _json(regenerated / "quality_report.json")
    report["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    (regenerated / "quality_report.json").write_text(json.dumps(report), encoding="utf-8")
    assert _history(regenerated) == ["COMPLETED"]
    capsys.readouterr()
    assert holdout.main(["attempts", "--benchmark", str(regenerated)]) == 0
    assert "COMPLETED" in capsys.readouterr().out


def test_failed_prediction_checks_stop_before_any_outcome_is_attached(
    run: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = holdout._predict

    def dead_solar(data: Any, fitted: Any, task: str) -> np.ndarray:
        values = original(data, fitted, task)
        return np.zeros_like(values) if data.technology == "solar" else values

    monkeypatch.setattr(holdout, "_predict", dead_solar)
    _forbid(monkeypatch, holdout_data, "with_scoring")
    _forbid(monkeypatch, holdout, "_score_task")
    assert holdout.evaluate_stage(run, fixture_root) == holdout.EXIT_CHECKS_FAILED
    attempt = run / "attempts/001"
    assert _json(attempt / "outcome.json") == {
        **_json(attempt / "outcome.json"),
        "status": "FAILED_PREDICTION_CHECKS",
        "scored": False,
    }
    assert not (attempt / "results.json").exists()
    assert _history(fixture_root) == ["FAILED_PREDICTION_CHECKS"]
    tasks = _json(attempt / "prediction_checks.json")["tasks"]
    assert {name for name, item in tasks.items() if not item["passed"]} == {
        "solar/day_ahead",
        "solar/week_ahead",
    }


def test_an_origin_that_was_never_prepared_is_a_missing_prediction(
    run: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The expected origins come from the schedule, not from what was prepared."""

    original = holdout_data.build_inputs

    def drop_last(data: Any, technology: str, origins: Any, statistics: Any) -> Any:
        return original(data, technology, origins[:-1], statistics)

    monkeypatch.setattr(holdout_data, "build_inputs", drop_last)
    assert holdout.evaluate_stage(run, fixture_root) == holdout.EXIT_CHECKS_FAILED
    tasks = _json(run / "attempts/001/prediction_checks.json")["tasks"]
    for item in tasks.values():
        assert [f["code"] for f in item["failures"]] == ["MISSING_PREDICTIONS"]
        assert item["failures"][0]["first_origin"] == str(SCHEDULE.evaluation_origins[-1].day)
    assert not (run / "attempts/001/results.json").exists()


@pytest.mark.parametrize(
    ("error", "status"), [(OSError, "ERROR"), (KeyboardInterrupt, "INTERRUPTED")]
)
def test_a_crash_after_the_claim_consumes_the_attempt(
    run: Path,
    fixture_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: type[BaseException],
    status: str,
) -> None:
    def crash(*args: object) -> None:
        assert (run / "attempts/001/claim.json").is_file()  # Claimed before reading.
        assert _history(fixture_root) == ["IN_PROGRESS"]
        raise error("stop")

    monkeypatch.setattr(holdout_data, "read_holdout_data", crash)
    with pytest.raises(error):
        holdout.evaluate_stage(run, fixture_root)
    assert _json(run / "attempts/001/outcome.json")["status"] == status
    assert _history(fixture_root) == [status]
    with pytest.raises(access.HoldoutAccessError, match="evaluated once"):
        holdout.evaluate_stage(run, fixture_root)


def _edit_json(path: Path, change: Callable[[Any], None]) -> None:
    payload = _json(path)
    change(payload)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _change_model(run: Path) -> None:
    path = sorted((run / "frozen/models").glob("solar__day_ahead/*.json"))[0]
    _edit_json(path, lambda model: model.update(intercept=0.0))


def _add_frozen_file(run: Path) -> None:
    (run / "frozen/models/extra.json").write_text("{}", encoding="utf-8")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_change_model, "frozen models and statistics"),
        (_add_frozen_file, "frozen models and statistics"),
        (
            lambda run: _edit_json(
                run / "frozen/statistics.json",
                lambda s: s["net_demand_mase_scales"].__setitem__(0, 1.0),
            ),
            "frozen models and statistics",
        ),
        (
            lambda run: _edit_json(
                run / "receipt.json", lambda r: r["code_sha256"].update(extra="0")
            ),
            "code",
        ),
        (
            lambda run: _edit_json(
                run / "receipt.json",
                lambda r: r["environment"]["thread_environment"].update(OMP_NUM_THREADS="99"),
            ),
            "environment and dependencies",
        ),
        (
            lambda run: _edit_json(
                run / "receipt.json", lambda r: r["benchmark"].update(quality_report_sha256="0")
            ),
            "quality report",
        ),
        (
            lambda run: _edit_json(
                run / "receipt.json", lambda r: r.update(protocol_sha256="0" * 64)
            ),
            "protocol",
        ),
        (lambda run: (run / "receipt.json").unlink(), "No run receipt"),
    ],
)
def test_anything_changed_since_the_fit_keeps_the_holdout_closed(
    run: Path,
    fixture_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[Path], None],
    message: str,
) -> None:
    change(run)
    _forbid(monkeypatch, holdout_data, "read_holdout_data")
    with pytest.raises(Exception, match=message):
        holdout.evaluate_stage(run, fixture_root)
    assert not (run / "attempts").exists()
    assert not list(ledger_module.ledger_root().iterdir())


def test_other_dependency_versions_are_refused(
    run: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="numpy"):
        holdout_receipt.require_pinned_packages({"numpy": "0"}, {"numpy": "2.4.6"})
    original = holdout_receipt.experiment.environment_record

    def upgraded() -> dict[str, Any]:
        record = original()
        record["packages"] = {**record["packages"], "numpy": "9.9.9"}
        return record

    monkeypatch.setattr(holdout_receipt.experiment, "environment_record", upgraded)
    with pytest.raises(RuntimeError, match="Dependency versions differ"):
        holdout.evaluate_stage(run, fixture_root)
    assert not (run / "attempts").exists()
    assert not list(ledger_module.ledger_root().iterdir())


def test_a_failed_fit_keeps_the_holdout_closed(
    tmp_path: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = models.fit_ridge_path

    def stalled(*args: Any) -> list[models.RidgeModel]:
        return [
            models.RidgeModel(m.standardiser, np.zeros_like(m.coefficients), m.intercept)
            for m in original(*args)
        ]

    monkeypatch.setattr(training, "fit_ridge_path", stalled)
    failed = tmp_path / "failed"
    assert holdout.fit_stage(failed, fixture_root, schedule=SCHEDULE) == 2
    health = _json(failed / "frozen/fit_health.json")
    assert not health["passed"]
    region = next(iter(health["tasks"]["wind/day_ahead"]["regions"].values()))
    assert "ALL_COEFFICIENTS_ZERO" in region["failures"]
    _forbid(monkeypatch, holdout_data, "read_holdout_data")
    with pytest.raises(RuntimeError, match="holdout stays closed"):
        holdout.evaluate_stage(failed, fixture_root)
    assert not (failed / "attempts").exists()


def test_the_real_route_needs_authorisation_bound_to_the_receipt(
    tmp_path: Path, fixture_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real-mode branch, driven with invented data presented as the benchmark."""

    identify = holdout.identify_dataset

    def as_real(root: Path, pinned: Any) -> access.DatasetIdentity:
        found = identify(root, {})
        return access.DatasetIdentity(
            access.MODE_REAL,
            found.manifest_sha256,
            found.quality_report_sha256,
            found.dataset_sha256,
        )

    monkeypatch.setattr(holdout, "identify_dataset", as_real)
    monkeypatch.setattr(holdout, "load_development_data", read_development_data)
    real = tmp_path / "real"
    with pytest.raises(RuntimeError, match="registered schedule only"):
        holdout.fit_stage(real, fixture_root, schedule=SCHEDULE)
    monkeypatch.setattr(holdout, "registered_schedule", lambda: SCHEDULE)
    assert holdout.fit_stage(real, fixture_root) == 0
    with monkeypatch.context() as other_schedule:
        other_schedule.setattr(holdout, "registered_schedule", access.registered_schedule)
        with pytest.raises(RuntimeError, match="registered schedule"):
            holdout.receipt_stage(real, fixture_root)

    with monkeypatch.context() as closed:
        _forbid(closed, holdout_data, "read_holdout_data")
        with pytest.raises(access.HoldoutAccessError, match="explicit owner authorisation"):
            holdout.evaluate_stage(real, fixture_root)
    receipt, digest = holdout.receipt_stage(real, fixture_root)
    record = {
        "schema": access.AUTHORISATION_SCHEMA,
        "decision": access.AUTHORISATION_DECISION,
        "authorised_by": "TEST FIXTURE ONLY",
        "authorised_at_utc": receipt["created_at_utc"],
        "protocol_sha256": receipt["protocol_sha256"],
        "receipt_sha256": digest,
        "attempt": 1,
        "prior_attempts_disclosed": [],
        "rerun_reason": None,
    }
    authorisation = tmp_path / "authorisation.json"
    authorisation.write_text(json.dumps(record), encoding="utf-8")
    assert parse_utc(record["authorised_at_utc"])
    twin = Path(shutil.copytree(real, tmp_path / "twin"))
    assert holdout.evaluate_stage(real, fixture_root, authorisation) == 0
    assert _json(real / "attempts/001/claim.json")["authorisation"] == record
    # The same record and a copy of the same run: the persistent ledger refuses.
    with pytest.raises(access.HoldoutAccessError, match="'attempt'"):
        holdout.evaluate_stage(twin, fixture_root, authorisation)
    assert _history(fixture_root) == ["COMPLETED"]


# Separation from development access ------------------------------------------


def _grant(directory: Path, dataset: dict[str, str]) -> access.HoldoutGrant:
    return access.open_attempt(
        directory,
        access.MODE_REHEARSAL,
        dataset_sha256=dataset,
        authorisation=None,
        protocol_sha256="a" * 64,
        receipt_sha256="b" * 64,
        receipt_created_at=parse_utc("2026-01-01T00:00:00Z"),
    )


@pytest.fixture(scope="module")
def reserved(
    tmp_path_factory: pytest.TempPathFactory, fixture_root: Path
) -> holdout_data.HoldoutData:
    ledger = tmp_path_factory.mktemp("module-ledger")
    dataset = access.identify_dataset(fixture_root, {}).dataset_sha256
    # Module fixtures are built outside the per-test ledger isolation.
    with pytest.MonkeyPatch.context() as isolated:
        isolated.setattr(ledger_module, "ledger_root", lambda: ledger)
        grant = _grant(tmp_path_factory.mktemp("grant"), dataset)
        data = holdout_data.read_holdout_data(fixture_root, grant, SCHEDULE.evaluation_origins)
        grant.finish({"status": "COMPLETED"})
    return data


def test_a_grant_reads_only_the_benchmark_its_attempt_was_recorded_against(
    tmp_path: Path, fixture_root: Path
) -> None:
    grant = _grant(tmp_path, {"demand": "1" * 64})
    with pytest.raises(access.HoldoutAccessError, match="not issued for these dataset"):
        holdout_data.read_holdout_data(fixture_root, grant, SCHEDULE.evaluation_origins)


def test_development_access_still_refuses_the_reserved_year(
    fixture_root: Path, reserved: holdout_data.HoldoutData
) -> None:
    development = read_development_data(fixture_root)
    assert all(s.last_start < RESERVED_START for s in development.actuals.values())
    key = SeriesKey("demand", "FIX-A")
    origin = SCHEDULE.evaluation_origins[0]
    with pytest.raises(ReservedDataError):
        PointInTimeView(origin, development.actuals[key], development.weather["FIX-A"])
    with pytest.raises(ReservedDataError):
        training_label(
            reserved.actuals[key], origin, origin.target_start, origin.issued_at + timedelta(30)
        )


def test_holdout_containers_cannot_supply_fitting(
    reserved: holdout_data.HoldoutData,
) -> None:
    series = reserved.actuals[SeriesKey("demand", "FIX-A")]
    assert series.last_start >= RESERVED_START
    with pytest.raises(access.HoldoutAccessError, match="cannot supply fitting"):
        series.history_known_at(RESERVED_START)
    with pytest.raises(access.HoldoutAccessError, match="cannot supply fitting"):
        prepare.prepare_technology(reserved, "demand", [SCHEDULE.fit_fold])  # type: ignore[arg-type]


def test_holdout_readers_need_a_grant(fixture_root: Path) -> None:
    for build in (
        lambda: holdout_data.read_holdout_data(fixture_root, None, SCHEDULE.evaluation_origins),
        lambda: holdout_data.HoldoutActualSeries([], None),
        lambda: holdout_data.HoldoutWeatherForecasts([], None),
    ):
        with pytest.raises(access.HoldoutAccessError, match="active holdout grant"):
            build()


def test_a_holdout_view_accepts_only_registered_origins_and_holdout_containers(
    fixture_root: Path, reserved: holdout_data.HoldoutData
) -> None:
    series = reserved.actuals[SeriesKey("demand", "FIX-A")]
    weather = reserved.weather["FIX-A"]
    development = read_development_data(fixture_root)
    with pytest.raises(access.HoldoutAccessError, match="registered evaluation origin"):
        holdout_data.HoldoutView(SCHEDULE.training_origins[-1], series, weather)
    with pytest.raises(access.HoldoutAccessError, match="holdout containers only"):
        holdout_data.HoldoutView(
            SCHEDULE.evaluation_origins[0],
            development.actuals[SeriesKey("demand", "FIX-A")],
            weather,
        )


def test_inputs_carry_no_labels_or_outcomes(
    fitted_run: Path, reserved: holdout_data.HoldoutData
) -> None:
    statistics = _json(fitted_run / "frozen/statistics.json")["technologies"]["solar"]
    inputs = holdout_data.build_inputs(reserved, "solar", SCHEDULE.evaluation_origins, statistics)
    assert np.isnan(inputs.labels).all() and np.isnan(inputs.scoring).all()
    assert inputs.normalisers[0].tolist() == statistics["normalisers"]
    assert inputs.mase_scales[0].tolist() == statistics["mase_scales"]
    # Without labels there is nothing to fit on.
    assert len(training.training_rows(inputs, 0, (0,), Horizon.DAY_AHEAD).target) == 0
    changed = {**statistics, "capacity_mw": [1.0, 1.0, 1.0]}
    with pytest.raises(Exception, match="capacity differs"):
        holdout_data.build_inputs(reserved, "solar", SCHEDULE.evaluation_origins[:1], changed)


def test_both_loaders_agree_on_development_data(
    fixture_root: Path, reserved: holdout_data.HoldoutData
) -> None:
    development = read_development_data(fixture_root)
    assert set(development.actuals) == set(reserved.actuals)
    assert development.installed_capacity_mw == reserved.installed_capacity_mw
    assert development.region_coordinates == reserved.region_coordinates
    assert development.firm_capacity_mw == reserved.firm_capacity_mw
    for key, series in development.actuals.items():
        shared = [o for o in reserved.actuals[key].observations() if o.start < RESERVED_START]
        assert shared == series.observations()
    # Only the vintages the evaluation origins may use are loaded.
    issued = {r.issued_at for r in reserved.weather["FIX-A"].records()}
    assert issued == {o.vintage_issued_at for o in SCHEDULE.evaluation_origins}


def test_only_declared_datasets_and_no_random_splitting_reach_the_holdout_code() -> None:
    package = REPOSITORY_ROOT / "src/grid_reliability/energy/forecasting"
    for path in package.glob("holdout*.py"):
        text = path.read_text(encoding="utf-8")
        for name in ("weather_actuals", "scenario_calendar", "interruptions", "train_test_split"):
            assert name not in text, f"{path.name}: {name}"


def test_the_supervisor_script_accepts_only_holdout_stages(tmp_path: Path) -> None:
    import run_holdout_evaluation

    with pytest.raises(SystemExit):
        run_holdout_evaluation.main(["--run", str(tmp_path), "--", "search"])


def test_no_origin_before_the_registered_ones_is_evaluable() -> None:
    assert ForecastOrigin(RESERVED_START.date() - timedelta(days=2)) not in final_test_origins()
