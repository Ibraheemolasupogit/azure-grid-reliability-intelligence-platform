"""Ridge quantile regression (E04B.4).

Core utilities (isotonic correction, intervals, leakage checks) are importable without
forecasting extras. Optimisation lives in :mod:`ridge_fit` (NumPy / SciPy).
"""

from grid_reliability.energy.forecasting.probabilistic.quantile_regression.constants import (
    QRIDGE_MAX_ITERATIONS,
    QRIDGE_PENALTIES,
    QRIDGE_SOLVER,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.crossing import (
    QuantileCrossingReport,
    count_quantile_crossings,
    detect_and_correct_crossings,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.intervals import (
    central_intervals_from_quantiles,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.isotonic import (
    isotonic_correct_quantiles,
)
from grid_reliability.energy.forecasting.probabilistic.quantile_regression.training import (
    QRTrainingLeakageError,
    QRTrainingRow,
    assert_training_rows_leakage_safe,
    filter_leakage_safe_training_rows,
)

__all__ = [
    "QRIDGE_MAX_ITERATIONS",
    "QRIDGE_PENALTIES",
    "QRIDGE_SOLVER",
    "QRTrainingLeakageError",
    "QRTrainingRow",
    "QuantileCrossingReport",
    "assert_training_rows_leakage_safe",
    "central_intervals_from_quantiles",
    "count_quantile_crossings",
    "detect_and_correct_crossings",
    "filter_leakage_safe_training_rows",
    "isotonic_correct_quantiles",
]
