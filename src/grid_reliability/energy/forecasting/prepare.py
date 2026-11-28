"""Arrays for one technology: features, labels, baselines and fold-fitted statistics.

Every feature and baseline value passes through an :class:`AuditingView`, which records how
close the values used came to the origin's information cutoff. Scoring actuals are kept in
a separate array that no model-fitting code reads.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.baselines import BASELINES, baseline_forecast
from grid_reliability.energy.forecasting.benchmark import DevelopmentData, SeriesKey
from grid_reliability.energy.forecasting.features import COLUMNS, FloatArray, origin_features
from grid_reliability.energy.forecasting.metrics import seasonal_naive_scale
from grid_reliability.energy.forecasting.pointintime import (
    ActualSeries,
    Observation,
    PointInTimeView,
    WeatherForecast,
    training_label,
)
from grid_reliability.energy.forecasting.splits import Fold, ForecastOrigin, Horizon
from grid_reliability.energy.temporal import TemporalIntegrityError

PEAK_QUANTILE = 0.9
STEPS = Horizon.WEEK_AHEAD.value


@dataclass
class Lineage:
    """Evidence gathered from the feature-generation run itself."""

    actual_reads: int = 0
    weather_reads: int = 0
    # Seconds between the newest availability used and the origin; never negative.
    minimum_actual_slack_seconds: float = math.inf
    minimum_weather_slack_seconds: float = math.inf


class AuditingView(PointInTimeView):
    """Re-checks, independently, everything the view hands out."""

    def __init__(self, *args: object, lineage: Lineage) -> None:
        super().__init__(*args)  # type: ignore[arg-type]
        self.lineage = lineage

    def _record_actual(self, item: Observation) -> None:
        slack = (self.origin.issued_at - item.available_at).total_seconds()
        if slack < 0:
            raise TemporalIntegrityError("A value published after the origin was returned.")
        self.lineage.actual_reads += 1
        self.lineage.minimum_actual_slack_seconds = min(
            self.lineage.minimum_actual_slack_seconds, slack
        )

    def actual(self, start: datetime) -> Observation | None:
        found = super().actual(start)
        if found is not None:
            self._record_actual(found)
        return found

    def latest_actual(self) -> Observation:
        found = super().latest_actual()
        self._record_actual(found)
        return found

    def weather(self, valid_starts: Sequence[datetime]) -> list[WeatherForecast]:
        records = super().weather(valid_starts)
        for record in records:
            if record.issued_at != self.origin.vintage_issued_at:
                raise TemporalIntegrityError("A forecast from another vintage was returned.")
            slack = (self.origin.issued_at - record.available_at).total_seconds()
            if slack < 0:
                raise TemporalIntegrityError("A forecast published after the origin was returned.")
            self.lineage.minimum_weather_slack_seconds = min(
                self.lineage.minimum_weather_slack_seconds, slack
            )
        self.lineage.weather_reads += len(records)
        return records


@dataclass
class TechnologyData:
    """Axes: R regions, O origins, S = 336 steps, C columns, F folds, B baselines."""

    technology: str
    regions: tuple[str, ...]
    fold_names: tuple[str, ...]
    origin_days: NDArray[np.int64]
    features: FloatArray  # R, O, S, C
    labels: FloatArray  # F, R, O, S; NaN unless a usable training label for that fold
    baselines: FloatArray  # B, R, O, S
    scoring: FloatArray  # R, O, S; for scoring only
    normalisers: FloatArray  # F, R
    mase_scales: FloatArray  # F, R; NaN when undefined
    peak_thresholds: FloatArray  # F, R
    capacity_mw: FloatArray  # R; NaN for demand
    firm_capacity_mw: FloatArray  # R
    coordinates: FloatArray  # R, 2
    lineage: Lineage = field(default_factory=Lineage)

    def origin_position(self, origin: ForecastOrigin) -> int:
        position = int(np.searchsorted(self.origin_days, origin.day.toordinal()))
        if self.origin_days[position] != origin.day.toordinal():
            raise KeyError(f"Origin {origin.day} was not prepared.")
        return position

    def origins(self) -> list[ForecastOrigin]:
        return [ForecastOrigin(date.fromordinal(int(value))) for value in self.origin_days]


def origins_for(folds: Sequence[Fold]) -> list[ForecastOrigin]:
    return sorted({o for fold in folds for o in (*fold.training, *fold.validation)})


def prepare_technology(
    data: DevelopmentData,
    technology: str,
    folds: Sequence[Fold],
    origins: Sequence[ForecastOrigin] | None = None,
) -> TechnologyData:
    regions = tuple(sorted(k.region_id for k in data.actuals if k.target == technology))
    chosen = list(origins) if origins is not None else origins_for(folds)
    shape = (len(regions), len(chosen), STEPS)
    features = np.empty((*shape, len(COLUMNS)))
    scoring = np.full(shape, np.nan)
    baselines = np.empty((len(BASELINES), *shape))
    labels = np.full((len(folds), *shape), np.nan)
    normalisers = np.empty((len(folds), len(regions)))
    scales = np.full((len(folds), len(regions)), np.nan)
    peaks = np.empty((len(folds), len(regions)))
    capacity = np.full(len(regions), np.nan)
    lineage = Lineage()
    for r, region in enumerate(regions):
        key = SeriesKey(technology, region)
        series: ActualSeries = data.actuals[key]
        if technology != "demand":
            capacity[r] = data.installed_capacity_mw[key]
        for f, fold in enumerate(folds):
            history = series.history_known_at(fold.fit_cutoff)
            norm = (
                math.fsum(history) / len(history) if technology == "demand" else float(capacity[r])
            )
            if not norm > 0:
                raise ValueError(f"Normaliser for {key} in {fold.name} is not positive.")
            normalisers[f, r] = norm
            scale = seasonal_naive_scale(history)
            if scale.value is not None:
                scales[f, r] = scale.value
            peaks[f, r] = float(np.quantile(history, PEAK_QUANTILE))
        training = [frozenset(fold.training) for fold in folds]
        for o, origin in enumerate(chosen):
            view = AuditingView(origin, series, data.weather[region], lineage=lineage)
            targets = origin.targets(Horizon.WEEK_AHEAD)
            features[r, o] = origin_features(
                view, data.region_coordinates[region], Horizon.WEEK_AHEAD
            )
            for b, name in enumerate(BASELINES):
                baselines[b, r, o] = baseline_forecast(name, view, targets)
            for s, target in enumerate(targets):
                if target <= series.last_start:
                    scoring[r, o, s] = series.scoring_actual(target)
            for f, fold in enumerate(folds):
                if origin not in training[f]:
                    continue
                for s, target in enumerate(targets):
                    # Targets in the reserved year cannot occur for a development origin.
                    if target > series.last_start:
                        continue
                    value = training_label(series, origin, target, fold.fit_cutoff)
                    if value is not None:
                        labels[f, r, o, s] = value
    return TechnologyData(
        technology=technology,
        regions=regions,
        fold_names=tuple(fold.name for fold in folds),
        origin_days=np.array([o.day.toordinal() for o in chosen], dtype=np.int64),
        features=features,
        labels=labels,
        baselines=baselines,
        scoring=scoring,
        normalisers=normalisers,
        mase_scales=scales,
        peak_thresholds=peaks,
        capacity_mw=capacity,
        firm_capacity_mw=np.array([data.firm_capacity_mw.get(r, np.nan) for r in regions]),
        coordinates=np.array([data.region_coordinates[r] for r in regions]),
        lineage=lineage,
    )


def net_demand_scales(data: DevelopmentData, folds: Sequence[Fold]) -> FloatArray:
    """MASE scales (F, R) for demand minus solar minus wind, from published history."""

    regions = sorted({k.region_id for k in data.actuals})
    result = np.full((len(folds), len(regions)), np.nan)
    for f, fold in enumerate(folds):
        for r, region in enumerate(regions):
            histories = [
                np.array(data.actuals[SeriesKey(target, region)].history_known_at(fold.fit_cutoff))
                for target in ("demand", "solar", "wind")
            ]
            length = min(len(h) for h in histories)
            net = histories[0][:length] - histories[1][:length] - histories[2][:length]
            scale = seasonal_naive_scale(net.tolist())
            if scale.value is not None:
                result[f, r] = scale.value
    return result


_ARRAYS = (
    "origin_days",
    "features",
    "labels",
    "baselines",
    "scoring",
    "normalisers",
    "mase_scales",
    "peak_thresholds",
    "capacity_mw",
    "firm_capacity_mw",
    "coordinates",
)


def arrays_of(data: TechnologyData) -> dict[str, np.ndarray]:
    return {name: getattr(data, name) for name in _ARRAYS}


def from_arrays(
    technology: str,
    regions: Sequence[str],
    fold_names: Sequence[str],
    arrays: dict[str, np.ndarray],
) -> TechnologyData:
    stored: dict[str, Any] = {name: arrays[name] for name in _ARRAYS}
    return TechnologyData(technology, tuple(regions), tuple(fold_names), **stored)
