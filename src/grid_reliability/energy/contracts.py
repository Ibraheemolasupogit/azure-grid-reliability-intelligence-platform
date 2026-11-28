"""Versioned energy data contracts. The YAML files are the single source of truth."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.energy.timebase import parse_utc

CONTRACT_DIR = Path("configs/energy_contracts")
DATASETS = (
    "network_topology",
    "assets",
    "customer_populations",
    "demand",
    "renewable_generation",
    "weather_actuals",
    "weather_forecasts",
    "interruptions",
    "scenario_calendar",
)
DATA_ORIGINS = frozenset(
    {
        "OBSERVED",
        "PUBLISHER_ESTIMATE",
        "PUBLISHER_FORECAST",
        "REANALYSIS",
        "ALLOCATED",
        "SYNTHETIC",
        "SIMULATED_OUTCOME",
    }
)
PROVENANCE_FIELDS = ("data_origin", "source_id", "schema_version")
FIELD_TYPES = frozenset({"string", "integer", "number", "boolean", "timestamp", "date"})


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: str
    required: bool
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    allowed: tuple[str, ...] = ()

    def parse(self, text: str) -> Any:
        """Parse one serialised value, raising ``ValueError`` if it breaks the contract."""

        if text == "":
            if self.required:
                raise ValueError("required value is missing")
            return None
        value: Any = text
        if self.type == "integer":
            value = int(text)
        elif self.type == "number":
            value = float(text)
            if not math.isfinite(value):
                raise ValueError("number must be finite")
        elif self.type == "boolean":
            if text not in ("true", "false"):
                raise ValueError("boolean must be true or false")
            value = text == "true"
        elif self.type == "timestamp":
            if not text.endswith("Z"):
                raise ValueError("timestamp must be UTC and end in Z")
            value = parse_utc(text)
        elif self.type == "date":
            value = date.fromisoformat(text)
        if self.allowed and text not in self.allowed:
            raise ValueError(f"value is not one of {', '.join(self.allowed)}")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"below minimum {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"above maximum {self.maximum}")
        return value


@dataclass(frozen=True)
class EnergyContract:
    dataset: str
    version: str
    value_type: str
    primary_key: tuple[str, ...]
    fields: tuple[FieldSpec, ...]
    origins_by_level: dict[str, tuple[str, ...]]
    feature_eligible: bool = True

    @property
    def field_names(self) -> list[str]:
        return [item.name for item in self.fields]

    @property
    def units(self) -> dict[str, str]:
        return {item.name: item.unit for item in self.fields if item.unit}


def load_energy_contracts(directory: Path) -> dict[str, EnergyContract]:
    contracts = {name: _load(directory / f"{name}.yaml") for name in DATASETS}
    for name, contract in contracts.items():
        if contract.dataset != name:
            raise ConfigurationError(f"Contract {name}.yaml declares {contract.dataset}.")
    return contracts


def _load(path: Path) -> EnergyContract:
    if not path.is_file():
        raise ConfigurationError(f"Energy contract not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        fields = tuple(
            FieldSpec(
                name=item["name"],
                type=item["type"],
                required=item["required"],
                unit=item.get("unit"),
                minimum=item.get("minimum"),
                maximum=item.get("maximum"),
                allowed=tuple(str(value) for value in item.get("allowed", ())),
            )
            for item in raw["fields"]
        )
        contract = EnergyContract(
            dataset=raw["dataset"],
            version=raw["contract_version"],
            value_type=raw["value_type"],
            primary_key=tuple(raw["primary_key"]),
            fields=fields,
            origins_by_level={
                level: tuple(values)
                for level, values in raw.get("allowed_origins_by_geography_level", {}).items()
            },
            feature_eligible=raw.get("feature_eligible", True),
        )
    except (KeyError, TypeError) as exc:
        raise ConfigurationError(f"Invalid energy contract {path.name}: {exc}") from exc
    names = contract.field_names
    problems = []
    if len(set(names)) != len(names):
        problems.append("duplicate field names")
    if not set(contract.primary_key) <= set(names):
        problems.append("primary key is not made of declared fields")
    if not set(PROVENANCE_FIELDS) <= set(names):
        problems.append("provenance fields are missing")
    if any(item.type not in FIELD_TYPES for item in fields):
        problems.append("unknown field type")
    if any(item.type in ("number", "integer") and not item.unit for item in fields):
        problems.append("numeric field without a unit")
    origins = {v for item in fields if item.name == "data_origin" for v in item.allowed}
    if not origins or not origins <= DATA_ORIGINS:
        problems.append("data_origin values are missing or unknown")
    if problems:
        raise ConfigurationError(f"Invalid energy contract {path.name}: {'; '.join(problems)}.")
    return contract
