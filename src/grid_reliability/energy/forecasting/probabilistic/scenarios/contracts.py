"""Downstream scenario export labelling (E04A §2.5, §8.4-8.5)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

JOINT_TRAJECTORY_NOT_MODELED = "JOINT_TRAJECTORY_NOT_MODELED"
STOCHASTIC_OPT_NOT_APPROVED = "STOCHASTIC_OPT_NOT_APPROVED"


class ScenarioStability(StrEnum):
    """Batch stability diagnostic (E04A §8.2); report-only."""

    SCENARIO_STABLE = "SCENARIO_STABLE"
    SCENARIO_UNSTABLE = "SCENARIO_UNSTABLE"
    INSUFFICIENT_BATCHES = "INSUFFICIENT_BATCHES"


class PsdcorrectionMethod(StrEnum):
    """Documented positive-semidefinite repair for estimated copula correlations."""

    NONE = "NONE"
    EIGENVALUE_CLIP = "EIGENVALUE_CLIP"


@dataclass(frozen=True)
class ScenarioDownstreamContract:
    """Mandatory labels on scenario exports until controlled validation passes."""

    joint_trajectory_label: str = JOINT_TRAJECTORY_NOT_MODELED
    dependence_validation_passed: bool = False
    stochastic_optimisation_label: str = STOCHASTIC_OPT_NOT_APPROVED

    def to_manifest(self) -> dict[str, object]:
        return {
            "joint_trajectory_label": self.joint_trajectory_label,
            "dependence_validation_passed": self.dependence_validation_passed,
            "stochastic_optimisation_label": self.stochastic_optimisation_label,
        }


DEFAULT_SCENARIO_DOWNSTREAM = ScenarioDownstreamContract()
