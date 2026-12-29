# -*- coding: utf-8 -*-
"""W4 robustness work package: shared protocol layer.

Reuses the frozen shared protocol (smfteo_shared) and the E4 harness helpers
(H = run_e4_v2). No core operator, frame rule or threshold law is redefined.

Degradation chain per condition
------------------------------
1. background stationary noise segment b (dev/test noise pool, 14 classes);
2. optional impulsive process added to b before the SNR scaling:
   - BG  : Bernoulli-Gaussian, duty p, peak/background-sigma ratio r;
   - ST  : symmetric alpha-stable, scale normalized to unit realized power;
3. speech + noise mixed at target SNR (H.mix_at_snr, same as main experiment);
4. optional axis impairment applied to both the mixed signal and the null
   (RIR / gain / band-limit / spectral tilt).

H0 null frames come from the SAME noise realization at the SAME SNR scaling
(hard rule), and for impulsive conditions the null realization carries the
same impulse process draw as the H1 mix.

Calibration
-----------
- deployed : shared dev stationary null calibration (S.op_point), frozen.
- recal    : dev-only recalibration on degraded dev copies (dev-clean speech
  pool + dev noise pool); test-side data never enters calibration.
"""
from __future__ import annotations

import os
import pathlib
import sys
import math

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
from scipy import signal as sps
from scipy import stats as sps_stats

sys.path.insert(0, r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
import smfteo_shared as S  # noqa: E402
import run_e4_v2 as H  # noqa: E402  (path inserted by shared layer)
from common import smfteo_core as core  # noqa: E402
from common import metrics  # noqa: E402

FS = S.FS
ALPHA = S.ALPHA_DEPLOY
BETA = 0.01
DEV_N_NULL = S.DEV_N_NULL
RNG_SEED = 20261228

# Three stationary background classes carried into the impulsive sweep.
BG_CLASSES = ["traffic", "multi_talker_babble", "vacuum_cleaner"]
SNR_GRID = [-5.0, 0.0, 5.0]
# 40 utts x 3 background classes x 18 null frames = 2160 null frames per
# condition (G12: n_null >= 2000).
N_UTT_PER_CLASS = 40


# ---------------------------------------------------------------------------
# Inventory / sampling
# ---------------------------------------------------------------------------

def all_noise_rows(inv):
    return [r for rows in inv["noise_pool"].values() for r in rows]


def rows_for_class(inv, cls):
    return inv["noise_pool"][cls]


def sample_utts(inv, n_per_class=N_UTT_PER_CLASS, seed=RNG_SEED):
    """Deterministic (utt, background-class) pairing on test-clean.

    Returns list of dicts: utt record + bg_class. Speakers are disjoint from
    dev by construction (inventory property).
    """
    rng = np.random.default_rng(seed)
    test = inv["test_utterances"]
    rng.shuffle(test)
    out = []
    for cls in BG_CLASSES:
        for u in test[:n_per_class]:
            out.append({"utt": u, "bg_class": cls})
    return out


# ---------------------------------------------------------------------------
# Impulsive processes
# ---------------------------------------------------------------------------

def make_impulse(n: int, spec: dict, sigma_bg: float,
                 rng: np.random.Generator) -> np.ndarray:
    """Impulsive process realization.

    spec = {"kind": "bg",  "p": 0.01, "ratio": 10.0}
         | {"kind": "stab", "alpha": 1.5}
    """
    kind = spec["kind"]
    if kind == "bg":
        mask = rng.random(n) < spec["p"]
        imp = np.zeros(n)
        if mask.any():
            imp[mask] = spec["ratio"] * sigma_bg * rng.standard_normal(mask.sum())
        return imp
    if kind == "stab":
        x = sps_stats.levy_stable.rvs(spec["alpha"], 0.0, loc=0.0, scale=1.0,
                                       size=n, random_state=rng.integers(1 << 30))
        sd = float(np.std(x))
        if sd > 1e-12:
            x = x / sd  # equal-power normalization to unit-variance Gaussian
        return x * sigma_bg
    raise ValueError(f"unknown impulse kind {kind}")


# ---------------------------------------------------------------------------
# Axis impairments (device variation)
# ---------------------------------------------------------------------------

def synth_rir(t60: float, rng: np.random.Generator) -> np.ndarray:
    """Synthetic exponentially-decaying RIR with a direct-path delta."""
    n = max(int(FS * t60), FS // 2)
    t = np.arange(n) / FS
    decay = np.exp(-6.9 * t / t60)
    h = rng.standard_normal(n) * decay
    h[0] += 1.0
    h /= np.linalg.norm(h)
    return h


def _bandlimit_roundtrip(x: np.ndarray, lo: float = 300.0,
                         hi: float = 3400.0) -> np.ndarray:
    """Band-limited round trip: 16k -> 8k -> 16k, Butterworth bandpass."""
    nyq = FS / 2.0
    bp = sps.butter(4, [lo / nyq, hi / nyq], btype="bandpass")
    x = sps.filtfilt(bp[0], bp[1], x)
    x8 = sps.resample_poly(x, 1, 2)
    x16 = sps.resample_poly(x8, 2, 1)
    if len(x16) < len(x):
        x16 = np.pad(x16, (0, len(x) - len(x16)))
    else:
        x16 = x16[:len(x)]
    return x16


def _tilt(x: np.ndarray, slope_db_oct: float) -> np.ndarray:
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, d=1.0 / FS)
    f0 = 1000.0
    expo = slope_db_oct / 20.0  # 6 dB/oct -> 0.3
    g = np.ones_like(f)
    pos = f > 0
    g[pos] = (f[pos] / f0) ** expo
    return np.fft.irfft(X * g, n)


def apply_axis(axis: dict | None, mixed: np.ndarray, null: np.ndarray,
               speech: np.ndarray, rng: np.random.Generator):
    """Apply axis impairment to (mixed, null). Returns (mixed, null).

    axis = None | {"axis": "rir", "t60": 0.4}
                | {"axis": "gain", "db": 3.0}
                | {"axis": "bandlimit"}
                | {"axis": "tilt", "db_oct": 6.0}
    """
    if axis is None:
        return mixed, null
    name = axis["axis"]
    if name == "rir":
        h = synth_rir(axis["t60"], rng)
        mixed = sps.fftconvolve(speech, h)[:len(speech)]
        # null is convolved with the same RIR at the SNR scaling applied later
        null = sps.fftconvolve(null, h)[:len(speech)]
        return mixed, null
    if name == "gain":
        g = 10.0 ** (axis["db"] / 20.0)
        return mixed * g, null * g
    if name == "bandlimit":
        lo, hi = axis.get("lo", 300.0), axis.get("hi", 3400.0)
        return _bandlimit_roundtrip(mixed, lo, hi), _bandlimit_roundtrip(null, lo, hi)
    if name == "tilt":
        return _tilt(mixed, axis["db_oct"]), _tilt(null, axis["db_oct"])
    raise ValueError(f"unknown axis {name}")


# ---------------------------------------------------------------------------
# Cell construction (generalized frame rule; same selection logic as E4)
# ---------------------------------------------------------------------------

def build_cell(utt: dict, bg_row: dict, snr_db: float, seed: int,
               impulse: dict | None = None, axis: dict | None = None,
               win_ms: float = 25.0, hop_ms: float = 10.0,
               max_h1: int = 18):
    """Return H1 frames, H0 frames, realized SNR, with the E4 selection rule.

    Framing/active mask are rebuilt from the clean speech for the requested
    window/hop (frame-length experiment does not reuse 25 ms frames).
    """
    rng = np.random.default_rng(seed)
    s = H.load_audio(utt["path"])
    n_base = H.read_noise_segment(bg_row["file"], len(s), rng)
    if len(n_base) < len(s):
        n_base = np.pad(n_base, (0, len(s) - len(n_base)), mode="wrap")

    if impulse is not None:
        sigma_bg = float(np.std(n_base))
        imp = make_impulse(len(n_base), impulse, sigma_bg, rng)
        n_base = n_base + imp

    mixed, n_scaled, realized = H.mix_at_snr(s, n_base, snr_db)

    if axis is not None and axis["axis"] == "rir":
        # RIR convolves speech and noise before the SNR mix; rebuild mix.
        h = synth_rir(axis["t60"], rng)
        s_rev = sps.fftconvolve(s, h)[:len(s)]
        n_rev = sps.fftconvolve(n_base, h)[:len(s)]
        mixed, n_scaled, realized = H.mix_at_snr(s_rev, n_rev, snr_db)
    else:
        mixed, n_scaled = apply_axis(axis, mixed, n_scaled, s, rng)

    mixed_fr = core.frame_signal(mixed, FS, win_ms, hop_ms)
    null_fr = core.frame_signal(n_scaled, FS, win_ms, hop_ms)
    clean_fr = core.frame_signal(s, FS, win_ms, hop_ms)
    act = H.active_mask(clean_fr)

    h1_idx = np.where(act)[0]
    h1_idx = H._even_pick(h1_idx, max_h1, rng)
    h1_idx = h1_idx[h1_idx < mixed_fr.shape[0]]
    h0_idx = H._even_pick(np.arange(null_fr.shape[0]),
                          max(h1_idx.size, 1), rng)
    h0_idx = h0_idx[h0_idx < null_fr.shape[0]]
    return {
        "h1_frames": mixed_fr[h1_idx],
        "h0_frames": null_fr[h0_idx],
        "realized_snr": realized,
        "utt_id": utt["utt_id"],
        "speaker": utt["speaker"],
    }


# ---------------------------------------------------------------------------
# Dev-only recalibration on degraded copies
# ---------------------------------------------------------------------------

def dev_recalibrate(inv, impulse: dict | None, axis: dict | None,
                    win_ms: float, hop_ms: float, seed: int = RNG_SEED):
    """Dev-only threshold recalibration on degraded dev null segments.

    Returns {B_hat, sigma0, tau, n_null}. Test-side data is never touched.
    """
    rng = np.random.default_rng(seed)
    rows = all_noise_rows(inv)
    segs = []
    for _ in range(DEV_N_NULL):
        seg, _, _ = H.draw_noise(rows, 4096, rng)
        if impulse is not None:
            sigma_bg = float(np.std(seg))
            seg = seg + make_impulse(len(seg), impulse, sigma_bg, rng)
        # apply the same axis impairment to the dev null copy
        seg_m, seg_n = apply_axis(axis, seg, seg, seg, rng)
        _fr = core.frame_signal(seg_n, FS, win_ms, hop_ms)
        segs.append(_fr)
    null_frames = np.concatenate(segs, axis=0)
    psi = S.psi_batch(null_frames, ALPHA)
    b_hat = float(np.mean(psi))
    s0 = float(np.std(psi - b_hat, ddof=1))
    tau = float(sps_stats.norm.ppf(1.0 - BETA) * s0)
    return {"B_hat": b_hat, "sigma0": s0, "tau": tau,
            "n_null": int(null_frames.shape[0])}


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def metrics_block(z0: np.ndarray, z1: np.ndarray, tau: float) -> dict:
    far = S.far_pd(z0, z1, tau)
    scores = np.concatenate([z0, z1])
    labels = np.concatenate([np.zeros(z0.size, int), np.ones(z1.size, int)])
    auc = S.auc(scores, labels)
    dp = metrics.dprime(scores, labels)
    return {
        "far": far["far"], "far_ci95": far["far_ci95"], "far_k": far["far_k"],
        "n_null": far["n_null"], "pd": far["pd"], "n_alt": far["n_alt"],
        "auc": auc, "dprime": dp, "tau": float(tau),
    }


def score_condition(inv, pairing: list, snr_db: float, impulse, axis,
                    calib: dict, win_ms: float, hop_ms: float,
                    seed: int) -> dict:
    """Pool H1/H0 frames across utterances, then score against calib."""
    z1_all, z0_all, clusters = [], [], []
    realized = []
    for i, pc in enumerate(pairing):
        rows = rows_for_class(inv, pc["bg_class"])
        row = rows[(seed + i) % len(rows)]
        cell = build_cell(pc["utt"], row, snr_db, seed + i,
                          impulse=impulse, axis=axis,
                          win_ms=win_ms, hop_ms=hop_ms)
        if cell["h1_frames"].size == 0 or cell["h0_frames"].size == 0:
            continue
        z1_all.append(S.z_scores(cell["h1_frames"], ALPHA, calib["B_hat"]))
        z0_all.append(S.z_scores(cell["h0_frames"], ALPHA, calib["B_hat"]))
        clusters += [cell["utt_id"]] * cell["h1_frames"].shape[0]
        realized.append(cell["realized_snr"])
    z1 = np.concatenate(z1_all)
    z0 = np.concatenate(z0_all)
    out = metrics_block(z0, z1, calib["tau"])
    out["realized_snr_db"] = float(np.nanmean(realized)) if realized else float("nan")
    out["n_utt"] = len(realized)
    return out
