# -*- coding: utf-8 -*-
"""
E3 — Cross-noise transfer + PSD sensitivity (closed loop: pilot -> check ->
fix -> rerun -> full).

Scope (EXPERIMENT_DESIGN.md §4 E3, EXPERIMENT_CONTRACT.md §2/§3/§5/§9,
DETECTION_THEORY.md §5 failure modes, COUNTEREXAMPLES.md §3(b)/(c)/(j.b)):

  * Transfer matrix: training noise A, test noise B. Three arms differ in both
    the selected fractional order and the bias B / null sigma0 source:
      oracle_test   : alpha* and B from analytic oracle PSD of test noise B;
                      sigma0 from B dev noise-only (structural upper bound).
      estimated_test: alpha* and B from Welch PSD of B dev noise-only;
                      sigma0 from B dev (isolates PSD-estimation error).
      transferred   : alpha*, B and sigma0 from training noise A dev noise-only
                      (cross-noise transfer itself).
  * PSD-error sweep: misspecified (perturbed) PSD selects the order and supplies
    B; measured moment-relative error on the x-axis, AUC on y.
  * Non-stationary test noise: piecewise variance jump, amplitude modulation;
    stationary-trained B applied to the non-stationary record; drift reported.
  * Short-window arm: {10, 25, 50} ms; carrier-period coverage recorded.

Metrics (common.metrics): AUC (exact rank), EER, P_D@FAR 1%/5%, d';
independent pairwise AUC cross-check. Cluster bootstrap (1000, realization
cluster) is run once per pooled condition and attached to the matched rows;
per-cell point estimates come from the shared metric implementation. Negative
controls: shuffled labels, random alpha (AUC expected near 0.5).

Boundary: only imports experiments/common. Core operator, bias law, alpha
grid, baselines and metrics are NOT re-implemented here. Every run is
archived under run_<mode>_<timestamp>/; previous runs are never overwritten.
Nothing outside experiments/E3/ is written.
"""

from __future__ import annotations

import os  # injected by release builder
import argparse
import datetime
import json
import pathlib
import sys
import time

import numpy as np
import pandas as pd
from scipy import signal as scipy_signal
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
F_S_HZ = 1000.0                          # known carrier (tone)
A_S = 1.0
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
DT = 1.0 / FS
OMEGA_S = 2.0 * np.pi * F_S_HZ
GRID = core.alpha_grid()                 # [0, 1.5] step 0.01, locked
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)

WIN_MS_MAIN = 25.0
SHORT_WIN_MS = (10.0, 25.0, 50.0)
PSD_ERR_GRID = (0.0, 0.05, 0.10, 0.20, 0.40)
SWEEP_SNR = -5.0                         # discriminating bucket (>=0 dB ceilings)

NOISE_PARAMS = {
    # E1 frozen regime: carrier inside the noise band; two_band is a sharply
    # structured PSD whose optimizer clamps to a boundary (counterexample e).
    "white": {"f_band_hz": 2000.0},
    "butterworth": {"order": 2, "cutoff_hz": 1500.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 4000.0},
    "two_band": {"f_a_hz": 800.0, "f_b_hz": 1300.0, "bandwidth_hz": 80.0},
}
NOISE_KINDS = list(NOISE_PARAMS.keys())
ARMS = ("oracle_test", "estimated_test", "transferred")
NS_MODES = ("piecewise", "am_mod")

REAL_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\DEMAND"))

PILOT = {
    "pairs": [("white", "pink"), ("butterworth", "white"),
              ("two_band", "butterworth"),
              ("pink", "pink"), ("white", "white"),
              ("butterworth", "butterworth")],
    "seeds": [0, 1, 2, 3, 4],
    "snrs": [-5.0, 0.0, 10.0],
    "r_per_class": 40,
    "r_dev": 40,
}
FULL = {
    # Contract revision 2026-11-21 03:35: synthetic seeds 0..19, all reported.
    "pairs": [(a, b) for a in NOISE_KINDS for b in NOISE_KINDS],
    "seeds": list(range(20)),
    "snrs": [-5.0, 0.0, 10.0],
    "r_per_class": 30,
    "r_dev": 30,
}


# ---------------------------------------------------------------------------
# Oracle PSD -> moment function (production one-sided cyclic convention)
# ---------------------------------------------------------------------------

def build_oracle_moment(kind: str, params: dict, n_grid: int = 40001):
    """M(q)=int_0^{fs/2} P(f)(2 pi f)^{2q} df; design S2 normalized M(0)=1."""
    f = np.linspace(1e-6, FS / 2.0, n_grid)
    w = 2.0 * np.pi * f
    s2 = np.maximum(synth.noise_s2(kind, w, params), 0.0)
    dw = float(w[1] - w[0])
    m0 = float(np.sum(s2) * dw / np.pi)
    if m0 > 0.0:
        s2 = s2 / m0
    P = 2.0 * s2
    df = float(f[1] - f[0])

    def moment_fn(q: float) -> float:
        integrand = P * (2.0 * np.pi * f) ** (2.0 * float(q))
        return float(np.sum(integrand) * df)

    return moment_fn, f, P


def select_orders(kind: str, params: dict) -> dict:
    """alpha_D* on the oracle moment of this noise (pre-registered grid)."""
    moment_fn, f, P = build_oracle_moment(kind, params)
    d_star = baselines.alpha_d_star(moment_fn, OMEGA_S, a_s=A_S, grid=GRID)
    return {"moment_fn": moment_fn, "f": f, "P": P,
            "alpha_d": d_star["alpha"], "D_at_dstar": d_star["D"]}


# ---------------------------------------------------------------------------
# Synthetic realizations (deterministic seeds; common synth + E-side variance
# renormalization, same fix as E1/E2; common itself is untouched)
# ---------------------------------------------------------------------------

def _rseed(master_seed: int, tag: str, idx: int) -> int:
    tag_code = {"dev": 1, "test": 2, "ctrl": 3}[tag]
    return (master_seed * 1_000_003 + tag_code * 10_000 + idx) % (1 << 31)


def _renormalize(n: np.ndarray, variance: float) -> np.ndarray:
    cur = float(np.var(n))
    if cur > 1e-12:
        n = n * np.sqrt(variance / cur)
    return n


def gen_noise(kind: str, params: dict, seed: int, variance: float,
              n_win: int) -> np.ndarray:
    n = synth.synthesize_noise(kind, n_win, fs=FS, seed=seed,
                               params=params, variance=1.0)
    return _renormalize(n, variance)


def gen_ns(kind: str, params: dict, seed: int, variance: float,
           mode: str, n_win: int) -> np.ndarray:
    """Non-stationary test noise on a stationary Gaussian base.

    piecewise : variance jump 1.0 -> 1.6 across the midpoint.
    am_mod    : amplitude (hence variance) modulated at 2 Hz, depth 0.5.
    """
    n0 = gen_noise(kind, params, seed, 1.0, n_win)
    t = np.arange(n_win) / FS
    if mode == "piecewise":
        scale = np.where(np.arange(n_win) < n_win // 2, 1.0, 1.6)
    elif mode == "am_mod":
        scale = 1.0 + 0.5 * np.sin(2.0 * np.pi * 2.0 * t)
    else:
        raise ValueError(f"unknown ns mode: {mode}")
    return _renormalize(n0 * scale, variance)


def psi_at(x: np.ndarray, alpha: float) -> float:
    _, val = core.psi_alpha(x, alpha, dt=DT, edge_frac=EDGE_FRAC)
    return val


def welch_moment_fn(records: np.ndarray, n_win: int):
    """One-sided cyclic Welch moment from dev noise-only records (E2 interface).

    P normalized so int P df = E[n^2] of the dev null (contract §2).
    """
    rec = np.asarray(records, dtype=float)
    nperseg = min(256, n_win)
    f, Pxx = scipy_signal.welch(rec, fs=FS, window="hann", nperseg=nperseg,
                                noverlap=nperseg // 2, scaling="density",
                                axis=1, detrend="constant")
    P = Pxx.mean(axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean(np.var(rec, axis=1, ddof=1)))
    integ = float(np.sum(P) * df)
    if integ > 0.0:
        P = P * e_n2 / integ

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))

    return moment_fn, f, P, e_n2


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


def seed_block_ci(aucs: list[float], n_boot: int = BOOT_N,
                  seed: int = REAL_RNG) -> tuple[float, float, float, int]:
    """Cluster bootstrap at the seed-realization block level.

    Blocks (=seeds) are resampled with replacement; the statistic is the mean
    block AUC. No record/frame-level independent resampling (contract §5).
    Returns (mean, ci_low, ci_high, n_blocks).
    """
    arr = np.asarray(aucs, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return float("nan"), float("nan"), float("nan"), 0
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):
        idx = rng.integers(0, arr.size, arr.size)
        boots[i] = float(arr[idx].mean())
    return (float(arr.mean()), float(np.percentile(boots, 2.5)),
            float(np.percentile(boots, 97.5)), int(arr.size))


def point_metrics(s: np.ndarray, labels: np.ndarray) -> dict:
    auc = metrics.auc_rank(s, labels)
    auc_ind = auc_pairwise(s, labels)
    return {
        "auc": auc,
        "eer": metrics.eer(s, labels),
        "pd_far01": metrics.pd_at_far(s, labels, 0.01),
        "pd_far05": metrics.pd_at_far(s, labels, 0.05),
        "dprime": metrics.dprime(s, labels),
        "auc_indep_pairwise": auc_ind,
        "auc_indep_maxdiff": abs(auc - auc_ind),
    }


# ---------------------------------------------------------------------------
# Transfer cell evaluation
# ---------------------------------------------------------------------------

def evaluate_cell(train_kind: str, test_kind: str, seed: int, snr_db: float,
                  orders: dict, r_per_class: int, r_dev: int,
                  win_ms: float = WIN_MS_MAIN, ns_mode: str | None = None,
                  arms: tuple[str, ...] = ARMS) -> dict:
    """One (train A -> test B, seed, SNR) cell; shared realizations, per-arm
    order / B / sigma0."""
    n_win = int(round(FS * win_ms / 1000))
    tone = synth.make_tone(n_win, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    var_n = var_s / (10.0 ** (snr_db / 10.0))

    def test_noise(r: int) -> np.ndarray:
        if ns_mode:
            return gen_ns(test_kind, NOISE_PARAMS[test_kind],
                          _rseed(seed, "test", r), var_n, ns_mode, n_win)
        return gen_noise(test_kind, NOISE_PARAMS[test_kind],
                         _rseed(seed, "test", r), var_n, n_win)

    dev_train = [gen_noise(train_kind, NOISE_PARAMS[train_kind],
                           _rseed(seed, "dev", r), var_n, n_win)
                 for r in range(r_dev)]
    dev_test = [test_noise(r) for r in range(r_dev)]

    # Welch moment of the test dev null (estimated-test arm order + B)
    mfn_w, _, _, e_n2 = welch_moment_fn(np.asarray(dev_test), n_win)
    d_est = baselines.alpha_d_star(mfn_w, OMEGA_S, a_s=A_S, grid=GRID)

    alpha_train = orders[train_kind]["alpha_d"]
    alpha_test = orders[test_kind]["alpha_d"]
    alpha_est = float(d_est["alpha"])
    arm_alpha = {"oracle_test": alpha_test,
                 "estimated_test": alpha_est,
                 "transferred": alpha_train}

    h0, h1 = [], []
    for r in range(r_per_class):
        n = test_noise(r)
        h0.append(n)
        h1.append(tone + n)

    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([np.arange(r_per_class), np.arange(r_per_class)])

    rows: list[dict] = []
    per_arm: dict[str, dict] = {}

    for arm in arms:
        alpha = arm_alpha[arm]
        degenerate = abs(float(alpha)) < 1e-6

        if arm == "transferred":
            dev_psi = np.asarray([psi_at(n, alpha) for n in dev_train])
            B = float(np.mean(dev_psi))
            sigma0 = float(np.std(dev_psi - B, ddof=1))
            M_ref = orders[test_kind]["moment_fn"](alpha) * var_n
            M_train = orders[train_kind]["moment_fn"](alpha) * var_n
            psd_rel = (abs(M_train / M_ref - 1.0)
                       if M_ref > 1e-12 else float("nan"))
            # mismatch audit: bias mean observed on the (different) test dev
            dt_mean = float(np.mean([psi_at(n, alpha) for n in dev_test]))
        else:
            dev_psi = np.asarray([psi_at(n, alpha) for n in dev_test])
            if arm == "oracle_test":
                M_unit = orders[test_kind]["moment_fn"](alpha)
                B = core.bias_B(alpha, M_unit) * var_n
                M_ref = M_unit * var_n
                psd_rel = 0.0
            else:  # estimated_test
                M_welch = float(mfn_w(alpha))
                B = core.bias_B(alpha, M_welch)
                M_ref = orders[test_kind]["moment_fn"](alpha) * var_n
                psd_rel = (abs(M_welch / M_ref - 1.0)
                           if M_ref > 1e-12 else float("nan"))
            sigma0 = float(np.std(dev_psi - B, ddof=1))

        emp_dev_mean = dt_mean if arm == "transferred" else float(np.mean(dev_psi))

        z0 = np.asarray([psi_at(x, alpha) for x in h0])
        z1 = np.asarray([psi_at(x, alpha) for x in h1])

        Z0 = z0 - B
        Z1 = z1 - B
        if degenerate:
            Z0, Z1 = np.zeros_like(Z0), np.zeros_like(Z1)
        s = np.concatenate([Z1, Z0])
        m = point_metrics(s, labels)

        calib = {beta: core.threshold_calib(dev_psi - B, beta=beta,
                                            method="gaussian")
                 for beta in BETAS}

        rows.append({
            "train_noise": train_kind, "test_noise": test_kind,
            "seed": seed, "snr_db": snr_db, "arm": arm,
            "alpha": round(float(alpha), 4), "ns_mode": ns_mode,
            "win_ms": win_ms, "n_win": n_win,
            "n_carrier_periods": round(n_win / FS * F_S_HZ, 2),
            "n_h1": r_per_class, "n_h0": r_per_class,
            "n_utterances": 2 * r_per_class, "n_speakers": 0,
            "n_noise_types": 1,
            "n_small": bool(2 * r_per_class < 40),
            "duration_hours": round(2 * r_per_class * n_win / FS / 3600.0, 8),
            "split": "test (dev noise-only used for B/sigma0 threshold only)",
            "realization_seed_base": seed, "n_dev_null": r_dev,
            **m,
            "auc_ci_low": None, "auc_ci_high": None,
            "B": B, "sigma0_dev": sigma0,
            "psd_rel_error": psd_rel,
            "B_emp_dev_test": emp_dev_mean,
            "B_rel_residual_emp": (float(emp_dev_mean - B) / B
                                   if abs(B) > 1e-12 else float("nan")),
            "psi_mean_H0": float(z0.mean()),
            "psi_mean_H1": float(z1.mean()),
            "z_mean_H0": float(Z0.mean()), "z_mean_H1": float(Z1.mean()),
            "tau_gauss_01": calib[0.01]["tau"],
            "tau_gauss_05": calib[0.05]["tau"],
            "emp_far_test_01": float(np.mean(s[labels == 0] > calib[0.01]["tau"])),
            "emp_far_test_05": float(np.mean(s[labels == 0] > calib[0.05]["tau"])),
            "degenerate_alpha": bool(degenerate),
            "control_tag": "main",
        })
        per_arm[arm] = {"scores": s, "labels": labels, "clusters": clusters}

    drift = {}
    if ns_mode:
        dt_train_psi = np.asarray([psi_at(n, alpha_train) for n in dev_test])
        quarters = np.array_split(dt_train_psi, 4)
        qmeans = np.asarray([float(q.mean()) for q in quarters])
        drift = {"quarter_means": qmeans.tolist(),
                 "q_max_min": float(qmeans.max() - qmeans.min()),
                 "drift_over_mean": float((qmeans.max() - qmeans.min()) /
                                          max(abs(qmeans.mean()), 1e-12))}

    return {"rows": rows, "per_arm": per_arm, "drift": drift,
            "var_n": var_n}


# ---------------------------------------------------------------------------
# PSD-error sweep (misspecified PSD selects order and supplies B)
# ---------------------------------------------------------------------------

def perturb_moment(kind: str, params: dict, err: float, alpha_ref: float):
    """Perturb oracle PSD with a centered log-frequency tilt; return moment fn,
    measured moment-relative error at alpha_ref, shape L2 error."""
    mfn_true, f, P_true = build_oracle_moment(kind, params)
    if err <= 0.0:
        return mfn_true, 0.0, 0.0, f, P_true
    g = (np.log10(np.maximum(f, 1e-6)) - np.log10(50.0)) / \
        (np.log10(4000.0) - np.log10(50.0)) - 0.5
    P_u = np.maximum(P_true * (1.0 + err * g), 0.0)
    mask = P_true > 1e-12

    def mfn_u(q: float) -> float:
        return core.moment_one_sided_cyclic(P_u, f, float(q))

    rel_m = abs(mfn_u(alpha_ref) / mfn_true(alpha_ref) - 1.0) \
        if mfn_true(alpha_ref) > 1e-12 else float("nan")
    shape_l2 = float(np.sqrt(np.mean((P_u[mask] / P_true[mask] - 1.0) ** 2)))
    return mfn_u, float(rel_m), shape_l2, f, P_u


def evaluate_sweep(kind: str, seed: int, snr_db: float, orders: dict,
                   r_per_class: int, r_dev: int) -> list[dict]:
    """PSD-error sweep on the diagonal (train=test=kind). The perturbed PSD
    selects alpha_u and supplies B; scores are computed on true-noise records.
    """
    n_win = int(round(FS * WIN_MS_MAIN / 1000))
    tone = synth.make_tone(n_win, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    var_n = var_s / (10.0 ** (snr_db / 10.0))
    params = NOISE_PARAMS[kind]

    dev = [gen_noise(kind, params, _rseed(seed, "dev", r), var_n, n_win)
           for r in range(r_dev)]
    h0, h1 = [], []
    for r in range(r_per_class):
        n = gen_noise(kind, params, _rseed(seed, "test", r), var_n, n_win)
        h0.append(n)
        h1.append(tone + n)

    alpha_true = orders[kind]["alpha_d"]
    rows: list[dict] = []
    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([np.arange(r_per_class), np.arange(r_per_class)])

    for err in PSD_ERR_GRID:
        mfn_u, rel_m, shape_l2, _, _ = perturb_moment(kind, params, err,
                                                       alpha_true)
        d_star = baselines.alpha_d_star(mfn_u, OMEGA_S, a_s=A_S, grid=GRID)
        alpha_u = float(d_star["alpha"])
        degenerate = abs(alpha_u) < 1e-6

        dev_psi = np.asarray([psi_at(n, alpha_u) for n in dev])
        h0_psi = np.asarray([psi_at(n, alpha_u) for n in h0])
        h1_psi = np.asarray([psi_at(x, alpha_u) for x in h1])

        M_u_unit = float(mfn_u(alpha_u))
        B_u = core.bias_B(alpha_u, M_u_unit) * var_n
        Z0 = h0_psi - B_u
        Z1 = h1_psi - B_u
        if degenerate:
            Z0, Z1 = np.zeros_like(Z0), np.zeros_like(Z1)
        s = np.concatenate([Z1, Z0])
        m = point_metrics(s, labels)

        rows.append({
            "train_noise": kind, "test_noise": kind, "seed": seed,
            "snr_db": snr_db, "arm": "psd_sweep", "alpha": round(alpha_u, 4),
            "alpha_true": round(alpha_true, 4), "psd_err_injected": err,
            "psd_rel_error_moment": rel_m, "psd_shape_l2": shape_l2,
            "ns_mode": None, "win_ms": WIN_MS_MAIN, "n_win": n_win,
            "n_carrier_periods": round(n_win / FS * F_S_HZ, 2),
            "n_h1": r_per_class, "n_h0": r_per_class,
            "n_utterances": 2 * r_per_class, "n_speakers": 0,
            "n_noise_types": 1,
            "duration_hours": round(2 * r_per_class * n_win / FS / 3600.0, 8),
            "split": "test (dev noise-only used for B/sigma0)",
            "realization_seed_base": seed, "n_dev_null": r_dev, **m,
            "auc_ci_low": None, "auc_ci_high": None,
            "B": B_u, "sigma0_dev": float(np.std(dev_psi - B_u, ddof=1)),
            "control_tag": "psd_sweep",
        })
    return rows


# ---------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------

def negative_controls(kind: str, seed: int, snr_db: float, orders: dict,
                      r_per_class: int, r_dev: int) -> list[dict]:
    """Shuffled-label AUC and random-alpha AUC; both expected near 0.5."""
    out: list[dict] = []
    cell = evaluate_cell(kind, kind, seed, snr_db, orders, r_per_class, r_dev)
    z = cell["per_arm"]["oracle_test"]
    rng = np.random.default_rng(REAL_RNG + seed)

    shuffled = rng.permutation(z["labels"])
    auc_shuf = metrics.auc_rank(z["scores"], shuffled)
    out.append({"train_noise": kind, "test_noise": kind, "seed": seed,
                "snr_db": snr_db, "arm": "oracle_test",
                "score": "control_shuffle_labels",
                "alpha": orders[kind]["alpha_d"], "control_tag": "negative_control",
                "auc": auc_shuf, "auc_ci_low": None, "auc_ci_high": None,
                "eer": None, "pd_far01": None, "pd_far05": None, "dprime": None,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1, "split": "test", "n_dev_null": r_dev})

    n_win = int(round(FS * WIN_MS_MAIN / 1000))
    tone = synth.make_tone(n_win, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    var_n = var_s / (10.0 ** (snr_db / 10.0))
    dev = [gen_noise(kind, NOISE_PARAMS[kind], _rseed(seed, "dev", r),
                     var_n, n_win) for r in range(r_dev)]
    h0, h1, rand_a = [], [], []
    for r in range(r_per_class):
        n = gen_noise(kind, NOISE_PARAMS[kind], _rseed(seed, "test", r),
                      var_n, n_win)
        ar = float(rng.choice(GRID))
        rand_a.append(ar)
        h0.append(psi_at(n, ar))
        h1.append(psi_at(tone + n, ar))
    h0, h1 = np.asarray(h0), np.asarray(h1)
    B_rand = {ar: float(np.mean([psi_at(n, ar) for n in dev]))
              for ar in set(rand_a)}
    z0 = np.array([h0[i] - B_rand[rand_a[i]] for i in range(r_per_class)])
    z1 = np.array([h1[i] - B_rand[rand_a[i]] for i in range(r_per_class)])
    s = np.concatenate([z1, z0])
    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    auc_rand = metrics.auc_rank(s, y)
    out.append({"train_noise": kind, "test_noise": kind, "seed": seed,
                "snr_db": snr_db, "arm": "oracle_test",
                "score": "control_random_alpha", "alpha": None,
                "control_tag": "negative_control", "auc": auc_rand,
                "auc_ci_low": None, "auc_ci_high": None, "eer": None,
                "pd_far01": None, "pd_far05": None, "dprime": None,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1, "split": "test", "n_dev_null": r_dev})
    return out


# ---------------------------------------------------------------------------
# Real-noise arm: synthetic-white calibration -> real recording test
# ---------------------------------------------------------------------------

def evaluate_real(env_wavs: list[pathlib.Path], env_name: str, env_idx: int,
                  seed: int, snr_db: float, orders: dict, r_per_class: int,
                  r_dev: int, signal: np.ndarray | None = None) -> list[dict]:
    """B/alpha/sigma0 calibrated on synthetic white dev noise-only; test
    segments drawn from the real DEMAND recording and scaled to var_n.
    Two arms: oracle_test (white oracle PSD B), transferred (white dev B)."""
    from scipy.io import wavfile

    n_win = int(round(FS * WIN_MS_MAIN / 1000))
    tone = synth.make_tone(n_win, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    var_n = var_s / (10.0 ** (snr_db / 10.0))
    alpha = orders["white"]["alpha_d"]

    dev = [gen_noise("white", NOISE_PARAMS["white"], _rseed(seed, "dev", r),
                     var_n, n_win) for r in range(r_dev)]
    dev_psi = np.asarray([psi_at(n, alpha) for n in dev])
    B_train = float(np.mean(dev_psi))
    sigma0_train = float(np.std(dev_psi - B_train, ddof=1))
    M_unit = orders["white"]["moment_fn"](alpha)
    B_oracle = core.bias_B(alpha, M_unit) * var_n
    sigma0_oracle = float(np.std(dev_psi - B_oracle, ddof=1))

    if signal is None:
        sr, raw = wavfile.read(str(env_wavs[0]))
        if raw.ndim > 1:
            raw = raw[:, 0]
        if sr != FS:
            n_new = int(round(len(raw) * FS / sr))
            raw = scipy_signal.resample(raw, n_new)
        x = raw.astype(float)
        if np.issubdtype(raw.dtype, np.integer):
            x = x / 32768.0
    else:
        x = np.asarray(signal, dtype=float)

    rng = np.random.default_rng(REAL_RNG + seed * 1000 + env_idx)
    h0, h1 = [], []
    for r in range(r_per_class):
        if len(x) <= n_win:
            break
        start = int(rng.integers(0, len(x) - n_win))
        seg = x[start:start + n_win]
        cur = float(np.var(seg))
        if cur < 1e-12:
            continue
        seg = seg * np.sqrt(var_n / cur)
        h0.append(psi_at(seg, alpha))
        h1.append(psi_at(tone + seg, alpha))
    h0, h1 = np.asarray(h0), np.asarray(h1)
    n_used = h0.size
    if n_used == 0:
        return []
    labels = np.concatenate([np.ones(n_used), np.zeros(n_used)])

    rows: list[dict] = []
    for arm, B, sigma0 in (("oracle_test", B_oracle, sigma0_oracle),
                           ("transferred", B_train, sigma0_train)):
        s = np.concatenate([h1 - B, h0 - B])
        m = point_metrics(s, labels)
        rows.append({
            "train_noise": "white_synth", "test_noise": f"real:{env_name}",
            "seed": seed, "snr_db": snr_db, "arm": arm, "alpha": round(float(alpha), 4),
            "ns_mode": None, "win_ms": WIN_MS_MAIN, "n_win": n_win,
            "n_carrier_periods": round(n_win / FS * F_S_HZ, 2),
            "n_h1": n_used, "n_h0": n_used, "n_utterances": 2 * n_used,
            "n_speakers": 0, "n_noise_types": 1,
            "n_small": bool(2 * n_used < 40),
            "duration_hours": round(2 * n_used * n_win / FS / 3600.0, 8),
            "split": "real test (calibration on synthetic white dev noise-only)",
            "realization_seed_base": seed, "n_dev_null": r_dev, **m,
            "auc_ci_low": None, "auc_ci_high": None,
            "B": B, "sigma0_dev": sigma0, "psd_rel_error": None,
            "control_tag": "real_noise",
        })
    return rows


# ---------------------------------------------------------------------------
# Real-noise availability scan (optional, non-blocking)
# ---------------------------------------------------------------------------

def scan_real_noise() -> dict:
    envs: dict[str, list[pathlib.Path]] = {}
    if REAL_ROOT.exists():
        for d in REAL_ROOT.iterdir():
            if d.is_dir():
                wavs = sorted(d.rglob("*.wav"))
                if wavs:
                    envs[d.name] = wavs
    return envs


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_transfer_heatmap(out_dir: pathlib.Path, df: pd.DataFrame, mode: str):
    main = df[df["control_tag"] == "main"]
    for arm in ARMS:
        sub = main[main["arm"] == arm]
        if sub.empty:
            continue
        piv = sub.pivot_table(index="train_noise", columns="test_noise",
                              values="auc", aggfunc="mean")
        piv = piv.reindex(index=NOISE_KINDS, columns=NOISE_KINDS)
        fig, ax = plt.subplots(figsize=(6.2, 5.2))
        im = ax.imshow(piv.values, aspect="auto", cmap="viridis",
                       vmin=0.5, vmax=1.0)
        ax.set_xticks(range(len(NOISE_KINDS)))
        ax.set_xticklabels(NOISE_KINDS, rotation=45, ha="right")
        ax.set_yticks(range(len(NOISE_KINDS)))
        ax.set_yticklabels(NOISE_KINDS)
        ax.set_xlabel("test noise B")
        ax.set_ylabel("train noise A")
        for i in range(piv.shape[0]):
            for j in range(piv.shape[1]):
                v = piv.values[i, j]
                if np.isfinite(v):
                    ax.text(j, i, f"{v:.3f}", ha="center", va="center",
                            fontsize=8, color="white" if v < 0.75 else "black")
        ax.set_title(f"E3 transfer AUC — {arm} ({mode})")
        fig.colorbar(im, ax=ax, label="AUC")
        fig.tight_layout()
        fig.savefig(out_dir / f"fig_transfer_heatmap_{arm}.png", dpi=150)
        plt.close(fig)


def plot_psd_curve(out_dir: pathlib.Path, df: pd.DataFrame):
    sweep = df[df["control_tag"] == "psd_sweep"]
    if sweep.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for kind, sub in sweep.groupby("train_noise"):
        g = sub.groupby("psd_err_injected").agg(
            x=("psd_rel_error_moment", "mean"), auc=("auc", "mean"),
            sd=("auc", "std")).reset_index()
        ax.errorbar(g["x"], g["auc"], yerr=g["sd"], marker="o", label=kind)
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_xlabel("PSD moment-relative error at operating alpha")
    ax.set_ylabel("AUC")
    ax.set_title("E3 PSD error vs AUC (diagonal, perturbed order + B)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_psd_error_curve.png", dpi=150)
    plt.close(fig)


def plot_short_window(out_dir: pathlib.Path, df: pd.DataFrame):
    sw = df[df["control_tag"] == "short_window"]
    if sw.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for kind, sub in sw.groupby("test_noise"):
        g = sub.groupby("win_ms")["auc"].mean().sort_index()
        ax.plot(g.index, g.values, marker="o", label=kind)
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_xlabel("window length (ms)")
    ax.set_ylabel("AUC")
    ax.set_title("E3 short-window degradation (oracle_test, diagonal)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_short_window.png", dpi=150)
    plt.close(fig)


def plot_nonstationary(out_dir: pathlib.Path, df: pd.DataFrame):
    ns = df[df["ns_mode"].notna()] if "ns_mode" in df else df.iloc[0:0]
    if ns.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 4.5))
    labels = list(NS_MODES)
    for arm in ARMS:
        sub = ns[ns["arm"] == arm]
        if sub.empty:
            continue
        vals = [sub[sub["ns_mode"] == mode]["auc"].mean() for mode in labels]
        ax.plot(labels, vals, marker="o", label=arm)
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_ylabel("AUC")
    ax.set_title("E3 non-stationary test noise (trained on stationary white)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_nonstationary.png", dpi=150)
    plt.close(fig)


def plot_real(out_dir: pathlib.Path, df: pd.DataFrame):
    real = df[df["control_tag"] == "real_noise"]
    if real.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for arm, sub in real.groupby("arm"):
        g = sub.groupby("test_noise")["auc"].mean().sort_values()
        ax.bar(np.arange(len(g)) + (0.2 if arm == "transferred" else -0.2),
               g.values, width=0.4, label=arm)
    ax.set_xticks(np.arange(real["test_noise"].nunique()))
    ax.set_xticklabels(sorted(real["test_noise"].unique()), rotation=45, ha="right")
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_ylabel("AUC")
    ax.set_title("E3 synthetic-white train -> real DEMAND test")
    ax.grid(alpha=0.3, axis="y")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_real_noise.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Summary / verdict
# ---------------------------------------------------------------------------

def summarize(df: pd.DataFrame, mode: str) -> dict:
    main = df[df["control_tag"] == "main"].copy()
    ctrl = df[df["control_tag"] == "negative_control"]

    diag = main[main["train_noise"] == main["test_noise"]]
    off = main[main["train_noise"] != main["test_noise"]]

    drop_rows = []
    if not diag.empty and not off.empty:
        diag_key = diag.groupby(["test_noise", "snr_db", "arm"])["auc"].mean()
        for _, r in off.iterrows():
            key = (r["test_noise"], r["snr_db"], r["arm"])
            if key in diag_key.index:
                drop_rows.append({"drop": r["auc"] - diag_key[key],
                                  "arm": r["arm"], "snr_db": r["snr_db"]})
    drops = pd.DataFrame(drop_rows) if drop_rows else pd.DataFrame()

    transfer = drops[drops["arm"] == "transferred"] if not drops.empty else drops
    # stationary transfer gate: report -5 dB separately (>=0 dB ceilings) and
    # the stationary pooled mean.
    stat_drop = transfer
    low_drop = transfer[transfer["snr_db"] == -5.0]

    def agg(d: pd.DataFrame) -> dict:
        if d.empty:
            return {"mean_drop": float("nan"), "median_drop": float("nan"),
                    "max_drop": float("nan"), "n_cells": 0,
                    "frac_drop_gt_003": float("nan")}
        return {"mean_drop": float(d["drop"].mean()),
                "median_drop": float(d["drop"].median()),
                "max_drop": float(d["drop"].min()),
                "n_cells": int(len(d)),
                "frac_drop_gt_003": float(np.mean(d["drop"] < -0.03))}

    transfer_stat = agg(stat_drop)
    transfer_low = agg(low_drop)

    gap_rows = {}
    if not diag.empty:
        o = diag[diag["arm"] == "oracle_test"].set_index(
            ["train_noise", "seed", "snr_db"])["auc"]
        e = diag[diag["arm"] == "estimated_test"].set_index(
            ["train_noise", "seed", "snr_db"])["auc"]
        common = o.index.intersection(e.index)
        if len(common):
            gap = (e.loc[common] - o.loc[common])
            gap_rows = {"mean_gap": float(gap.mean()),
                        "sd_gap": float(gap.std(ddof=1)),
                        "n_pairs": int(len(gap))}

    ctrl_stats = {r["score"]: float(r["auc"]) for _, r in ctrl.iterrows()}
    # Gate: shuffle-label control only (E2 convention). The random-alpha
    # control is diagnostic: a random order still retains tone-energy
    # separation (E2 observed ~0.92), so it is not a null-AUC gate.
    shuffle_stats = {k: v for k, v in ctrl_stats.items()
                     if k == "control_shuffle_labels"}
    controls_ok = all(abs(v - 0.5) <= 0.1 for v in shuffle_stats.values()) \
        if shuffle_stats else True

    # Within-cell transfer gap: transferred - oracle_test on the same test
    # noise/seed/SNR (upper bound = oracle on test). Split broadband stationary
    # families from the structured two_band source (counterexample e).
    BROADBAND = ["white", "butterworth", "pink"]
    within: dict = {}
    within_bb: dict = {}
    within_struct: dict = {}
    if not main.empty:
        piv = main.pivot_table(index=["train_noise", "test_noise", "seed",
                                      "snr_db"],
                               columns="arm", values="auc")
        if {"transferred", "oracle_test"}.issubset(piv.columns):
            g = (piv["transferred"] - piv["oracle_test"]).dropna().reset_index()
            g.columns = list(g.columns[:-1]) + ["gap"]

            def _agg(gg: pd.DataFrame) -> dict:
                if gg.empty:
                    return {"mean_gap": float("nan"), "min_gap": float("nan"),
                            "n_cells": 0, "frac_gap_lt_-003": float("nan")}
                return {"mean_gap": float(gg["gap"].mean()),
                        "min_gap": float(gg["gap"].min()),
                        "n_cells": int(len(gg)),
                        "frac_gap_lt_-003": float((gg["gap"] < -0.03).mean())}

            within = _agg(g)
            within_bb = _agg(g[g["train_noise"].isin(BROADBAND)])
            within_struct = _agg(g[~g["train_noise"].isin(BROADBAND)])

    stationary_chance = bool((off[off["arm"] == "transferred"]["auc"]
                              .median() < 0.55)) if not off.empty else False

    notes = []
    if transfer_stat["n_cells"] and transfer_stat["mean_drop"] < -0.03:
        notes.append(f"mean stationary transfer AUC drop "
                     f"{transfer_stat['mean_drop']:.4f} < -0.03")
    if within_bb and within_bb["mean_gap"] < -0.03:
        notes.append(f"broadband within-cell gap {within_bb['mean_gap']:.4f} < -0.03")
    if within_struct and within_struct["mean_gap"] < -0.03:
        notes.append(f"structured two_band source transfer gap "
                     f"{within_struct['mean_gap']:.4f} < -0.03 (boundary-clamped order, counterexample e)")
    if gap_rows and gap_rows["mean_gap"] < -0.03:
        notes.append(f"oracle-estimated diagonal AUC gap {gap_rows['mean_gap']:.4f}")
    if not controls_ok:
        notes.append("shuffle-label control outside [0.4,0.6] (possible leakage)")
    if stationary_chance:
        notes.append("stationary transfer AUC near chance — check audit chain")

    bb_pass = (within_bb["n_cells"] > 0 and within_bb["mean_gap"] >= -0.03)
    struct_pass = (within_struct["n_cells"] == 0 or
                   within_struct["mean_gap"] >= -0.03)
    success_line = bb_pass
    if stationary_chance:
        verdict = "NEGATIVE_AFTER_AUDIT"
    elif success_line and struct_pass:
        verdict = "PASS"
    elif success_line:
        verdict = "PASS_WITH_BOUNDARY"
    else:
        verdict = "FAIL"

    return {"verdict": verdict, "mode": mode,
            "transfer_drop_stat": transfer_stat,
            "transfer_drop_low_snr": transfer_low,
            "within_cell_transfer_gap": within,
            "within_cell_gap_broadband": within_bb,
            "within_cell_gap_structured": within_struct,
            "oracle_vs_estimated_gap": gap_rows,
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

    orders = {kind: select_orders(kind, NOISE_PARAMS[kind])
              for kind in NOISE_KINDS}

    all_rows: list[dict] = []
    all_drift: list[dict] = []

    # --- main transfer matrix ----------------------------------------------
    for train_k, test_k in cfg["pairs"]:
        for seed in cfg["seeds"]:
            for snr in cfg["snrs"]:
                cell = evaluate_cell(train_k, test_k, seed, snr, orders,
                                     cfg["r_per_class"], cfg["r_dev"])
                all_rows.extend(cell["rows"])
                if cell["drift"]:
                    all_drift.append({"train_noise": train_k,
                                      "test_noise": test_k, "seed": seed,
                                      "snr_db": snr, **cell["drift"]})

    # --- PSD error sweep (diagonal; discriminating -5 dB) -------------------
    for kind in NOISE_KINDS:
        for seed in cfg["seeds"]:
            all_rows.extend(evaluate_sweep(kind, seed, SWEEP_SNR, orders,
                                           cfg["r_per_class"], cfg["r_dev"]))

    # --- non-stationary arm: trained on stationary white, test NS ----------
    ns_snrs = [-5.0, 0.0] if mode == "pilot" else [-5.0, 0.0, 5.0]
    for ns_mode in NS_MODES:
        for seed in cfg["seeds"]:
            for snr in ns_snrs:
                cell = evaluate_cell("white", "white", seed, snr, orders,
                                     cfg["r_per_class"], cfg["r_dev"],
                                     ns_mode=ns_mode)
                all_rows.extend(cell["rows"])
                if cell["drift"]:
                    all_drift.append({"train_noise": "white",
                                      "test_noise": "white", "seed": seed,
                                      "snr_db": snr, "ns_mode": ns_mode,
                                      **cell["drift"]})

    # --- short-window arm: diagonal, oracle_test, -5 dB --------------------
    for kind in NOISE_KINDS:
        for seed in cfg["seeds"]:
            for win_ms in SHORT_WIN_MS:
                cell = evaluate_cell(kind, kind, seed, SWEEP_SNR, orders,
                                     cfg["r_per_class"], cfg["r_dev"],
                                     win_ms=win_ms, arms=("oracle_test",))
                for row in cell["rows"]:
                    row["control_tag"] = "short_window"
                    all_rows.append(row)

    # --- negative controls (one representative diagonal cell) --------------
    ctrl = negative_controls("white", cfg["seeds"][0], min(cfg["snrs"]),
                             orders, cfg["r_per_class"], cfg["r_dev"])
    all_rows.extend(ctrl)

    # --- seed-block cluster bootstrap per condition (1000 resamples) -------
    main_rows = [r for r in all_rows if r.get("control_tag") == "main"]
    by_key: dict[tuple, list[float]] = {}
    for r in main_rows:
        pk = (r["train_noise"], r["test_noise"], r["snr_db"], r["arm"])
        by_key.setdefault(pk, []).append(r["auc"])
    ci_map: dict[tuple, tuple[float, float, int]] = {}
    for pk, aucs in by_key.items():
        _, lo, hi, n_blocks = seed_block_ci(aucs)
        ci_map[pk] = (lo, hi, n_blocks)

    for row in all_rows:
        if row.get("control_tag") != "main":
            continue
        pk = (row["train_noise"], row["test_noise"], row["snr_db"], row["arm"])
        if pk in ci_map:
            row["auc_ci_low"], row["auc_ci_high"], _ = ci_map[pk]

    # --- real-noise arm: synthetic-white train -> real recording test ------
    envs = scan_real_noise()
    n_real_env = len(envs)
    real_status = "partial" if n_real_env < 8 else "evaluated"
    env_cache: dict[str, np.ndarray] = {}
    if n_real_env >= 8:
        real_snrs = [-5.0, 0.0]
        from scipy.io import wavfile as _wav
        for env_idx, (env_name, wavs) in enumerate(envs.items()):
            sr, raw = _wav.read(str(wavs[0]))
            if raw.ndim > 1:
                raw = raw[:, 0]
            if sr != FS:
                raw = scipy_signal.resample(raw, int(round(len(raw) * FS / sr)))
            sig = raw.astype(float)
            if np.issubdtype(raw.dtype, np.integer):
                sig = sig / 32768.0
            env_cache[env_name] = sig
            for seed in cfg["seeds"][:10]:
                for snr in real_snrs:
                    all_rows.extend(evaluate_real(
                        wavs, env_name, env_idx, seed, snr, orders, 30,
                        cfg["r_dev"], signal=sig))

    df = pd.DataFrame(all_rows)

    # Figures
    plot_transfer_heatmap(run_dir, df, mode)
    plot_psd_curve(run_dir, df)
    plot_short_window(run_dir, df)
    plot_nonstationary(run_dir, df)
    plot_real(run_dir, df)

    order_rows = [{"noise_kind": k, "alpha_D*": v["alpha_d"],
                   "D_at_Dstar": v["D_at_dstar"]} for k, v in orders.items()]
    order_df = pd.DataFrame(order_rows)

    params = {
        "mode": mode, "fs": FS, "f_s_hz": F_S_HZ, "a_s": A_S,
        "window_ms_main": WIN_MS_MAIN,
        "short_window_ms": list(SHORT_WIN_MS),
        "edge_frac": EDGE_FRAC,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "alpha_selection": "alpha_D* per source noise (oracle/Welch/train moment, pre-registered grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "seed_expansion": "10->20, pre-registered",
        "pairs": [f"{a}->{b}" for a, b in cfg["pairs"]],
        "snr_db": cfg["snrs"], "r_per_class": cfg["r_per_class"],
        "r_dev": cfg["r_dev"], "bootstrap_n": BOOT_N,
        "bootstrap_unit": "seed-realization block cluster (block resample, mean block AUC)",
        "betas": list(BETAS), "signal": "pure tone a cos(2 pi f_s t)",
        "noise_families": list(NOISE_PARAMS.keys()),
        "arms": list(ARMS), "psd_err_grid": list(PSD_ERR_GRID),
        "ns_modes": list(NS_MODES),
        "real_noise_status": real_status, "n_real_noise_env": n_real_env,
        "real_noise_root": str(REAL_ROOT),
        "real_noise_seeds": "first 10 of registered seeds (optional non-blocking arm)",
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Core operator/bias/alpha-grid/point metrics imported from "
                "common; oracle/estimated/transferred share one realization set; "
                "B_hat and sigma0 estimated on dev noise-only; test never "
                "calibrated; cluster bootstrap resamples seed-realization "
                "blocks, 1000 resamples, seed 20261121.",
    }
    io_utils.write_results(
        run_dir, "E3", all_rows, params,
        data_version="synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        contract_compliance=contract_compliance,
        extra={"drift": all_drift, "orders": order_rows,
               "real_noise_envs": sorted(envs.keys())})

    df.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")
    if all_drift:
        pd.DataFrame(all_drift).to_csv(run_dir / "ns_drift.csv",
                                       index=False, encoding="utf-8")

    # per_seed.csv: every seed reported, no bad-seed removal
    main_df = df[df["control_tag"].isin(["main", "short_window", "psd_sweep",
                                         "real_noise"])].copy()
    per_seed = pd.DataFrame({
        "seed": main_df["seed"].astype(int),
        "train_noise": main_df["train_noise"],
        "test_noise": main_df["test_noise"],
        "snr_db": main_df["snr_db"],
        "arm": main_df["arm"],
        "alpha": main_df["alpha"],
        "auc": main_df["auc"],
        "auc_ci_low": main_df["auc_ci_low"],
        "auc_ci_high": main_df["auc_ci_high"],
        "eer": main_df["eer"],
        "pd_far01": main_df["pd_far01"],
        "pd_far05": main_df["pd_far05"],
        "dprime": main_df["dprime"],
        "psd_rel_error": main_df.get("psd_rel_error", np.nan),
        "win_ms": main_df["win_ms"],
        "ns_mode": main_df["ns_mode"],
        "control_tag": main_df["control_tag"],
    })
    per_seed.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    real_df = df[df["control_tag"] == "real_noise"]
    real_stats: list[dict] = []
    if not real_df.empty:
        g = real_df.groupby(["test_noise", "arm"])["auc"].agg(
            ["mean", "std", "count"]).reset_index()
        real_stats = g.to_dict("records")

    summary = summarize(df, mode)
    summary["run_dir"] = str(run_dir)
    summary["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    summary["n_real_noise_env"] = n_real_env
    summary["real_noise_status"] = real_status
    summary["real_noise_auc"] = real_stats
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    print(f"[E3:{mode}] run dir: {run_dir}")
    print(order_df.to_string(index=False))
    print(f"[E3:{mode}] verdict: {summary['verdict']}")
    print(f"[E3:{mode}] transfer drop: "
          f"{json.dumps(summary['transfer_drop_stat'], ensure_ascii=False)}")
    print(f"[E3:{mode}] transfer drop -5dB: "
          f"{json.dumps(summary['transfer_drop_low_snr'], ensure_ascii=False)}")
    print(f"[E3:{mode}] oracle-est gap: "
          f"{json.dumps(summary['oracle_vs_estimated_gap'], ensure_ascii=False)}")
    print(f"[E3:{mode}] controls: {summary['negative_controls_auc']}")
    print(f"[E3:{mode}] real noise: {real_status} (n_env={n_real_env})")
    print(f"[E3:{mode}] notes: {summary['notes']}")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = ap.parse_args()
    res = run(args.mode)
    sys.exit(0 if res["verdict"] in ("PASS", "PASS_WITH_BOUNDARY") else 2)
