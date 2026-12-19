"""E04B.6 retrospective stages (forecasting extra required)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from grid_reliability.energy.forecasting.benchmark import require_pinned_benchmark
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    RetrospectivePartition,
    partition_origins,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.preflight import run_preflight
from grid_reliability.energy.forecasting.probabilistic.retrospective.receipt import (
    RECEIPT_NAME,
    verify_retrospective_receipt,
)
from grid_reliability.energy.forecasting.probabilistic.retrospective.runner import (
    RetrospectiveRunConfig,
    protocol_sha256,
    run_retrospective_benchmark,
)


def code_sha256() -> str:
    from grid_reliability.energy.forecasting import experiment

    sources = (*experiment.PREDICTION_SOURCES, *experiment.DECISION_SOURCES)
    package = Path(experiment.__file__).parent
    digest = hashlib.sha256()
    for name in sorted(set(sources)):
        digest.update((package / name).read_bytes())
    digest.update(Path(__file__).read_bytes())
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "full", "verify"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.stage == "preflight":
        report = run_preflight(
            run_dir=args.run, benchmark_root=args.benchmark, code_sha256=code_sha256()
        )
        print(json.dumps(report, indent=1))
        return 0 if report["feasibility"] == "GO" else 2

    if args.stage == "full":
        origins = partition_origins(RetrospectivePartition.TRAINING)
        require_pinned_benchmark(args.benchmark)
        summary = run_retrospective_benchmark(
            RetrospectiveRunConfig(args.run, args.benchmark, origins, enable_scenarios=True)
        )
        print(
            json.dumps(
                {
                    "origins": len(origins),
                    "seconds": summary.seconds,
                    "method": summary.method_selection.frozen_method.value,
                },
                indent=1,
            )
        )
        return 0

    verify_retrospective_receipt(
        args.run / RECEIPT_NAME,
        expected_protocol_sha256=protocol_sha256(),
        expected_code_sha256=code_sha256(),
    )
    print("receipt verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
