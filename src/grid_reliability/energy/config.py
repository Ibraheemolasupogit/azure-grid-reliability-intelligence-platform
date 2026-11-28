"""Configuration for synthetic energy datasets."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from grid_reliability.common.config_checks import reject_unknown_keys
from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.energy.provenance import PURPOSES
from grid_reliability.energy.timebase import parse_utc

REGION_IDS = ("GRID-NORTH", "GRID-SOUTH", "GRID-EAST", "GRID-WEST", "GRID-CENTRAL")
BENCHMARK_MINIMUM_DAYS = 730
# A forecast issued on day D must cover the whole of D+7.
BENCHMARK_MINIMUM_FORECAST_DAYS = 8
OUTPUT_PARENT = Path("data/processed/energy")
BENCHMARK_ROOT = OUTPUT_PARENT / "benchmark"


@dataclass(frozen=True)
class EnergyDataConfig:
    purpose: str
    random_seed: int
    start_utc: datetime
    end_utc: datetime
    number_of_regions: int
    substations_per_region: int
    feeders_per_substation: int
    forecast_horizon_days: int
    forecast_availability_delay_minutes: int
    actual_publication_delay_minutes: int
    interruptions_per_feeder_year: float
    output_root: Path


def load_energy_config(
    config_path: Path | str,
    *,
    project_root: Path,
    seed: int | None = None,
    output_root: str | None = None,
) -> EnergyDataConfig:
    path = Path(config_path)
    path = path if path.is_absolute() else project_root / path
    if not path.is_file():
        raise ConfigurationError(f"Energy data config not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    names = [item.name for item in fields(EnergyDataConfig)]
    reject_unknown_keys(raw, names, "energy data")
    if output_root is not None:
        raw["output_root"] = output_root
    missing = [name for name in names if name not in raw]
    if missing:
        raise ConfigurationError(f"Missing energy data setting(s): {', '.join(missing)}.")
    try:
        start, end = parse_utc(str(raw["start_utc"])), parse_utc(str(raw["end_utc"]))
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from exc
    config = EnergyDataConfig(
        purpose=str(raw["purpose"]),
        random_seed=_integer(raw, "random_seed", 0),
        start_utc=start,
        end_utc=end,
        number_of_regions=_integer(raw, "number_of_regions", 1, len(REGION_IDS)),
        substations_per_region=_integer(raw, "substations_per_region", 1, 20),
        feeders_per_substation=_integer(raw, "feeders_per_substation", 1, 20),
        forecast_horizon_days=_integer(raw, "forecast_horizon_days", 1, 14),
        forecast_availability_delay_minutes=_integer(raw, "forecast_availability_delay_minutes", 0),
        actual_publication_delay_minutes=_integer(raw, "actual_publication_delay_minutes", 0),
        interruptions_per_feeder_year=float(raw["interruptions_per_feeder_year"]),
        output_root=Path(str(raw["output_root"])),
    )
    if seed is not None:
        config = replace(config, random_seed=seed)
    _validate(config)
    return config


def _integer(raw: dict[str, Any], key: str, minimum: int, maximum: int | None = None) -> int:
    value = raw[key]
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        raise ConfigurationError(f"{key} is outside its supported integer range.")
    return value


def _validate(config: EnergyDataConfig) -> None:
    if config.purpose not in PURPOSES:
        raise ConfigurationError(f"purpose must be one of: {', '.join(sorted(PURPOSES))}.")
    midnight = (0, 0, 0, 0)
    for value in (config.start_utc, config.end_utc):
        if (value.hour, value.minute, value.second, value.microsecond) != midnight:
            raise ConfigurationError("start_utc and end_utc must be UTC midnight.")
    if config.end_utc <= config.start_utc:
        raise ConfigurationError("start_utc must be before end_utc.")
    if config.interruptions_per_feeder_year < 0:
        raise ConfigurationError("interruptions_per_feeder_year cannot be negative.")
    if config.output_root.is_absolute() or ".." in config.output_root.parts:
        raise ConfigurationError("output_root must be a safe relative path.")
    if not config.output_root.is_relative_to(OUTPUT_PARENT) or config.output_root == OUTPUT_PARENT:
        raise ConfigurationError(
            f"output_root must be a directory under {OUTPUT_PARENT}, which Git ignores."
        )
    is_benchmark_root = config.output_root.is_relative_to(BENCHMARK_ROOT)
    if is_benchmark_root != (config.purpose == "analytical_benchmark"):
        raise ConfigurationError(
            f"Only analytical benchmark data may be written under {BENCHMARK_ROOT}."
        )
    if config.purpose == "analytical_benchmark":
        if config.end_utc - config.start_utc < timedelta(days=BENCHMARK_MINIMUM_DAYS):
            raise ConfigurationError(f"A benchmark needs at least {BENCHMARK_MINIMUM_DAYS} days.")
        if config.forecast_horizon_days < BENCHMARK_MINIMUM_FORECAST_DAYS:
            raise ConfigurationError(
                f"A benchmark needs forecasts of at least {BENCHMARK_MINIMUM_FORECAST_DAYS} days."
            )
