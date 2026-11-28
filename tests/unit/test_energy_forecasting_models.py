"""E03B features, fold-fitted preprocessing, leakage, determinism and artefacts."""
# ruff: noqa: E402  (imports must follow the optional-dependency check)

from __future__ import annotations

import ast
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from forecasting_support import (
    REGIONS,
    require_forecasting_libraries,
    tiny_data,
    tiny_folds,
)
from support import REPOSITORY_ROOT

require_forecasting_libraries()

import numpy as np

from grid_reliability.energy.forecasting import experiment, features, models, prepare, training
from grid_reliability.energy.forecasting.benchmark import DevelopmentData, SeriesKey
from grid_reliability.energy.forecasting.features import INDEX
from grid_reliability.energy.forecasting.models import ModelConfig, configurations
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    PointInTimeView,
    WeatherForecasts,
)
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    RESERVED_START,
    ForecastOrigin,
    Horizon,
    ReservedDataError,
    final_test_origins,
)
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL

RIDGE = ModelConfig("ridge", penalty=1.0, temperature_window_hours=24)
BOOSTING = ModelConfig("boosting", learning_rate=0.1, max_leaf_nodes=15, min_samples_leaf=100)
PACKAGE = REPOSITORY_ROOT / "src/grid_reliability/energy/forecasting"
FOLDS = tiny_folds(count=2, origins=3)


@pytest.fixture(scope="module")
def data() -> DevelopmentData:
    return tiny_data()


@pytest.fixture(scope="module")
def demand(data: DevelopmentData) -> prepare.TechnologyData:
    return prepare.prepare_technology(data, "demand", FOLDS)


def _utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=DEVELOPMENT_START.tzinfo)  # type: ignore[arg-type]


# Features --------------------------------------------------------------------


def test_feature_row_matches_hand_calculation(
    data: DevelopmentData, demand: prepare.TechnologyData
) -> None:
    origin = ForecastOrigin(date(2023, 3, 1))
    series = data.actuals[SeriesKey("demand", "R1")]
    values = {item.start: item.value_mw for item in series.observations()}
    row = demand.features[0, demand.origin_position(origin), 0]
    # First target 2 March 00:00; 28 Feb 00:00 is the newest published midnight.
    daily = _utc(2023, 2, 28, 0, 0)
    assert row[INDEX["lead_days"]] == pytest.approx(0.75)
    assert row[INDEX["local_slot"]] == 0
    assert row[INDEX["lag_daily"]] == values[daily]
    assert row[INDEX["lag_daily_age_days"]] == 2
    assert row[INDEX["lag_weekly"]] == values[_utc(2023, 2, 23, 0, 0)]
    assert row[INDEX["latest"]] == values[_utc(2023, 2, 28, 5, 30)]
    assert row[INDEX["same_slot_mean_7"]] == pytest.approx(
        sum(values[daily - timedelta(days=k)] for k in range(7)) / 7
    )
    newest = _utc(2023, 2, 28, 5, 30)
    assert row[INDEX["mean_last_24h"]] == pytest.approx(
        sum(values[newest - i * INTERVAL] for i in range(48)) / 48
    )
    forecast = data.weather["R1"]
    issued = origin.vintage_issued_at
    target = origin.target_start

    def vintage_mean(count: int) -> float:
        starts = [target - i * INTERVAL for i in range(count)]
        found = [forecast.get(issued, s) for s in starts if s >= issued]
        return sum(r.temperature_c for r in found if r) / len(found)

    assert row[INDEX["temperature_mean_24h"]] == pytest.approx(vintage_mean(48))
    # The 48 hour window would start before the vintage, so it is truncated, not spliced.
    assert row[INDEX["temperature_mean_48h"]] == pytest.approx(vintage_mean(96))


def test_calendar_uses_uk_local_time_and_flags_clock_changes() -> None:
    summer = features.calendar_features(_utc(2024, 6, 1, 23, 0), _utc(2024, 5, 31, 6, 0))
    assert summer[1] == 0  # 00:00 BST on 2 June.
    assert summer[2] == 6
    changed = features.calendar_features(_utc(2024, 4, 3, 12, 0), _utc(2024, 4, 2, 6, 0))
    assert changed[4] == 1


def test_day_ahead_is_the_first_48_rows(demand: prepare.TechnologyData) -> None:
    fold = FOLDS[0]
    positions = [demand.origin_position(o) for o in fold.validation]
    short = training.prediction_rows(demand, 0, [0], positions, Horizon.DAY_AHEAD)
    long = training.prediction_rows(demand, 0, [0], positions, Horizon.WEEK_AHEAD)
    assert short.raw.shape[0] == 3 * 48
    assert long.raw.shape[0] == 3 * 336
    np.testing.assert_array_equal(short.raw[:48], long.raw[:48])


def test_lineage_is_recorded_and_never_uses_unpublished_values(
    demand: prepare.TechnologyData,
) -> None:
    assert demand.lineage.actual_reads > 0
    assert demand.lineage.weather_reads > 0
    assert demand.lineage.minimum_actual_slack_seconds >= 0
    assert demand.lineage.minimum_weather_slack_seconds >= 0


def test_the_audit_catches_a_view_that_leaks(
    data: DevelopmentData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def leaking(self: PointInTimeView, start: datetime) -> Observation | None:
        return self._actuals.known_at(start, self.origin.issued_at + timedelta(days=30))

    monkeypatch.setattr(PointInTimeView, "actual", leaking)
    with pytest.raises(TemporalIntegrityError, match="after the origin"):
        prepare.prepare_technology(data, "demand", FOLDS[:1])


# Leakage through the real feature path and fitted preprocessing ---------------


@pytest.mark.parametrize("technology", ["demand", "solar", "wind"])
def test_poisoning_the_unknown_changes_no_feature_preprocessing_fit_or_prediction(
    data: DevelopmentData, technology: str
) -> None:
    prepared = prepare.prepare_technology(data, technology, FOLDS)
    result = experiment.leakage_gate(data, prepared, 1, FOLDS)
    assert result["passed"], result
    assert result["poisoning_changed_unknown_values"]
    assert len(result["model_checks"]) == 8  # two families; 3 regional fits and 1 pooled.


def test_the_gate_fails_when_preprocessing_sees_the_future(
    data: DevelopmentData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def whole_series(self: ActualSeries, cutoff: datetime) -> list[float]:
        # The first version of every interval, including intervals not yet published.
        first: dict[datetime, float] = {}
        for item in self.observations():
            first.setdefault(item.start, item.value_mw)
        return list(first.values())

    monkeypatch.setattr(ActualSeries, "history_known_at", whole_series)
    prepared = prepare.prepare_technology(data, "demand", FOLDS)
    result = experiment.leakage_gate(data, prepared, 1, FOLDS)
    assert not result["passed"]
    assert not result["identical_arrays"]["normalisers"]


@pytest.mark.parametrize("config", [RIDGE, BOOSTING], ids=lambda c: c.family)
@pytest.mark.parametrize("arm", models.ARMS)
def test_future_perturbations_cannot_change_earlier_predictions(
    data: DevelopmentData, config: ModelConfig, arm: str
) -> None:
    """Perturb everything unknown at the second validation origin and rerun both folds."""

    boundary = FOLDS[0].validation[1]

    def run(source: DevelopmentData) -> np.ndarray:
        prepared = prepare.prepare_technology(source, "demand", FOLDS)
        outputs, _ = training.run_folds(prepared, [config], arm, FOLDS, Horizon.WEEK_AHEAD)
        return outputs[0]

    actuals = {
        key: ActualSeries(
            item if item.available_at <= boundary.issued_at else replace(item, value_mw=500.0)
            for item in series.observations()
        )
        for key, series in data.actuals.items()
    }
    weather = {
        region: WeatherForecasts(
            r
            if r.issued_at <= boundary.vintage_issued_at
            else replace(r, temperature_c=90.0, wind_speed_mps=90.0, solar_irradiance_wm2=0.0)
            for r in forecasts.records()
        )
        for region, forecasts in data.weather.items()
    }
    before = run(data)
    after = run(replace(data, actuals=actuals, weather=weather))
    np.testing.assert_array_equal(before[:, :2], after[:, :2])
    assert not np.array_equal(before[:, 2:], after[:, 2:])


def test_training_rows_are_published_by_the_cutoff_and_expand(
    demand: prepare.TechnologyData,
) -> None:
    previous = 0
    for index, fold in enumerate(FOLDS):
        rows = training.training_rows(demand, index, [0], Horizon.WEEK_AHEAD)
        last_published = fold.fit_cutoff - timedelta(hours=24) - INTERVAL
        expected = sum(
            sum(target <= last_published for target in o.targets(Horizon.WEEK_AHEAD))
            for o in fold.training
        )
        assert len(rows.target) == expected > previous
        previous = expected


def test_normalisers_and_scales_use_only_history_published_by_the_cutoff(
    data: DevelopmentData, demand: prepare.TechnologyData
) -> None:
    series = data.actuals[SeriesKey("demand", "R1")]
    for index, fold in enumerate(FOLDS):
        history = series.history_known_at(fold.fit_cutoff)
        assert demand.normalisers[index, 0] == pytest.approx(sum(history) / len(history))
        differences = [abs(b - a) for a, b in zip(history, history[336:], strict=False)]
        assert demand.mase_scales[index, 0] == pytest.approx(sum(differences) / len(differences))


def test_standardisation_is_fitted_on_training_rows_and_neutralises_constants() -> None:
    matrix = np.array([[1.0, 5.0], [3.0, 5.0]])
    fitted = models.Standardiser.fit(matrix)
    np.testing.assert_array_equal(fitted.mean, [2.0, 5.0])
    np.testing.assert_array_equal(fitted.scale, [1.0, 1.0])
    unseen = np.array([[5.0, 5.0]])
    fitted.apply_in_place(unseen)
    np.testing.assert_array_equal(unseen, [[3.0, 0.0]])


# No random splitting ---------------------------------------------------------


def test_boosting_runs_every_iteration_without_a_validation_split(
    demand: prepare.TechnologyData,
) -> None:
    # Above 10,000 rows, scikit-learn's default would hold out a random validation set.
    fitted = training.fit(demand, [BOOSTING], 1, (0, 1, 2), Horizon.WEEK_AHEAD)[0]
    assert fitted.training_rows > 10_000
    model = fitted.model
    assert model.early_stopping is False
    assert model.do_early_stopping_ is False
    assert model.n_iter_ == models.BOOSTING_ITERATIONS == 300
    assert len(model.validation_score_) == 0


def test_no_random_splitting_utility_is_imported_or_named() -> None:
    forbidden = {
        "train_test_split", "KFold", "StratifiedKFold", "ShuffleSplit", "GroupKFold",
        "cross_val_score", "cross_validate", "GridSearchCV", "RandomizedSearchCV",
        "RidgeCV", "model_selection",
    }  # fmt: skip
    for path in PACKAGE.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                used |= set((node.module or "").split("."))
                used |= {a.name for a in node.names}
        assert not used & forbidden, path.name


# 2025 ------------------------------------------------------------------------


def test_the_reserved_year_cannot_be_prepared_trained_or_evaluated(
    data: DevelopmentData,
) -> None:
    assert all(
        o.target_end(Horizon.WEEK_AHEAD) <= RESERVED_START
        for fold in experiment.ALL_FOLDS
        for o in (*fold.training, *fold.validation)
    )
    final = final_test_origins()[0]
    with pytest.raises(ReservedDataError):
        prepare.prepare_technology(data, "demand", FOLDS[:1], [final])
    # E03C: only these may name the reserved origins, and development code may not reach
    # any holdout module.
    named_in = {"splits.py", "holdout_access.py", "holdout_data.py"}
    for path in PACKAGE.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        if path.name not in named_in:
            assert "final_test_origins" not in source, path.name
        if not path.name.startswith("holdout"):
            imported = set()
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.ImportFrom):
                    imported |= {node.module or "", *(alias.name for alias in node.names)}
                elif isinstance(node, ast.Import):
                    imported |= {alias.name for alias in node.names}
            assert not any("holdout" in name for name in imported), path.name


# Search space, design matrices and artefacts ---------------------------------


def test_the_search_space_is_the_registered_one() -> None:
    for technology, count in (("demand", 12), ("solar", 6), ("wind", 6)):
        assert len(configurations("ridge", technology)) == count
        assert len(configurations("boosting", technology)) == 12
    assert {c.penalty for c in configurations("ridge", "wind")} == set(models.RIDGE_PENALTIES)
    assert models.TEMPERATURE_HINGES == (3, 6, 9, 12, 15, 18, 21, 24)
    assert models.WIND_KNOTS == (2, 4, 6, 8, 10, 12, 14, 16)


@pytest.mark.parametrize("family", models.FAMILIES)
@pytest.mark.parametrize("technology", ["demand", "solar", "wind"])
def test_arms_differ_only_by_region_and_ablation_removes_only_weather(
    demand: prepare.TechnologyData, family: str, technology: str
) -> None:
    rows = training.training_rows(demand, 0, [0], Horizon.DAY_AHEAD)
    config = RIDGE if family == "ridge" else BOOSTING

    def names(pooled: bool, weather: bool) -> set[str]:
        return set(
            models.design_matrix(
                config, rows.raw, rows.norm, rows.region,
                technology=technology, pooled=pooled, weather=weather,
            )[1]
        )  # fmt: skip

    added = names(True, True) - names(False, True)
    assert added and all(name.startswith("region") for name in added)
    removed = names(False, True) - names(False, False)
    weather = ("temperature", "irradiance", "wind")
    assert removed and all(any(word in name for word in weather) for name in removed)
    assert not any(any(word in name for word in weather) for name in names(False, False))


@pytest.mark.parametrize("config", [RIDGE, BOOSTING], ids=lambda c: c.family)
def test_artefacts_reload_bit_for_bit_and_refuse_tampering(
    demand: prepare.TechnologyData, config: ModelConfig, tmp_path_factory: pytest.TempPathFactory
) -> None:
    directory = tmp_path_factory.mktemp("artefacts")
    positions = [demand.origin_position(o) for o in FOLDS[0].validation]
    fitted = training.fit(demand, [config], 0, (0,), Horizon.DAY_AHEAD)[0]
    expected = training.predict(demand, config, fitted.model, 0, (0,), positions, Horizon.DAY_AHEAD)
    record = models.save_model(directory, REGIONS[0], fitted.model, {"note": "test"})
    reloaded = models.load_model(directory, record)
    np.testing.assert_array_equal(
        training.predict(demand, config, reloaded, 0, (0,), positions, Horizon.DAY_AHEAD),
        expected,
    )
    again = training.fit(demand, [config], 0, (0,), Horizon.DAY_AHEAD)[0]
    np.testing.assert_array_equal(
        training.predict(demand, config, again.model, 0, (0,), positions, Horizon.DAY_AHEAD),
        expected,
    )
    with (directory / record["file"]).open("ab") as handle:
        handle.write(b" ")
    with pytest.raises(ValueError, match="checksum"):
        models.load_model(directory, record)


def test_shared_ridge_path_matches_single_fits(demand: prepare.TechnologyData) -> None:
    configs = [replace(RIDGE, penalty=p) for p in (0.01, 100.0)]
    together = training.fit(demand, configs, 0, (0,), Horizon.DAY_AHEAD)
    for config, item in zip(configs, together, strict=True):
        alone = training.fit(demand, [config], 0, (0,), Horizon.DAY_AHEAD)[0]
        np.testing.assert_array_equal(alone.model.coefficients, item.model.coefficients)
    with pytest.raises(ValueError, match="share a design"):
        training.fit(
            demand, [RIDGE, replace(RIDGE, temperature_window_hours=48)], 0, (0,),
            Horizon.DAY_AHEAD,
        )  # fmt: skip
