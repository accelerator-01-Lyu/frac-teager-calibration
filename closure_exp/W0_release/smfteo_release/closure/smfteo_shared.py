# -*- coding: utf-8 -*-
"""Shared protocol layer for the 2026-12-28 closure experiments.

One place defines: frame protocol (25 ms / 10 ms / 16 kHz), the deployed order
alpha = 0.45, the dev-only null calibration (B_hat, sigma0, tau) and the
cell-construction rule, so that every closure experiment reports numbers on the
SAME operating point as the manuscript.

Nothing here writes outside 15_Closure_Exp/.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np

EXP_ROOT = pathlib.Path((os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r""))
E4_DIR = EXP_ROOT / "E4"
SHARED = pathlib.Path(__file__).resolve().parent
CALIB_JSON = SHARED / "calibration.json"
INVENTORY_JSON = SHARED / "inventory.json"
DEVPOOL_NPZ = SHARED / "dev_pool.npz"

for _p in (str(EXP_ROOT), str(E4_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from common import smfteo_core as core            # noqa: E402
from common import baselines                      # noqa: E402
from common import metrics                        # noqa: E402
import run_e4_v2 as H                             # noqa: E402

FS = core.FS_TARGET
DT = 1.0 / FS
EDGE_FRAC = H.EDGE_FRAC
WIN = core.frame_params(FS)["win_len"]            # 400 samples = 25 ms
HOP = core.frame_params(FS)["hop_len"]            # 160 samples = 10 ms
ALPHA_DEPLOY = 0.45                               # deployed order (Sec. 5)
ALPHA_REF = 1.0                                   # classical TEO reference
BETAS = (0.01, 0.05)
DEV_N_NULL = 510                                  # paper's dev null pool size
REAL_RNG_SEED = core.REAL_RNG_SEED


def frame_signal(x):
    return core.frame_signal(x, FS)


def psi_batch(frames, alpha):
    """psi_alpha per frame (vectorised, same FFT path as the harness)."""
    frames = np.asarray(frames, dtype=float)
    if frames.ndim == 1:
        frames = frames[None, :]
    return H.batch_psi(frames, float(alpha))


def load_inventory():
    if INVENTORY_JSON.exists():
        return json.loads(INVENTORY_JSON.read_text(encoding="utf-8"))
    inv = H.build_inventory()
    INVENTORY_JSON.write_text(json.dumps(inv), encoding="utf-8")
    return inv


def _noise_rows(inv):
    return [r for rows in inv["noise_pool"].values() for r in rows]


def build_dev_pool(inv=None, n_null=DEV_N_NULL, seed=REAL_RNG_SEED):
    """Dev-only null pool (noise-only frames) + dev H1 pool, exactly the
    recipe of run_e4_v2.calibrate() but with the pool size persisted."""
    inv = inv or load_inventory()
    rng = np.random.default_rng(seed)
    rows = _noise_rows(inv)
    segs = []
    for _ in range(n_null):
        seg, _, _ = H.draw_noise(rows, WIN, rng)
        segs.append(seg)
    null_frames = np.asarray(segs, dtype=np.float32)
    h1_frames = []
    for r in inv["dev_utterances"][: H.DEV_N_UTT]:
        s = H.load_audio(r["path"])
        if len(s) < WIN:
            continue
        n, _, _ = H.draw_noise(rows, len(s), rng)
        mixed, _, _ = H.mix_at_snr(s, n, 0.0)
        fr = core.frame_signal(mixed, FS)
        act = H.active_mask(core.frame_signal(s, FS))
        idx = np.where(act)[0]
        if idx.size == 0:
            continue
        idx = H._even_pick(idx, 8, rng)
        h1_frames.extend(list(fr[idx]))
        if len(h1_frames) >= 240:
            break
    return null_frames, np.asarray(h1_frames[:240], dtype=np.float32)


def calibrate(force=False):
    """Dev-only calibration cache: B_hat(alpha), sigma0(alpha), tau(alpha,beta),
    empirical deflection. Written to shared/calibration.json."""
    if CALIB_JSON.exists() and not force:
        return json.loads(CALIB_JSON.read_text(encoding="utf-8"))
    inv = load_inventory()
    null_frames, h1_frames = build_dev_pool(inv)
    np.savez_compressed(DEVPOOL_NPZ, null=null_frames, h1=h1_frames)
    alphas = sorted(set([round(a, 6) for a in core.alpha_grid()] +
                        [ALPHA_DEPLOY, ALPHA_REF]))
    rec = {}
    for a in alphas:
        p0 = psi_batch(null_frames, a)
        b = float(np.mean(p0))
        s0 = float(np.std(p0 - b, ddof=1))
        p1 = psi_batch(h1_frames, a) if h1_frames.size else np.array([])
        tau = {}
        for beta in BETAS:
            tau[str(beta)] = {
                "gaussian": float(core.threshold_calib(p0 - b, beta=beta,
                                                       method="gaussian")["tau"]),
                "quantile": float(core.threshold_calib(p0 - b, beta=beta,
                                                       method="quantile")["tau"]),
            }
        rec[f"{a:.6f}"] = {
            "alpha": a, "B_hat": b, "sigma0": s0,
            "mu_null": float(np.mean(p0)),
            "deflection": (float(np.mean(p1) - b) / s0) if s0 > 1e-12 and p1.size else None,
            "tau": tau,
            "null_q": {str(q): float(np.quantile(p0 - b, q)) for q in (0.5, 0.9, 0.95, 0.99, 0.999)},
        }
    out = {
        "fs": FS, "win": WIN, "hop": HOP, "edge_frac": EDGE_FRAC,
        "alpha_deploy": ALPHA_DEPLOY, "alpha_ref": ALPHA_REF,
        "dev_n_null": int(null_frames.shape[0]), "dev_n_h1": int(h1_frames.shape[0]),
        "seed": REAL_RNG_SEED, "per_alpha": rec,
        "note": ("Dev-only calibration on the noise-only dev pool; threshold "
                 "tau = z_{1-beta} sigma0(alpha), the manuscript's Gaussian rule."),
    }
    CALIB_JSON.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def op_point(alpha=ALPHA_DEPLOY, beta=0.01):
    """Returns dict(B_hat, sigma0, tau) for the deployed operating point."""
    c = calibrate()
    k = f"{alpha:.6f}"
    r = c["per_alpha"][k]
    return {"alpha": alpha, "B_hat": r["B_hat"], "sigma0": r["sigma0"],
            "tau": r["tau"][str(beta)]["gaussian"], "beta": beta}


def z_scores(frames, alpha=ALPHA_DEPLOY, B_hat=None):
    if B_hat is None:
        B_hat = op_point(alpha)["B_hat"]
    return psi_batch(frames, alpha) - float(B_hat)


# --------------------------------------------------------------------------
# Cell construction (frame selection identical to E4 score_utterance_cell)
# --------------------------------------------------------------------------

def build_cell_frames(utt, noise_row, snr_db, alpha=ALPHA_DEPLOY, seed=None,
                      max_h1=None, max_h0=None):
    """Return dict with H1 frames (speech+noise) and H0 frames (scaled noise)
    for one (utterance, noise clip, SNR) cell, using the E4 selection rule."""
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
    h1_idx = H._even_pick(h1_idx, max_h1 or H.MAX_ACTIVE_PER_UTT, rng)
    h1_idx = h1_idx[h1_idx < mixed_frames.shape[0]]
    h0_idx = H._even_pick(np.arange(null_frames.shape[0]),
                          max_h0 or max(max(h1_idx.size, 1), 1), rng)
    h0_idx = h0_idx[h0_idx < null_frames.shape[0]]
    return {"h1_frames": mixed_frames[h1_idx], "h0_frames": null_frames[h0_idx],
            "realized_snr_db": realized, "utt_id": utt["utt_id"],
            "speaker": utt["speaker"], "snr_db": float(snr_db),
            "noise_file": noise_row.get("stem") or noise_row.get("file") or "",
            "n_h1": int(h1_idx.size), "n_h0": int(h0_idx.size)}


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------

def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def far_pd(null_scores, alt_scores, tau):
    null_scores = np.asarray(null_scores, float)
    alt_scores = np.asarray(alt_scores, float)
    k = int(np.sum(null_scores > tau))
    m = int(np.sum(alt_scores > tau))
    lo, hi = wilson(k, null_scores.size)
    return {
        "far": k / null_scores.size if null_scores.size else float("nan"),
        "far_ci95": [lo, hi], "far_k": k, "n_null": int(null_scores.size),
        "pd": m / alt_scores.size if alt_scores.size else float("nan"),
        "n_alt": int(alt_scores.size),
    }


def auc(scores, labels):
    return metrics.auc_rank(np.asarray(scores, float), np.asarray(labels, int))


def write_json(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")
    return path
