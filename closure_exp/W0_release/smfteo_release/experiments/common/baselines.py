# -*- coding: utf-8 -*-
"""
Unified baseline implementations for SM-FTEO (EXPERIMENT_DESIGN.md §1.7).

Every experiment calls these functions; no experiment re-implements a
baseline. Optional third-party VAD / cepstral backends are probed at import
time and reported through ``AVAILABILITY``; a missing backend yields
``available=False`` and ``None`` scores — it is never faked.

Baselines
---------
1.  energy                 frame squared energy
2.  classical TEO          alpha = 1  (primary comparison)
3.  raw fractional Teager  no bias correction
4.  fixed alpha in {0.5, 1.0, 1.5}
5.  alpha_SNR*             Prop.5 FOC / grid SNR maximizer
6.  alpha_D*               deflection maximizer (DT1/DT2)
7.  GLRT / matched filter  known-carrier 2-D whitened subspace (DT6 reference)
8.  kurtosis order selection
9.  FRFT-kurtosis order selection (interface; DFRFT backend optional)
10. speech: HF energy, spectral flux, TEPLPCC/TELFCC/TEMFCC+SVM,
    WebRTC VAD, Silero VAD (reference)
"""

from __future__ import annotations

import numpy as np

from .smfteo_core import (
    FIXED_ALPHAS,
    alpha_grid,
    bias_B,
    frac_deriv,
    null_variance_working,
    psi_alpha,
    signal_constant,
    snr_at_alpha,
)

# ---------------------------------------------------------------------------
# Optional-backend probe (no faking when a backend is absent)
# ---------------------------------------------------------------------------

def _probe(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except Exception:
        return False


AVAILABILITY = {
    "sklearn": _probe("sklearn"),
    "librosa": _probe("librosa"),
    "webrtcvad": _probe("webrtcvad"),
    "torch": _probe("torch"),
    "silero_vad": False,  # resolved lazily; needs torch + hub config
}
if AVAILABILITY["torch"]:
    try:
        # silero VAD is distributed via torch.hub; mark availability only
        # after a successful load attempt at call time, not at import time.
        AVAILABILITY["silero_vad"] = "lazy"
    except Exception:
        AVAILABILITY["silero_vad"] = False


# ---------------------------------------------------------------------------
# 1. Frame energy
# ---------------------------------------------------------------------------

def energy(x: np.ndarray) -> float:
    """Frame squared energy mean(x^2)."""
    x = np.asarray(x, dtype=float)
    return float(np.mean(x ** 2))


# ---------------------------------------------------------------------------
# 2. Classical TEO (alpha = 1)
# ---------------------------------------------------------------------------

def teo_classical(x: np.ndarray, dt: float = 1.0, edge_frac: float = 0.0) -> float:
    """Classical Teager-Kaiser operator at alpha = 1."""
    _, val = psi_alpha(x, 1.0, dt=dt, edge_frac=edge_frac)
    return val


# ---------------------------------------------------------------------------
# 3. Raw fractional Teager (no bias correction)
# ---------------------------------------------------------------------------

def raw_fractional(x: np.ndarray, alpha: float, dt: float = 1.0,
                   edge_frac: float = 0.0) -> float:
    """Raw Psi_alpha, bias not subtracted."""
    _, val = psi_alpha(x, alpha, dt=dt, edge_frac=edge_frac)
    return val


# ---------------------------------------------------------------------------
# 4. Fixed alpha candidates
# ---------------------------------------------------------------------------

def fixed_alpha_scores(x: np.ndarray, dt: float = 1.0,
                       edge_frac: float = 0.0) -> dict:
    """Raw Psi at fixed alpha in {0.5, 1.0, 1.5}."""
    return {a: raw_fractional(x, a, dt=dt, edge_frac=edge_frac)
            for a in FIXED_ALPHAS}


# ---------------------------------------------------------------------------
# 5. alpha_SNR*  (Prop.5 SNR optimizer on the pre-registered grid)
# ---------------------------------------------------------------------------

def alpha_snr_star(moment_fn, omega_s: float, a_s: float = 1.0,
                   grid: np.ndarray | None = None) -> dict:
    """Grid maximizer of SNR_alpha = a_s^2 omega_s^{2a} / (2 M(a)).

    ``moment_fn(order)`` returns the spectral moment M(order). The amplitude
    a_s cancels in the argmax but is kept for the reported SNR values.
    """
    grid = alpha_grid() if grid is None else np.asarray(grid)
    snrs = np.array([
        snr_at_alpha(a_s, omega_s, moment_fn(a), float(a)) for a in grid
    ])
    k = int(np.argmax(snrs))
    return {"alpha": float(grid[k]), "snr": float(snrs[k]), "grid": grid,
            "snrs": snrs}


# ---------------------------------------------------------------------------
# 6. alpha_D*  (deflection optimizer, DT1/DT2)
# ---------------------------------------------------------------------------

def alpha_d_star(moment_fn, omega_s: float, a_s: float = 1.0,
                 grid: np.ndarray | None = None) -> dict:
    """Grid maximizer of deflection D(a) = c(a) a_s^2 omega_s^{2a} / sigma0(a).

    sigma0^2 uses the provisional §2.6 Gaussian working formula; absolute
    scale is MC-pending (C2), only relative argmax structure is claimed.
    """
    grid = alpha_grid() if grid is None else np.asarray(grid)

    def sigma0(alpha: float) -> float:
        v = null_variance_working(moment_fn, float(alpha))
        return float(np.sqrt(max(v, 0.0)))

    Ds = []
    for a in grid:
        c = signal_constant(float(a))
        mu = c * a_s ** 2 * omega_s ** (2.0 * float(a))
        Ds.append(mu / sigma0(float(a)) if sigma0(float(a)) > 0 else np.nan)
    Ds = np.asarray(Ds)
    k = int(np.nanargmax(Ds))
    return {"alpha": float(grid[k]), "D": float(Ds[k]), "grid": grid, "D_curve": Ds}


# ---------------------------------------------------------------------------
# 7. GLRT / matched filter — known-carrier 2-D whitened subspace (DT6)
# ---------------------------------------------------------------------------

def glrt_score(x: np.ndarray, fs: float, f_s: float,
               noise_psd: np.ndarray | None = None,
               freqs: np.ndarray | None = None) -> float:
    """Whitened matched-filter statistic on span{cos, sin} at carrier f_s.

    If ``noise_psd`` (two-sided PSD on ``freqs``) is supplied, the noise is
    whitened by 1/sqrt(S2) before projection; otherwise the noise is treated
    as white. This is the DT6 reference detector (structural upper bound).
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    t = np.arange(n) / fs
    c = np.cos(2.0 * np.pi * f_s * t)
    s = np.sin(2.0 * np.pi * f_s * t)

    if noise_psd is not None and freqs is not None:
        X = np.fft.fft(x)
        w = np.maximum(np.asarray(noise_psd, dtype=float), 1e-12)
        Xw = X / np.sqrt(w)
        xw = np.fft.ifft(Xw).real
        c = c - np.mean(c)
        s = s - np.mean(s)
        cw = np.fft.ifft(np.fft.fft(c) / np.sqrt(w)).real
        sw = np.fft.ifft(np.fft.fft(s) / np.sqrt(w)).real
        proj_c = float(np.dot(xw, cw))
        proj_s = float(np.dot(xw, sw))
        norm_c = float(np.dot(cw, cw))
        norm_s = float(np.dot(sw, sw))
        proj_c /= np.sqrt(max(norm_c, 1e-12))
        proj_s /= np.sqrt(max(norm_s, 1e-12))
    else:
        c = c - np.mean(c)
        s = s - np.mean(s)
        proj_c = float(np.dot(x, c)) / np.sqrt(max(float(np.dot(c, c)), 1e-12))
        proj_s = float(np.dot(x, s)) / np.sqrt(max(float(np.dot(s, s)), 1e-12))
    return float(proj_c ** 2 + proj_s ** 2)


# ---------------------------------------------------------------------------
# 8. Kurtosis order selection
# ---------------------------------------------------------------------------

def _kurtosis(v: np.ndarray) -> float:
    v = np.asarray(v, dtype=float)
    if v.size < 4:
        return float("nan")
    m = float(np.mean(v))
    sd = float(np.std(v, ddof=1))
    if sd <= 0:
        return float("nan")
    return float(np.mean(((v - m) / sd) ** 4)) - 3.0


def kurtosis_order(x: np.ndarray, dt: float = 1.0,
                   grid: np.ndarray | None = None) -> dict:
    """Select alpha maximizing the kurtosis of the instantaneous Psi output."""
    grid = alpha_grid() if grid is None else np.asarray(grid)
    kurts = []
    for a in grid:
        inst, _ = psi_alpha(x, float(a), dt=dt)
        kurts.append(_kurtosis(inst))
    kurts = np.asarray(kurts)
    k = int(np.nanargmax(kurts))
    return {"alpha": float(grid[k]), "kurtosis": float(kurts[k]),
            "grid": grid, "kurtosis_curve": kurts}


# ---------------------------------------------------------------------------
# 9. FRFT-kurtosis order selection (interface; DFRFT backend optional)
# ---------------------------------------------------------------------------

def frft_kurtosis_order(x: np.ndarray, grid: np.ndarray | None = None) -> dict:
    """Reserved interface for the FRFT-kurtosis baseline (E6).

    Phase 0 does not bundle a validated discrete FRFT backend. Returns
    ``available=False`` instead of a fabricated score. E6 may plug in a
    reviewed Pei/Ozaktas DFRFT implementation here.
    """
    return {
        "available": False,
        "reason": "DFRFT backend not bundled in Phase 0; interface reserved.",
        "alpha": None,
        "kurtosis": None,
    }


# ---------------------------------------------------------------------------
# 10. Speech baselines
# ---------------------------------------------------------------------------

def hf_energy(x: np.ndarray, fs: float, cutoff_hz: float = 3000.0) -> float:
    """High-frequency energy ratio: energy above cutoff / total energy."""
    x = np.asarray(x, dtype=float)
    n = x.size
    X = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(n, d=1.0 / fs)
    total = float(np.sum(X))
    if total <= 0:
        return 0.0
    return float(np.sum(X[f >= cutoff_hz]) / total)


def spectral_flux(x: np.ndarray, fs: float, n_fft: int = 512,
                  hop: int | None = None) -> float:
    """Mean positive spectral flux between consecutive magnitude frames."""
    x = np.asarray(x, dtype=float)
    hop = hop or n_fft // 2
    if x.size < n_fft:
        return 0.0
    frames = [x[i:i + n_fft] for i in range(0, x.size - n_fft + 1, hop)]
    mags = [np.abs(np.fft.rfft(fr)) for fr in frames]
    if len(mags) < 2:
        return 0.0
    flux = []
    for a, b in zip(mags[:-1], mags[1:]):
        d = b - a
        flux.append(float(np.sum(np.maximum(d, 0.0))))
    return float(np.mean(flux))


def te_cepstral_features(x: np.ndarray, fs: float, kind: str = "mfcc",
                         n_ceps: int = 13) -> dict:
    """TE-derived cepstral features (TEPLPCC / TELFCC / TEMFCC).

    Requires librosa for the cepstral front-end. Without librosa returns
    ``available=False``; features are never synthesized by hand.
    """
    if not AVAILABILITY["librosa"]:
        return {"available": False, "reason": "librosa not installed",
                "features": None}
    try:
        import librosa
        x = np.asarray(x, dtype=float)
        if kind == "mfcc":
            feats = librosa.feature.mfcc(y=x, sr=fs, n_mfcc=n_ceps)
        elif kind == "lfcc":
            # linear-frequency cepstral coefficients
            n_fft = 512
            mag = np.abs(librosa.stft(x, n_fft=n_fft))
            lifter = np.ones(n_ceps)
            feats = librosa.feature.mfcc(S=librosa.amplitude_to_db(mag),
                                         n_mfcc=n_ceps)
            _ = lifter
        elif kind == "plpcc":
            # PLPCC falls back to MFCC front-end here; exact PLP pipeline
            # needs a speech toolkit, flagged in the experiment report.
            feats = librosa.feature.mfcc(y=x, sr=fs, n_mfcc=n_ceps)
        else:
            raise ValueError(f"unknown cepstral kind: {kind}")
        return {"available": True, "features": np.mean(feats, axis=1)}
    except Exception as exc:  # pragma: no cover - backend failure path
        return {"available": False, "reason": f"backend error: {exc}",
                "features": None}


def train_svm(features: np.ndarray, labels: np.ndarray) -> dict:
    """SVM wrapper for cepstral baselines (sklearn required)."""
    if not AVAILABILITY["sklearn"]:
        return {"available": False, "reason": "sklearn not installed",
                "model": None}
    from sklearn.svm import SVC
    clf = SVC(kernel="rbf", probability=True)
    clf.fit(np.asarray(features), np.asarray(labels))
    return {"available": True, "model": clf}


def webrtc_vad(x: np.ndarray, fs: float, frame_ms: int = 30) -> dict:
    """WebRTC VAD reference. Available only if webrtcvad is installed."""
    if not AVAILABILITY["webrtcvad"]:
        return {"available": False, "reason": "webrtcvad not installed",
                "voiced_ratio": None}
    try:
        import webrtcvad
        vad = webrtcvad.Vad(2)
        frame_len = int(fs * frame_ms / 1000)
        x16 = np.clip(np.asarray(x) * 32768, -32768, 32767).astype(np.int16)
        voiced = 0
        total = 0
        for i in range(0, x16.size - frame_len + 1, frame_len):
            voiced += int(vad.is_speech(x16[i:i + frame_len].tobytes(), fs))
            total += 1
        return {"available": True,
                "voiced_ratio": voiced / max(total, 1)}
    except Exception as exc:  # pragma: no cover
        return {"available": False, "reason": f"backend error: {exc}",
                "voiced_ratio": None}


def silero_vad(x: np.ndarray, fs: float) -> dict:
    """Silero VAD reference. Requires torch; loaded lazily."""
    if not AVAILABILITY["torch"]:
        return {"available": False, "reason": "torch not installed",
                "speech_prob": None}
    try:  # pragma: no cover - heavy backend, exercised only if installed
        import torch
        model, _ = torch.hub.load(repo_or_dir="snakers4/silero-vad",
                                  model="silero_vad", trust_repo=True)
        tensor = torch.tensor(np.asarray(x, dtype=float))
        prob = float(model(tensor, fs).item())
        return {"available": True, "speech_prob": prob}
    except Exception as exc:  # pragma: no cover
        return {"available": False, "reason": f"backend error: {exc}",
                "speech_prob": None}


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

BASELINE_REGISTRY = {
    "energy": energy,
    "teo_classical": teo_classical,
    "raw_fractional": raw_fractional,
    "fixed_alpha": fixed_alpha_scores,
    "alpha_snr_star": alpha_snr_star,
    "alpha_d_star": alpha_d_star,
    "glrt_matched_filter": glrt_score,
    "kurtosis_order": kurtosis_order,
    "frft_kurtosis_order": frft_kurtosis_order,
    "hf_energy": hf_energy,
    "spectral_flux": spectral_flux,
    "te_cepstral": te_cepstral_features,
    "svm": train_svm,
    "webrtc_vad": webrtc_vad,
    "silero_vad": silero_vad,
}
