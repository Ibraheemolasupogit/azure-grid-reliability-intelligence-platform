"""Predeclared ridge quantile regression grids (E04A §7.3)."""

from __future__ import annotations

# ≤3 penalties per τ per task (matches E03B ridge magnitude span, coarsened).
QRIDGE_PENALTIES: tuple[float, ...] = (0.01, 1.0, 10.0)

QRIDGE_MAX_ITERATIONS = 2_000
QRIDGE_ABS_TOL = 1e-8
QRIDGE_GTOL = 1e-6
# L-BFGS-B success is necessary but not sufficient for non-smooth pinball + ridge.
# Stationarity certificate (optimality.stationarity_diagnostic):
# hypot(|dL/db|, ||dL/dw||_2) on column-standardised X; ridge on w only; intercept free.
# After bounded subgradient LS fix: certified SLSQP cells on reference fixtures peak
# near 2.2e-2 (n 50-70, p 1-2). atol 2.5e-2 is unchanged; fail-closed above that.
QRIDGE_STATIONARITY_ATOL = 2.5e-2
# Independent SLSQP / grid references on small synthetics (verification only).
QRIDGE_REFERENCE_OBJECTIVE_GAP_ATOL = 6e-4

# L-BFGS-B on pinball + L2; intercept is explicit and **not** penalised.
QRIDGE_SOLVER = "L-BFGS-B"
# Production certified-candidate pool (owner-approved E04B.4); not a verification reference.
QRIDGE_PRODUCTION_CERTIFIED_SLSQP = "SLSQP"
QRIDGE_INIT_MEDIAN = "median_intercept_zero_weights"
QRIDGE_INIT_OLS = "ols_weights_median_intercept"

# Memory (E04B.4 -> E04B.6): fits use O(n*p) design; stationarity LS is (p+1) x n_free rows
# (one row per nonzero residual slope plus ridge on w), not dense n*n. Brute verification
# grids are test-only. Week-ahead runner scale and chunking remain E04B.5/E04B.6 (see R-57).
