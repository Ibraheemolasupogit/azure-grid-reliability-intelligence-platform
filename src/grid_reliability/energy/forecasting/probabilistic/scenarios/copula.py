"""Gaussian copula correlation transforms and matrix validity (E04A §8.1)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from grid_reliability.energy.forecasting.probabilistic.scenarios.constants import (
    MATRIX_SYMMETRY_TOLERANCE,
    PSD_EIGENVALUE_FLOOR,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.contracts import (
    PsdcorrectionMethod,
)
from grid_reliability.energy.forecasting.probabilistic.scenarios.ranks import is_symmetric


class CopulaMatrixError(ValueError):
    """Raised when a copula correlation matrix fails validity checks."""


def spearman_to_gaussian_correlation(spearman_rho: float) -> float:
    """Map Spearman rho to Pearson correlation of Gaussian marginals."""

    clipped = max(-1.0 + 1e-12, min(1.0 - 1e-12, spearman_rho))
    return float(2.0 * math.sin(math.pi * clipped / 6.0))


def gaussian_copula_from_spearman(
    spearman: Sequence[Sequence[float]],
) -> tuple[tuple[float, ...], ...]:
    """Convert a Spearman matrix to the Gaussian copula correlation matrix."""

    size = len(spearman)
    matrix: list[list[float]] = []
    for i in range(size):
        if len(spearman[i]) != size:
            raise CopulaMatrixError("Spearman matrix must be square.")
        row: list[float] = []
        for j in range(size):
            if i == j:
                row.append(1.0)
            else:
                row.append(spearman_to_gaussian_correlation(spearman[i][j]))
        matrix.append(row)
    return tuple(tuple(item for item in row) for row in matrix)


def _symmetric_eigenvalues(matrix: Sequence[Sequence[float]]) -> tuple[float, ...]:
    """Real eigenvalues of a small symmetric matrix (orders 1-3 supported)."""

    size = len(matrix)
    if size == 1:
        return (float(matrix[0][0]),)
    if size == 2:
        a = matrix[0][0]
        b = matrix[0][1]
        c = matrix[1][1]
        trace = a + c
        det = a * c - b * b
        delta = max(trace * trace - 4.0 * det, 0.0)
        root = math.sqrt(delta)
        return ((trace + root) / 2.0, (trace - root) / 2.0)
    if size != 3:
        raise CopulaMatrixError(f"Unsupported copula order {size}; expected 3 variables.")
    m00, m01, m02 = matrix[0]
    _, m11, m12 = matrix[1]
    _, _, m22 = matrix[2]
    # Characteristic polynomial λ^3 - c2 λ^2 + c1 λ - c0 = 0
    c2 = m00 + m11 + m22
    c1 = m00 * m11 + m00 * m22 + m11 * m22 - m01 * m01 - m02 * m02 - m12 * m12
    c0 = (
        m00 * m11 * m22
        + 2.0 * m01 * m02 * m12
        - m00 * m12 * m12
        - m11 * m02 * m02
        - m22 * m01 * m01
    )
    p = c1 - c2 * c2 / 3.0
    q = 2.0 * c2 * c2 * c2 / 27.0 - c1 * c2 / 3.0 + c0
    if abs(p) < 1e-14:
        if abs(q) < 1e-14:
            return (c2 / 3.0, c2 / 3.0, c2 / 3.0)
        root = math.copysign(math.pow(abs(q), 1.0 / 3.0), q)
        return (-2.0 * root + c2 / 3.0, root + c2 / 3.0, root + c2 / 3.0)
    disc = (q / 2.0) ** 2 + (p / 3.0) ** 3
    if disc < 0.0:
        radius = math.sqrt(-((p / 3.0) ** 3))
        angle = math.acos(max(-1.0, min(1.0, -q / (2.0 * radius))))
        factor = 2.0 * math.pow(radius, 1.0 / 3.0)
        offsets = (0.0, 2.0 * math.pi, 4.0 * math.pi)
        return tuple(factor * math.cos((angle + offset) / 3.0) + c2 / 3.0 for offset in offsets)
    sqrt_disc = math.sqrt(disc)
    u = math.copysign(math.pow(abs(-q / 2.0 + sqrt_disc), 1.0 / 3.0), -q / 2.0 + sqrt_disc)
    v = math.copysign(math.pow(abs(-q / 2.0 - sqrt_disc), 1.0 / 3.0), -q / 2.0 - sqrt_disc)
    return (u + v + c2 / 3.0, -(u + v) / 2.0 + c2 / 3.0, -(u + v) / 2.0 + c2 / 3.0)


def is_positive_semidefinite(
    matrix: Sequence[Sequence[float]],
    *,
    tolerance: float = MATRIX_SYMMETRY_TOLERANCE,
) -> bool:
    if not is_symmetric(matrix, tolerance=tolerance):
        return False
    return all(eigen >= -tolerance for eigen in _symmetric_eigenvalues(matrix))


@dataclass(frozen=True)
class CopulaCorrelationMatrix:
    """Validated Gaussian copula correlation for demand, solar and wind."""

    spearman: tuple[tuple[float, ...], ...]
    correlation: tuple[tuple[float, ...], ...]
    sample_size: int
    psd_correction: PsdcorrectionMethod
    min_eigenvalue: float

    def cholesky_factor(self) -> tuple[tuple[float, ...], ...]:
        return cholesky_lower(self.correlation)


def eigenvalue_clip_psd(
    matrix: Sequence[Sequence[float]],
    *,
    floor: float = PSD_EIGENVALUE_FLOOR,
) -> tuple[tuple[float, ...], ...]:
    """Project a symmetric matrix to a correlation matrix via eigenvalue clipping.

    Documented E04B.5 repair when Spearman→Gaussian conversion is not PSD (E04A §8.1).
    """

    size = len(matrix)
    if size == 0:
        raise CopulaMatrixError("Matrix is empty.")
    repaired = _reconstruct_clipped(matrix, floor=floor)
    if is_positive_semidefinite(repaired):
        return repaired
    blend = 0.05
    identity = _identity_matrix(size)
    while blend <= 1.0 + MATRIX_SYMMETRY_TOLERANCE:
        mixed = _blend_to_correlation(matrix, identity, blend)
        candidate = _reconstruct_clipped(mixed, floor=floor)
        if is_positive_semidefinite(candidate):
            return candidate
        blend += 0.05
    raise CopulaMatrixError("PSD repair failed after identity blending.")


def _identity_matrix(size: int) -> tuple[tuple[float, ...], ...]:
    return tuple(
        tuple(1.0 if column == row else 0.0 for column in range(size)) for row in range(size)
    )


def _blend_to_correlation(
    matrix: Sequence[Sequence[float]],
    identity: Sequence[Sequence[float]],
    weight: float,
) -> tuple[tuple[float, ...], ...]:
    size = len(matrix)
    blended = [
        [(1.0 - weight) * matrix[i][j] + weight * identity[i][j] for j in range(size)]
        for i in range(size)
    ]
    correlation = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            denom = math.sqrt(blended[i][i] * blended[j][j])
            correlation[i][j] = blended[i][j] / denom if denom > 0.0 else (1.0 if i == j else 0.0)
    return tuple(tuple(row) for row in correlation)


def _reconstruct_clipped(
    matrix: Sequence[Sequence[float]],
    *,
    floor: float,
) -> tuple[tuple[float, ...], ...]:
    size = len(matrix)
    eigenvalues = _symmetric_eigenvalues(matrix)
    eigenvectors = _symmetric_eigenvectors(matrix, eigenvalues)
    clipped = tuple(max(floor, value) for value in eigenvalues)
    reconstructed = [[0.0] * size for _ in range(size)]
    for value, vector in zip(clipped, eigenvectors, strict=True):
        for i in range(size):
            for j in range(size):
                reconstructed[i][j] += value * vector[i] * vector[j]
    correlation = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            denom = math.sqrt(reconstructed[i][i] * reconstructed[j][j])
            if denom <= 0.0:
                correlation[i][j] = 1.0 if i == j else 0.0
            else:
                correlation[i][j] = reconstructed[i][j] / denom
    return tuple(tuple(row) for row in correlation)


def _symmetric_eigenvectors(
    matrix: Sequence[Sequence[float]],
    eigenvalues: Sequence[float],
) -> tuple[tuple[float, ...], ...]:
    size = len(matrix)
    identity = [[1.0 if i == j else 0.0 for j in range(size)] for i in range(size)]
    off_diag = [sum(abs(matrix[i][j]) for j in range(size) if j != i) for i in range(size)]
    if max(off_diag) <= MATRIX_SYMMETRY_TOLERANCE:
        return tuple(tuple(identity[index]) for index in range(size))
    return _jacobi_eigenvectors(matrix, eigenvalues)


def _jacobi_eigenvectors(
    matrix: Sequence[Sequence[float]],
    eigenvalues: Sequence[float],
) -> tuple[tuple[float, ...], ...]:
    del eigenvalues
    size = len(matrix)
    work = [list(row) for row in matrix]
    vectors = [[1.0 if i == j else 0.0 for j in range(size)] for i in range(size)]
    for _iteration in range(50):
        pivot = 0.0
        p = q = 0
        for i in range(size):
            for j in range(i + 1, size):
                if abs(work[i][j]) > pivot:
                    pivot = abs(work[i][j])
                    p, q = i, j
        if pivot <= MATRIX_SYMMETRY_TOLERANCE:
            break
        phi = 0.5 * math.atan2(2.0 * work[p][q], work[q][q] - work[p][p])
        cos_t = math.cos(phi)
        sin_t = math.sin(phi)
        for k in range(size):
            app = work[k][p]
            aqq = work[k][q]
            work[k][p] = cos_t * app - sin_t * aqq
            work[k][q] = sin_t * app + cos_t * aqq
            app = work[p][k]
            aqq = work[q][k]
            work[p][k] = cos_t * app - sin_t * aqq
            work[q][k] = sin_t * app + cos_t * aqq
        work[p][p] = (
            cos_t * cos_t * work[p][p]
            + sin_t * sin_t * work[q][q]
            - 2.0 * sin_t * cos_t * work[p][q]
        )
        work[q][q] = (
            sin_t * sin_t * work[p][p]
            + cos_t * cos_t * work[q][q]
            + 2.0 * sin_t * cos_t * work[p][q]
        )
        work[p][q] = work[q][p] = 0.0
        for k in range(size):
            app = vectors[k][p]
            aqq = vectors[k][q]
            vectors[k][p] = cos_t * app - sin_t * aqq
            vectors[k][q] = sin_t * app + cos_t * aqq
    return tuple(tuple(vectors[index]) for index in range(size))


def validate_and_repair_correlation(
    spearman: Sequence[Sequence[float]],
    *,
    sample_size: int,
) -> CopulaCorrelationMatrix:
    """Build a copula matrix, repairing non-PSD estimates via eigenvalue clipping."""

    if len(spearman) != 3:
        raise CopulaMatrixError("Copula supports exactly three variables (demand, solar, wind).")
    raw = gaussian_copula_from_spearman(spearman)
    eigenvalues = _symmetric_eigenvalues(raw)
    min_eigen = min(eigenvalues)
    correction = PsdcorrectionMethod.NONE
    correlation = raw
    if not is_positive_semidefinite(raw):
        correlation = eigenvalue_clip_psd(raw)
        correction = PsdcorrectionMethod.EIGENVALUE_CLIP
        eigenvalues = _symmetric_eigenvalues(correlation)
        min_eigen = min(eigenvalues)
        if not is_positive_semidefinite(correlation):
            raise CopulaMatrixError("PSD repair failed.")
    return CopulaCorrelationMatrix(
        tuple(tuple(row) for row in spearman),
        correlation,
        sample_size,
        correction,
        float(min_eigen),
    )


def cholesky_lower(matrix: Sequence[Sequence[float]]) -> tuple[tuple[float, ...], ...]:
    """Lower Cholesky factor for a positive definite correlation matrix."""

    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            total = matrix[i][j]
            for k in range(j):
                total -= lower[i][k] * lower[j][k]
            if i == j:
                if total <= MATRIX_SYMMETRY_TOLERANCE:
                    raise CopulaMatrixError("Matrix is not positive definite.")
                lower[i][j] = math.sqrt(total)
            else:
                if lower[j][j] == 0.0:
                    raise CopulaMatrixError("Cholesky failed on singular pivot.")
                lower[i][j] = total / lower[j][j]
    return tuple(tuple(row) for row in lower)


def matrix_vector_multiply(
    matrix: Sequence[Sequence[float]],
    vector: Sequence[float],
) -> tuple[float, ...]:
    return tuple(
        math.fsum(matrix[i][j] * vector[j] for j in range(len(vector))) for i in range(len(matrix))
    )


def standard_normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def standard_normal_ppf(probability: float) -> float:
    """Inverse normal CDF (Acklam rational approximation)."""

    if not 0.0 < probability < 1.0:
        raise ValueError("probability must lie strictly in (0, 1).")
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.559698647897240e02,
        6.784233772364787e01,
        -1.305529357740813e00,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580655365e-01,
        -2.400758277161838e00,
        -2.549407539901731e00,
        4.374664141464968e00,
        2.938163982142386e00,
    )
    d = (
        7.784695709041462e-03,
        3.222529398464103e-01,
        2.445066137726943e00,
        3.754408661907416e00,
    )
    plow = 0.02425
    if probability < plow:
        q = math.sqrt(-2.0 * math.log(probability))
        numerator = ((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]
        denominator = (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        return numerator / denominator
    if probability > 1.0 - plow:
        q = math.sqrt(-2.0 * math.log(1.0 - probability))
        numerator = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        denominator = (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        return numerator / denominator
    q = probability - 0.5
    r = q * q
    numerator = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
    denominator = ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0
    return numerator / denominator
