"""Generate and validate synthetic energy datasets."""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from grid_reliability.common.clock import utc_now
from grid_reliability.common.exceptions import ConfigurationError
from grid_reliability.common.paths import resolve_project_root
from grid_reliability.data_generation.writers import sha256_file
from grid_reliability.energy.config import EnergyDataConfig, load_energy_config
from grid_reliability.energy.contracts import (
    CONTRACT_DIR,
    DATASETS,
    EnergyContract,
    load_energy_contracts,
)
from grid_reliability.energy.provenance import (
    MANIFEST_NAME,
    SOURCE_REGISTER,
    ProvenanceError,
    load_manifest,
    load_source_register,
)
from grid_reliability.energy.quality import DatasetValidator, benchmark_sufficiency
from grid_reliability.energy.synthetic import GENERATOR_VERSION, SOURCE_ID, SyntheticEnergyData
from grid_reliability.energy.timebase import format_utc

QUALITY_REPORT = "quality_report.json"
EXIT_QUALITY_FAILED = 1


def generate_energy_datasets(
    config: EnergyDataConfig, *, project_root: Path, config_path: Path
) -> Path:
    """Write all datasets and their manifest. They are unusable until validated."""

    contracts = load_energy_contracts(project_root / CONTRACT_DIR)
    source = load_source_register(project_root / SOURCE_REGISTER)[SOURCE_ID]
    root = project_root / config.output_root
    root.mkdir(parents=True, exist_ok=True)
    # A partial run must not leave an earlier manifest or pass result behind.
    (root / QUALITY_REPORT).unlink(missing_ok=True)
    (root / MANIFEST_NAME).unlink(missing_ok=True)

    data = SyntheticEnergyData(config)
    datasets: dict[str, Any] = {}
    for name in DATASETS:
        path = root / f"{name}.csv"
        count = _write_csv(path, contracts[name], getattr(data, name)())
        datasets[name] = {
            "filename": path.name,
            "record_count": count,
            "sha256": sha256_file(path),
            "contract_version": contracts[name].version,
            "contract_sha256": sha256_file(project_root / CONTRACT_DIR / f"{name}.yaml"),
            "units": contracts[name].units,
            "feature_eligible": contracts[name].feature_eligible,
        }
    manifest = {
        "manifest_version": "1.0.0",
        "purpose": config.purpose,
        "synthetic_data_statement": "All records are fictional synthetic or simulated data.",
        "range": {
            "start_utc": format_utc(config.start_utc),
            "end_utc": format_utc(config.end_utc),
        },
        "forecast_horizon_days": config.forecast_horizon_days,
        "random_seed": config.random_seed,
        "created_at_utc": format_utc(utc_now().replace(microsecond=0)),
        "sources": [
            {
                "source_id": SOURCE_ID,
                "licence_name": source["licence_name"],
                "attribution": source["attribution"],
                "retrieved_at_utc": None,
            }
        ],
        "lineage": [
            {
                "step": "synthetic_generation",
                "generator_version": GENERATOR_VERSION,
                "configuration_sha256": sha256_file(config_path),
                "random_seed": config.random_seed,
                "inputs": [],
                "outputs": sorted(datasets),
            }
        ],
        "datasets": datasets,
    }
    _write_json(root / MANIFEST_NAME, manifest)
    return root


def validate_energy_datasets(root: Path, *, project_root: Path) -> dict[str, Any]:
    """Validate a dataset directory and record the result against its manifest."""

    (root / QUALITY_REPORT).unlink(missing_ok=True)
    manifest_path = root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise ProvenanceError(f"No dataset manifest in {root}.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    load_manifest(root, require_purpose=manifest["purpose"])
    outcome = DatasetValidator(
        root,
        load_energy_contracts(project_root / CONTRACT_DIR),
        manifest,
        set(load_source_register(project_root / SOURCE_REGISTER)),
    ).run()
    sufficiency = None
    passed = outcome.passed
    if manifest["purpose"] == "analytical_benchmark" and passed:
        sufficiency = benchmark_sufficiency(outcome.summary)
        passed = all(sufficiency.values())
    report = {
        "status": "PASSED" if passed else "FAILED",
        "purpose": manifest["purpose"],
        "manifest_sha256": sha256_file(manifest_path),
        "issue_counts": dict(sorted(outcome.issues.counts.items())),
        "issue_examples": dict(sorted(outcome.issues.examples.items())),
        "row_counts": outcome.row_counts,
        "summary": outcome.summary,
        "benchmark_sufficiency": sufficiency,
        "analytical_validity": "NOT_ESTABLISHED: structural and physical checks only.",
    }
    _write_json(root / QUALITY_REPORT, report)
    return report


def load_validated_manifest(root: Path, *, require_purpose: str) -> dict[str, Any]:
    """The only supported way to consume a dataset: unchanged, validated, right purpose."""

    manifest = load_manifest(root, require_purpose=require_purpose)
    path = root / QUALITY_REPORT
    if not path.is_file():
        raise ProvenanceError("Dataset has not been validated.")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["status"] != "PASSED":
        raise ProvenanceError("Dataset failed validation.")
    if report["manifest_sha256"] != sha256_file(root / MANIFEST_NAME):
        raise ProvenanceError("Validation result belongs to a different manifest.")
    return manifest


def _serialise(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def _write_csv(path: Path, contract: EnergyContract, rows: Iterable[Mapping[str, Any]]) -> int:
    names = contract.field_names
    expected = set(names)
    count = 0
    with NamedTemporaryFile(
        "w", encoding="utf-8", newline="", dir=path.parent, delete=False
    ) as temp:
        temp_path = Path(temp.name)
        writer = csv.writer(temp, lineterminator="\n")
        writer.writerow(names)
        for row in rows:
            if row.keys() != expected:
                raise ValueError(f"{contract.dataset} row does not match its contract.")
            writer.writerow([_serialise(row[name]) for name in names])
            count += 1
    temp_path.replace(path)
    return count


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        json.dump(payload, temp, indent=2, sort_keys=True)
        temp.write("\n")
    temp_path.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate and validate synthetic energy data.")
    parser.add_argument("--config", default="configs/energy_data_ci.yaml")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output-root")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(argv)
    project_root = resolve_project_root()
    try:
        config = load_energy_config(
            args.config, project_root=project_root, seed=args.seed, output_root=args.output_root
        )
        root = project_root / config.output_root
        if not args.validate_only:
            generate_energy_datasets(
                config, project_root=project_root, config_path=project_root / args.config
            )
        report = validate_energy_datasets(root, project_root=project_root)
    except ConfigurationError as exc:
        parser.error(str(exc))
    except ProvenanceError as exc:
        print({"status": "failed", "error": str(exc)})
        return EXIT_QUALITY_FAILED
    print(
        {
            "status": report["status"],
            "purpose": report["purpose"],
            "output_root": str(config.output_root),
            "row_counts": report["row_counts"],
            "issue_counts": report["issue_counts"],
        }
    )
    return 0 if report["status"] == "PASSED" else EXIT_QUALITY_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
