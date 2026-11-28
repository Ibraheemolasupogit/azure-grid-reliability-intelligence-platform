"""E03B baselines and the pre-registered selection rule (standard library only)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from forecasting_support import tiny_data

from grid_reliability.energy.forecasting.baselines import BASELINES, baseline_forecast
from grid_reliability.energy.forecasting.benchmark import SeriesKey
from grid_reliability.energy.forecasting.pointintime import PointInTimeView
from grid_reliability.energy.forecasting.selection import (
    LADDER,
    Scores,
    best_of,
    compare,
    needs_investigation,
    select,
)
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    ForecastOrigin,
    Horizon,
)
from grid_reliability.energy.temporal import TemporalIntegrityError
from grid_reliability.energy.timebase import INTERVAL

ORIGIN = ForecastOrigin(date(2023, 3, 1))


@pytest.fixture(scope="module")
def view_and_values() -> tuple[PointInTimeView, dict[datetime, float]]:
    data = tiny_data()
    series = data.actuals[SeriesKey("demand", "R1")]
    values = {item.start: item.value_mw for item in series.observations()}
    return PointInTimeView(ORIGIN, series, data.weather["R1"]), values


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2023, 2 if day > 1 else 3, day, hour, minute, tzinfo=DEVELOPMENT_START.tzinfo)


@pytest.mark.parametrize("horizon", list(Horizon))
def test_persistence_holds_the_latest_published_value(
    view_and_values: tuple[PointInTimeView, dict[datetime, float]], horizon: Horizon
) -> None:
    view, values = view_and_values
    forecast = baseline_forecast("persistence", view, ORIGIN.targets(horizon))
    # Origin 1 March 06:00 with a 24 hour delay: the newest interval starts 28 Feb 05:30.
    assert forecast == [values[_at(28, 5, 30)]] * horizon.value


@pytest.mark.parametrize("horizon", list(Horizon))
@pytest.mark.parametrize(
    ("name", "days"), [("daily_seasonal_naive", 1), ("weekly_seasonal_naive", 7)]
)
def test_seasonal_naive_copies_the_nearest_published_whole_period(
    view_and_values: tuple[PointInTimeView, dict[datetime, float]],
    name: str,
    days: int,
    horizon: Horizon,
) -> None:
    view, values = view_and_values
    targets = ORIGIN.targets(horizon)
    forecast = baseline_forecast(name, view, targets)
    assert len(forecast) == horizon.value
    newest = ORIGIN.issued_at - timedelta(hours=24) - INTERVAL
    for target, value in zip(targets, forecast, strict=True):
        source = target
        while source > newest:
            source -= timedelta(days=days)
        assert value == values[source]


@pytest.mark.parametrize("name", BASELINES)
def test_baselines_refuse_targets_outside_the_window(
    view_and_values: tuple[PointInTimeView, dict[datetime, float]], name: str
) -> None:
    with pytest.raises(TemporalIntegrityError):
        baseline_forecast(name, view_and_values[0], [ORIGIN.issued_at])


# Selection -------------------------------------------------------------------


def _scores(name: str, value: float, **regions: float) -> Scores:
    fold = {"a": value, "b": value, "c": value} | regions
    return Scores(name, tuple(dict(fold) for _ in range(12)))


def _per_fold(name: str, values: list[float]) -> Scores:
    return Scores(name, tuple({"a": v, "b": v, "c": v} for v in values))


def test_improvement_must_reach_two_percent() -> None:
    incumbent = _scores("base", 1.0)
    assert compare(_scores("m", 0.98), incumbent, None).adopted
    step = compare(_scores("m", 0.981), incumbent, None)
    assert step.reasons == ("IMPROVEMENT_BELOW_2_PERCENT",)


def test_eight_strict_fold_wins_are_required() -> None:
    incumbent = _scores("base", 1.0)
    assert compare(_per_fold("m", [0.9] * 8 + [1.0] * 4), incumbent, None).adopted
    step = compare(_per_fold("m", [0.5] * 7 + [1.0] * 5), incumbent, None)
    assert step.fold_wins == 7
    assert step.reasons == ("FEWER_THAN_8_FOLD_WINS",)


@pytest.mark.parametrize(
    ("worst", "incumbent_region", "regional_region", "reasons"),
    [
        (1.04, 1.0, 1.0, ()),
        (1.06, 1.0, 1.1, ("REGION_DEGRADED_OVER_5_PERCENT_VS_INCUMBENT",)),
        (1.06, 1.1, 1.0, ("REGION_DEGRADED_OVER_5_PERCENT_VS_REGIONAL",)),
    ],
)
def test_a_global_model_may_not_degrade_any_region_by_over_five_percent(
    worst: float, incumbent_region: float, regional_region: float, reasons: tuple[str, ...]
) -> None:
    step = compare(
        _scores("global", 0.5, c=worst),
        _scores("incumbent", 1.0, c=incumbent_region),
        _scores("regional", 1.0, c=regional_region),
    )
    assert step.reasons == reasons


def _ladder(**values: float) -> dict[tuple[str, str], Scores]:
    return {
        (family, arm): _scores(f"{family}/{arm}", values[f"{family}_{arm}"])
        for family, arm in LADDER
    }


def test_beating_persistence_alone_promotes_nothing() -> None:
    baselines = [_scores("persistence", 2.0), _scores("weekly", 1.0), _scores("daily", 1.2)]
    selected, reference, steps = select(
        baselines,
        _ladder(ridge_regional=1.5, ridge_global=1.1, boosting_regional=1.0, boosting_global=0.99),
    )
    assert (selected, reference) == ("weekly", "weekly")
    assert not any(step.adopted for step in steps)


def test_the_ladder_compares_with_the_current_choice() -> None:
    selected, _, steps = select(
        [_scores("weekly", 1.0)],
        _ladder(ridge_regional=0.8, ridge_global=0.79, boosting_regional=0.7,
                boosting_global=0.695),
    )  # fmt: skip
    assert selected == "boosting/regional"
    assert [step.incumbent for step in steps] == [
        "weekly",
        "ridge/regional",
        "ridge/regional",
        "boosting/regional",
    ]


def test_selection_needs_every_candidate_and_twelve_defined_folds() -> None:
    with pytest.raises(ValueError, match="12 folds"):
        _per_fold("m", [1.0] * 11)
    with pytest.raises(ValueError, match="defined score"):
        _per_fold("m", [1.0] * 11 + [float("nan")])
    with pytest.raises(ValueError, match="Missing candidate"):
        select([_scores("weekly", 1.0)], {})


def test_an_exact_tie_keeps_the_earlier_entry() -> None:
    assert best_of([_scores("first", 1.0), _scores("second", 1.0)]).name == "first"


def test_investigation_triggers_strictly_below_half() -> None:
    assert needs_investigation(0.49, 1.0)
    assert not needs_investigation(0.5, 1.0)
