# -*- coding: utf-8 -*-
"""
Synthetic signal/noise generation for SM-FTEO Phase 0+.

Four stationary Gaussian noise families (EXPERIMENT_DESIGN.md §1.6):
white / Butterworth low-pass / pink 1/f / two narrow bands, plus tone and
narrowband AM-FM signals. Fixed-seed interface, 16 kHz by default.

All noise is synthesized in the frequency domain by filtering white Gaussian
noise with sqrt(S2(omega)); the waveform variance is normalized to the target
second moment. No legacy Track A/B/KL numbers are reused.
"""

from __future__ import annotations

import numpy as np

from .smfteo_core import FS_TARGET

NOISE_KINDS = ("white", "butterworth", "pink", "two_band")


def _angular_grid(n: int, fs: float) -> np.ndarray:
    dt = 1.0 / fs
    return 2.0 * np.pi * np.fft.fftfreq(n, d=dt)


def noise_s2(kind: str, omega: np.ndarray, params: dict | None = None) -> np.ndarray:
    """Two-sided even angular PSD S2(omega) on the supplied grid.

    Parameters
    ----------
    kind : one of NOISE_KINDS.
    params : tuning overrides; see defaults below.
    """
    p = dict(params or {})
    w = np.abs(omega)
    if kind == "white":
        f_band = p.get("f_band_hz", 4000.0)
        Omega = 2.0 * np.pi * f_band
        return np.where(w < Omega, 1.0, 0.0)
    if kind == "butterworth":
        k = p.get("order", 2)
        f_c = p.get("cutoff_hz", 1000.0)
        wc = 2.0 * np.pi * f_c
        return 1.0 / (1.0 + (w / wc) ** (2 * k))
    if kind == "pink":
        f_lo = p.get("f_lo_hz", 50.0)
        f_hi = p.get("f_hi_hz", 4000.0)
        mask = (w >= 2.0 * np.pi * f_lo) & (w <= 2.0 * np.pi * f_hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(mask, 1.0 / np.maximum(w, 1e-12), 0.0)
    if kind == "two_band":
        f_a = p.get("f_a_hz", 300.0)
        f_b = p.get("f_b_hz", 1200.0)
        width = p.get("bandwidth_hz", 60.0)
        wa, wb, dw = 2.0 * np.pi * f_a, 2.0 * np.pi * f_b, 2.0 * np.pi * width
        return np.exp(-0.5 * ((w - wa) / dw) ** 2) + np.exp(-0.5 * ((w - wb) / dw) ** 2)
    raise ValueError(f"unknown noise kind: {kind}")


def synthesize_noise(kind: str, n: int, fs: float = FS_TARGET, seed: int = 0,
                     params: dict | None = None, variance: float = 1.0) -> np.ndarray:
    """Stationary Gaussian colored noise, fixed seed, target variance.

    Returns real waveform of length n sampled at fs.
    """
    rng = np.random.default_rng(seed)
    omega = _angular_grid(n, fs)
    s2 = np.maximum(noise_s2(kind, omega, params), 0.0)
    h = np.sqrt(s2)
    w = rng.standard_normal(n)
    raw = np.fft.ifft(h * np.fft.fft(w)).real
    # analytic second moment on the discrete grid: E[n^2] = (1/2pi) int S2 dω
    dw = omega[1] - omega[0] if n > 1 else 0.0
    second_moment = float(np.sum(s2) * dw / (2.0 * np.pi)) if dw > 0 else float(np.var(raw))
    if second_moment > 0:
        scale = np.sqrt(variance / second_moment)
    else:
        scale = np.sqrt(variance / max(float(np.var(raw)), 1e-12))
    return raw * scale


def make_tone(n: int, fs: float, freq_hz: float, amplitude: float = 1.0,
              phase: float = 0.0) -> np.ndarray:
    """Pure tone a cos(2 pi f t + phi)."""
    t = np.arange(n) / fs
    return amplitude * np.cos(2.0 * np.pi * freq_hz * t + phase)


def make_amfm(n: int, fs: float, f0_hz: float, amplitude: float = 1.0,
              f_mod_hz: float = 5.0, depth_fm: float = 30.0,
              depth_am: float = 0.3, f_am_hz: float = 3.0,
              seed: int | None = None) -> np.ndarray:
    """Narrowband AM-FM signal a(t) cos Phi(t), slow envelope / chirp.

    Phi(t) = 2 pi f0 t + depth_fm * sin(2 pi f_mod t)
    a(t)   = amplitude * (1 + depth_am sin(2 pi f_am t))
    """
    rng = np.random.default_rng(seed) if seed is not None else None
    t = np.arange(n) / fs
    phase0 = float(rng.uniform(0, 2 * np.pi)) if rng is not None else 0.0
    env = amplitude * (1.0 + depth_am * np.sin(2.0 * np.pi * f_am_hz * t))
    phase = 2.0 * np.pi * f0_hz * t + depth_fm * np.sin(2.0 * np.pi * f_mod_hz * t)
    return env * np.cos(phase + phase0)


def mix_at_snr(signal: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    """Mix signal with noise at a given SNR (power ratio in dB)."""
    sig_p = float(np.var(signal))
    noi_p = float(np.var(noise))
    if noi_p <= 0:
        return signal.copy()
    target_noi_p = sig_p / (10.0 ** (snr_db / 10.0))
    scale = np.sqrt(target_noi_p / noi_p)
    return signal + noise * scale


def signal_duration_for_periods(freq_hz: float, n_periods: int = 10,
                                fs: float = FS_TARGET) -> int:
    """Window length (samples) covering >= n_periods of the carrier."""
    return int(np.ceil(n_periods * fs / freq_hz))
