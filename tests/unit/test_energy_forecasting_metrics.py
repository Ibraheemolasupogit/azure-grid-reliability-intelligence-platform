"""E03A metric definitions, including undefined values."""

from __future__ import annotations

import math

import pytest

from grid_reliability.energy.forecasting.metrics import (
    MASE_SEASON,
    Ratio,
    mean_of_defined,
    point_errors,
    ratio,
    seasonal_naive_scale,
)


def test_point_errors_match_hand_calculated_values_and_bias_sign() -> None:
    errors = point_errors([10.0, 10.0, 10.0, 10.0], [13.0, 9.0, 10.0, 14.0])
    assert (errors.count, errors.mae, errors.bias) == (4, 2.0, 1.5)
    assert errors.rmse == pytest.approx(math.sqrt(26 / 4))


@pytest.mark.parametrize(
    ("actual", "forecast"),
    [([], []), ([1.0], []), ([1.0], [math.nan]), ([math.inf], [1.0])],
)
def test_missing_or_non_finite_pairs_are_errors(actual: list[float], forecast: list[float]) -> None:
    with pytest.raises(ValueError):
        point_errors(actual, forecast)


def test_scale_is_the_mean_absolute_seasonal_difference() -> None:
    assert MASE_SEASON == 336
    assert seasonal_naive_scale([1, 5, 2, 9], season=2) == Ratio(2.5)


@pytest.mark.parametrize(
    ("training", "reason"),
    [([1.0] * 2, "TRAINING_SHORTER_THAN_SEASON"), ([0.0] * 10, "ZERO_SCALE")],
)
def test_an_unusable_scale_is_undefined_with_a_reason(training: list[float], reason: str) -> None:
    assert seasonal_naive_scale(training, season=2) == Ratio(None, reason)


def test_zero_denominators_are_undefined_even_for_a_perfect_forecast() -> None:
    assert ratio(0.0, 0.0) == Ratio(None, "ZERO_DENOMINATOR")
    assert ratio(1.0, 1e-12) == Ratio(None, "ZERO_DENOMINATOR")
    assert ratio(1.0, None) == Ratio(None, "UNDEFINED_DENOMINATOR")
    assert ratio(1.0, 4.0) == Ratio(0.25)
    with pytest.raises(ValueError):
        ratio(1.0, -1.0)


def test_a_summary_never_silently_drops_an_undefined_series() -> None:
    assert mean_of_defined([Ratio(1.0), Ratio(3.0)]) == Ratio(2.0)
    assert mean_of_defined([Ratio(1.0), Ratio(None, "ZERO_SCALE")]) == Ratio(
        None, "UNDEFINED_MEMBERS:1"
    )
    assert mean_of_defined([]) == Ratio(None, "NO_VALUES")
