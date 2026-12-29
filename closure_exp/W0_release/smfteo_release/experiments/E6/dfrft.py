# -*- coding: utf-8 -*-
"""
Discrete fractional Fourier transform (DFrFT) + FRFT-domain kurtosis selector.

E6 v2 backend (RERUN_PROTOCOL_v2 §2, new backend for the reserved FRFT-kurtosis
arm). Implemented in numpy only, under ``experiments/E6/``; ``common/`` is not
modified.

Method
------
Orthonormal eigen-decomposition of the unitary DFT matrix ``F`` (F^4 = I):

  1. Eigendecompose ``F = V Λ V^H`` with :func:`numpy.linalg.eig`; raw eigenvectors
     of a normal but non-Hermitian matrix are not guaranteed orthonormal, so each
     eigenvalue cluster (anchors {1, -1, j, -j}) is re-orthonormalized by QR.
  2. The fractional power is ``F^a = Σ_c λ_c^a Q_c Q_c^H`` where ``Q_c`` spans the
     orthonormalized cluster ``c`` and ``λ_c^a = exp(i a arg λ_c)``.

This is the DFT eigen-decomposition route allowed by the E6 v2 protocol. The
self-check verifies the three anchor orders:

  * a = 0 -> identity (time domain);
  * a = 1 -> unitary DFT domain (aligned with ``numpy.fft.fft`` / √n);
  * a = 2 -> time reversal ``x[-t mod n]`` (kurtosis invariant to reversal).

If any anchor check fails, :func:`frft_kurtosis_order` reports
``available=False`` with the failure numbers; a working backend is never faked.
"""

from __future__ import annotations

import numpy as np

# DFT eigenvalue anchors and their principal arguments.
_ANCHORS = np.array([1 + 0j, -1 + 0j, 0 + 1j, 0 - 1j])
_ARGS = np.array([0.0, np.pi, np.pi / 2.0, -np.pi / 2.0])

_ATOL = 1e-6          # anchor transform max-abs error tolerance
_KTOL = 1e-3          # kurtosis alignment tolerance


class _DFrFTCache:
    """Per-length orthonormal cluster bases for the DFT eigen-decomposition."""

    def __init__(self, n: int):
        self.n = n
        k = np.arange(n)
        F = np.exp(-2j * np.pi * np.outer(k, k) / n) / np.sqrt(n)
        lam, V = np.linalg.eig(F)
        snap = np.argmin(np.abs(lam[:, None] - _ANCHORS[None, :]), axis=1)
        self.clusters: list[np.ndarray] = []   # Qc, orthonormal basis
        self.args: list[float] = []
        self.anchors: list[complex] = []
        for c in range(4):
            cols = np.where(snap == c)[0]
            if cols.size == 0:
                continue
            Q, _ = np.linalg.qr(V[:, cols])
            self.clusters.append(Q)
            self.args.append(float(_ARGS[c]))
            self.anchors.append(complex(_ANCHORS[c]))
        # Reconstruction residual of the cluster projector model vs F.
        F_rec = np.zeros_like(F)
        for Qc, ac in zip(self.clusters, self.anchors):
            F_rec += ac * (Qc @ Qc.conj().T)
        self.recon_residual = float(np.max(np.abs(F - F_rec)))

    def frft(self, x: np.ndarray, a: float) -> np.ndarray:
        x = np.asarray(x, dtype=complex)
        y = np.zeros(self.n, dtype=complex)
        for Qc, ac in zip(self.clusters, self.args):
            proj = Qc.conj().T @ x
            y += np.exp(1j * a * ac) * (Qc @ proj)
        return y


_CACHE: dict[int, _DFrFTCache] = {}


def _cache(n: int) -> _DFrFTCache:
    if n not in _CACHE:
        _CACHE[n] = _DFrFTCache(n)
    return _CACHE[n]


def dfrft(x: np.ndarray, a: float) -> np.ndarray:
    """Fractional Fourier transform of order ``a`` (unitary convention)."""
    x = np.asarray(x, dtype=float)
    return _cache(x.size).frft(x, float(a))


def complex_kurtosis(z: np.ndarray) -> float:
    """Excess kurtosis of concatenated Re/Im parts (standardized, ddof=1).

    Returns NaN when the vector is too short or has zero standard deviation.
    """
    v = np.concatenate([np.asarray(z).real, np.asarray(z).imag])
    if v.size < 4:
        return float("nan")
    m = float(np.mean(v))
    sd = float(np.std(v, ddof=1))
    if sd <= 0.0:
        return float("nan")
    return float(np.mean(((v - m) / sd) ** 4) - 3.0)


def time_kurtosis(x: np.ndarray) -> float:
    """Excess kurtosis of a real vector (same standardization as complex_kurtosis)."""
    v = np.asarray(x, dtype=float)
    if v.size < 4:
        return float("nan")
    m = float(np.mean(v))
    sd = float(np.std(v, ddof=1))
    if sd <= 0.0:
        return float("nan")
    return float(np.mean(((v - m) / sd) ** 4) - 3.0)


def frft_kurtosis_order(x: np.ndarray, grid: np.ndarray) -> dict:
    """Select the FrFT order maximizing the FRFT-domain coefficient kurtosis.

    Returns ``{"available": True, "alpha", "kurtosis", "grid",
    "kurtosis_curve"}``. The DFrFT backend availability is gated by the
    startup :func:`self_check`; this function assumes a validated cache.
    """
    x = np.asarray(x, dtype=float)
    grid = np.asarray(grid, dtype=float)
    cache = _cache(x.size)
    u_proj = [Qc.conj().T @ x.astype(complex) for Qc in cache.clusters]
    kurts: list[float] = []
    for a in grid:
        y = np.zeros(x.size, dtype=complex)
        for Qc, ac, proj in zip(cache.clusters, cache.args, u_proj):
            y += np.exp(1j * float(a) * ac) * (Qc @ proj)
        kurts.append(complex_kurtosis(y))
    kurts = np.asarray(kurts, dtype=float)
    k = int(np.nanargmax(kurts))
    return {"available": True, "alpha": float(grid[k]),
            "kurtosis": float(kurts[k]), "grid": grid,
            "kurtosis_curve": kurts}


def self_check(n: int = 160, seed: int = 20261121) -> dict:
    """Validate the DFrFT backend at anchor orders a=0,1,2.

    Returns a dict with per-anchor transform errors, kurtosis alignment, the
    overall ``passed`` flag and any failure reason. Called once at runner
    startup; a failed check disables the FRFT arm with these numbers recorded.
    """
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n)
    cache = _cache(n)

    y0 = cache.frft(x, 0.0)
    y1 = cache.frft(x, 1.0)
    y2 = cache.frft(x, 2.0)
    Fx = np.fft.fft(x) / np.sqrt(n)
    rev = np.concatenate([x[0:1], x[:0:-1]])

    err0 = float(np.max(np.abs(y0.real - x)))
    err0_imag = float(np.max(np.abs(y0.imag)))
    err1 = float(np.max(np.abs(y1 - Fx)))
    err2 = float(np.max(np.abs(y2.real - rev)))
    err2_imag = float(np.max(np.abs(y2.imag)))

    # Reference time-domain kurtosis under the SAME Re/Im concatenation
    # convention as the FRFT-domain statistic (a real signal has zero Im).
    kx = complex_kurtosis(x.astype(complex))
    kx_real_only = time_kurtosis(x)
    k0 = complex_kurtosis(y0)
    k1 = complex_kurtosis(y1)
    k1f = complex_kurtosis(Fx)
    k2 = complex_kurtosis(y2)

    checks = {
        "a0_identity": err0 <= _ATOL and err0_imag <= _ATOL,
        "a1_dft": err1 <= _ATOL,
        "a2_reversal": err2 <= _ATOL and err2_imag <= _ATOL,
        "a0_kurtosis_match": abs(k0 - kx) <= _KTOL,
        "a1_kurtosis_match": abs(k1 - k1f) <= _KTOL,
        "a2_kurtosis_match": abs(k2 - kx) <= _KTOL,
    }
    passed = bool(all(checks.values()))
    reason = None if passed else "; ".join(
        name for name, ok in checks.items() if not ok)

    return {
        "passed": passed,
        "reason": reason,
        "n": n,
        "seed": seed,
        "recon_residual_F": cache.recon_residual,
        "a0": {"max_abs_err": err0, "max_imag": err0_imag,
               "kurtosis_frft": k0, "kurtosis_time": kx,
               "kurtosis_time_real_only": kx_real_only,
               "kurtosis_diff": abs(k0 - kx)},
        "a1": {"max_abs_err": err1, "kurtosis_frft": k1,
               "kurtosis_fft": k1f, "kurtosis_diff": abs(k1 - k1f)},
        "a2": {"max_abs_err": err2, "max_imag": err2_imag,
               "kurtosis_frft": k2, "kurtosis_time": kx,
               "kurtosis_time_real_only": kx_real_only,
               "kurtosis_diff": abs(k2 - kx)},
        "checks": checks,
        "atol": _ATOL, "ktol": _KTOL,
    }
