# -*- coding: utf-8 -*-
"""W5 quality-degradation ladder: shared degradation chain and objective metrics.

Protocol locked to the shared layer (16 kHz, 25 ms / 10 ms, alpha=0.45, dev-only
calibration). Degradations L1..L5 are deterministic channel models; L0 is the
reference noisy observation from the E4 protocol.
"""
from __future__ import annotations

import os
import pathlib
import sys

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
from scipy import signal as sc_signal

EXP15 = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp")
sys.path.insert(0, str(EXP15 / "shared"))
import smfteo_shared as S  # noqa: E402

inv = S.load_inventory()
OP = S.op_point()
FS = S.FS
WIN = S.WIN
HOP = S.HOP

ALL_NOISE_ROWS = [r for rows in inv["noise_pool"].values() for r in rows]
BABBLE_ROWS = inv["noise_pool"]["multi_talker_babble"]

SNR_GRID = [-5.0, 0.0, 5.0, 10.0]

TIERS = ["L0", "L1", "L2", "L3", "L4", "L5"]

TIER_DESC = {
    "L0": "Reference: clean speech mixed with the main-experiment noise pool at the tier SNR grid (E4 protocol).",
    "L1": "8 kHz band-limiting round trip: resample 16 kHz -> 8 kHz -> 16 kHz (telephone band).",
    "L2": "mu-law 8-bit quantization (G.711 mu=255), encode/decode round trip.",
    "L3": "Competing-speech interference: babble mixture added at 5 dB SNR relative to speech.",
    "L4": "Synthetic room impulse response, exponential decay with T60 = 0.4 s, convolution.",
    "L5": "Hard-clipping nonlinearity: the top 10% largest-magnitude samples hard-limited to 0.1 FS.",
}

# ---------------------------------------------------------------------------
# Synthetic RIR (L4)
# ---------------------------------------------------------------------------

def synthetic_rir(t60_s: float, fs: int = FS, rng: np.random.Generator | None = None) -> np.ndarray:
    """Energy-decay RIR: h(t) = exp(-6.9078 t / T60), direct sample at t=0.

    6.9078 = ln(1000) (60 dB decay). Peak normalized to 1. Deterministic apart
    from a very late diffuse noise floor disabled here; same RIR for all utts.
    """
    n = int(round(t60_s * fs))
    t = np.arange(n) / fs
    h = np.exp(-6.9078 * t / t60_s)
    h[0] = 1.0
    return h / np.max(np.abs(h))


RIR_L4 = synthetic_rir(0.40)

# ---------------------------------------------------------------------------
# mu-law G.711 (L2)
# ---------------------------------------------------------------------------

MU = 255.0


def mulaw_roundtrip(x: np.ndarray) -> np.ndarray:
    """mu-law 8-bit encode/decode (G.711, mu=255), 256 reconstruction levels."""
    x = np.clip(x, -1.0, 1.0)
    c = np.sign(x) * np.log1p(MU * np.abs(x)) / np.log1p(MU)
    # 8-bit uniform quantization of c in [-1, 1]
    level = np.rint((c + 1.0) * 127.5)
    level = np.clip(level, 0, 255)
    c_hat = level / 127.5 - 1.0
    y = np.sign(c_hat) * (1.0 / MU) * ((1.0 + MU) ** np.abs(c_hat) - 1.0)
    return y.astype(np.float64)


# ---------------------------------------------------------------------------
# Channel degradations
# ---------------------------------------------------------------------------

def degrade(tier: str, mixed: np.ndarray, null: np.ndarray,
            babble: np.ndarray | None, speech_var: float) -> tuple[np.ndarray, np.ndarray]:
    """Apply tier channel to the H1 mixed waveform and the H0 null waveform.

    Returns (h1_wave, h0_wave) at 16 kHz.
    """
    if tier == "L0":
        return mixed.astype(float), null.astype(float)

    if tier == "L1":
        x8 = sc_signal.resample_poly(mixed, 1, 2)
        h1 = sc_signal.resample_poly(x8, 2, 1)
        n8 = sc_signal.resample_poly(null, 1, 2)
        h0 = sc_signal.resample_poly(n8, 2, 1)
        return _trim_pair(h1, h0, mixed.size, null.size)

    if tier == "L2":
        return mulaw_roundtrip(mixed), mulaw_roundtrip(null)

    if tier == "L3":
        # babble scaled to 5 dB SNR relative to speech variance; added to both
        # the H1 mixed observation and the H0 noise-only observation.
        if babble is None:
            return mixed.astype(float), null.astype(float)
        b_scale = np.sqrt(speech_var / (10.0 ** (5.0 / 10.0)) /
                          max(float(np.var(babble)), 1e-12))
        bab = babble * b_scale
        h1 = mixed + _align(bab, mixed.size)
        h0 = null + _align(bab, null.size)
        return h1, h0

    if tier == "L4":
        h1 = sc_signal.fftconvolve(mixed, RIR_L4)[:mixed.size]
        h0 = sc_signal.fftconvolve(null, RIR_L4)[:null.size]
        return h1, h0

    if tier == "L5":
        h1 = _clip_topk(mixed, frac=0.10, ceiling=0.10)
        h0 = _clip_topk(null, frac=0.10, ceiling=0.10)
        return h1, h0

    raise ValueError(f"unknown tier {tier}")


def _align(x: np.ndarray, size: int) -> np.ndarray:
    if x.size >= size:
        return x[:size]
    return np.pad(x, (0, size - x.size), mode="wrap")


def _trim_pair(h1: np.ndarray, h0: np.ndarray, n1: int, n0: int):
    h1 = h1[:n1] if h1.size >= n1 else np.pad(h1, (0, n1 - h1.size))
    h0 = h0[:n0] if h0.size >= n0 else np.pad(h0, (0, n0 - h0.size))
    return h1.astype(float), h0.astype(float)


def _clip_topk(x: np.ndarray, frac: float = 0.10, ceiling: float = 0.10) -> np.ndarray:
    """Hard-limit the top `frac` largest-magnitude samples to +/-ceiling FS."""
    x = x.astype(float)
    if x.size == 0:
        return x
    thr = float(np.quantile(np.abs(x), 1.0 - frac))
    mask = np.abs(x) > thr
    y = x.copy()
    y[mask] = np.sign(x[mask]) * ceiling
    return y


# ---------------------------------------------------------------------------
# Objective quality metrics (published definitions)
# ---------------------------------------------------------------------------

_EPS = 1e-12


def lsd(clean: np.ndarray, deg: np.ndarray, win: int = WIN, hop: int = HOP,
        n_fft: int = 512) -> float:
    """Log spectral distortion in dB (frame-wise mean over active frames and bins).

    Per frame: LSD_f = mean_k |20 log10(|X_deg,k| / (|X_ref,k| + eps))|;
    utterance LSD = mean over clean-active frames. Hann window, nfft 512.
    Reference: Quatieri, Discrete-Time Speech Signal Processing (LSD definition);
    frame/hop locked to the detector protocol.
    """
    n = min(clean.size, deg.size)
    clean, deg = clean[:n], deg[:n]
    ref_frames = S.core.frame_signal(clean, FS)
    deg_frames = S.core.frame_signal(deg, FS)
    act = S.H.active_mask(ref_frames)
    idx = np.where(act)[0]
    if idx.size == 0:
        return float("nan")
    idx = idx[idx < deg_frames.shape[0]]
    Xr = np.abs(S.core.stft(ref_frames[idx], n_fft=n_fft))
    Xd = np.abs(S.core.stft(deg_frames[idx], n_fft=n_fft))
    ratio = 20.0 * np.log10((Xd + _EPS) / (Xr + _EPS))
    return float(np.mean(np.abs(ratio)))


def seg_snr(clean: np.ndarray, deg: np.ndarray, hop: int = HOP,
            lo_db: float = -10.0, hi_db: float = 35.0) -> float:
    """Segmental SNR in dB, clipped per frame to [-10, 35], mean over active frames.

    Reference: Hansen & Quatieri / standard segSNR definition (Loizou,
    Speech Enhancement: Theory and Practice, CRC). Frame length 25 ms, hop 10 ms.
    """
    n = min(clean.size, deg.size)
    clean, deg = clean[:n], deg[:n]
    ref_frames = S.core.frame_signal(clean, FS)
    deg_frames = S.core.frame_signal(deg, FS)
    act = S.H.active_mask(ref_frames)
    idx = np.where(act)[0]
    if idx.size == 0:
        return float("nan")
    idx = idx[idx < deg_frames.shape[0]]
    e_ref = np.mean(ref_frames[idx] ** 2, axis=1)
    e_res = np.mean((ref_frames[idx] - deg_frames[idx]) ** 2, axis=1)
    snr = 10.0 * np.log10((e_ref + _EPS) / (e_res + _EPS))
    snr = np.clip(snr, lo_db, hi_db)
    return float(np.mean(snr))


def stoi_score(clean: np.ndarray, deg: np.ndarray) -> float:
    """STOI short-time objective intelligibility (pystoi 0.4.1, extended=False).

    Reference: Taal et al., IEEE TASLP 191(11):2125-2131, 2011.
    """
    from pystoi import stoi
    n = min(clean.size, deg.size)
    return float(stoi(clean[:n], deg[:n], FS, extended=False))
