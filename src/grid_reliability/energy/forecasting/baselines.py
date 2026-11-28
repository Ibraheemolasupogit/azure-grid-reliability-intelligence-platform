"""The three unfitted baselines, computed only through the point-in-time view."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from grid_reliability.energy.forecasting.pointintime import PointInTimeView

# Order matters: it breaks an exact tie when the best baseline is chosen.
BASELINES = ("persistence", "daily_seasonal_naive", "weekly_seasonal_naive")


def baseline_forecast(name: str, view: PointInTimeView, targets: Sequence[datetime]) -> list[float]:
    """Forecast ``targets`` (all in the origin's window) in MW."""

    if name == "persistence":
        for target in targets:
            view.origin.lead_step(target)
        return [view.latest_actual().value_mw] * len(targets)
    if name == "daily_seasonal_naive":
        return [view.seasonal_actual(target, 1).value_mw for target in targets]
    if name == "weekly_seasonal_naive":
        return [view.seasonal_actual(target, 7).value_mw for target in targets]
    raise ValueError(f"Unknown baseline: {name}.")
