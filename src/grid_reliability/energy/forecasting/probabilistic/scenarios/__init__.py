"""Gaussian copula scenario generation (E04B.5)."""

from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    SCENARIO_COUNT,
    SCENARIO_DRAW_SEED,
    SPEARMAN_DIAGNOSTIC_THRESHOLD,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.constraints import (
    ConstrainedScenario,
    ScenarioComponents,
    ScenarioConstraintFlag,
    apply_scenario_physical_constraints,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    DEFAULT_SCENARIO_DOWNSTREAM,
    JOINT_TRAJECTORY_NOT_MODELED,
    STOCHASTIC_OPT_NOT_APPROVED,
    PsdcorrectionMethod,
    ScenarioDownstreamContract,
    ScenarioStability,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.copula import (
    CopulaCorrelationMatrix,
    CopulaMatrixError,
    eigenvalue_clip_psd,
    is_positive_semidefinite,
    spearman_to_gaussian_correlation,
    validate_and_repair_correlation,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.diagnostics import (
    BatchStabilityDiagnostic,
    DependenceValidationReport,
    SpearmanDistanceDiagnostic,
    dependence_validation_report,
    scenario_batch_stability,
    spearman_distance_diagnostic,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.estimation import (
    CopulaDependenceModel,
    CopulaStratumEstimate,
    DependenceEstimationStatus,
    RegionalCopulaModel,
    estimate_copula_dependence,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.generation import (
    OriginScenarioBatch,
    ScenarioDraw,
    ScenarioStepDraw,
    StepMarginalQuantiles,
    draw_correlated_uniforms,
    generate_origin_scenarios,
    scenario_memory_estimate_bytes,
    scenario_rng,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.marginals import (
    inverse_marginal_quantile,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.ranks import (
    frobenius_norm,
    spearman_correlation,
    spearman_correlation_matrix,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.streaming import (
    ScenarioMemoryBudgetError,
    assert_origin_within_memory_budget,
    stream_scenarios_by_origin,
)

__all__ = [
    "DEFAULT_SCENARIO_DOWNSTREAM",
    "JOINT_TRAJECTORY_NOT_MODELED",
    "SCENARIO_COUNT",
    "SCENARIO_DRAW_SEED",
    "SPEARMAN_DIAGNOSTIC_THRESHOLD",
    "STOCHASTIC_OPT_NOT_APPROVED",
    "BatchStabilityDiagnostic",
    "ConstrainedScenario",
    "CopulaCorrelationMatrix",
    "CopulaDependenceModel",
    "CopulaMatrixError",
    "CopulaStratumEstimate",
    "DependenceEstimationStatus",
    "DependenceValidationReport",
    "OriginScenarioBatch",
    "PsdcorrectionMethod",
    "RegionalCopulaModel",
    "ScenarioComponents",
    "ScenarioConstraintFlag",
    "ScenarioDownstreamContract",
    "ScenarioDraw",
    "ScenarioMemoryBudgetError",
    "ScenarioStability",
    "ScenarioStepDraw",
    "SpearmanDistanceDiagnostic",
    "StepMarginalQuantiles",
    "apply_scenario_physical_constraints",
    "assert_origin_within_memory_budget",
    "dependence_validation_report",
    "draw_correlated_uniforms",
    "eigenvalue_clip_psd",
    "estimate_copula_dependence",
    "frobenius_norm",
    "generate_origin_scenarios",
    "inverse_marginal_quantile",
    "is_positive_semidefinite",
    "scenario_batch_stability",
    "scenario_memory_estimate_bytes",
    "scenario_rng",
    "spearman_correlation",
    "spearman_correlation_matrix",
    "spearman_distance_diagnostic",
    "spearman_to_gaussian_correlation",
    "stream_scenarios_by_origin",
    "validate_and_repair_correlation",
]
