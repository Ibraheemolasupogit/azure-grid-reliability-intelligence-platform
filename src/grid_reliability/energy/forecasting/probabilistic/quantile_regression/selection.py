"""Certified-candidate selection audit types and reference-grid reporting (E04B.4)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_PENALTIES,
)

REFERENCE_FIXTURE_GRID: tuple[tuple[str, int], ...] = (
    ("linear_2d", 1),
    ("skew_1d", 2),
    ("moderate_2d", 4),
)
REFERENCE_FIXTURE_GRID_CELL_COUNT = (
    len(REFERENCE_FIXTURE_GRID) * len(APPROVED_QUANTILE_LEVELS) * len(QRIDGE_PENALTIES)
)
VALID_FIXTURE_FAILURE_KINDS = frozenset(
    {"solver_failure", "stationarity_rejection", "no_certified_candidate"}
)
VALID_CANDIDATE_REJECTION_REASONS = frozenset(
    {
        "solver_did_not_converge",
        "non_finite_parameters",
        "stationarity_exceeds_provisional_atol",
    }
)


@dataclass(frozen=True)
class QRidgeCandidateRecord:
    """One production-candidate solve attempt (not an offline verification reference)."""

    solver: str
    initialization: str
    converged: bool
    iterations: int
    solver_message: str
    objective: float | None
    stationarity_norm: float | None
    accepted: bool
    rejection_reason: str | None


@dataclass(frozen=True)
class QRidgeSelectionAudit:
    attempts: tuple[QRidgeCandidateRecord, ...]
    selected_index: int | None

    @property
    def accepted_count(self) -> int:
        return sum(1 for item in self.attempts if item.accepted)

    def selected(self) -> QRidgeCandidateRecord | None:
        if self.selected_index is None:
            return None
        return self.attempts[self.selected_index]


@dataclass(frozen=True)
class FixtureGridCellOutcome:
    fixture_id: str
    tau: float
    penalty: float
    accepted: bool
    failure_kind: str | None


@dataclass(frozen=True)
class FixtureGridCertificationSummary:
    cells: tuple[FixtureGridCellOutcome, ...]
    accepted: int
    rejected_solver_failure: int
    rejected_stationarity_only: int
    rejected_no_certified_candidate: int

    @property
    def total(self) -> int:
        return len(self.cells)


def _fixture_data(fixture_id: str, seed: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    rng = np.random.default_rng(seed)
    if fixture_id == "linear_2d":
        design = rng.normal(size=(50, 2))
        targets = 1.5 * design[:, 0] - 0.75 * design[:, 1] + rng.normal(scale=0.2, size=50) + 3.0
    elif fixture_id == "skew_1d":
        design = rng.normal(size=(60, 1)) * 0.5
        targets = rng.exponential(scale=2.0, size=60) + 0.3 * design[:, 0]
    else:
        design = rng.normal(size=(70, 2))
        targets = design[:, 0] + 0.5 * design[:, 1] + rng.normal(scale=0.35, size=70) + 1.0
    return design, targets


def assert_reference_fixture_grid_contract(summary: FixtureGridCertificationSummary) -> None:
    """Partition and uniqueness checks for the 63-cell reference grid (counts are not fixed)."""

    if summary.total != REFERENCE_FIXTURE_GRID_CELL_COUNT:
        raise AssertionError(
            f"expected {REFERENCE_FIXTURE_GRID_CELL_COUNT} cells, got {summary.total}"
        )
    keys = {(cell.fixture_id, cell.tau, cell.penalty) for cell in summary.cells}
    if len(keys) != REFERENCE_FIXTURE_GRID_CELL_COUNT:
        raise AssertionError("duplicate or missing fixture grid cells")
    partition = (
        summary.accepted
        + summary.rejected_solver_failure
        + summary.rejected_stationarity_only
        + summary.rejected_no_certified_candidate
    )
    if partition != summary.total:
        raise AssertionError("fixture grid outcome counts do not partition the cells")
    for cell in summary.cells:
        if cell.accepted:
            if cell.failure_kind is not None:
                raise AssertionError("accepted cell must not carry a failure_kind")
        elif cell.failure_kind not in VALID_FIXTURE_FAILURE_KINDS:
            raise AssertionError(f"invalid failure_kind {cell.failure_kind!r}")


def summarize_reference_fixture_grid() -> FixtureGridCertificationSummary:
    """Classify all 63 reference tau-lambda cells using the production candidate search."""

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.ridge_fit import (
        certified_candidate_search,
    )

    cells: list[FixtureGridCellOutcome] = []
    for fixture_id, seed in REFERENCE_FIXTURE_GRID:
        design, targets = _fixture_data(fixture_id, seed)
        for tau in APPROVED_QUANTILE_LEVELS:
            for penalty in QRIDGE_PENALTIES:
                result, _optimality, audit = certified_candidate_search(
                    design, targets, tau=tau, penalty=penalty
                )
                if result is not None and audit.selected_index is not None:
                    cells.append(FixtureGridCellOutcome(fixture_id, tau, penalty, True, None))
                    continue
                solver_failed = all(not item.converged for item in audit.attempts)
                stationarity_only = any(
                    item.converged
                    and item.rejection_reason == "stationarity_exceeds_provisional_atol"
                    for item in audit.attempts
                ) and not any(item.accepted for item in audit.attempts)
                kind = "solver_failure" if solver_failed else "no_certified_candidate"
                if stationarity_only and not solver_failed:
                    kind = "stationarity_rejection"
                cells.append(FixtureGridCellOutcome(fixture_id, tau, penalty, False, kind))
    accepted = sum(1 for cell in cells if cell.accepted)
    rejected_solver = sum(1 for cell in cells if cell.failure_kind == "solver_failure")
    rejected_stat = sum(1 for cell in cells if cell.failure_kind == "stationarity_rejection")
    rejected_none = sum(1 for cell in cells if cell.failure_kind == "no_certified_candidate")
    return FixtureGridCertificationSummary(
        tuple(cells), accepted, rejected_solver, rejected_stat, rejected_none
    )
