# -*- coding: utf-8 -*-
"""
SM-FTEO shared core (Phase 0 preflight).

Single authoritative implementation of the locked operator, bias law,
detector scores, alpha grid and threshold calibration. Every experiment
(E0..E8) imports this module; no experiment may re-implement the core
operator or the bias law.

Authority: EXPERIMENT_DESIGN.md (唯一执行规范), PROOF_NOTE.md,
DETECTION_THEORY.md. Formulas below are copied verbatim from those files.

Conventions
-----------
- Fourier transform: x(t) = (1/2pi) int X(omega) e^{i omega t} d omega.
- D^alpha is the DFT multiplier (i omega)^alpha, principal branch:
    omega > 0: (i omega)^alpha = omega^alpha exp(+i pi alpha/2)
    omega < 0: (i omega)^alpha = |omega|^alpha exp(-i pi alpha/2)
    omega = 0: multiplier 0 for alpha > 0.
- Operator: Psi_alpha(x) = (D^alpha x)^2 - x * D^{2 alpha} x.
- Bias (one-sided cyclic PSD P(f) is the ONLY production convention):
    M(alpha) = int_0^inf P(f) (2 pi f)^{2 alpha} df,  int P df = E[n^2]
    B(alpha) = (1 - cos pi alpha) M(alpha) = 2 sin^2(pi alpha/2) M(alpha).
  Two-sided / one-sided angular forms are kept ONLY as document-conversion
  tools; never mix conventions inside one integral.
"""

from __future__ import annotations

import numpy as np
from scipy import stats

# ---------------------------------------------------------------------------
# Locked protocol constants (EXPERIMENT_DESIGN.md §1.4, §1.5)
# ---------------------------------------------------------------------------

FS_TARGET = 16000          # Hz, all synthetic and real speech resampled here
FRAME_WIN_MS = 25.0        # speech frame window
FRAME_HOP_MS = 10.0        # speech frame hop
FFT_MIN = 512
FFT_MAX = 1024
ALPHA_LO = 0.0
ALPHA_HI = 1.5
ALPHA_STEP = 0.01
SYNTH_SEEDS = list(range(20))          # seeds 0..19 (pre-registered 10->20 expansion, 2026-11-21)
REAL_RNG_SEED = 20261121
BOOTSTRAP_N = 1000
FIXED_ALPHAS = (0.5, 1.0, 1.5)


def alpha_grid(lo: float = ALPHA_LO, hi: float = ALPHA_HI,
               step: float = ALPHA_STEP) -> np.ndarray:
    """Pre-registered alpha grid [0, 1.5] step 0.01. Test must not refine."""
    n = int(round((hi - lo) / step)) + 1
    return np.round(lo + np.arange(n) * step, 10)


# ---------------------------------------------------------------------------
# Fractional derivative and operator
# ---------------------------------------------------------------------------

def _freq_angular(n: int, dt: float) -> np.ndarray:
    """Angular frequency grid for an n-point FFT with sample period dt."""
    return 2.0 * np.pi * np.fft.fftfreq(n, d=dt)


def _multiplier(omega: np.ndarray, alpha: float) -> np.ndarray:
    """Principal-branch multiplier (i omega)^alpha; DC multiplier = 0."""
    mult = np.zeros_like(omega, dtype=complex)
    if alpha == 0.0:
        # D^0 = identity; DC stays identity for alpha = 0.
        mult[:] = 1.0
        return mult
    pos = omega > 0
    neg = omega < 0
    mult[pos] = omega[pos] ** alpha * np.exp(1j * alpha * np.pi / 2.0)
    mult[neg] = (-omega[neg]) ** alpha * np.exp(-1j * alpha * np.pi / 2.0)
    # omega == 0: multiplier 0 (already zero-initialized)
    return mult


def frac_deriv(x: np.ndarray, alpha: float, dt: float = 1.0) -> np.ndarray:
    """DFT-multiplier fractional derivative D^alpha x (real output).

    Parameters
    ----------
    x : real 1-D array.
    alpha : derivative order; 0 returns x unchanged.
    dt : sample period in seconds (only needed to map FFT bins to Hz).
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    omega = _freq_angular(n, dt)
    mult = _multiplier(omega, alpha)
    y = np.fft.ifft(mult * np.fft.fft(x))
    return np.real_if_close(y).real


def signal_constant(alpha: float) -> float:
    """C_sig(alpha) = sin^2(pi alpha / 2), pure-tone response factor."""
    return float(np.sin(np.pi * alpha / 2.0) ** 2)


def psi_alpha(x: np.ndarray, alpha: float, dt: float = 1.0,
              edge_frac: float = 0.0):
    """Per-sample Psi_alpha(x) = (D^a x)^2 - x D^{2a} x.

    Returns (instantaneous array, interior mean). ``edge_frac`` trims a
    fraction of samples at each endpoint to remove FFT wrap-around transients
    (PROOF_NOTE.md Prop. 7). The interior mean is the frame-level statistic.
    """
    x = np.asarray(x, dtype=float)
    da_x = frac_deriv(x, alpha, dt)
    d2a_x = frac_deriv(x, 2.0 * alpha, dt)
    inst = da_x ** 2 - x * d2a_x
    if edge_frac > 0.0:
        k = int(round(edge_frac * x.size))
        interior = inst[k:x.size - k] if k > 0 else inst
    else:
        interior = inst
    return inst, float(np.mean(interior))


# ---------------------------------------------------------------------------
# Spectral moments and bias B(alpha)
# ---------------------------------------------------------------------------

def bias_B(alpha: float, M_alpha: float) -> float:
    """B(alpha) = (1 - cos pi alpha) M(alpha) = 2 sin^2(pi a/2) M(alpha)."""
    return float((1.0 - np.cos(np.pi * alpha)) * M_alpha)


def moment_two_sided(S2: np.ndarray, omega: np.ndarray, alpha: float) -> float:
    """M(a) = (1/2pi) int_R S2(omega) |omega|^{2a} d omega (rectangle rule).

    S2 is the even two-sided angular PSD; quadrature on the supplied grid.
    Document/conversion use only; production code uses the one-sided cyclic
    moment below.
    """
    S2 = np.asarray(S2, dtype=float)
    omega = np.asarray(omega, dtype=float)
    dw = float(omega[1] - omega[0]) if omega.size > 1 else 1.0
    integrand = S2 * np.abs(omega) ** (2.0 * alpha)
    return float(np.sum(integrand) * dw / (2.0 * np.pi))


def moment_one_sided_angular(S: np.ndarray, w: np.ndarray, alpha: float) -> float:
    """M(a) = (1/2pi) int_0^inf S(omega) omega^{2a} d omega.

    S(omega) = 2 S2(omega) for omega >= 0. Conversion tool only.
    """
    S = np.asarray(S, dtype=float)
    w = np.asarray(w, dtype=float)
    dw = float(w[1] - w[0]) if w.size > 1 else 1.0
    return float(np.sum(S * w ** (2.0 * alpha)) * dw / (2.0 * np.pi))


def moment_one_sided_cyclic(P: np.ndarray, f: np.ndarray, alpha: float) -> float:
    """Production moment: M(a) = int_0^inf P(f) (2 pi f)^{2a} df.

    P(f) is the Welch one-sided cyclic-frequency PSD, int P df = E[n^2].
    """
    P = np.asarray(P, dtype=float)
    f = np.asarray(f, dtype=float)
    df = float(f[1] - f[0]) if f.size > 1 else 1.0
    integrand = P * (2.0 * np.pi * f) ** (2.0 * alpha)
    return float(np.sum(integrand) * df)


def two_sided_to_one_sided_cyclic(S2: np.ndarray, omega: np.ndarray):
    """Convert even two-sided angular S2(omega) to one-sided cyclic P(f).

    Returns (f, P) on the positive-frequency half:
        f = omega/(2pi),  P(f) = 2 S2(2 pi f)   (f >= 0).
    """
    omega = np.asarray(omega, dtype=float)
    S2 = np.asarray(S2, dtype=float)
    pos = omega >= 0
    w = omega[pos]
    s = S2[pos]
    f = w / (2.0 * np.pi)
    P = 2.0 * s
    return f, P


def moment_consistency_check(S2: np.ndarray, omega: np.ndarray,
                             alpha: float) -> dict:
    """Verify two-sided and one-sided cyclic moments agree (unit-test anchor 5).

    Returns dict with both moments and their absolute difference.
    """
    M2 = moment_two_sided(S2, omega, alpha)
    f, P = two_sided_to_one_sided_cyclic(S2, omega)
    Mc = moment_one_sided_cyclic(P, f, alpha)
    return {"M_two_sided": M2, "M_one_sided_cyclic": Mc,
            "abs_diff": abs(M2 - Mc)}


# ---------------------------------------------------------------------------
# Detector scores
# ---------------------------------------------------------------------------

def detector_score(x: np.ndarray, alpha: float, B_hat: float | None = None,
                   dt: float = 1.0, edge_frac: float = 0.0) -> dict:
    """Frame-level detector outputs.

    Z_alpha = Psi_alpha(x) - B(alpha)          (primary)
    R_alpha = Z_alpha / B(alpha)               (auxiliary relative correction)

    At alpha = 0 the operator is identically zero and B = 0; the ratio is a
    removable singularity. We never evaluate 0/0: R is returned as NaN there
    and callers must use the continuity limit (PROOF_NOTE.md §2.3).

    Returns dict with psi (interior mean), Z, R, raw=psi.
    """
    _, psi = psi_alpha(x, alpha, dt=dt, edge_frac=edge_frac)
    out = {"psi": psi, "Z": psi, "R": float("nan"), "alpha": alpha}
    if B_hat is not None:
        B_hat = float(B_hat)
        Z = psi - B_hat
        out["Z"] = Z
        if B_hat > 1e-12:
            out["R"] = Z / B_hat
        else:
            # removable singularity at alpha = 0: do not divide 0/0.
            out["R"] = float("nan")
    return out


def threshold_calib(null_scores: np.ndarray, beta: float,
                    method: str = "gaussian") -> dict:
    """Threshold calibrated on dev noise-only scores only.

    method='gaussian'  : tau = z_{1-beta} sigma_hat_0(alpha)  (primary)
    method='quantile' : nonparametric validation quantile 1-beta (robustness)

    sigma_hat_0 is the null standard deviation (ddof=1). Test data must never
    be used for calibration.
    """
    null_scores = np.asarray(null_scores, dtype=float)
    sigma0 = float(np.std(null_scores, ddof=1)) if null_scores.size > 1 else 0.0
    if method == "gaussian":
        z = float(stats.norm.ppf(1.0 - beta))
        tau = z * sigma0
    elif method == "quantile":
        tau = float(np.quantile(null_scores, 1.0 - beta))
    else:
        raise ValueError(f"unknown threshold method: {method}")
    return {"tau": float(tau), "sigma0": sigma0, "beta": beta,
            "method": method, "n_null": int(null_scores.size)}


# ---------------------------------------------------------------------------
# Theory helpers used by baselines / E0-E1
# ---------------------------------------------------------------------------

def snr_at_alpha(a_s: float, omega_s: float, M_alpha: float, alpha: float) -> float:
    """SNR_alpha = a_s^2 omega_s^{2 alpha} / (2 M(alpha))."""
    return float(a_s ** 2 * omega_s ** (2.0 * alpha) / (2.0 * M_alpha))


def deflection(mu_h1: float, sigma0: float) -> float:
    """D(alpha) = (E[Z|H1] - E[Z|H0]) / sigma0(alpha)."""
    if sigma0 <= 0:
        return float("nan")
    return float(mu_h1 / sigma0)


def null_variance_working(moment_fn, alpha: float) -> float:
    """Gaussian Isserlis working formula (DETECTION_THEORY.md §2.6).

    sigma0^2(a) = (2 + cos^2 pi a) M(a)^2 + M(0) M(2a)
                  - 4 cos^2(pi a/2) M(a/2) M(3a/2).

    Status: provisional, Monte-Carlo pending (C2); relative argmax structure
    only. ``moment_fn(order)`` returns M(order).
    """
    M = moment_fn
    Ma = M(alpha)
    return float(
        (2.0 + np.cos(np.pi * alpha) ** 2) * Ma ** 2
        + M(0.0) * M(2.0 * alpha)
        - 4.0 * np.cos(np.pi * alpha / 2.0) ** 2
        * M(alpha / 2.0) * M(3.0 * alpha / 2.0)
    )


# ---------------------------------------------------------------------------
# Shared framing / STFT — the single implementation for E0..E8.
# No experiment directory may re-implement windowing, framing or the STFT.
# ---------------------------------------------------------------------------

def frame_params(fs: int = FS_TARGET, win_ms: float = FRAME_WIN_MS,
                 hop_ms: float = FRAME_HOP_MS) -> dict:
    """Frame length / hop in samples, derived from the locked constants."""
    win_len = int(round(fs * win_ms / 1000.0))
    hop_len = int(round(fs * hop_ms / 1000.0))
    return {"fs": int(fs), "win_ms": float(win_ms), "hop_ms": float(hop_ms),
            "win_len": win_len, "hop_len": hop_len}


def frame_signal(x: np.ndarray, fs: int = FS_TARGET,
                 win_ms: float = FRAME_WIN_MS, hop_ms: float = FRAME_HOP_MS,
                 pad: bool = True) -> np.ndarray:
    """Slice a mono waveform into overlapping frames.

    Returns an array of shape ``(n_frames, win_len)``. Defaults follow the
    locked 25 ms window / 10 ms hop at 16 kHz. With ``pad=True`` the tail is
    zero-padded so the final partial frame is retained; ``pad=False`` drops
    the tail.
    """
    x = np.asarray(x, dtype=float)
    p = frame_params(fs, win_ms, hop_ms)
    win_len, hop_len = p["win_len"], p["hop_len"]
    if x.size < win_len:
        if pad:
            x = np.pad(x, (0, win_len - x.size))
            return x[None, :]
        raise ValueError("signal shorter than one frame and pad=False")
    n_frames = 1 + int(np.floor((x.size - win_len) / hop_len))
    if pad:
        last_start = (n_frames - 1) * hop_len
        tail = x.size - (last_start + win_len)
        if tail > 0:
            x = np.pad(x, (0, hop_len - tail))
            n_frames += 1
    idx = np.lib.stride_tricks.sliding_window_view(x, win_len)[::hop_len]
    return np.ascontiguousarray(idx[:n_frames])


def stft(frames: np.ndarray, n_fft: int | None = None,
         window: str = "hann") -> np.ndarray:
    """STFT of a framed signal.

    ``frames`` is ``(n_frames, win_len)`` as returned by :func:`frame_signal`.
    Returns a complex array ``(n_frames, n_fft // 2 + 1)``. ``n_fft`` defaults
    to ``FFT_MAX`` (1024); the frame is zero-padded to ``n_fft``. Window is
    periodic Hann (or rectangular via ``window='rect'``).
    """
    frames = np.asarray(frames, dtype=float)
    if frames.ndim != 2:
        raise ValueError("frames must be 2-D (n_frames, win_len)")
    if n_fft is None:
        n_fft = FFT_MAX
    n_win = frames.shape[1]
    if n_fft < n_win:
        raise ValueError("n_fft < frame length")
    if window == "hann":
        win = np.hanning(n_win + 1)[:-1]
    elif window == "rect":
        win = np.ones(n_win)
    else:
        raise ValueError(f"unknown window: {window}")
    weighted = frames * win[None, :]
    if n_fft > n_win:
        weighted = np.pad(weighted, ((0, 0), (0, n_fft - n_win)))
    return np.fft.rfft(weighted, n=n_fft, axis=1)
