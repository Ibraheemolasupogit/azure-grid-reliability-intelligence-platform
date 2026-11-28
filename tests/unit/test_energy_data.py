"""Energy contracts, provenance, synthetic data and validator behaviour."""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from support import REPOSITORY_ROOT, copy_workspace

from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.allocation import allocate_national_demand
from grid_reliability.energy.config import load_energy_config
from grid_reliability.energy.contracts import (
    CONTRACT_DIR,
    DATASETS,
    PROVENANCE_FIELDS,
    load_energy_contracts,
)
from grid_reliability.energy.pipeline import (
    generate_energy_datasets,
    load_validated_manifest,
    main,
    validate_energy_datasets,
)
from grid_reliability.energy.provenance import (
    SOURCE_REGISTER,
    ExternalRetrieval,
    ProvenanceError,
    check_retrieval,
    load_manifest,
    load_source_register,
)
from grid_reliability.energy.synthetic import SyntheticEnergyData
from grid_reliability.energy.timebase import parse_utc

CI_CONFIG = "configs/energy_data_ci.yaml"


def _config(**changes: object):
    config = load_energy_config(CI_CONFIG, project_root=REPOSITORY_ROOT)
    return replace(config, **changes)  # type: ignore[arg-type]


def _generate(root: Path, seed: int | None = None) -> Path:
    config = load_energy_config(CI_CONFIG, project_root=root, seed=seed)
    return generate_energy_datasets(config, project_root=root, config_path=root / CI_CONFIG)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_every_dataset_has_a_versioned_contract_with_units_and_provenance() -> None:
    contracts = load_energy_contracts(REPOSITORY_ROOT / CONTRACT_DIR)
    assert set(contracts) == set(DATASETS)
    for contract in contracts.values():
        assert contract.version == "1.0.0"
        assert set(PROVENANCE_FIELDS) <= set(contract.field_names)
        assert set(contract.primary_key) <= set(contract.field_names)
    assert contracts["demand"].units["demand_mw"] == "MW"
    assert contracts["scenario_calendar"].feature_eligible is False


def test_observed_demand_is_permitted_only_at_national_level() -> None:
    contract = load_energy_contracts(REPOSITORY_ROOT / CONTRACT_DIR)["demand"]
    for level in ("region", "substation", "feeder"):
        allowed = contract.origins_by_level[level]
        assert not {"OBSERVED", "PUBLISHER_ESTIMATE"} & set(allowed)
    assert "ALLOCATED" not in contract.origins_by_level["national"]


def test_allocated_demand_is_labelled_and_traceable() -> None:
    national = [
        {
            "geography_level": "national",
            "geography_id": "GB",
            "demand_mw": 30000,
            "data_origin": "OBSERVED",
            "source_id": "neso-historic-demand",
        }
    ]
    rows, lineage = allocate_national_demand(
        national, {"F1": 0.0001, "F2": 0.0002}, source_id="allocation-test"
    )
    assert [(r["geography_id"], r["demand_mw"], r["data_origin"]) for r in rows] == [
        ("F1", 3.0, "ALLOCATED"),
        ("F2", 6.0, "ALLOCATED"),
    ]
    assert lineage["input_data_origins"] == ["OBSERVED"]
    assert national[0]["geography_level"] == "national"
    with pytest.raises(ValueError, match="exceed"):
        allocate_national_demand(national, {"F1": 0.7, "F2": 0.4}, source_id="x")
    with pytest.raises(ValueError, match="Only national"):
        allocate_national_demand(rows, {"F3": 0.1}, source_id="x")


def test_no_external_source_is_approved_or_accessed() -> None:
    register = load_source_register(REPOSITORY_ROOT / SOURCE_REGISTER)
    external = [s for s in register.values() if s["approval_status"] != "INTERNAL"]
    assert len(external) >= 6
    assert all(s["approval_status"] != "APPROVED" for s in external)
    assert all(s["data_accessed"] is False for s in register.values())
    by_status = {
        status: {key for key, s in register.items() if s["approval_status"] == status}
        for status in ("APPROVED_IN_PRINCIPLE", "DEFERRED")
    }
    assert by_status["APPROVED_IN_PRINCIPLE"] == {
        key for key in register if key.startswith("neso-")
    }
    assert by_status["DEFERRED"] == {
        "midas-open-hourly-weather",
        "era5-single-levels",
        "open-meteo-forecast-archive",
    }


def test_retrieval_evidence_requires_an_approved_source_and_complete_record() -> None:
    register = load_source_register(REPOSITORY_ROOT / SOURCE_REGISTER)
    source = register["neso-historic-demand"]
    record = ExternalRetrieval(
        "neso-historic-demand",
        "https://example.invalid/file.csv",
        parse_utc("2026-11-28T00:00:00Z"),
        "a" * 64,
        source["licence_name"],
        source["attribution"],
    )
    # Approval in principle is not authorisation to retrieve.
    assert source["approval_status"] == "APPROVED_IN_PRINCIPLE"
    with pytest.raises(ProvenanceError, match="not APPROVED"):
        check_retrieval(record, register)
    approved = {**register, record.source_id: {**source, "approval_status": "APPROVED"}}
    check_retrieval(record, approved)
    for bad in (
        replace(record, sha256="not-a-checksum"),
        replace(record, licence_name="Some other licence"),
        replace(record, attribution=""),
    ):
        with pytest.raises(ProvenanceError):
            check_retrieval(bad, approved)
    with pytest.raises(ValueError, match="no timezone"):
        check_retrieval(replace(record, retrieved_at=datetime(2026, 1, 1)), approved)


def test_same_seed_gives_identical_files_and_another_seed_does_not(tmp_path: Path) -> None:
    roots = [copy_workspace(tmp_path / name) for name in ("a", "b", "c")]
    outputs = [_generate(roots[0]), _generate(roots[1]), _generate(roots[2], seed=7)]
    hashes = [{name: sha256_file(out / f"{name}.csv") for name in DATASETS} for out in outputs]
    assert hashes[0] == hashes[1]
    assert hashes[0]["demand"] != hashes[2]["demand"]
    assert hashes[0]["interruptions"] != hashes[2]["interruptions"]


@pytest.mark.parametrize("seed", [1, 7, 20260201])
def test_interruptions_never_exceed_customers_at_any_instant(seed: int) -> None:
    """Checked minute by minute, independently of the sweep used by the generator."""

    data = SyntheticEnergyData(_config(random_seed=seed, interruptions_per_feeder_year=2000.0))
    events = data.interruption_events
    assert events
    for feeder in data.feeders:
        own = [e for e in events if e[0].feeder_id == feeder.feeder_id]
        minute = data.config.start_utc
        while minute < data.config.end_utc:
            off = sum(c for _, start, end, c, _ in own if start <= minute < end)
            assert off <= feeder.total_customers
            minute += timedelta(minutes=1)
        assert all(1 <= e[3] <= feeder.total_customers for e in own)
    supplied = [v for values in data.supplied_fractions.values() for v in values.values()]
    assert supplied and all(0 <= value <= 1 for value in supplied)


def test_energy_generator_bounds_deliberately_overlapping_candidates() -> None:
    data = SyntheticEnergyData(_config())
    start = data.config.start_utc

    def candidates(feeder, *_: object):
        # (start minute, end minute, share): the second must be cut, the third dropped.
        return [
            (start + timedelta(minutes=a), start + timedelta(minutes=b), share, "equipment_failure")
            for a, b, share in ((0, 120, 0.7), (30, 90, 0.7), (45, 60, 0.7), (200, 260, 1.0))
        ]

    data._candidate_interruptions = candidates  # type: ignore[method-assign]
    for feeder in data.feeders:
        total = feeder.total_customers
        first = round(0.7 * total)
        assert [e[3] for e in data.interruption_events if e[0] is feeder] == [
            first,
            total - first,
            total,
        ]


def test_demand_and_generation_respond_to_a_full_feeder_interruption() -> None:
    data = SyntheticEnergyData(_config(interruptions_per_feeder_year=0.0))
    baseline = {(r["geography_id"], r["interval_start_utc"]): r for r in data.demand()}
    feeder = data.feeders[0]
    start = data.config.start_utc + timedelta(hours=12)
    outage = SyntheticEnergyData(data.config)
    outage.__dict__["interruption_events"] = [
        (feeder, start, start + timedelta(minutes=45), feeder.total_customers, "equipment_failure")
    ]
    for rows, field in ((outage.demand(), "demand_mw"), (outage.renewable_generation(), None)):
        values = {
            r["interval_start_utc"]: r[field or "generation_mw"]
            for r in rows
            if r["geography_id"] == feeder.feeder_id and r.get("technology") in (None, "wind")
        }
        assert values["2026-03-28T12:00:00Z"] == 0
        if field:
            normal = baseline[(feeder.feeder_id, "2026-03-28T12:30:00Z")][field]
            assert values["2026-03-28T12:30:00Z"] == pytest.approx(normal / 2, abs=1e-3)


def test_ci_fixture_validates_and_cannot_be_used_as_a_benchmark(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    output = _generate(root)
    with pytest.raises(ProvenanceError, match="not been validated"):
        load_validated_manifest(output, require_purpose="ci_fixture")
    report = validate_energy_datasets(output, project_root=root)
    assert report["status"] == "PASSED", report["issue_examples"]
    assert report["summary"]["settlement_days_with_46_periods"] == 1
    assert report["analytical_validity"].startswith("NOT_ESTABLISHED")
    manifest = load_validated_manifest(output, require_purpose="ci_fixture")
    assert manifest["lineage"][0]["configuration_sha256"] == sha256_file(root / CI_CONFIG)
    assert manifest["sources"][0]["retrieved_at_utc"] is None
    with pytest.raises(ProvenanceError, match="not analytical_benchmark"):
        load_validated_manifest(output, require_purpose="analytical_benchmark")
    (output / "demand.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ProvenanceError, match="checksum"):
        load_manifest(output, require_purpose="ci_fixture")


def test_benchmark_and_fixture_configuration_cannot_be_crossed(tmp_path: Path) -> None:
    benchmark = load_energy_config(
        "configs/energy_data_benchmark.yaml", project_root=REPOSITORY_ROOT
    )
    assert benchmark.purpose == "analytical_benchmark"
    assert benchmark.output_root != _config().output_root
    with pytest.raises(ConfigurationError, match="Only analytical benchmark"):
        load_energy_config(
            CI_CONFIG, project_root=REPOSITORY_ROOT, output_root=str(benchmark.output_root)
        )
    short = tmp_path / "short.yaml"
    short.write_text(
        (REPOSITORY_ROOT / "configs/energy_data_benchmark.yaml")
        .read_text(encoding="utf-8")
        .replace('end_utc: "2026-01-01T00:00:00Z"', 'end_utc: "2023-03-01T00:00:00Z"'),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="at least 730 days"):
        load_energy_config(short, project_root=REPOSITORY_ROOT)


Mutation = Callable[[list[dict[str, str]]], None]


def _set(index: int, **values: str) -> Mutation:
    return lambda rows: rows[index].update(values)


def _first(technology: str, **values: str) -> Mutation:
    def apply(rows: list[dict[str, str]]) -> None:
        next(r for r in rows if r["technology"] == technology).update(values)

    return apply


def _concurrent_excess(rows: list[dict[str, str]]) -> None:
    rows[0]["customers_interrupted"] = "1500"
    rows.append({**rows[0], "interruption_id": "INT-COPY", "customers_interrupted": "1500"})


@pytest.mark.parametrize(
    ("dataset", "mutate", "code"),
    [
        ("demand", lambda rows: rows.pop(10), "MISSING_INTERVAL"),
        ("demand", lambda rows: rows.insert(10, dict(rows[10])), "DUPLICATE_OR_UNORDERED_INTERVAL"),
        ("demand", lambda rows: rows.pop(), "SERIES_INCOMPLETE"),
        ("demand", _set(5, demand_mw=""), "MISSING_VALUE"),
        ("demand", _set(5, demand_mw="-1"), "FIELD_INVALID"),
        ("demand", _set(5, demand_mw="999"), "DEMAND_EXCEEDS_PHYSICAL_LIMIT"),
        ("demand", _set(5, data_origin="OBSERVED"), "ORIGIN_NOT_ALLOWED_AT_LEVEL"),
        ("demand", _set(5, settlement_period="9"), "SETTLEMENT_PERIOD_MISMATCH"),
        ("demand", _set(5, interval_start_utc="2026-03-28T02:30:00"), "FIELD_INVALID"),
        ("demand", _set(5, source_id="unknown-source"), "UNREGISTERED_SOURCE"),
        (
            "demand",
            _set(5, available_at_utc="2026-03-28T00:00:00Z"),
            "ACTUAL_AVAILABLE_BEFORE_IT_HAPPENED",
        ),
        ("network_topology", _set(-1, parent_node_id="NOWHERE"), "HIERARCHY_INVALID"),
        ("assets", _set(0, node_id="NOWHERE"), "FOREIGN_KEY_NOT_FOUND"),
        ("customer_populations", lambda rows: rows.append(dict(rows[0])), "DUPLICATE_PRIMARY_KEY"),
        ("interruptions", _set(0, substation_id="SUB-WRONG"), "HIERARCHY_INVALID"),
        ("interruptions", _set(0, customers_interrupted="99999"), "CUSTOMERS_EXCEED_POPULATION"),
        ("interruptions", _concurrent_excess, "CONCURRENT_CUSTOMERS_EXCEED_POPULATION"),
        ("renewable_generation", _first("solar", generation_mw="0.05"), "SOLAR_AT_NIGHT"),
        (
            "renewable_generation",
            _first("wind", generation_mw="999"),
            "GENERATION_EXCEEDS_CAPACITY",
        ),
        (
            "weather_forecasts",
            _set(3, available_at_utc="2026-03-27T00:00:00Z"),
            "FORECAST_CHRONOLOGY",
        ),
        ("weather_forecasts", lambda rows: rows.__delitem__(slice(96, None)), "SERIES_MISSING"),
        ("weather_actuals", _set(0, temperature_c="80"), "FIELD_INVALID"),
    ],
)
def test_validator_rejects_each_injected_defect(
    dataset: str, mutate: Mutation, code: str, tmp_path: Path
) -> None:
    root = copy_workspace(tmp_path)
    output = _generate(root)
    path = output / f"{dataset}.csv"
    rows = _rows(path)
    mutate(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    # Re-sign the file, so the semantic check must catch it rather than the checksum.
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["datasets"][dataset].update(sha256=sha256_file(path), record_count=len(rows))
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    report = validate_energy_datasets(output, project_root=root)

    assert report["status"] == "FAILED"
    assert f"{dataset}:{code}" in report["issue_counts"], report["issue_counts"]
    with pytest.raises(ProvenanceError, match="failed validation"):
        load_validated_manifest(output, require_purpose="ci_fixture")


def test_validator_rejects_changed_units(tmp_path: Path) -> None:
    root = copy_workspace(tmp_path)
    output = _generate(root)
    path = output / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["datasets"]["demand"]["units"]["demand_mw"] = "kW"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    report = validate_energy_datasets(output, project_root=root)
    assert "demand:UNITS_MISMATCH" in report["issue_counts"]


def test_cli_exits_zero_for_the_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(copy_workspace(tmp_path))
    assert main(["--config", CI_CONFIG]) == 0
    assert main(["--config", CI_CONFIG, "--validate-only"]) == 0
