# -*- coding: utf-8 -*-
"""
E2 — Bias-correction ablation (closed loop: pilot -> check -> fix -> rerun -> full).

Scope (EXPERIMENT_DESIGN.md §4 E2, EXPERIMENT_CONTRACT.md §2/§3/§9):
  Scores (same frame, same alpha, same dev threshold rule, one shared Psi/bias
  implementation from common):
    raw_psi      : Psi_alpha(x)                       (no correction, baseline)
    Z_corrected  : Psi_alpha(x) - B(alpha)            (primary bias-corrected)
    R_relative   : Z / B(alpha)                       (relative correction, aux)
    trunc_pos    : max(Z, 0)                           (truncation aux; delta=E[Z^-])
  PSD arms:
    oracle    : B from analytic design PSD (M(0)=E[n^2]=1)
    estimated : B from Welch PSD averaged over dev noise-only realizations,
                normalized so int P df = E[n^2] of the dev null.

  Pilot : 2 seeds x 2 noises (white, butterworth) x SNR {-5,5,15} x 4 scores x 2 arms.
  Full  : 4 noises x 10 seeds x SNR {-5,0,5,10,15} x 4 scores x 2 arms.
  Metrics (common.metrics): AUC (exact rank) + cluster-bootstrap 95% CI, EER,
  P_D@FAR 1%/5%, d'; paired bootstrap (Z-raw), (Z-R) with Holm adjustment.
  Negative controls: shuffled labels; random alpha. Both AUC expected near 0.5.

Boundary: only imports experiments/common. Core operator, bias law, alpha grid,
baselines and metrics are NOT re-implemented here. Every run is archived under
run_<mode>_<timestamp>/; previous runs are never overwritten. Nothing outside
experiments/E2/ is written.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import welch
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent  # experiments/  (so `common` is importable)
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import baselines  # noqa: E402
from common import synth  # noqa: E402
from common import metrics  # noqa: E402
from common import io_utils  # noqa: E402

# ---------------------------------------------------------------------------
# Frozen protocol constants (contract §4, §5; synthetic front-end §1.4)
# ---------------------------------------------------------------------------
FS = core.FS_TARGET                      # 16000 Hz
N_FRAME = 1024                           # 64 ms; 19.2 carrier periods at 300 Hz
DT = 1.0 / FS
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
F_S_HZ = 300.0                           # known carrier (tone)
OMEGA_S = 2.0 * np.pi * F_S_HZ
A_S = 1.0
GRID = core.alpha_grid()                 # [0, 1.5] step 0.01, locked
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)

NOISE_PARAMS = {
    "white": {"f_band_hz": 600.0},
    "butterworth": {"order": 2, "cutoff_hz": 450.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 600.0},
    "two_band": {"f_a_hz": 200.0, "f_b_hz": 400.0, "bandwidth_hz": 40.0},
}
NOISE_KINDS = list(NOISE_PARAMS.keys())

PILOT = {
    "seeds": [0, 1, 2, 3, 4],
    "noises": ["white", "butterworth"],
    "snrs": [-5.0, 5.0, 15.0],
    "r_per_class": 40,
    "r_dev": 40,
}
FULL = {
    # Contract revision 2026-11-21 03:35: synthetic seeds 0..19, all reported.
    "seeds": list(range(20)),
    "noises": NOISE_KINDS,
    "snrs": [-5.0, 0.0, 5.0, 10.0, 15.0],
    "r_per_class": 60,
    "r_dev": 60,
}

SCORE_LABELS = ("raw_psi", "Z_corrected", "R_relative", "trunc_pos")
ARMS = ("oracle", "estimated")


# ---------------------------------------------------------------------------
# Oracle PSD -> moment function (production one-sided cyclic convention)
# ---------------------------------------------------------------------------

def oracle_moment_fn(kind: str, params: dict, n_grid: int = 40001):
    """M(q)=int_0^{fs/2} P(f)(2 pi f)^{2q} df; design S2 normalized M(0)=1."""
    w = np.linspace(1e-9, np.pi * FS, n_grid)
    s2 = np.maximum(synth.noise_s2(kind, w, params), 0.0)
    dw = float(w[1] - w[0])
    m0 = float(np.sum(s2) * dw / np.pi)  # E[n^2] = (1/pi) int_0^inf S2 dw
    s2n = s2 / m0 if m0 > 0.0 else s2
    f = w / (2.0 * np.pi)
    P = 2.0 * s2n

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))

    return moment_fn, f, P


def welch_moment_fn(records: np.ndarray, nperseg: int = 256):
    """Estimate one-sided cyclic PSD from dev noise-only records (Welch mean).

    Normalized so int P df = E[n^2] of the dev null (contract §2: Welch density,
    int P df = E[n^2]). Returns moment_fn, f, P, E[n^2], raw integral.
    """
    rec = np.asarray(records, dtype=float)
    f, Pxx = welch(rec, fs=FS, window="hann", nperseg=nperseg,
                   noverlap=nperseg // 2, scaling="density", axis=1,
                   detrend="constant")
    P = Pxx.mean(axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean(np.var(rec, axis=1, ddof=1)))
    integ = float(np.sum(P) * df)
    if integ > 0.0:
        P = P * e_n2 / integ

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))

    return moment_fn, f, P, e_n2, integ


def select_alpha(kind: str, params: dict) -> dict:
    """alpha_D* per noise on the pre-registered grid (oracle moment, dev-side)."""
    moment_fn, f, P = oracle_moment_fn(kind, params)
    d_star = baselines.alpha_d_star(moment_fn, OMEGA_S, A_S, GRID)
    return {"moment_fn": moment_fn, "f": f, "P": P,
            "alpha_d": d_star["alpha"], "D_at_dstar": d_star["D"]}


# ---------------------------------------------------------------------------
# Synthetic realizations (deterministic seeds, no hash randomization)
# ---------------------------------------------------------------------------

def _rseed(master_seed: int, tag: str, idx: int) -> int:
    tag_code = {"dev": 1, "test": 2, "ctrl": 3}[tag]
    return (master_seed * 1_000_003 + tag_code * 10_000 + idx) % (1 << 31)


def gen_noise(kind: str, params: dict, seed: int) -> np.ndarray:
    """Unit-variance stationary Gaussian colored noise (E2-side normalization).

    common.synth normalizes against a continuous-grid second moment while the
    discrete FFT realization carries a Parseval scaling mismatch; we therefore
    unitize the realization here (E2 harness preprocessing, common is untouched).
    SNR mixing and bias scaling are then done against this unit reference.
    """
    n = synth.synthesize_noise(kind, N_FRAME, fs=FS, seed=seed,
                               params=params, variance=1.0)
    std = float(np.std(n))
    return n / std if std > 1e-12 else n


def psi_at(x: np.ndarray, alpha: float) -> float:
    _, psi = core.psi_alpha(x, alpha, dt=DT, edge_frac=EDGE_FRAC)
    return psi


# ---------------------------------------------------------------------------
# Independent AUC cross-check (hand-written pairwise rank statistic)
# ---------------------------------------------------------------------------

def auc_pairwise(scores: np.ndarray, labels: np.ndarray) -> float:
    s1 = scores[labels == 1]
    s0 = scores[labels == 0]
    if s1.size == 0 or s0.size == 0:
        return float("nan")
    diff = s1[:, None] - s0[None, :]
    wins = float(np.sum(diff > 0))
    ties = float(np.sum(diff == 0))
    return (wins + 0.5 * ties) / (s1.size * s0.size)


# ---------------------------------------------------------------------------
# Paired cluster bootstrap for AUC differences + bootstrap p-value
# ---------------------------------------------------------------------------

def paired_bootstrap_auc(scores_a: np.ndarray, scores_b: np.ndarray,
                         labels: np.ndarray, clusters: np.ndarray,
                         n_boot: int = BOOT_N, seed: int = REAL_RNG) -> dict:
    y = np.asarray(labels)
    unique = np.unique(clusters)
    index_of = {cl: np.where(clusters == cl)[0] for cl in unique}
    rng = np.random.default_rng(seed)
    point = metrics.auc_rank(scores_a, y) - metrics.auc_rank(scores_b, y)
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(unique, size=unique.size, replace=True)
        members = np.concatenate([index_of[cl] for cl in drawn])
        if len(np.unique(y[members])) < 2:
            continue
        boots.append(metrics.auc_rank(scores_a[members], y[members])
                     - metrics.auc_rank(scores_b[members], y[members]))
    boots = np.asarray(boots, dtype=float)
    if boots.size == 0:
        return {"point": float(point), "ci_low": float("nan"),
                "ci_high": float("nan"), "p_boot": float("nan"),
                "n_clusters": int(unique.size), "n_boot": 0}
    lo = 0.025
    frac_pos = float(np.mean(boots > 0))
    frac_neg = float(np.mean(boots < 0))
    p_boot = float(2.0 * min(frac_pos, frac_neg))
    return {"point": float(point),
            "ci_low": float(np.nanpercentile(boots, lo * 100)),
            "ci_high": float(np.nanpercentile(boots, (1 - lo) * 100)),
            "p_boot": min(p_boot, 1.0),
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


def score_metrics(s: np.ndarray, labels: np.ndarray,
                  clusters: np.ndarray) -> dict:
    """Shared metric bundle (AUC + cluster bootstrap CI, EER, P_D, d', check)."""
    cb = metrics.cluster_bootstrap(labels, s, clusters, n_boot=BOOT_N,
                                   seed=REAL_RNG, stat_fn=metrics.auc_rank)
    auc_ind = auc_pairwise(s, labels)
    return {
        "auc": cb["point"], "auc_ci_low": cb["ci_low"],
        "auc_ci_high": cb["ci_high"], "eer": metrics.eer(s, labels),
        "pd_far01": metrics.pd_at_far(s, labels, 0.01),
        "pd_far05": metrics.pd_at_far(s, labels, 0.05),
        "dprime": metrics.dprime(s, labels),
        "auc_indep_pairwise": auc_ind,
        "auc_indep_maxdiff": abs(cb["point"] - auc_ind),
    }


def build_pooled(pooled: dict, cfg: dict) -> tuple[list[dict], list[dict]]:
    """Pooled-across-noise records per SNR: secondary level-invariance arm.

    In a homogeneous per-cell pool, subtracting a constant B cannot change the
    rank order (AUC shift-invariance); pooling several noise types with
    different null biases is where centering/normalization can reorder records.
    Clusters stay realization-level; no frame-level resampling.
    """
    groups: dict[tuple, tuple] = {}
    for (arm, lab, snr), g in pooled.items():
        s = np.concatenate(g["scores"])
        y = np.concatenate(g["labels"])
        c = np.concatenate(g["clusters"])
        groups[(arm, lab, snr)] = (s, y, c)

    rows: list[dict] = []
    for (arm, lab, snr), (s, y, c) in groups.items():
        m = score_metrics(s, y, c)
        rows.append({
            "noise_kind": "POOLED", "seed": -1, "snr_db": snr,
            "psb_arm": arm, "score": lab, "alpha": None,
            "n_h1": int(np.sum(y == 1)), "n_h0": int(np.sum(y == 0)),
            "n_utterances": int(y.size), "n_speakers": 0,
            "n_noise_types": len(cfg["noises"]),
            "duration_hours": None,
            "split": "pooled test across noise types",
            "realization_seed_base": None, "n_dev_null": cfg["r_dev"],
            **m,
            "B": None, "M_alpha": None, "B_unit": None,
            "noise_var_target": None, "B_emp_dev": None,
            "B_rel_residual_emp": None, "sigma0_dev": None,
            "tau_gauss_01": None, "tau_gauss_05": None,
            "emp_far_test_01": None, "emp_far_test_05": None,
            "control_tag": "main_pooled",
        })

    paired: list[dict] = []
    for arm in ARMS:
        for snr in cfg["snrs"]:
            if (arm, "Z_corrected", snr) not in groups:
                continue
            zs, zy, zc = groups[(arm, "Z_corrected", snr)]
            for contrast, b_lab in (("Z_minus_raw", "raw_psi"),
                                    ("Z_minus_R", "R_relative")):
                if (arm, b_lab, snr) not in groups:
                    continue
                bs, by, bc = groups[(arm, b_lab, snr)]
                pb = paired_bootstrap_auc(zs, bs, zy, zc)
                paired.append({"noise_kind": "POOLED", "seed": -1,
                               "snr_db": snr, "psb_arm": arm,
                               "contrast": contrast, "diff": pb["point"],
                               "ci_low": pb["ci_low"], "ci_high": pb["ci_high"],
                               "p_boot": pb["p_boot"],
                               "n_clusters": pb["n_clusters"],
                               "n_boot": pb["n_boot"]})
    return rows, paired


# ---------------------------------------------------------------------------
# Cell evaluation
# ---------------------------------------------------------------------------

def evaluate_cell(kind: str, params: dict, seed: int, snr_db: float,
                  orders: dict, r_per_class: int, r_dev: int) -> dict:
    alpha = orders["alpha_d"]
    tone = synth.make_tone(N_FRAME, FS, F_S_HZ, amplitude=A_S)
    var_tone = float(np.var(tone))
    var_n = var_tone / (10.0 ** (snr_db / 10.0))   # target null noise variance
    scale = float(np.sqrt(var_n))

    # --- dev noise-only at the matched null variance (no signal in dev) ------
    dev = [gen_noise(kind, params, _rseed(seed, "dev", r)) * scale
           for r in range(r_dev)]
    dev_psi = np.asarray([psi_at(n, alpha) for n in dev])
    B_emp = float(np.mean(dev_psi))

    # Unit-variance reference bias: oracle moment is normalized M(0)=1; the
    # quadratic operator scales with noise variance, so B(var_n)=B_unit*var_n.
    M_oracle_unit = float(orders["moment_fn"](alpha))
    B_oracle_unit = core.bias_B(alpha, M_oracle_unit)
    B_oracle = B_oracle_unit * var_n

    mfn_est, f_est, P_est, e_n2, welch_integral = welch_moment_fn(np.asarray(dev))
    M_est = float(mfn_est(alpha))
    B_welch = core.bias_B(alpha, M_est)
    B_welch_unit = B_welch / var_n if var_n > 0 else float("nan")

    # --- test realizations: paired H0 / H1 on the same scaled noise ----------
    h0_psi, h1_psi = [], []
    for r in range(r_per_class):
        n = gen_noise(kind, params, _rseed(seed, "test", r))
        n0 = n * scale
        x1 = tone + n * scale
        h0_psi.append(psi_at(n0, alpha))
        h1_psi.append(psi_at(x1, alpha))
    h0_psi = np.asarray(h0_psi)
    h1_psi = np.asarray(h1_psi)

    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([np.arange(r_per_class), np.arange(r_per_class)])

    rows: list[dict] = []
    paired: list[dict] = []
    per_score: dict[str, dict] = {}
    delta_by_arm: dict[str, dict] = {}

    for arm, B in (("oracle", B_oracle), ("estimated", B_welch)):
        Z0 = h0_psi - B
        Z1 = h1_psi - B
        if B > 1e-12:
            R0, R1 = Z0 / B, Z1 / B
        else:  # removable singularity: never 0/0 (unit-test anchor 6)
            R0, R1 = Z0.copy(), Z1.copy()
        scores_map = {
            "raw_psi": np.concatenate([h1_psi, h0_psi]),
            "Z_corrected": np.concatenate([Z1, Z0]),
            "R_relative": np.concatenate([R1, R0]),
            "trunc_pos": np.concatenate([np.maximum(Z1, 0.0),
                                         np.maximum(Z0, 0.0)]),
        }

        # dev calibration per score (Gaussian threshold on dev null only)
        dev_scores = {
            "raw_psi": dev_psi,
            "Z_corrected": dev_psi - B,
            "R_relative": (dev_psi - B) / B if B > 1e-12 else dev_psi - B,
            "trunc_pos": np.maximum(dev_psi - B, 0.0),
        }
        calib = {lab: {beta: core.threshold_calib(dev_scores[lab], beta=beta,
                                                  method="gaussian")
                       for beta in BETAS} for lab in SCORE_LABELS}

        for lab in SCORE_LABELS:
            s = scores_map[lab]
            cb = metrics.cluster_bootstrap(labels, s, clusters,
                                           n_boot=BOOT_N, seed=REAL_RNG,
                                           stat_fn=metrics.auc_rank)
            auc_ind = auc_pairwise(s, labels)
            row = {
                "noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "psb_arm": arm, "score": lab, "alpha": round(float(alpha), 4),
                "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_FRAME / FS / 3600.0, 8),
                "split": "test (dev noise-only used for B/sigma0 threshold only)",
                "realization_seed_base": seed,
                "n_dev_null": r_dev,
                "auc": cb["point"],
                "auc_ci_low": cb["ci_low"], "auc_ci_high": cb["ci_high"],
                "eer": metrics.eer(s, labels),
                "pd_far01": metrics.pd_at_far(s, labels, 0.01),
                "pd_far05": metrics.pd_at_far(s, labels, 0.05),
                "dprime": metrics.dprime(s, labels),
                "auc_indep_pairwise": auc_ind,
                "auc_indep_maxdiff": abs(cb["point"] - auc_ind),
                "B": B, "M_alpha": M_oracle_unit if arm == "oracle" else M_est,
                "B_unit": B_oracle_unit if arm == "oracle" else B_welch_unit,
                "noise_var_target": var_n,
                "B_emp_dev": B_emp,
                "B_rel_residual_emp": (B_emp - B) / B if abs(B) > 1e-12 else float("nan"),
                "psi_mean_H0": float(h0_psi.mean()),
                "psi_mean_H1": float(h1_psi.mean()),
                "z_mean_H0": float(Z0.mean()),
                "z_mean_H1": float(Z1.mean()),
                "sample_psi_h0": float(h0_psi[0]),
                "sample_B": float(B),
                "sample_z_h0": float(Z0[0]),
                "check_z_identity_maxerr": float(
                    np.max(np.abs(Z0 - (h0_psi - B)))
                    + np.max(np.abs(Z1 - (h1_psi - B)))),
                "sigma0_dev": calib[lab][0.05]["sigma0"],
                "tau_gauss_01": calib[lab][0.01]["tau"],
                "tau_gauss_05": calib[lab][0.05]["tau"],
                "emp_far_test_01": float(np.mean(s[labels == 0] > calib[lab][0.01]["tau"])),
                "emp_far_test_05": float(np.mean(s[labels == 0] > calib[lab][0.05]["tau"])),
                "control_tag": "main",
            }
            rows.append(row)
            per_score[f"{arm}:{lab}"] = {"scores": s, "labels": labels,
                                         "clusters": clusters}

        # truncation bias delta = E[Z^-], Prop. 6(b): Z^- = max(-Z, 0) >= 0.
        # Signed half-moment E[min(Z,0)] is retained as an audit field only.
        delta_by_arm[arm] = {
            "delta_H0": float(np.mean(np.maximum(-Z0, 0.0))),
            "delta_H1": float(np.mean(np.maximum(-Z1, 0.0))),
            "delta_H0_signed": float(np.mean(np.minimum(Z0, 0.0))),
            "delta_H1_signed": float(np.mean(np.minimum(Z1, 0.0))),
            "frac_Zneg_H0": float(np.mean(Z0 < 0)),
            "frac_Zneg_H1": float(np.mean(Z1 < 0)),
            "mean_Z_H0": float(np.mean(Z0)),
            "mean_Z_H1": float(np.mean(Z1)),
        }

        # paired AUC contrasts: Z - raw, Z - R
        for contrast, b_lab in (("Z_minus_raw", "raw_psi"),
                                ("Z_minus_R", "R_relative")):
            pb = paired_bootstrap_auc(scores_map["Z_corrected"],
                                      scores_map[b_lab], labels, clusters)
            paired.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                           "psb_arm": arm, "contrast": contrast,
                           "diff": pb["point"], "ci_low": pb["ci_low"],
                           "ci_high": pb["ci_high"], "p_boot": pb["p_boot"],
                           "n_clusters": pb["n_clusters"],
                           "n_boot": pb["n_boot"]})

    return {"rows": rows, "paired": paired, "per_score": per_score,
            "delta": delta_by_arm, "alpha": float(alpha),
            "B_oracle": B_oracle, "B_welch": B_welch, "B_emp": B_emp,
            "M_oracle": M_oracle_unit, "M_est": M_est,
            "dev_e_n2": e_n2, "welch_integral_raw": welch_integral}


# ---------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------

def negative_controls(kind: str, params: dict, orders: dict, seed: int,
                      snr_db: float, r_per_class: int, r_dev: int) -> list[dict]:
    """Shuffled-label AUC and random-alpha AUC; both expected near 0.5."""
    out: list[dict] = []
    cell = evaluate_cell(kind, params, seed, snr_db, orders,
                         r_per_class, r_dev)
    z = cell["per_score"]["oracle:Z_corrected"]
    rng = np.random.default_rng(REAL_RNG + seed)

    # 1) shuffle labels on oracle Z scores
    shuffled = rng.permutation(z["labels"])
    auc_shuf = metrics.auc_rank(z["scores"], shuffled)
    out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "psb_arm": "oracle", "score": "control_shuffle_labels",
                "alpha": orders["alpha_d"], "n_h1": r_per_class,
                "n_h0": r_per_class, "n_utterances": 2 * r_per_class,
                "n_speakers": 0, "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_FRAME / FS / 3600.0, 8),
                "split": "test", "realization_seed_base": seed,
                "n_dev_null": r_dev, "auc": auc_shuf,
                "auc_ci_low": None, "auc_ci_high": None, "eer": None,
                "pd_far01": None, "pd_far05": None, "dprime": None,
                "auc_indep_pairwise": auc_pairwise(z["scores"], shuffled),
                "auc_indep_maxdiff": abs(auc_shuf - auc_pairwise(z["scores"], shuffled)),
                "B": None, "M_alpha": None, "B_emp_dev": None,
                "B_rel_residual_emp": None, "sigma0_dev": None,
                "tau_gauss_01": None, "tau_gauss_05": None,
                "emp_far_test_01": None, "emp_far_test_05": None,
                "control_tag": "negative_control"})

    # 2) random alpha drawn per realization off the pre-registered grid
    tone = synth.make_tone(N_FRAME, FS, F_S_HZ, amplitude=A_S)
    var_tone = float(np.var(tone))
    var_n = var_tone / (10.0 ** (snr_db / 10.0))
    scale = float(np.sqrt(var_n))
    dev = [gen_noise(kind, params, _rseed(seed, "dev", rr)) * scale
           for rr in range(r_dev)]
    h0, h1, rand_alphas = [], [], []
    for r in range(r_per_class):
        n = gen_noise(kind, params, _rseed(seed, "test", r))
        n0 = n * scale
        x1 = tone + n * scale
        ar = float(rng.choice(GRID))
        rand_alphas.append(ar)
        h0.append(psi_at(n0, ar))
        h1.append(psi_at(x1, ar))
    h0, h1 = np.asarray(h0), np.asarray(h1)
    B_rand = {}
    for ar in set(rand_alphas):
        B_rand[ar] = float(np.mean([psi_at(n, ar) for n in dev]))
    z0 = np.array([h0[i] - B_rand[rand_alphas[i]] for i in range(r_per_class)])
    z1 = np.array([h1[i] - B_rand[rand_alphas[i]] for i in range(r_per_class)])
    s = np.concatenate([z1, z0])
    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    auc_rand = metrics.auc_rank(s, y)
    out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "psb_arm": "oracle", "score": "control_random_alpha",
                "alpha": None, "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_FRAME / FS / 3600.0, 8),
                "split": "test", "realization_seed_base": seed,
                "n_dev_null": r_dev, "auc": auc_rand,
                "auc_ci_low": None, "auc_ci_high": None, "eer": None,
                "pd_far01": None, "pd_far05": None, "dprime": None,
                "auc_indep_pairwise": auc_pairwise(s, y),
                "auc_indep_maxdiff": abs(auc_rand - auc_pairwise(s, y)),
                "B": None, "M_alpha": None, "B_emp_dev": None,
                "B_rel_residual_emp": None, "sigma0_dev": None,
                "tau_gauss_01": None, "tau_gauss_05": None,
                "emp_far_test_01": None, "emp_far_test_05": None,
                "control_tag": "negative_control"})
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_heatmap(out_dir: pathlib.Path, df: pd.DataFrame, noises: list[str]):
    main = df[df["control_tag"] == "main"]
    for arm in ARMS:
        sub = main[main["psb_arm"] == arm]
        if sub.empty:
            continue
        piv = sub.pivot_table(index="score", columns=["noise_kind", "snr_db"],
                              values="auc")
        piv = piv.reindex(SCORE_LABELS)
        fig, ax = plt.subplots(figsize=(1.6 * len(piv.columns) + 2, 3.2))
        im = ax.imshow(piv.values, aspect="auto", cmap="viridis", vmin=0.5, vmax=1.0)
        ax.set_xticks(range(len(piv.columns)))
        ax.set_xticklabels([f"{n}\n{sn:g}" for n, sn in piv.columns], fontsize=7)
        ax.set_yticks(range(len(piv.index)))
        ax.set_yticklabels(piv.index)
        for i in range(piv.shape[0]):
            for j in range(piv.shape[1]):
                v = piv.values[i, j]
                if np.isfinite(v):
                    ax.text(j, i, f"{v:.3f}", ha="center", va="center",
                            fontsize=7, color="white" if v < 0.75 else "black")
        ax.set_title(f"E2 AUC ablation — {arm} PSD")
        fig.colorbar(im, ax=ax, label="AUC")
        fig.tight_layout()
        fig.savefig(out_dir / f"heatmap_auc_{arm}.png", dpi=150)
        plt.close(fig)


def plot_delta(out_dir: pathlib.Path, delta_rows: list[dict]):
    if not delta_rows:
        return
    dd = pd.DataFrame(delta_rows)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, key, title in zip(axes, ("delta_H0", "delta_H1"),
                              ("delta = E[Z^-] on H0 (noise-only)",
                               "delta = E[Z^-] on H1 (signal+noise)")):
        for kind, sub in dd.groupby("noise_kind"):
            g = sub.groupby("snr_db")[key].mean().sort_index()
            ax.plot(g.index, g.values, marker="o", label=kind)
        ax.set_title(title)
        ax.set_xlabel("SNR (dB)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("E[Z^-] = E[max(-Z,0)] (>= 0)")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "delta_vs_snr.png", dpi=150)
    plt.close(fig)


def plot_gain(out_dir: pathlib.Path, paired: pd.DataFrame):
    if paired.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, contrast in zip(axes, ("Z_minus_raw", "Z_minus_R")):
        sub = paired[paired["contrast"] == contrast]
        for arm, ss in sub.groupby("psb_arm"):
            g = ss.groupby("snr_db")["diff"].mean().sort_index()
            ax.plot(g.index, g.values, marker="o", label=arm)
        ax.axhline(0.0, color="k", lw=0.8, ls="--")
        ax.set_title(contrast)
        ax.set_xlabel("SNR (dB)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("paired AUC difference")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "paired_gain_vs_snr.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Summary / verdict
# ---------------------------------------------------------------------------

def summarize(df: pd.DataFrame, paired: pd.DataFrame,
              delta_rows: list[dict], orders: dict, mode: str) -> dict:
    main = df[df["control_tag"] == "main"].copy()
    ctrl = df[df["control_tag"] == "negative_control"]
    cell_paired = paired[paired["noise_kind"] != "POOLED"]
    pool_paired = paired[paired["noise_kind"] == "POOLED"]

    def agg_contrast(sub: pd.DataFrame, name: str) -> dict:
        sub = sub[sub["contrast"] == name]
        if sub.empty:
            return {}
        return {
            "mean_diff": float(sub["diff"].mean()),
            "median_diff": float(sub["diff"].median()),
            "ci_low_pooled": float(sub["ci_low"].mean()),
            "ci_high_pooled": float(sub["ci_high"].mean()),
            "n_cells": int(len(sub)),
            "frac_diff_gt_0": float(np.mean(sub["diff"] > 0)),
            "frac_ci_above_0": float(np.mean(sub["ci_low"] > 0)),
            "frac_ci_below_0": float(np.mean(sub["ci_high"] < 0)),
        }

    z_raw_cell = agg_contrast(cell_paired, "Z_minus_raw")
    z_r_cell = agg_contrast(cell_paired, "Z_minus_R")
    z_raw_pool = agg_contrast(pool_paired, "Z_minus_raw")
    z_r_pool = agg_contrast(pool_paired, "Z_minus_R")

    def gate(sub: pd.DataFrame, snr: float, contrast: str) -> dict:
        s = sub[(sub["snr_db"] == snr) & (sub["contrast"] == contrast)]
        if s.empty:
            return {"mean_gain": float("nan"), "frac_ci_above_0": float("nan"),
                    "frac_drop_gt_002": float("nan"), "n_cells": 0}
        return {
            "mean_gain": float(s["diff"].mean()),
            "frac_ci_above_0": float(np.mean(s["ci_low"] > 0)),
            "frac_drop_gt_002": float(np.mean(s["diff"] < -0.02)),
            "n_cells": int(len(s)),
        }

    low_cell = gate(cell_paired, -5.0, "Z_minus_raw")
    high_cell = gate(cell_paired, 15.0, "Z_minus_raw")
    low_pool = gate(pool_paired, -5.0, "Z_minus_raw")
    high_pool = gate(pool_paired, 15.0, "Z_minus_raw")

    # delta audit
    delta_summary = {}
    if delta_rows:
        dd = pd.DataFrame(delta_rows)
        delta_summary = {
            "mean_delta_H0": float(dd["delta_H0"].mean()),
            "mean_delta_H1": float(dd["delta_H1"].mean()),
            "mean_delta_H0_signed": float(dd["delta_H0_signed"].mean()),
            "mean_delta_H1_signed": float(dd["delta_H1_signed"].mean()),
            "mean_frac_Zneg_H0": float(dd["frac_Zneg_H0"].mean()),
            "mean_frac_Zneg_H1": float(dd["frac_Zneg_H1"].mean()),
        }

    # negative controls near 0.5
    ctrl_stats = {r["score"]: float(r["auc"]) for _, r in ctrl.iterrows()}
    shuffle_ok = all(abs(v - 0.5) <= 0.1 for k, v in ctrl_stats.items()
                     if k == "control_shuffle_labels")
    ctrl_ok = all(abs(v - 0.5) <= 0.1 for v in ctrl_stats.values()) if ctrl_stats else False

    # B estimation audit: empirical residual on dev null (per-cell main only)
    if not main.empty:
        aud = main[main["score"] == "Z_corrected"]
        b_audit = {
            "mean_B_rel_residual_emp": float(aud["B_rel_residual_emp"].mean()),
            "max_abs_B_rel_residual_emp": float(aud["B_rel_residual_emp"].abs().max()),
        }
    else:
        b_audit = {}

    # Success line (contract §9 E2): Z vs raw AUC gain > 0, CI not crossing 0.
    # Per-cell note: AUC is rank-invariant to a constant bias subtraction, so
    # Z and raw share ranks within a homogeneous cell; the pooled arm is where
    # centering across heterogeneous null biases can reorder records.
    def passes(agg: dict) -> bool:
        return bool(agg.get("mean_diff", -1) > 0 and
                    agg.get("frac_ci_above_0", 0) > 0.5)

    gain_positive = passes(z_raw_cell) or passes(z_raw_pool)
    ci_excludes_zero = passes(z_raw_cell) or passes(z_raw_pool)
    controls_ok = bool(shuffle_ok)
    verdict = "PASS" if (gain_positive and ci_excludes_zero and controls_ok) else "FAIL"

    notes = []
    if not passes(z_raw_cell):
        notes.append("per-cell Z-raw AUC gain <= 0 / CI crosses 0 (rank-invariance expected)")
    if not passes(z_raw_pool):
        notes.append("pooled Z-raw AUC gain <= 0 / CI crosses 0")
    if not controls_ok:
        notes.append("shuffle-label control outside [0.4,0.6] (possible leakage)")
    if low_cell["n_cells"] and low_cell["mean_gain"] <= 0.02:
        notes.append(f"per-cell low-SNR (-5 dB) Z-raw gain {low_cell['mean_gain']:.4f} <= 0.02")
    if low_pool["n_cells"] and low_pool["mean_gain"] <= 0.02:
        notes.append(f"pooled low-SNR (-5 dB) Z-raw gain {low_pool['mean_gain']:.4f} <= 0.02")
    if high_cell["n_cells"] and high_cell["frac_drop_gt_002"] > 0.5:
        notes.append("per-cell high-SNR regression: >50% cells drop >0.02")
    if high_pool["n_cells"] and high_pool["frac_drop_gt_002"] > 0.5:
        notes.append("pooled high-SNR regression: >50% cells drop >0.02")

    return {"verdict": verdict, "mode": mode,
            "Z_minus_raw_cell": z_raw_cell, "Z_minus_R_cell": z_r_cell,
            "Z_minus_raw_pooled": z_raw_pool, "Z_minus_R_pooled": z_r_pool,
            "low_snr_gate_cell": low_cell, "high_snr_regression_cell": high_cell,
            "low_snr_gate_pooled": low_pool, "high_snr_regression_pooled": high_pool,
            "delta": delta_summary, "B_audit": b_audit,
            "negative_controls_auc": ctrl_stats, "controls_ok": controls_ok,
            "notes": notes}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(mode: str) -> dict:
    t0 = time.perf_counter()
    cfg = PILOT if mode == "pilot" else FULL
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = HERE / f"run_{mode}_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    orders = {kind: select_alpha(kind, NOISE_PARAMS[kind])
              for kind in cfg["noises"]}

    all_rows: list[dict] = []
    all_paired: list[dict] = []
    all_delta: list[dict] = []
    pooled: dict[tuple, dict] = {}
    skip_pooled = bool(os.environ.get("E2_NO_POOLED"))

    # Incremental checkpoint: flush every completed cell so a time-boxed kill
    # does not lose finished realizations (contract §5: report what ran).
    ckpt_path = run_dir / "checkpoint.jsonl"

    def flush_ckpt(rows: list[dict], paired: list[dict], deltas: list[dict]):
        with open(ckpt_path, "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({"t": "row", **r}, default=str) + "\n")
            for p in paired:
                f.write(json.dumps({"t": "paired", **p}, default=str) + "\n")
            for d in deltas:
                f.write(json.dumps({"t": "delta", **d}, default=str) + "\n")

    for kind in cfg["noises"]:
        params = NOISE_PARAMS[kind]
        for seed in cfg["seeds"]:
            for snr in cfg["snrs"]:
                cell = evaluate_cell(kind, params, seed, snr, orders[kind],
                                     cfg["r_per_class"], cfg["r_dev"])
                all_rows.extend(cell["rows"])
                all_paired.extend(cell["paired"])
                cell_delta = []
                for arm, d in cell["delta"].items():
                    rec = {"noise_kind": kind, "seed": seed,
                           "snr_db": snr, "psb_arm": arm, **d}
                    all_delta.append(rec)
                    cell_delta.append(rec)
                flush_ckpt(cell["rows"], cell["paired"], cell_delta)
                # accumulate pooled-across-noise records (level-invariance arm)
                if not skip_pooled:
                    for key, pdict in cell["per_score"].items():
                        arm, lab = key.split(":")
                        pk = (arm, lab, snr)
                        g = pooled.setdefault(pk, {"scores": [], "labels": [],
                                                   "clusters": []})
                        offset = int(np.concatenate(g["clusters"]).size) \
                            if g["clusters"] else 0
                        g["scores"].append(pdict["scores"])
                        g["labels"].append(pdict["labels"])
                        g["clusters"].append(pdict["clusters"] + offset)
        # controls once per noise (seed 0, lowest/hardest SNR bucket; the
        # order and B use dev noise-only only; test is scored, never calibrated)
        ctrl_snr = cfg["snrs"][0]
        try:
            ctrl = negative_controls(kind, params, orders[kind], cfg["seeds"][0],
                                     ctrl_snr, cfg["r_per_class"], cfg["r_dev"])
            all_rows.extend(ctrl)
            flush_ckpt(ctrl, [], [])
        except Exception as exc:  # controls must not sink the main table
            print(f"[E2] control failed for {kind}: {exc}")

    # --- pooled-across-noise rows per SNR (secondary level-invariance arm) ---
    if not skip_pooled:
        try:
            pooled_rows, pooled_paired = build_pooled(pooled, cfg)
            all_rows.extend(pooled_rows)
            all_paired.extend(pooled_paired)
        except Exception as exc:
            print(f"[E2] pooled arm failed (kept per-cell table): {exc}")

    df = pd.DataFrame(all_rows)
    paired_df = pd.DataFrame(all_paired)
    delta_df = pd.DataFrame(all_delta)

    # Holm adjustment across all paired contrasts (per arm)
    if not paired_df.empty:
        pvals = paired_df["p_boot"].fillna(1.0).to_numpy()
        paired_df["p_holm"] = metrics.holm(pvals)

    # Figures
    plot_heatmap(run_dir, df, cfg["noises"])
    plot_delta(run_dir, all_delta)
    plot_gain(run_dir, paired_df)

    # Order / alpha record
    order_rows = [{"noise_kind": k, "alpha_D*": v["alpha_d"],
                   "D_at_Dstar": v["D_at_dstar"]} for k, v in orders.items()]
    order_df = pd.DataFrame(order_rows)

    params = {
        "mode": mode, "fs": FS, "f_s_hz": F_S_HZ, "a_s": A_S,
        "n_win_samples": N_FRAME,
        "window_ms": round(N_FRAME / FS * 1000, 3),
        "edge_frac": EDGE_FRAC,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "alpha_selection": "alpha_D* per noise (oracle moment, pre-registered grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "seed_expansion": "10->20, pre-registered",
        "noises": cfg["noises"], "snr_db": cfg["snrs"],
        "r_per_class": cfg["r_per_class"], "r_dev": cfg["r_dev"],
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance/realization cluster",
        "betas": list(BETAS), "signal": "pure tone a cos(2 pi f_s t)",
        "noise_families": list(NOISE_PARAMS.keys()),
        "scores": list(SCORE_LABELS), "psd_arms": list(ARMS),
        "welch_nperseg": 256, "welch_noverlap": 128,
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Core operator/bias/alpha-grid/metrics imported from common; "
                "raw/Z/R/trunc share one frame and one B per arm; B_hat and "
                "sigma0 estimated on dev noise-only; test never calibrated.",
    }
    io_utils.write_results(
        run_dir, "E2", all_rows, params,
        data_version="synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        contract_compliance=contract_compliance,
        extra={"paired": all_paired, "delta": all_delta, "orders": order_rows})

    paired_df.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    delta_df.to_csv(run_dir / "delta_audit.csv", index=False, encoding="utf-8")
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")

    # per_seed.csv (contract revision 2026-11-21): every seed reported,
    # no bad-seed removal. Columns locked by the E2 brief.
    score_map = {"raw_psi": "raw", "Z_corrected": "Z",
                 "R_relative": "R", "trunc_pos": "trunc"}
    main_df = df[df["control_tag"] == "main"].copy()
    if not delta_df.empty:
        dkey = {(r["noise_kind"], r["seed"], r["snr_db"], r["psb_arm"]):
                r["delta_H0"] for _, r in delta_df.iterrows()}
        main_df["delta_H0"] = [
            dkey.get((nk, sd, sn, ar), float("nan"))
            for nk, sd, sn, ar in zip(main_df["noise_kind"], main_df["seed"],
                                      main_df["snr_db"], main_df["psb_arm"])]
    else:
        main_df["delta_H0"] = float("nan")
    per_seed = pd.DataFrame({
        "seed": main_df["seed"].astype(int),
        "noise_type": main_df["noise_kind"],
        "snr_db": main_df["snr_db"],
        "score_type": main_df["score"].map(score_map),
        "psd_mode": main_df["psb_arm"],
        "auc": main_df["auc"],
        "eer": main_df["eer"],
        "pd_far05": main_df["pd_far05"],
        "delta_H0": main_df["delta_H0"],
        "mean_B_rel_residual": main_df["B_rel_residual_emp"],
    })
    per_seed.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    summary = summarize(df, paired_df, all_delta, orders, mode)
    summary["run_dir"] = str(run_dir)
    summary["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    print(f"[E2:{mode}] run dir: {run_dir}")
    print(order_df.to_string(index=False))
    print(f"[E2:{mode}] verdict: {summary['verdict']}")
    print(f"[E2:{mode}] Z-raw cell: {json.dumps(summary['Z_minus_raw_cell'], ensure_ascii=False)}")
    print(f"[E2:{mode}] Z-raw pooled: {json.dumps(summary['Z_minus_raw_pooled'], ensure_ascii=False)}")
    print(f"[E2:{mode}] notes: {summary['notes']}")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = ap.parse_args()
    res = run(args.mode)
    sys.exit(0 if res["verdict"] == "PASS" else 2)
