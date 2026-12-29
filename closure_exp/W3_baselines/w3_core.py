# -*- coding: utf-8 -*-
"""W3 core: detectors, temporal streaming, counters and calibration helpers.

Reads the shared protocol layer (smfteo_shared) and the frozen E4 harness
helpers (H, core) imported through it. Nothing here writes outside
15_Closure_Exp/W3_baselines/.
"""
from __future__ import annotations

import os
import sys
import pathlib

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np

sys.path.insert(0, r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
import smfteo_shared as S  # noqa: E402
from common import smfteo_core as core  # noqa: E402
from common import baselines  # noqa: E402
from common import metrics  # noqa: E402
import run_e4_v2 as H  # noqa: E402

FS = S.FS
WIN = S.WIN
HOP = S.HOP
DT = 1.0 / FS
EDGE = S.EDGE_FRAC
ALPHA_DEPLOY = S.ALPHA_DEPLOY
SNR_GRID = [-5.0, 0.0, 5.0, 10.0, 15.0]
DETECTORS = ["energy", "teo_a1", "glrt_220", "glrt_500", "glrt_1000",
             "ca_cfar", "os_cfar", "hf", "dstar"]
GLRT_FS = {"glrt_220": 220.0, "glrt_500": 500.0, "glrt_1000": 1000.0}

# --------------------------------------------------------------------------
# CFAR window parameters (frame-level, temporal order preserved)
# --------------------------------------------------------------------------
CA_OS_HALF_WIN = 8          # reference half-window in cells (frames)
CA_OS_GUARD = 2             # guard cells each side
OS_ORDER_FRAC = 0.75        # OS-CFAR rank fraction of the reference set

N = WIN  # frame length, samples


# --------------------------------------------------------------------------
# Frame-level raw statistics (larger = more target-like)
# --------------------------------------------------------------------------

def batch_energy(frames: np.ndarray) -> np.ndarray:
    return np.mean(np.asarray(frames, float) ** 2, axis=1)


def batch_teo_a1(frames: np.ndarray) -> np.ndarray:
    return S.psi_batch(frames, 1.0)


def batch_dstar(frames: np.ndarray, B_hat: float) -> np.ndarray:
    return S.psi_batch(frames, ALPHA_DEPLOY) - float(B_hat)


def _carrier_basis(f_s: float, n: int):
    """Offline cos/sin basis over t = k/fs (stored constant table on deploy)."""
    t = np.arange(n) / FS
    c = np.cos(2.0 * np.pi * f_s * t)
    s = np.sin(2.0 * np.pi * f_s * t)
    c = c - c.mean()
    s = s - s.mean()
    return c, s


def batch_glrt(frames: np.ndarray, f_s: float) -> np.ndarray:
    """White-noise matched filter on span{cos, sin} at carrier f_s (no PSD)."""
    frames = np.asarray(frames, float)
    F, n = frames.shape
    c, s = _carrier_basis(f_s, n)
    nc = float(np.dot(c, c))
    ns = float(np.dot(s, s))
    xc = frames @ c / np.sqrt(nc)
    xs = frames @ s / np.sqrt(ns)
    return xc ** 2 + xs ** 2


def batch_hf(frames: np.ndarray, cutoff_hz: float = 3000.0) -> np.ndarray:
    frames = np.asarray(frames, float)
    F, n = frames.shape
    X = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    f = np.fft.rfftfreq(n, d=1.0 / FS)
    total = X.sum(axis=1)
    hf = X[:, f >= cutoff_hz].sum(axis=1)
    return np.divide(hf, total, out=np.zeros_like(hf), where=total > 0)


# --------------------------------------------------------------------------
# Temporal CFAR (operated on the ordered frame stream; neighbors stay in time
# order). Base per-cell statistic is frame energy e_i.
# --------------------------------------------------------------------------

def _reference_indices(i: int, T: int, half: int, guard: int) -> np.ndarray:
    lo_l, hi_l = max(0, i - half), i - guard
    lo_r, hi_r = i + guard + 1, min(T, i + half + 1)
    left = np.arange(lo_l, hi_l) if hi_l > lo_l else np.arange(0)
    right = np.arange(lo_r, hi_r) if hi_r > lo_r else np.arange(0)
    return np.concatenate([left, right])


def _cfar_scores(e: np.ndarray, kind: str) -> np.ndarray:
    """Ordered-stream CFAR ratio scores. kind in {'ca', 'os'}."""
    e = np.asarray(e, float)
    T = e.size
    half, guard = CA_OS_HALF_WIN, CA_OS_GUARD
    ref_counts = 2 * (half - guard)
    r = int(round(OS_ORDER_FRAC * ref_counts))
    scores = np.zeros(T)
    if kind == "ca":
        cs = np.concatenate([[0.0], np.cumsum(e)])
        for i in range(T):
            lo_l, hi_l = max(0, i - half), i - guard
            lo_r, hi_r = i + guard + 1, min(T, i + half + 1)
            s_left = cs[hi_l] - cs[lo_l] if hi_l > lo_l else 0.0
            s_right = cs[hi_r] - cs[lo_r] if hi_r > lo_r else 0.0
            n_ref = (hi_l - lo_l) + (hi_r - lo_r)
            if n_ref == 0:
                continue
            mu = (s_left + s_right) / n_ref
            scores[i] = e[i] / mu if mu > 1e-12 else 0.0
        return scores
    for i in range(T):
        ref = e[_reference_indices(i, T, half, guard)]
        if ref.size == 0:
            continue
        q = float(np.sort(ref)[min(r - 1, ref.size - 1)])
        scores[i] = e[i] / q if q > 1e-12 else 0.0
    return scores


def cfar_stream_scores(mixed_frames: np.ndarray, null_frames: np.ndarray,
                       kind: str) -> tuple[np.ndarray, np.ndarray]:
    """Return ordered CFAR scores for mixed and null streams."""
    e_mix = batch_energy(mixed_frames)
    e_null = batch_energy(null_frames)
    return _cfar_scores(e_mix, kind), _cfar_scores(e_null, kind)


# --------------------------------------------------------------------------
# Test cell construction (mirrors S.build_cell_frames but keeps ordered streams)
# --------------------------------------------------------------------------

def build_cell(utt: dict, noise_row: dict, snr_db: float, seed: int):
    rng = np.random.default_rng(H.REAL_RNG if seed is None else seed)
    s = H.load_audio(utt["path"])
    n_path = noise_row.get("file") or noise_row.get("path")
    n_base = H.read_noise_segment(n_path, len(s), rng)
    if len(n_base) < len(s):
        n_base = np.pad(n_base, (0, len(s) - len(n_base)), mode="wrap")
    mixed, n_scaled, realized = H.mix_at_snr(s, n_base, float(snr_db))
    mixed_frames = core.frame_signal(mixed, FS)
    null_frames = core.frame_signal(n_scaled, FS)
    act = H.active_mask(core.frame_signal(s, FS))
    h1_idx = np.where(act)[0]
    h1_idx = H._even_pick(h1_idx, H.MAX_ACTIVE_PER_UTT, rng)
    h1_idx = h1_idx[h1_idx < mixed_frames.shape[0]]
    n_h1 = h1_idx.size
    h0_idx = H._even_pick(np.arange(null_frames.shape[0]),
                          max(n_h1, 1), rng)
    h0_idx = h0_idx[h0_idx < null_frames.shape[0]]
    return {
        "utt_id": utt["utt_id"], "speaker": utt["speaker"],
        "snr_db": float(snr_db), "noise_file": noise_row.get("stem", ""),
        "mixed_frames": mixed_frames, "null_frames": null_frames,
        "h1_idx": h1_idx, "h0_idx": h0_idx,
        "h1_frames": mixed_frames[h1_idx], "h0_frames": null_frames[h0_idx],
        "realized_snr_db": realized,
    }


# --------------------------------------------------------------------------
# Arithmetic budget (integer, element-level over N = WIN; calibrated to the
# actual code paths in this module). Caliber: one FFT of N real samples is
# charged (N/2) log2 N complex multiplies; a complex multiply counts as 4
# real multiplies (2 mult real, 2 mult imag + 1 add) following the frozen
# E9 fixed_point convention. Adds and FFT point counts are reported too.
# --------------------------------------------------------------------------

def _fft_butterfly_mult(N: int) -> float:
    return (N / 2.0) * np.log2(N)  # complex multiplies per FFT


def arithmetic_budget(detector: str, n: int = N) -> dict:
    fft_cplx = _fft_butterfly_mult(n)
    if detector == "energy":
        return {"mults": n, "adds": n - 1 + 1, "fft_calls": 0,
                "fft_points": 0, "fft_complex_mults": 0,
                "fft_real_mults": 0}
    if detector == "teo_a1":
        # batch_psi path: 1 forward + 2 inverse FFT, two multiplier sets.
        fft_calls = 3
        deriv_cplx = 2 * n  # two multiplier sets x N complex mults
        inst = 2 * n       # da^2 and x*d2a
        return {"mults": int(round(4 * fft_calls * fft_cplx + 4 * deriv_cplx + inst)),
                "adds": int(2 * n), "fft_calls": fft_calls,
                "fft_points": fft_calls * n,
                "fft_complex_mults": int(round(fft_calls * fft_cplx)),
                "fft_real_mults": int(round(4 * fft_calls * fft_cplx))}
    if detector == "glrt_220" or detector == "glrt_500" or detector == "glrt_1000":
        # 2 projections dot(x,c), dot(x,s); 2 norms; 2 squares; 2 ratio mults.
        proj = 4 * n
        return {"mults": int(proj + 6), "adds": int(2 * n), "fft_calls": 0,
                "fft_points": 0, "fft_complex_mults": 0, "fft_real_mults": 0}
    if detector == "hf":
        return {"mults": int(round(4 * fft_cplx + (n // 2 + 1) + 1)),
                "adds": int(n // 2 + 1), "fft_calls": 1,
                "fft_points": n, "fft_complex_mults": int(round(fft_cplx)),
                "fft_real_mults": int(round(4 * fft_cplx))}
    if detector in ("ca_cfar", "os_cfar"):
        R = 2 * (CA_OS_HALF_WIN - CA_OS_GUARD)
        if detector == "ca_cfar":
            return {"mults": 1, "adds": int(R - 1), "fft_calls": 0,
                    "fft_points": 0, "fft_complex_mults": 0, "fft_real_mults": 0}
        return {"mults": 1, "adds": int(R * (R - 1) / 2), "fft_calls": 0,
                "fft_points": 0, "fft_complex_mults": 0, "fft_real_mults": 0}
    if detector == "dstar":
        # batch_psi: 1 forward + 2 inverse FFT, two multiplier sets.
        fft_calls = 3
        deriv_cplx = 2 * n
        inst = 2 * n
        return {"mults": int(round(4 * fft_calls * fft_cplx + 4 * deriv_cplx + inst)),
                "adds": int(2 * n), "fft_calls": fft_calls,
                "fft_points": fft_calls * n,
                "fft_complex_mults": int(round(fft_calls * fft_cplx)),
                "fft_real_mults": int(round(4 * fft_calls * fft_cplx))}
    raise ValueError(detector)
