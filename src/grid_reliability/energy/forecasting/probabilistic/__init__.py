"""E04B probabilistic forecasting contracts, partitions and leakage safeguards.

No models, calibration pools or E04C corpus reads live here. :data:`MEMORY_LIMIT_BYTES` and
:data:`MEMORY_TARGET_BYTES` are shared constants for receipts and runners; they do **not** by
themselves cap process memory (see ``scripts/run_energy_forecasting.py``).
"""

from grid_reliability.energy.forecasting.probabilistic.access import (
    AUTHORISATION_DECISION_EVALUATION,
    AUTHORISATION_DECISION_GENERATION,
    AUTHORISATION_SCHEMA_EVALUATION,
    AUTHORISATION_SCHEMA_GENERATION,
    E04_EVAL_BENCHMARK_SEED,
    E04_EVAL_DATA_SEGMENT,
    EvalCorpusAccessError,
    EvaluationGrant,
    GenerationGrant,
    assert_e04b_readable_path,
    forbid_reserved_year_interval,
    require_e04c_eval_grant,
    require_e04c_generation_grant,
)
from grid_reliability.energy.forecasting.probabilistic.contracts import (
    APPROVED_CENTRAL_INTERVAL_LEVELS,
    APPROVED_QUANTILE_LEVELS,
    COMPONENT_SERIES,
    DERIVED_NET_DEMAND,
    ForecastSeries,
    PredictionInterval,
    PredictionIntervalSet,
    ProbabilisticTarget,
    QuantileForecast,
    net_demand_mw,
)
from grid_reliability.energy.forecasting.probabilistic.evidence import (
    EvidenceClass,
    RetrospectivePartition,
    classify_origin,
    partition_origins,
    retrospective_partitions,
)
from grid_reliability.energy.forecasting.probabilistic.purging import (
    WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS,
    chronologically_before,
    day_ahead_targets_overlap,
    filter_chronological_pool,
    origin_pair_requires_purge,
    purged_calibration_origins,
    week_ahead_targets_overlap,
)
from grid_reliability.energy.forecasting.probabilistic.schema import (
    ProbabilisticSchemaError,
    validate_central_interval,
    validate_finite,
    validate_interval_set,
    validate_physical_bounds,
    validate_quantile_forecast,
    validate_quantile_monotone,
)
from grid_reliability.energy.forecasting.probabilistic.temporal import (
    ProbabilisticTemporalError,
    require_label_at_cutoff,
    require_probabilistic_target,
    require_publication_cutoff,
)
from grid_reliability.energy.forecasting.supervisor_budget import (
    MEMORY_LIMIT_BYTES,
    MEMORY_TARGET_BYTES,
)

__all__ = [
    "APPROVED_CENTRAL_INTERVAL_LEVELS",
    "APPROVED_QUANTILE_LEVELS",
    "AUTHORISATION_DECISION_EVALUATION",
    "AUTHORISATION_DECISION_GENERATION",
    "AUTHORISATION_SCHEMA_EVALUATION",
    "AUTHORISATION_SCHEMA_GENERATION",
    "COMPONENT_SERIES",
    "DERIVED_NET_DEMAND",
    "E04_EVAL_BENCHMARK_SEED",
    "E04_EVAL_DATA_SEGMENT",
    "MEMORY_LIMIT_BYTES",
    "MEMORY_TARGET_BYTES",
    "WEEK_AHEAD_CONSERVATIVE_ORIGIN_GAP_DAYS",
    "EvalCorpusAccessError",
    "EvaluationGrant",
    "EvidenceClass",
    "ForecastSeries",
    "GenerationGrant",
    "PredictionInterval",
    "PredictionIntervalSet",
    "ProbabilisticSchemaError",
    "ProbabilisticTarget",
    "ProbabilisticTemporalError",
    "QuantileForecast",
    "RetrospectivePartition",
    "assert_e04b_readable_path",
    "chronologically_before",
    "classify_origin",
    "day_ahead_targets_overlap",
    "filter_chronological_pool",
    "forbid_reserved_year_interval",
    "net_demand_mw",
    "origin_pair_requires_purge",
    "partition_origins",
    "purged_calibration_origins",
    "require_e04c_eval_grant",
    "require_e04c_generation_grant",
    "require_label_at_cutoff",
    "require_probabilistic_target",
    "require_publication_cutoff",
    "retrospective_partitions",
    "validate_central_interval",
    "validate_finite",
    "validate_interval_set",
    "validate_physical_bounds",
    "validate_quantile_forecast",
    "validate_quantile_monotone",
    "week_ahead_targets_overlap",
]
