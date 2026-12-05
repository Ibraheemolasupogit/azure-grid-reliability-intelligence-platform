"""Ridge (L2) quantile regression via pinball loss — forecasting extras only."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray
from scipy import optimize

from grid_reliability.energy.forecasting.probabilistic.contracts import APPROVED_QUANTILE_LEVELS
from grid_reliability.energy.forecasting.probabilistic.metrics import mean_pinball
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_ABS_TOL,
    QRIDGE_GTOL,
    QRIDGE_INIT_MEDIAN,
    QRIDGE_INIT_OLS,
    QRIDGE_MAX_ITERATIONS,
    QRIDGE_PENALTIES,
    QRIDGE_PRODUCTION_CERTIFIED_SLSQP,
    QRIDGE_SOLVER,
    QRIDGE_STATIONARITY_ATOL,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.objective import (
    batch_mean_pinball,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.selection import (
    QRidgeCandidateRecord,
    QRidgeSelectionAudit,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.optimality import (
        QRidgeOptimalityDiagnostic,
    )


class QuantileRegressionOptimizationError(RuntimeError):
    """Optimisation did not converge or produced non-finite parameters."""


@dataclass(frozen=True)
class QRidgeConvergenceDiagnostic:
    tau: float
    penalty: float
    success: bool
    iterations: int
    message: str
    final_objective: float
    training_mean_pinball: float
    stationarity_norm: float
    intercept_subgradient_violation: float
    coefficient_subgradient_norm: float
    selected_solver: str
    selected_initialization: str


@dataclass(frozen=True)
class RidgeQuantileModel:
    tau: float
    penalty: float
    coefficients: tuple[float, ...]
    intercept: float
    feature_means: tuple[float, ...]
    feature_stds: tuple[float, ...]
    diagnostic: QRidgeConvergenceDiagnostic
    selection_audit: QRidgeSelectionAudit

    def predict_one(self, features: Sequence[float]) -> float:
        if len(features) != len(self.coefficients):
            raise ValueError("feature dimension mismatch.")
        triples = zip(features, self.feature_means, self.feature_stds, strict=True)
        scaled = [(float(value) - mean) / std for value, mean, std in triples]
        linear = sum(coef * value for coef, value in zip(self.coefficients, scaled, strict=True))
        return float(linear + self.intercept)


def _standardise_design(
    x: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    means = np.mean(x, axis=0)
    stds = np.std(x, axis=0, ddof=0)
    stds = np.where(stds < 1e-12, 1.0, stds)
    xs = (x - means) / stds
    return xs, means, stds


def _fit_intercept_only_ridge_quantile(
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
    means: NDArray[np.float64],
    stds: NDArray[np.float64],
) -> RidgeQuantileModel:
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.optimality import (
        best_intercept_pinball,
        stationarity_diagnostic,
    )

    intercept, objective = best_intercept_pinball(targets, tau=tau)
    params = np.array([intercept], dtype=np.float64)
    empty_design = np.zeros((len(targets), 0), dtype=np.float64)
    optimality = stationarity_diagnostic(params, empty_design, targets, tau=tau, penalty=penalty)
    if optimality.stationarity_norm > QRIDGE_STATIONARITY_ATOL:
        raise QuantileRegressionOptimizationError(
            "Intercept-only ridge QR stationarity check failed "
            f"(‖g‖={optimality.stationarity_norm:.3g})."
        )
    train_pinball = batch_mean_pinball((targets - intercept).tolist(), tau)
    intercept_record = QRidgeCandidateRecord(
        "intercept_exact",
        QRIDGE_INIT_MEDIAN,
        True,
        0,
        "intercept_only_exact",
        objective + 0.5 * penalty * 0.0,
        optimality.stationarity_norm,
        True,
        None,
    )
    audit = QRidgeSelectionAudit((intercept_record,), 0)
    diagnostic = QRidgeConvergenceDiagnostic(
        tau=tau,
        penalty=penalty,
        success=True,
        iterations=0,
        message="intercept_only_exact",
        final_objective=objective + 0.5 * penalty * 0.0,
        training_mean_pinball=train_pinball,
        stationarity_norm=optimality.stationarity_norm,
        intercept_subgradient_violation=optimality.intercept_subgradient_violation,
        coefficient_subgradient_norm=optimality.coefficient_subgradient_norm,
        selected_solver="intercept_exact",
        selected_initialization=QRIDGE_INIT_MEDIAN,
    )
    return RidgeQuantileModel(
        tau=tau,
        penalty=penalty,
        coefficients=(),
        intercept=float(intercept),
        feature_means=tuple(float(value) for value in means),
        feature_stds=tuple(float(value) for value in stds),
        diagnostic=diagnostic,
        selection_audit=audit,
    )


def _initial_parameter_guesses(
    x: NDArray[np.float64],
    y: NDArray[np.float64],
) -> tuple[NDArray[np.float64], ...]:
    n_features = x.shape[1]
    median = np.zeros(n_features + 1, dtype=np.float64)
    median[-1] = float(np.median(y))
    guesses: list[NDArray[np.float64]] = [median]
    if n_features and x.shape[0] > n_features:
        coefficients, _, _, _ = np.linalg.lstsq(x, y, rcond=None)
        ols = np.zeros(n_features + 1, dtype=np.float64)
        ols[:-1] = coefficients
        ols[-1] = float(np.median(y - x @ coefficients))
        guesses.append(ols)
    return tuple(guesses)


def _minimize_pinball_ridge(
    x0: NDArray[np.float64],
    x: NDArray[np.float64],
    y: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> optimize.OptimizeResult:
    return optimize.minimize(
        _pinball_ridge_loss,
        x0,
        args=(x, y, tau, penalty),
        method=QRIDGE_SOLVER,
        options={
            "maxiter": QRIDGE_MAX_ITERATIONS,
            "ftol": QRIDGE_ABS_TOL,
            "gtol": QRIDGE_GTOL,
        },
    )


def _pinball_ridge_loss(
    params: NDArray[np.float64],
    x: NDArray[np.float64],
    y: NDArray[np.float64],
    tau: float,
    penalty: float,
) -> float:
    weights = params[:-1]
    intercept = params[-1]
    residuals = y - x @ weights - intercept
    pinball = float(np.mean(np.maximum(tau * residuals, (tau - 1.0) * residuals)))
    ridge = 0.5 * penalty * float(np.dot(weights, weights))
    return pinball + ridge


def _record_candidate_attempt(
    *,
    solver: str,
    initialization: str,
    result: optimize.OptimizeResult,
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    tau: float,
    penalty: float,
) -> tuple[QRidgeCandidateRecord, QRidgeOptimalityDiagnostic | None]:
    from grid_reliability.energy.forecasting.probabilistic.quantile_regression.optimality import (
        QRidgeOptimalityDiagnostic,
        stationarity_diagnostic,
    )

    if not result.success:
        return (
            QRidgeCandidateRecord(
                solver,
                initialization,
                False,
                int(result.nit),
                str(result.message),
                None,
                None,
                False,
                "solver_did_not_converge",
            ),
            None,
        )
    if not np.all(np.isfinite(result.x)):
        return (
            QRidgeCandidateRecord(
                solver,
                initialization,
                False,
                int(result.nit),
                str(result.message),
                None,
                None,
                False,
                "non_finite_parameters",
            ),
            None,
        )
    optimality = stationarity_diagnostic(result.x, design, targets, tau=tau, penalty=penalty)
    objective = float(result.fun)
    if optimality.stationarity_norm > QRIDGE_STATIONARITY_ATOL:
        return (
            QRidgeCandidateRecord(
                solver,
                initialization,
                True,
                int(result.nit),
                str(result.message),
                objective,
                optimality.stationarity_norm,
                False,
                "stationarity_exceeds_provisional_atol",
            ),
            optimality,
        )
    return (
        QRidgeCandidateRecord(
            solver,
            initialization,
            True,
            int(result.nit),
            str(result.message),
            objective,
            optimality.stationarity_norm,
            True,
            None,
        ),
        optimality,
    )


def certified_candidate_search(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> tuple[
    optimize.OptimizeResult | None,
    QRidgeOptimalityDiagnostic | None,
    QRidgeSelectionAudit,
]:
    """Production pool: L-BFGS-B multistart plus certified SLSQP; min objective among accepted."""

    x, _, _ = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    if x.shape[1] == 0:
        raise ValueError("use fit_ridge_quantile for intercept-only design.")

    attempts: list[QRidgeCandidateRecord] = []
    certified: list[tuple[float, int, optimize.OptimizeResult, QRidgeOptimalityDiagnostic]] = []

    for index, guess in enumerate(_initial_parameter_guesses(x, y)):
        init_label = QRIDGE_INIT_MEDIAN if index == 0 else QRIDGE_INIT_OLS
        result = _minimize_pinball_ridge(guess, x, y, tau=tau, penalty=penalty)
        record, optimality = _record_candidate_attempt(
            solver=QRIDGE_SOLVER,
            initialization=init_label,
            result=result,
            design=design,
            targets=targets,
            tau=tau,
            penalty=penalty,
        )
        attempts.append(record)
        if record.accepted and optimality is not None and record.objective is not None:
            certified.append((record.objective, len(attempts) - 1, result, optimality))

    median_start = _initial_parameter_guesses(x, y)[0]
    slsqp_result = optimize.minimize(
        _pinball_ridge_loss,
        median_start,
        args=(x, y, tau, penalty),
        method=QRIDGE_PRODUCTION_CERTIFIED_SLSQP,
        options={"maxiter": 500, "ftol": 1e-12},
    )
    slsqp_record, slsqp_optimality = _record_candidate_attempt(
        solver=QRIDGE_PRODUCTION_CERTIFIED_SLSQP,
        initialization=QRIDGE_INIT_MEDIAN,
        result=slsqp_result,
        design=design,
        targets=targets,
        tau=tau,
        penalty=penalty,
    )
    attempts.append(slsqp_record)
    if (
        slsqp_record.accepted
        and slsqp_optimality is not None
        and slsqp_record.objective is not None
    ):
        certified.append(
            (slsqp_record.objective, len(attempts) - 1, slsqp_result, slsqp_optimality)
        )

    selected_index: int | None = None
    best_result: optimize.OptimizeResult | None = None
    best_optimality: QRidgeOptimalityDiagnostic | None = None
    if certified:
        certified.sort(key=lambda item: item[0])
        _, selected_index, best_result, best_optimality = certified[0]
    return best_result, best_optimality, QRidgeSelectionAudit(tuple(attempts), selected_index)


def fit_ridge_quantile(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalty: float,
) -> RidgeQuantileModel:
    """Fit one τ with L2-regularised pinball loss; fail closed on bad optimisation."""

    if design.ndim != 2 or design.shape[0] != targets.shape[0]:
        raise ValueError("design and targets must align on row count.")
    if design.shape[0] < 2:
        raise ValueError("At least two training rows are required.")
    if not 0.0 < tau < 1.0:
        raise ValueError("tau must lie strictly between 0 and 1.")
    if penalty < 0.0:
        raise ValueError("penalty must be non-negative.")

    x, means, stds = _standardise_design(np.asarray(design, dtype=np.float64))
    y = np.asarray(targets, dtype=np.float64)
    n_features = x.shape[1]

    if n_features == 0:
        return _fit_intercept_only_ridge_quantile(
            y,
            tau=tau,
            penalty=penalty,
            means=means,
            stds=stds,
        )

    result, optimality, audit = certified_candidate_search(
        design, targets, tau=tau, penalty=penalty
    )
    if result is None or optimality is None or audit.selected() is None:
        last = audit.attempts[-1].solver_message if audit.attempts else "no attempt"
        raise QuantileRegressionOptimizationError(
            "Ridge QR failed: no certified production candidate "
            f"(tau={tau}, penalty={penalty}): {last}"
        )
    selected = audit.selected()
    assert selected is not None

    weights = result.x[:-1]
    intercept = float(result.x[-1])
    predictions = x @ weights + intercept
    train_pinball = batch_mean_pinball((y - predictions).tolist(), tau)

    diagnostic = QRidgeConvergenceDiagnostic(
        tau=tau,
        penalty=penalty,
        success=bool(result.success),
        iterations=int(result.nit),
        message=str(result.message),
        final_objective=float(result.fun),
        training_mean_pinball=train_pinball,
        stationarity_norm=optimality.stationarity_norm,
        intercept_subgradient_violation=optimality.intercept_subgradient_violation,
        coefficient_subgradient_norm=optimality.coefficient_subgradient_norm,
        selected_solver=selected.solver,
        selected_initialization=selected.initialization,
    )
    return RidgeQuantileModel(
        tau=tau,
        penalty=penalty,
        coefficients=tuple(float(value) for value in weights),
        intercept=intercept,
        feature_means=tuple(float(value) for value in means),
        feature_stds=tuple(float(value) for value in stds),
        diagnostic=diagnostic,
        selection_audit=audit,
    )


def fit_ridge_quantile_penalty_candidates(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    tau: float,
    penalties: Sequence[float] = QRIDGE_PENALTIES,
) -> tuple[RidgeQuantileModel, ...]:
    """Fit each predeclared penalty for one τ (selection deferred to E04B.6)."""

    if len(penalties) > 3:
        raise ValueError("At most three penalties per tau are permitted (E04A §7.3).")
    return tuple(
        fit_ridge_quantile(design, targets, tau=tau, penalty=float(penalty))
        for penalty in penalties
    )


def fit_ridge_quantile_surface(
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    penalty: float,
) -> tuple[RidgeQuantileModel, ...]:
    """Fit all approved τ levels at a single explicit penalty value."""

    return tuple(
        fit_ridge_quantile(design, targets, tau=tau, penalty=penalty)
        for tau in APPROVED_QUANTILE_LEVELS
    )


def predict_quantiles_from_models(
    models: Sequence[RidgeQuantileModel],
    features: Sequence[float],
) -> tuple[float, ...]:
    """Marginal quantiles for one feature vector, model order = APPROVED_QUANTILE_LEVELS."""

    if len(models) != len(APPROVED_QUANTILE_LEVELS):
        raise ValueError("models must cover APPROVED_QUANTILE_LEVELS.")
    return tuple(model.predict_one(features) for model in models)


def evaluate_surface_pinball(
    models: Sequence[RidgeQuantileModel],
    design: NDArray[np.float64],
    targets: NDArray[np.float64],
) -> dict[float, float]:
    """Mean pinball per τ on a hold-out matrix (leakage-safe caller responsibility)."""

    y = np.asarray(targets, dtype=np.float64)
    out: dict[float, float] = {}
    for model in models:
        preds = np.array([model.predict_one(row) for row in design], dtype=np.float64)
        out[model.tau] = mean_pinball(y.tolist(), preds.tolist(), model.tau)
    return out
