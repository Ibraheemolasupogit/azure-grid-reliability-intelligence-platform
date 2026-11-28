"""The frozen 2025 evaluation protocol and its verification.

``configs/holdout_protocol_e03c.json`` is the record. Its SHA-256 is pinned below, and
:func:`verify_protocol` rebuilds the same content from the live code and E03B evidence, so
a change to the file, a registered setting, a feature, a prediction source or the E03B
evidence is refused. "Immutable" means that a change cannot go unnoticed, not that files
cannot be edited: changing the protocol takes a visible change to both file and pin.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from grid_reliability.energy.forecasting import (
    evaluation,
    experiment,
    holdout_checks,
    holdout_scoring,
    metrics,
    models,
    prepare,
)
from grid_reliability.energy.forecasting.baselines import BASELINES
from grid_reliability.energy.forecasting.benchmark import (
    BENCHMARK_GENERATOR_VERSION,
    BENCHMARK_SEED,
    TARGETS,
)
from grid_reliability.energy.forecasting.features import COLUMNS
from grid_reliability.energy.forecasting.holdout_access import (
    AUTHORISATION_DECISION,
    AUTHORISATION_SCHEMA,
    registered_schedule,
)
from grid_reliability.energy.forecasting.models import ModelConfig
from grid_reliability.energy.forecasting.splits import (
    DEVELOPMENT_START,
    LAST_DEVELOPMENT_ORIGIN,
    ORIGIN_TIME,
    RESERVED_START,
    Horizon,
)
from grid_reliability.energy.timebase import format_utc

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
PROTOCOL_PATH = REPOSITORY_ROOT / "configs/holdout_protocol_e03c.json"
EVIDENCE_PATH = REPOSITORY_ROOT / "docs/forecasting/results/e03b/evidence.json"
RESULTS_PATH = REPOSITORY_ROOT / "docs/forecasting/results/e03b/development-results.md"
PROTOCOL_SHA256 = "9d2f14c6b472abe11230db103cc3307eb9afe0fc2054064f55b8e98d3c6bfd64"
SCHEMA = "e03c-protocol-1"
E03B_COMMIT = "b40d1cf30c570cfa9651cef0bc1af79d7ff4c2f6"
OVERRIDDEN_TASK = "solar/day_ahead"


def _ridge(penalty: float, window: int | None = None) -> ModelConfig:
    return ModelConfig("ridge", penalty=penalty, temperature_window_hours=window)


# One regional ridge model per task and region: 18 fits. Written out, not recomputed, so
# that nothing at evaluation time can choose a model.
FROZEN_MODELS: dict[str, ModelConfig] = {
    "demand/day_ahead": _ridge(10.0, 48),
    "demand/week_ahead": _ridge(100.0, 48),
    "solar/day_ahead": _ridge(10.0),
    "solar/week_ahead": _ridge(0.01),
    "wind/day_ahead": _ridge(100.0),
    "wind/week_ahead": _ridge(0.01),
}
FROZEN_ARM = "regional"
FROZEN_METHOD = "ridge/regional"
# The E03B best development baseline per task. Never re-chosen on 2025.
PRIMARY_COMPARATORS: dict[str, str] = {
    "demand/day_ahead": "weekly_seasonal_naive",
    "demand/week_ahead": "weekly_seasonal_naive",
    "solar/day_ahead": "daily_seasonal_naive",
    "solar/week_ahead": "daily_seasonal_naive",
    "wind/day_ahead": "persistence",
    "wind/week_ahead": "persistence",
}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def design_columns(technology: str, config: ModelConfig) -> list[str]:
    """The exact ordered design-matrix columns of a regional model."""

    row = np.zeros((1, len(COLUMNS)))
    _, names, _ = models.design_matrix(
        config, row, np.ones(1), np.zeros(1, dtype=np.int64), technology=technology, pooled=False
    )
    return names


def build_protocol() -> dict[str, Any]:
    """The protocol as the current code and E03B evidence define it."""

    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    original: dict[str, Any] = {}
    frozen: dict[str, Any] = {}
    for task, config in FROZEN_MODELS.items():
        recorded = evidence["tasks"][task]
        original[task] = {
            "selected": recorded["selected"],
            "config": recorded["selected_config"],
        }
        # Nothing is tuned here: every frozen setting must already exist in E03B.
        if recorded["representative_configs"][FROZEN_METHOD] != config.as_dict():
            raise ValueError(f"{task}: frozen settings are not the E03B regional ridge ones.")
        if task != OVERRIDDEN_TASK and (
            recorded["selected"] != FROZEN_METHOD or recorded["selected_config"] != config.as_dict()
        ):
            raise ValueError(f"{task}: the E03B selection must be preserved.")
        if recorded["best_baseline"] != PRIMARY_COMPARATORS[task]:
            raise ValueError(f"{task}: the primary comparator differs from E03B.")
        technology = task.split("/")[0]
        names = design_columns(technology, config)
        frozen[task] = {
            "method": FROZEN_METHOD,
            "config": config.as_dict(),
            "models": "one per region",
            "design_columns": names,
            "primary_comparator": PRIMARY_COMPARATORS[task],
        }
    sources = experiment.source_hashes(experiment.PREDICTION_SOURCES)
    decisions = experiment.source_hashes(experiment.DECISION_SOURCES)
    manifest = evidence["manifest"]
    if (
        sources != manifest["prediction_source_sha256"]
        or decisions != (evidence["decision_source_sha256_at_finalize"])
    ):
        raise ValueError("E03B prediction, scoring or selection source has changed.")
    schedule = registered_schedule()
    training, final = schedule.training_origins, schedule.evaluation_origins
    return {
        "schema": SCHEMA,
        "purpose": "Single frozen evaluation of 2025 on the synthetic benchmark",
        "status": "FROZEN; the reserved year has not been opened by this protocol",
        "e03b": {
            "commit": E03B_COMMIT,
            "evidence_sha256": _digest(EVIDENCE_PATH),
            "development_results_sha256": _digest(RESULTS_PATH),
            "run_protocol_sha256": evidence["protocol_sha256"],
            "original_selection": original,
        },
        "overrides": [
            {
                "task": OVERRIDDEN_TASK,
                "from": original[OVERRIDDEN_TASK],
                "to": {"selected": FROZEN_METHOD, "config": frozen[OVERRIDDEN_TASK]["config"]},
                "timing": "post-development, pre-holdout: decided after 2024 results were "
                "seen and before any 2025 value was opened",
                "decided_by": "repository owner (E03C-A instruction)",
                "reason": "robustness: absolute-error boosting predicted zero everywhere in "
                "some solar folds, and the selected model met that failure's necessary "
                "condition in four folds",
                "development_mase": {"from": 0.325, "to": 0.363},
                "selection_rule_applied": False,
            }
        ],
        "frozen_models": frozen,
        "not_evaluated_on_2025": "every other E03B family, arm and configuration, including "
        "the displaced solar day-ahead boosting model",
        "hyperparameter_search": "none",
        "features": {"raw_columns": list(COLUMNS), "built_through": "point-in-time view"},
        "preprocessing": {
            "demand_normaliser": "mean of regional history published by the fit cutoff",
            "renewable_normaliser": "static regional installed capacity",
            "standardisation": "training-row mean and standard deviation; constant columns zero",
            "ridge_intercept": "mean normalised training target",
            "ridge_solver": "cholesky",
            "imputation": "none",
            "forecast_weather": "the origin day's 00:00 UTC vintage only",
            "temperature_windows": "causal, truncated at the vintage start",
        },
        "fitting": {
            "fits": "once per task and region, before the reserved year is opened",
            "training_data": "2023-2024 values published by the fit cutoff",
            "refit_recalibration_or_rescaling_in_2025": "none",
            "evaluation_inputs": "2025 actuals already published at each origin",
        },
        "baselines": list(BASELINES),
        "metrics": {
            "errors": "forecast minus actual, MW",
            "point": ["mae", "rmse", "bias"],
            "scaled": "MASE with one weekly (336) scale per series from the frozen fit",
            "mase_season_half_hours": metrics.MASE_SEASON,
            "zero_denominator_mw": metrics.ZERO_MW,
            "relative": "MAE ratio to each baseline on identical points",
            "normalised": {"renewables": "installed capacity", "demand": "mean absolute actual"},
            "primary": "mean over 12 target-month groups of the 3-region mean MASE; every "
            "group uses the frozen scale (as the E03B frozen diagnostic did)",
            "also_reported": "per-region metrics pooled over all points, lead tables, strata",
            "peak_quantile": prepare.PEAK_QUANTILE,
            "net_demand": "derived demand minus solar minus wind; not clipped",
        },
        "clipping": {
            "demand": "[0, infinity)",
            "solar": "[0, installed capacity]",
            "wind": "[0, installed capacity]",
            "baselines": "not clipped",
            "solar_night": "not forced to zero",
        },
        "uncertainty": holdout_scoring.uncertainty_record(),
        "failed_fit_rules": {
            "thresholds": holdout_checks.thresholds_record(),
            "when": "fit checks and training-origin prediction checks before authorisation; "
            "2025 prediction checks before any outcome is scored",
            "on_failure": "stop; no score, refit, fallback, substitution or threshold change; "
            "the owner decides",
            "provisional": {
                "maximum_productive_zero_share": "retained provisionally, subject to "
                "validation on development data (the fit health gate) before holdout access"
            },
        },
        "origins": {
            "origin_time_utc": ORIGIN_TIME.strftime("%H:%M"),
            "targets_from": "00:00 UTC on the next day",
            "horizon_half_hours": {h.name.lower(): h.value for h in Horizon},
            "training": {
                "first": str(training[0].day),
                "last": str(training[-1].day),
                "count": len(training),
            },
            "evaluation": {
                "first": str(final[0].day),
                "last": str(final[-1].day),
                "count": len(final),
                "groups": {g.name: len(g.validation) for g in schedule.evaluation_groups},
            },
        },
        "boundaries": {
            "development_start_utc": format_utc(DEVELOPMENT_START),
            "reserved_start_utc": format_utc(RESERVED_START),
            "last_development_origin": str(LAST_DEVELOPMENT_ORIGIN),
            "fit_cutoff_utc": format_utc(schedule.fit_fold.fit_cutoff),
        },
        "benchmark": {
            "seed": BENCHMARK_SEED,
            "generator_version": BENCHMARK_GENERATOR_VERSION,
            "targets": list(TARGETS),
            "dataset_sha256": manifest["benchmark"]["sha256"],
        },
        "seeds": {"bootstrap": evaluation.BOOTSTRAP_SEED, "model_random_state": None},
        "packages": manifest["environment"]["packages"],
        "e03b_source_sha256": {**sources, **decisions},
        "authorisation": {
            "schema": AUTHORISATION_SCHEMA,
            "decision": AUTHORISATION_DECISION,
            "binds": ["protocol_sha256", "receipt_sha256"],
            "attempts": "one per authorisation; reruns state a reason and disclose all attempts",
            "a_failed_or_interrupted_real_attempt": "is consumed",
        },
        "attempt_ledger": {
            "location": "per-user directory outside the repository and every run directory",
            "key": "benchmark dataset checksums, then protocol checksum",
            "numbering": "across all protocol versions of one benchmark",
            "concurrency": "one operating-system lock per benchmark, held for the attempt",
        },
        "owner_acceptance": {
            "all_six_regional_ridge_configurations": "frozen",
            "evaluation_scope": "selected models and all three baselines only",
            "original_e03b_solar_boosting_results": "preserved",
            "monthly_mase_with_frozen_scale": "approved",
            "failed_real_attempt_consumes_the_attempt": "approved",
        },
    }


def load_protocol() -> tuple[dict[str, Any], str]:
    """Return a fresh copy of the pinned protocol and its checksum."""

    digest = _digest(PROTOCOL_PATH)
    if digest != PROTOCOL_SHA256:
        raise ValueError("The protocol file differs from its pinned checksum.")
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8")), digest


def verify_protocol() -> tuple[dict[str, Any], str]:
    """The pinned file must also describe what the code would actually do."""

    protocol, digest = load_protocol()
    live = json.loads(json.dumps(build_protocol()))
    if live != protocol:
        differing = sorted(
            key for key in set(live) | set(protocol) if live.get(key) != protocol.get(key)
        )
        raise ValueError("Code or evidence disagrees with the protocol: " + ", ".join(differing))
    return protocol, digest
