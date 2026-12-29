# -*- coding: utf-8 -*-
"""
E6 — Order-selection comparison (closed loop: pilot -> check -> fix -> rerun -> full).

Scope (EXPERIMENT_DESIGN.md §4 E6, EXPERIMENT_CONTRACT.md §5/§8/§9,
DETECTION_THEORY.md DT1/DT2 α_D*, Prop.5 α_SNR*, SIMPLIFICATION_UPGRADE.md §2):

  Five order-selection arms, every one called from ``common.baselines`` (no
  baseline is re-implemented here):
    1. alpha_D*       deflection maximizer (DT1/DT2), baselines.alpha_d_star
    2. alpha_SNR*     Prop.5 SNR maximizer,     baselines.alpha_snr_star
    3. fixed alpha    locked set {0.5, 1.0, 1.5}, baselines.raw_fractional /
                      core.psi_alpha (fixed family; all three reported)
    4. kurtosis       baselines.kurtosis_order (max kurtosis of inst. Psi)
    5. FRFT-kurtosis  baselines.frft_kurtosis_order (reserved interface;
                      unavailable -> marked `unavailable`, never faked)

  Pilot : white + two_band, seeds 0..4, SNR {0, 5, 10} dB.
  Full  : 4 noises x 20 seeds (0..19) x SNR {-5,0,5,10,15} dB.
  Metrics (common.metrics): AUC (exact rank), EER, P_D@FAR 1%/5%, d';
  cluster-bootstrap 95% CI (realization clusters, 1000 resamples); paired
  bootstrap AUC differences; Holm correction on the main contrasts.
  Negative controls: shuffled labels; random alpha.

Boundary: only imports experiments/common. Core operator, bias law, root
solvers, baselines and metrics are NOT re-implemented. Every run is archived
under run_<mode>_<timestamp>/; previous runs are never overwritten. Nothing
outside experiments/E6/ is written.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import pathlib
import sys

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats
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
N_PERIODS = 10                           # window covers >= 10 carrier periods
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
N_WIN = int(np.ceil(FS * N_PERIODS / F_S_HZ))
DT = 1.0 / FS
OMEGA_S = 2.0 * np.pi * F_S_HZ

GRID = core.alpha_grid()                 # [0, 1.5] step 0.01 (locked)
# Anchor 6: Psi_0 == 0 identically; its FFT roundoff residual has an unstable
# standardized kurtosis and must not be a selectable order. The kurtosis
# candidate set keeps the locked grid minus the degenerate alpha=0 point;
# D*/SNR* still search the full locked grid.
KUR_GRID = GRID[1:]
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)
FIXED = tuple(core.FIXED_ALPHAS)         # (0.5, 1.0, 1.5)

NOISE_PARAMS = {
    "white": {"f_band_hz": 2000.0},
    "butterworth": {"order": 2, "cutoff_hz": 1500.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 4000.0},
    "two_band": {"f_a_hz": 800.0, "f_b_hz": 1300.0, "bandwidth_hz": 80.0},
}

N_SEEDS = len(core.SYNTH_SEEDS)
SEED_EXPANSION = "10->20, pre-registered"

PILOT = {
    "seeds": list(range(5)),             # 0..4
    "noises": ["white", "two_band"],
    "snrs": [0.0, 5.0, 10.0],
    "r_per_class": 40,
    "r_dev": 40,
    "r_select": 20,                      # realizations for dev-based selectors
}
FULL = {
    "seeds": list(core.SYNTH_SEEDS),     # 0..19
    "noises": ["white", "butterworth", "pink", "two_band"],
    "snrs": [-5.0, 0.0, 5.0, 10.0, 15.0],
    "r_per_class": 60,
    "r_dev": 60,
    "r_select": 24,
}

# Method families reported in the main table.
FIXED_LABELS = [f"fixed_{a:.1f}" for a in FIXED]
MAIN_METHODS = ["Dstar", "SNRstar"] + FIXED_LABELS + ["kurtosis", "frft_kurtosis"]
CONTRASTS = ["Dstar_minus_SNRstar", "Dstar_minus_fixed_best",
             "Dstar_minus_fixed_1.0", "Dstar_minus_kurtosis",
             "Dstar_minus_frft"]


# ---------------------------------------------------------------------------
# Oracle PSD -> moment function (production one-sided cyclic convention)
# ---------------------------------------------------------------------------

def build_oracle_moment(kind: str, params: dict, n_grid: int = 40001):
    """moment_fn(q)=M(q)=int_0^{fs/2} P(f)(2 pi f)^{2q} df (contract §2.3)."""
    f = np.linspace(1e-6, FS / 2.0, n_grid)
    w = 2.0 * np.pi * f
    s2 = np.maximum(synth.noise_s2(kind, w, params), 0.0)
    dw = float(w[1] - w[0])
    second_moment = float(np.sum(s2) * dw / np.pi)
    if second_moment > 0.0:
        s2 = s2 / second_moment
    P = 2.0 * s2
    df = float(f[1] - f[0])

    def moment_fn(q: float) -> float:
        integrand = P * (2.0 * np.pi * f) ** (2.0 * float(q))
        return float(np.sum(integrand) * df)

    return moment_fn, f, P


def select_orders(kind: str, params: dict) -> dict:
    """alpha_SNR* (Prop.5) and alpha_D* (deflection) via common.baselines."""
    moment_fn, _, _ = build_oracle_moment(kind, params)
    snr_star = baselines.alpha_snr_star(moment_fn, OMEGA_S, a_s=A_S)
    d_star = baselines.alpha_d_star(moment_fn, OMEGA_S, a_s=A_S)
    return {
        "moment_fn": moment_fn,
        "alpha_snr": snr_star["alpha"],
        "alpha_d": d_star["alpha"],
        "snr_curve": snr_star["snrs"],
        "D_curve": d_star["D_curve"],
        "snr_at_snrstar": snr_star["snr"],
        "D_at_dstar": d_star["D"],
    }


# ---------------------------------------------------------------------------
# Synthetic realizations (same frozen regime as E1/E3)
# ---------------------------------------------------------------------------

def _realization_seed(master_seed: int, tag: str, idx: int) -> int:
    # Deterministic arithmetic mix (do NOT use Python hash(): PYTHONHASHSEED
    # randomization breaks cross-run reproducibility of dev/test realizations).
    tag_code = sum(ord(c) for c in tag) & 0xFFFF
    h = (master_seed * 1_000_003 + tag_code * 10_007 + idx * 9176) % (1 << 30)
    return int(h)


def noise_variance(snr_db: float) -> float:
    tone = synth.make_tone(N_WIN, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    return var_s / (10.0 ** (snr_db / 10.0))


def gen_noise(kind: str, params: dict, seed: int,
              variance: float = 1.0) -> np.ndarray:
    n = synth.synthesize_noise(kind, N_WIN, fs=FS, seed=seed,
                               params=params, variance=1.0)
    cur = float(np.var(n))
    if cur > 1e-12:
        n = n * np.sqrt(variance / cur)
    return n


def gen_mixed(kind: str, params: dict, noise: np.ndarray,
              snr_db: float) -> np.ndarray:
    tone = synth.make_tone(N_WIN, FS, F_S_HZ, amplitude=A_S)
    return synth.mix_at_snr(tone, noise, snr_db)


def psi_at(x: np.ndarray, alpha: float) -> tuple[float, float]:
    inst, mean = core.psi_alpha(x, alpha, dt=DT, edge_frac=EDGE_FRAC)
    k = int(round(EDGE_FRAC * x.size))
    interior = inst[k:x.size - k] if k > 0 else inst
    return float(mean), float(np.median(interior))


# ---------------------------------------------------------------------------
# Dev-based order selectors (kurtosis; FRFT probe). Selection sees dev data
# only; test realizations are scored with the chosen order and are never
# used to calibrate B_hat / sigma0 / threshold.
# ---------------------------------------------------------------------------

def select_kurtosis(kind: str, params: dict, seed: int, r_select: int) -> dict:
    """Kurtosis order on a dev mixed pool (0 dB); curve averaged over
    realizations, argmax on the locked grid. Calls baselines.kurtosis_order."""
    v_n = noise_variance(0.0)
    curves = []
    for r in range(r_select):
        n = gen_noise(kind, params, _realization_seed(seed, "kur_dev", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, 0.0)
        res = baselines.kurtosis_order(x1, dt=DT, grid=KUR_GRID)
        curves.append(np.asarray(res["kurtosis_curve"], dtype=float))
    mean_curve = np.nanmean(np.vstack(curves), axis=0)
    k = int(np.nanargmax(mean_curve))
    return {"alpha": float(KUR_GRID[k]), "kurtosis": float(mean_curve[k]),
            "curve": mean_curve}


def probe_frft(kind: str, params: dict, seed: int) -> dict:
    """Call the reserved FRFT-kurtosis baseline; propagate availability."""
    v_n = noise_variance(0.0)
    n = gen_noise(kind, params, _realization_seed(seed, "frft_probe", 0),
                  variance=v_n)
    x1 = gen_mixed(kind, params, n, 0.0)
    res = baselines.frft_kurtosis_order(x1, grid=GRID)
    return res


# ---------------------------------------------------------------------------
# Independent AUC cross-check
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
# Paired cluster bootstrap for AUC differences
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
    return {"point": float(point),
            "ci_low": float(np.nanpercentile(boots, 2.5)),
            "ci_high": float(np.nanpercentile(boots, 97.5)),
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


# ---------------------------------------------------------------------------
# Cell evaluation
# ---------------------------------------------------------------------------

def evaluate_cell(kind: str, params: dict, seed: int, snr_db: float,
                  orders: dict, kur: dict, frft: dict,
                  r_per_class: int, r_dev: int) -> dict:
    v_n = noise_variance(snr_db)

    # dev noise-only: B_hat(alpha) and sigma0(alpha) per method order
    dev_noise = [gen_noise(kind, params, _realization_seed(seed, "dev", r),
                           variance=v_n) for r in range(r_dev)]

    # Method -> selected alpha (FRFT may be unavailable)
    alphas = {
        "Dstar": orders["alpha_d"],
        "SNRstar": orders["alpha_snr"],
        "fixed_0.5": 0.5, "fixed_1.0": 1.0, "fixed_1.5": 1.5,
        "kurtosis": kur["alpha"],
    }
    frft_available = bool(frft.get("available", False))
    if frft_available:
        alphas["frft_kurtosis"] = float(frft["alpha"])
    else:
        alphas["frft_kurtosis"] = None

    # dev mean Psi per order
    B_hat: dict[str, float] = {}
    dev_psi: dict[str, list] = {m: [] for m in alphas}
    for m, a in alphas.items():
        if a is None:
            continue
        for n in dev_noise:
            dev_psi[m].append(psi_at(n, a)[0])
        B_hat[m] = float(np.mean(dev_psi[m]))

    calib: dict[str, dict] = {}
    for m, a in alphas.items():
        if a is None:
            continue
        dev_z = np.asarray(dev_psi[m]) - B_hat[m]
        calib[m] = {beta: core.threshold_calib(dev_z, beta=beta,
                                               method="gaussian")
                    for beta in BETAS}

    # test realizations: paired H0 / H1 on the same noise
    h0: dict[str, list] = {m: [] for m in alphas}
    h1: dict[str, list] = {m: [] for m in alphas}
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        for m, a in alphas.items():
            if a is None:
                continue
            h0[m].append(psi_at(n, a)[0])
            h1[m].append(psi_at(x1, a)[0])

    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([np.arange(r_per_class), np.arange(r_per_class)])

    rows = []
    per_det: dict[str, dict] = {}
    for m, a in alphas.items():
        if a is None:
            rows.append({
                "noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "method": m, "alpha": None, "available": False,
                "unavailable_reason": frft.get("reason", "backend unavailable"),
                "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
                "split": "test (dev noise-only used for B_hat/sigma0 only)",
                "auc": None, "auc_ci_low": None, "auc_ci_high": None,
                "eer": None, "pd_far01": None, "pd_far05": None,
                "dprime": None, "B_hat": None, "sigma0_dev": None,
                "control_tag": "main",
            })
            continue

        z0 = np.asarray(h0[m]) - B_hat[m]
        z1 = np.asarray(h1[m]) - B_hat[m]
        s = np.concatenate([z1, z0])
        degenerate = abs(float(a)) < 1e-6
        if degenerate:
            s = np.zeros_like(s)
        auc_b = metrics.cluster_bootstrap(labels, s, clusters,
                                          n_boot=BOOT_N, seed=REAL_RNG,
                                          stat_fn=metrics.auc_rank)
        auc_ind = auc_pairwise(s, labels)
        dprime = metrics.dprime(s, labels)
        if degenerate or not np.isfinite(dprime):
            dprime = 0.0
        rows.append({
            "noise_kind": kind, "seed": seed, "snr_db": snr_db,
            "method": m, "alpha": round(float(a), 4), "available": True,
            "unavailable_reason": None,
            "n_h1": r_per_class, "n_h0": r_per_class,
            "n_utterances": 2 * r_per_class, "n_speakers": 0,
            "n_noise_types": 1,
            "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
            "split": "test (dev noise-only used for B_hat/sigma0 only)",
            "auc": auc_b["point"], "auc_ci_low": auc_b["ci_low"],
            "auc_ci_high": auc_b["ci_high"],
            "eer": metrics.eer(s, labels),
            "pd_far01": metrics.pd_at_far(s, labels, 0.01),
            "pd_far05": metrics.pd_at_far(s, labels, 0.05),
            "dprime": dprime,
            "B_hat": B_hat[m], "sigma0_dev": calib[m][0.05]["sigma0"],
            "emp_far_test_01": float(np.mean(s[labels == 0] > calib[m][0.01]["tau"])),
            "emp_far_test_05": float(np.mean(s[labels == 0] > calib[m][0.05]["tau"])),
            "auc_indep_pairwise": auc_ind,
            "auc_indep_maxdiff": abs(auc_b["point"] - auc_ind),
            "control_tag": "main",
        })
        per_det[m] = {"scores": s, "labels": labels, "clusters": clusters,
                      "alpha": float(a)}

    # Paired contrasts against Dstar
    paired = []
    if "Dstar" in per_det:
        d_scores = per_det["Dstar"]["scores"]
        targets = {"SNRstar": "Dstar_minus_SNRstar",
                   "fixed_1.0": "Dstar_minus_fixed_1.0",
                   "kurtosis": "Dstar_minus_kurtosis",
                   "frft_kurtosis": "Dstar_minus_frft"}
        for tgt, contrast in targets.items():
            if tgt in per_det:
                pb = paired_bootstrap_auc(d_scores, per_det[tgt]["scores"],
                                          labels, clusters)
                paired.append({"noise_kind": kind, "seed": seed,
                               "snr_db": snr_db, "contrast": contrast,
                               "diff": pb["point"], "ci_low": pb["ci_low"],
                               "ci_high": pb["ci_high"],
                               "n_clusters": pb["n_clusters"],
                               "n_boot": pb["n_boot"]})
        # fixed_best: best fixed order per cell on test AUC (reported as the
        # fixed family's fair best; selection is over the pre-registered fixed
        # constants only, no test fine-tuning of alpha)
        fixed_avail = {m: per_det[m] for m in FIXED_LABELS if m in per_det}
        if fixed_avail:
            best_fixed = max(fixed_avail,
                             key=lambda m: metrics.auc_rank(fixed_avail[m]["scores"], labels))
            pb = paired_bootstrap_auc(d_scores, fixed_avail[best_fixed]["scores"],
                                      labels, clusters)
            paired.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                           "contrast": "Dstar_minus_fixed_best",
                           "fixed_best": best_fixed, "diff": pb["point"],
                           "ci_low": pb["ci_low"], "ci_high": pb["ci_high"],
                           "n_clusters": pb["n_clusters"], "n_boot": pb["n_boot"]})

    return {"rows": rows, "paired": paired, "per_det": per_det,
            "alphas": alphas, "B_hat": B_hat}


# ---------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------

def negative_controls(kind: str, params: dict, orders: dict, kur: dict,
                      frft: dict, seed: int, snr_db: float,
                      r_per_class: int, r_dev: int) -> list[dict]:
    out = []
    cell = evaluate_cell(kind, params, seed, snr_db, orders, kur, frft,
                         r_per_class, r_dev)
    d = cell["per_det"].get("Dstar")
    if d is not None:
        rng = np.random.default_rng(REAL_RNG + seed)
        shuffled = rng.permutation(d["labels"])
        auc_shuf = metrics.auc_rank(d["scores"], shuffled)
        out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                    "method": "control_shuffle_labels", "alpha": orders["alpha_d"],
                    "available": True, "n_h1": r_per_class, "n_h0": r_per_class,
                    "n_utterances": 2 * r_per_class, "n_speakers": 0,
                    "n_noise_types": 1,
                    "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
                    "split": "test", "auc": auc_shuf,
                    "auc_indep_pairwise": auc_pairwise(d["scores"], shuffled),
                    "control_tag": "negative_control"})

    v_n = noise_variance(snr_db)
    dev_noises = [gen_noise(kind, params, _realization_seed(seed, "dev", rr),
                            variance=v_n) for rr in range(r_dev)]
    h0, h1, lab_rand = [], [], []
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        ar = float(rng.choice(GRID))
        h0.append(psi_at(n, ar)[0])
        h1.append(psi_at(x1, ar)[0])
        lab_rand.append(ar)
    h0, h1 = np.asarray(h0), np.asarray(h1)
    B_rand = {ar: float(np.mean([psi_at(n, ar)[0] for n in dev_noises]))
              for ar in set(lab_rand)}
    z0 = np.array([h0[i] - B_rand[lab_rand[i]] for i in range(r_per_class)])
    z1 = np.array([h1[i] - B_rand[lab_rand[i]] for i in range(r_per_class)])
    s = np.concatenate([z1, z0])
    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    auc_rand = metrics.auc_rank(s, y)
    out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "method": "control_random_alpha", "alpha": None,
                "available": True, "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
                "split": "test", "auc": auc_rand,
                "auc_indep_pairwise": auc_pairwise(s, y),
                "control_tag": "negative_control"})
    return out


# ---------------------------------------------------------------------------
# alpha -> empirical AUC sweep (per noise, seed 0, lowest SNR)
# ---------------------------------------------------------------------------

def auc_sweep(kind: str, params: dict, seed: int, snr_db: float,
              r_per_class: int, r_dev: int) -> list[dict]:
    v_n = noise_variance(snr_db)
    dev_psi = {a: [] for a in GRID}
    for rr in range(r_dev):
        n = gen_noise(kind, params, _realization_seed(seed, "dev", rr),
                      variance=v_n)
        for a in GRID:
            dev_psi[float(a)].append(psi_at(n, float(a))[0])
    B_hat = {float(a): float(np.mean(dev_psi[float(a)])) for a in GRID}

    h0 = {float(a): [] for a in GRID}
    h1 = {float(a): [] for a in GRID}
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        for a in GRID:
            h0[float(a)].append(psi_at(n, float(a))[0])
            h1[float(a)].append(psi_at(x1, float(a))[0])

    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    rows = []
    for a in GRID:
        af = float(a)
        z0 = np.asarray(h0[af]) - B_hat[af]
        z1 = np.asarray(h1[af]) - B_hat[af]
        s = np.concatenate([z1, z0])
        if af < 1e-6:
            s = np.zeros_like(s)
        rows.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                     "alpha": af, "auc": metrics.auc_rank(s, y)})
    return rows


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_auc_vs_alpha(out_dir: pathlib.Path, sweep: pd.DataFrame,
                      orders: dict, kur: dict, kinds: list[str]):
    n = len(kinds)
    fig, axes = plt.subplots(1, n, figsize=(5 * n, 4), sharey=True)
    if n == 1:
        axes = [axes]
    for ax, kind in zip(axes, kinds):
        sub = sweep[sweep["noise_kind"] == kind].sort_values("alpha")
        ax.plot(sub["alpha"], sub["auc"], color="tab:blue", label="empirical AUC")
        od = orders[kind]
        ax.axvline(od["alpha_d"], color="tab:red", ls="--", label="alpha_D*")
        ax.axvline(od["alpha_snr"], color="tab:green", ls="--", label="alpha_SNR*")
        if kind in kur:
            ax.axvline(kur[kind]["alpha"], color="tab:purple", ls=":",
                       label="kurtosis")
        for fa in FIXED:
            ax.axvline(fa, color="tab:gray", ls=":", alpha=0.4)
        ax.set_title(kind)
        ax.set_xlabel("alpha")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("AUC")
    axes[-1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "auc_vs_alpha.png", dpi=150)
    plt.close(fig)


def plot_method_bars(out_dir: pathlib.Path, df: pd.DataFrame, kinds: list[str]):
    main = df[df["control_tag"] == "main"].copy()
    methods = [m for m in MAIN_METHODS if m in main["method"].unique()]
    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4.5),
                             sharey=True)
    if len(kinds) == 1:
        axes = [axes]
    for ax, kind in zip(axes, kinds):
        sub = main[main["noise_kind"] == kind]
        means, lo, hi, labels = [], [], [], []
        for m in methods:
            g = sub[sub["method"] == m].dropna(subset=["auc"])
            if g.empty:
                continue
            means.append(g["auc"].mean())
            lo.append(g["auc_ci_low"].mean())
            hi.append(g["auc_ci_high"].mean())
            labels.append(m)
        x = np.arange(len(labels))
        err = [np.maximum(np.array(means) - np.array(lo), 0),
               np.maximum(np.array(hi) - np.array(means), 0)]
        ax.bar(x, means, yerr=err, capsize=3, alpha=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
        ax.set_title(kind)
        ax.grid(alpha=0.3, axis="y")
    axes[0].set_ylabel("AUC")
    fig.tight_layout()
    fig.savefig(out_dir / "method_comparison.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------

def _sanitize_json(obj):
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def build_per_seed(df: pd.DataFrame) -> pd.DataFrame:
    main = df[df["control_tag"] == "main"].copy()
    cols = ["seed", "noise_kind", "snr_db", "method", "alpha", "available",
            "auc", "eer", "pd_far01", "pd_far05", "dprime"]
    out = main[cols].rename(columns={"noise_kind": "noise_type"})
    return out.sort_values(["noise_type", "snr_db", "seed", "method"]).reset_index(drop=True)


def holm_contrasts(paired: pd.DataFrame) -> list[dict]:
    """Holm-adjusted p-values per (noise, snr) across the main contrasts.

    p-value from paired per-cell bootstrap diffs via one-sample t-test on the
    cell-level diffs; Holm step-down within each condition (common.metrics.holm).
    """
    results = []
    if paired.empty:
        return results
    for (kind, snr), g in paired.groupby(["noise_kind", "snr_db"]):
        contrasts = [c for c in CONTRASTS if c in set(g["contrast"])]
        pvals, rows = [], []
        for c in contrasts:
            gc = g[g["contrast"] == c]
            diffs = gc["diff"].dropna().values
            if diffs.size >= 2 and np.std(diffs, ddof=1) > 0:
                t, p = scipy_stats.ttest_1samp(diffs, 0.0)
                p = float(p)
            elif diffs.size >= 1 and np.allclose(diffs, 0.0):
                p = 1.0
            else:
                p = float("nan")
            pvals.append(p)
            rows.append({"noise_kind": kind, "snr_db": snr, "contrast": c,
                         "mean_diff": float(np.mean(diffs)) if diffs.size else None,
                         "ci_low": float(gc["ci_low"].mean()),
                         "ci_high": float(gc["ci_high"].mean()),
                         "p_raw": p, "n_cells": int(diffs.size)})
        adj = metrics.holm(pvals) if pvals else []
        for r, pa in zip(rows, adj):
            r["p_holm"] = float(pa) if np.isfinite(pa) else None
            results.append(r)
    return results


def summarize(df: pd.DataFrame, paired: pd.DataFrame, holm: list[dict],
              orders: dict, kur: dict, frft_global: dict,
              cfg: dict) -> dict:
    main = df[df["control_tag"] == "main"].copy()
    available = main[main["available"] == True]  # noqa: E712

    # Winner counts per cell (available methods only)
    winner_counts: dict[str, int] = {}
    noise_winners: dict[str, dict[str, int]] = {}
    if not available.empty:
        piv = available.pivot_table(index=["noise_kind", "seed", "snr_db"],
                                    columns="method", values="auc")
        for idx, row in piv.iterrows():
            row = row.dropna()
            if row.empty:
                continue
            win = row.idxmax()
            winner_counts[win] = winner_counts.get(win, 0) + 1
            noise_winners.setdefault(idx[0], {})
            noise_winners[idx[0]][win] = noise_winners[idx[0]].get(win, 0) + 1

    # Per-condition mean / SD / CI / per-seed direction
    per_condition: list[dict] = []
    if not available.empty:
        grp = available.groupby(["noise_kind", "snr_db", "method"])
        for (kind, snr, meth), g in grp:
            per_condition.append({
                "noise_kind": kind, "snr_db": snr, "method": meth,
                "n_seeds": int(len(g)),
                "auc_mean": float(g["auc"].mean()),
                "auc_sd": float(g["auc"].std(ddof=1)) if len(g) > 1 else 0.0,
                "auc_ci_low_pooled": float(g["auc_ci_low"].mean()),
                "auc_ci_high_pooled": float(g["auc_ci_high"].mean()),
                "eer_mean": float(g["eer"].mean()),
                "pd_far01_mean": float(g["pd_far01"].mean()),
                "pd_far05_mean": float(g["pd_far05"].mean()),
                "dprime_mean": float(g["dprime"].mean()),
            })

    # Order table per noise
    order_table = []
    for kind, od in orders.items():
        kur_a = kur.get(kind, {}).get("alpha")
        order_table.append({
            "noise_kind": kind,
            "alpha_D*": od["alpha_d"],
            "alpha_SNR*": od["alpha_snr"],
            "alpha_kurtosis": kur_a,
            "alpha_frft": (float(frft_global["alpha"]) if frft_global.get("available") else None),
            "delta_alpha_D_minus_SNR": round(od["alpha_d"] - od["alpha_snr"], 4),
            "D_at_Dstar": od["D_at_dstar"],
            "SNR_at_SNRstar": od["snr_at_snrstar"],
        })

    # D* vs SNR*: AUC and alpha gap per condition
    d_snr = []
    if not available.empty:
        piv = available.pivot_table(index=["noise_kind", "seed", "snr_db"],
                                    columns="method", values="auc")
        if "Dstar" in piv and "SNRstar" in piv:
            for (kind, snr), g in piv.groupby(["noise_kind", "snr_db"]):
                d_snr.append({
                    "noise_kind": kind, "snr_db": snr,
                    "auc_Dstar": float(g["Dstar"].mean()),
                    "auc_SNRstar": float(g["SNRstar"].mean()),
                    "auc_diff_D_minus_SNR": float((g["Dstar"] - g["SNRstar"]).mean()),
                    "frac_seeds_D_gt_SNR": float(np.mean(g["Dstar"] > g["SNRstar"])),
                })

    # Paired contrast pooled
    contrast_summary = []
    if not paired.empty:
        for c, g in paired.groupby("contrast"):
            contrast_summary.append({
                "contrast": c,
                "mean_diff": float(g["diff"].mean()),
                "ci_low_pooled": float(g["ci_low"].mean()),
                "ci_high_pooled": float(g["ci_high"].mean()),
                "n_cells": int(len(g)),
                "frac_ci_above_0": float(np.mean(g["ci_low"] > 0)),
                "frac_diff_gt_0": float(np.mean(g["diff"] > 0)),
            })

    # Success line (contract §9 E6): D* highest AUC in >= 2/3 of noise
    # conditions, CI vs kurtosis / FRFT not crossing 0.
    n_noises = len(cfg["noises"])
    dstar_wins = noise_winners.get("Dstar", {})
    n_conditions_dstar_top = sum(1 for k, v in noise_winners.items()
                                 if v.get("Dstar", 0) == max(v.values()))
    line_ok = n_conditions_dstar_top >= max(1, int(np.ceil(2 / 3 * n_noises)))

    # CI non-crossing vs kurtosis / FRFT. Pooled contrast CI (mean of cell
    # bootstrap bounds) must exclude 0; ceiling cells where both arms sit at
    # AUC ~= 1.0 cannot show separation and are reported separately, not mixed
    # into the discriminating-condition fraction.
    cond_auc = {(c["noise_kind"], c["snr_db"], c["method"]): c["auc_mean"]
                for c in per_condition}

    def ci_status(contrast: str, target: str) -> dict:
        g = paired[paired["contrast"] == contrast]
        if g.empty:
            return {"available": False}
        disc, ceil = [], []
        for _, r in g.iterrows():
            a_d = cond_auc.get((r["noise_kind"], r["snr_db"], "Dstar"))
            a_t = cond_auc.get((r["noise_kind"], r["snr_db"], target))
            (ceil if (a_d is not None and a_t is not None
                      and a_d >= 0.99 and a_t >= 0.99) else disc).append(r)
        disc = pd.DataFrame(disc)
        out = {
            "available": True,
            "mean_diff": float(g["diff"].mean()),
            "ci_low_pooled": float(g["ci_low"].mean()),
            "ci_high_pooled": float(g["ci_high"].mean()),
            "pooled_ci_clean": bool(float(g["ci_low"].mean()) > 0),
            "n_cells": int(len(g)),
            "frac_diff_gt_0": float(np.mean(g["diff"] > 0)),
            "n_ceiling_cells": int(len(ceil)),
            "n_discriminating": int(len(disc)),
        }
        if len(disc):
            out["disc_mean_diff"] = float(disc["diff"].mean())
            out["disc_ci_low"] = float(disc["ci_low"].mean())
            out["disc_ci_high"] = float(disc["ci_high"].mean())
            out["disc_ci_clean"] = bool(float(disc["ci_low"].mean()) > 0)
            out["disc_frac_ci_above_0"] = float(np.mean(disc["ci_low"] > 0))
        return out

    kur_status = ci_status("Dstar_minus_kurtosis", "kurtosis")
    ci_kur_ok = bool(kur_status.get("pooled_ci_clean", False))
    if frft_global.get("available"):
        frft_status = ci_status("Dstar_minus_frft", "frft_kurtosis")
        ci_frft_ok = bool(frft_status.get("pooled_ci_clean", False))
        frft_line_ok = ci_frft_ok
    else:
        frft_status = {"available": False,
                       "reason": frft_global.get("reason")}
        ci_frft_ok = None
        frft_line_ok = True  # backend unavailable: FRFT contrast N/A, not fail

    verdict = "PASS" if (line_ok and ci_kur_ok and frft_line_ok) else "FAIL"

    ctrl = df[df["control_tag"] == "negative_control"]
    ctrl_stats = {r["method"]: float(r["auc"]) for _, r in ctrl.iterrows()}

    return {
        "verdict": verdict,
        "n_noise_conditions": n_noises,
        "n_conditions_Dstar_top": n_conditions_dstar_top,
        "winner_counts": winner_counts,
        "noise_winners": noise_winners,
        "per_condition": per_condition,
        "order_table": order_table,
        "dstar_vs_snr": d_snr,
        "contrast_summary": contrast_summary,
        "holm": holm,
        "negative_controls_auc": ctrl_stats,
        "frft_available": bool(frft_global.get("available", False)),
        "frft_reason": frft_global.get("reason"),
        "ci_vs_kurtosis": kur_status,
        "ci_vs_frft": frft_status,
        "ci_vs_kurtosis_clean": ci_kur_ok,
        "ci_vs_frft_clean": ci_frft_ok,
        "success_line": {"Dstar_top_in_ge_2of3": line_ok,
                         "n_required": max(1, int(np.ceil(2 / 3 * n_noises)))},
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(mode: str) -> dict:
    cfg = PILOT if mode == "pilot" else FULL
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = HERE / f"run_{mode}_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    orders, kur, frft_global = {}, {}, {}
    frft_probe = None
    for kind in cfg["noises"]:
        orders[kind] = select_orders(kind, NOISE_PARAMS[kind])
        kur[kind] = select_kurtosis(kind, NOISE_PARAMS[kind],
                                    cfg["seeds"][0], cfg["r_select"])
        if frft_probe is None:
            frft_probe = probe_frft(kind, NOISE_PARAMS[kind], cfg["seeds"][0])
    frft_global = frft_probe

    all_rows: list[dict] = []
    all_paired: list[dict] = []
    all_sweep: list[dict] = []

    for kind in cfg["noises"]:
        params = NOISE_PARAMS[kind]
        for seed in cfg["seeds"]:
            for snr in cfg["snrs"]:
                cell = evaluate_cell(kind, params, seed, snr, orders[kind],
                                     kur[kind], frft_global,
                                     cfg["r_per_class"], cfg["r_dev"])
                all_rows.extend(cell["rows"])
                all_paired.extend(cell["paired"])
        # controls once per noise: seed 0, lowest SNR
        ctrl = negative_controls(kind, params, orders[kind], kur[kind],
                                 frft_global, cfg["seeds"][0], min(cfg["snrs"]),
                                 cfg["r_per_class"], cfg["r_dev"])
        all_rows.extend(ctrl)
        # sweep once per noise: seed 0, lowest SNR
        sweep = auc_sweep(kind, params, cfg["seeds"][0], min(cfg["snrs"]),
                          cfg["r_per_class"], cfg["r_dev"])
        all_sweep.extend(sweep)

    df = pd.DataFrame(all_rows)
    paired_df = pd.DataFrame(all_paired)
    sweep_df = pd.DataFrame(all_sweep)
    holm = holm_contrasts(paired_df)

    per_seed_df = build_per_seed(df)
    per_seed_df.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    plot_auc_vs_alpha(run_dir, sweep_df, orders, kur, cfg["noises"])
    plot_method_bars(run_dir, df, cfg["noises"])

    order_df = pd.DataFrame([{
        "noise_kind": k,
        "alpha_D*": v["alpha_d"], "alpha_SNR*": v["alpha_snr"],
        "alpha_kurtosis": kur[k]["alpha"],
        "delta_alpha_D_minus_SNR": round(v["alpha_d"] - v["alpha_snr"], 4),
    } for k, v in orders.items()])
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")
    sweep_df.to_csv(run_dir / "auc_sweep.csv", index=False, encoding="utf-8")
    paired_df.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    pd.DataFrame(holm).to_csv(run_dir / "holm.csv", index=False, encoding="utf-8")

    params = {
        "mode": mode, "fs": FS, "f_s_hz": F_S_HZ, "a_s": A_S,
        "n_win_samples": N_WIN, "window_ms": round(N_WIN / FS * 1000, 3),
        "edge_frac": EDGE_FRAC, "n_periods": N_PERIODS,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "seed_expansion": SEED_EXPANSION,
        "noises": cfg["noises"], "snr_db": cfg["snrs"],
        "r_per_class": cfg["r_per_class"], "r_dev": cfg["r_dev"],
        "r_select": cfg["r_select"],
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance/realization cluster",
        "betas": list(BETAS), "signal": "pure tone a cos(2 pi f_s t)",
        "noise_families": list(NOISE_PARAMS.keys()),
        "methods": MAIN_METHODS,
        "frft_available": bool(frft_global.get("available", False)),
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "All five order-selection arms called from common.baselines; "
                "B_hat/sigma0 estimated on dev noise-only; test never calibrated; "
                "FRFT backend absence recorded as unavailable, not faked.",
    }
    io_utils.write_results(
        run_dir, "E6", _sanitize_json(all_rows), params,
        data_version="synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        contract_compliance=contract_compliance,
        extra=_sanitize_json({"paired": all_paired, "orders": order_df.to_dict("records"),
                              "holm": holm, "sweep": all_sweep,
                              "per_seed_rows": int(len(per_seed_df)),
                              "per_seed_file": "per_seed.csv"}))

    summary = summarize(df, paired_df, holm, orders, kur, frft_global, cfg)
    summary["run_dir"] = str(run_dir)
    summary["mode"] = mode
    if summary.get("per_condition"):
        pd.DataFrame(summary["per_condition"]).to_csv(
            run_dir / "per_condition.csv", index=False, encoding="utf-8")
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(_sanitize_json(summary), f, indent=2,
                  ensure_ascii=False, default=str)

    print(f"[E6:{mode}] run dir: {run_dir}")
    print(order_df.to_string(index=False))
    print(f"[E6:{mode}] verdict: {summary['verdict']}")
    print(f"[E6:{mode}] winners: {summary['winner_counts']}")
    print(f"[E6:{mode}] notes: frft_available={summary['frft_available']}")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = ap.parse_args()
    res = run(args.mode)
    sys.exit(0 if res["verdict"] == "PASS" else 2)
