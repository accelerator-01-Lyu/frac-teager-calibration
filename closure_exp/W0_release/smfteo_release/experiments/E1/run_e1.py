# -*- coding: utf-8 -*-
"""
E1 — Synthetic ROC / detection-boundary experiment (closed loop).

Scope (EXPERIMENT_DESIGN.md §4 E1, EXPERIMENT_CONTRACT.md §9):
  * Pilot : 2 seeds x 2 noises (white, butterworth) x SNR {0,5,10} dB
            x 3 detectors (alpha_D*, alpha_SNR*, classical TEO alpha=1).
  * Full  : 4 noises x 10 seeds x SNR {-5,0,5,10,15} dB.
  * Metrics (common.metrics): AUC (exact rank), EER, P_D@FAR 1%/5%, d',
    cluster-bootstrap 95% CI (realization clusters, 1000 resamples),
    paired bootstrap CI for alpha_D* - alpha_SNR* and alpha_D* - TEO.
  * Negative controls: shuffled labels; random-alpha (alpha shuffled off target).
  * DT5 check: empirical AUC(alpha) vs oracle deflection D(alpha) monotonicity.

Boundary: only imports experiments/common. Core operator, bias law, FOC root
(alpha_SNR*), deflection optimizer (alpha_D*), baselines and metrics are NOT
re-implemented here. Every run is archived under run_<mode>_<timestamp>/;
previous runs are never overwritten.
"""

from __future__ import annotations

import argparse
import datetime
import math
import pathlib
import sys

import numpy as np
import pandas as pd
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
A_S = 1.0                                # amplitude (cancels in argmax)
N_PERIODS = 10                           # window covers >= 10 carrier periods
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
N_WIN = int(np.ceil(FS * N_PERIODS / F_S_HZ))
DT = 1.0 / FS
OMEGA_S = 2.0 * np.pi * F_S_HZ

ALPHA_GRID = core.alpha_grid()
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)

NOISE_PARAMS = {
    # Regime matched to DETECTION_THEORY.md §6 self-check: carrier sits inside
    # the noise band so the SNR/deflection optimizers are interior on white /
    # Butterworth / pink. two_band is a sharply structured PSD: its optimizer
    # clamps to a boundary (COUNTEREXAMPLES §3(e)); reported as a regime fact.
    "white": {"f_band_hz": 2000.0},
    "butterworth": {"order": 2, "cutoff_hz": 1500.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 4000.0},
    "two_band": {"f_a_hz": 800.0, "f_b_hz": 1300.0, "bandwidth_hz": 80.0},
}

# Contract revision 03:35 — synthetic front-end unified to 20 seeds (0..19),
# all drawn and all reported; no "bad seed" removal, no seed swapping.
# Seed list is the shared common.core.SYNTH_SEEDS (not an E1-local choice).
N_SEEDS = len(core.SYNTH_SEEDS)
SEED_EXPANSION = "10->20, pre-registered"
PILOT = {
    "seeds": list(core.SYNTH_SEEDS),
    "noises": ["white", "butterworth"],
    # -5 dB included: 0/5/10 dB cells ceiling at AUC=1.0 in the first pilot
    # pass and cannot resolve order differences (power/regime check, not a
    # metric or grid change).
    "snrs": [-5.0, 0.0, 5.0],
    "r_per_class": 40,
    "r_dev": 40,
}
FULL = {
    "seeds": list(core.SYNTH_SEEDS),
    "noises": ["white", "butterworth", "pink", "two_band"],
    "snrs": [-5.0, 0.0, 5.0, 10.0, 15.0],
    "r_per_class": 60,
    "r_dev": 60,
}

DETECTOR_LABELS = ("alpha_D*", "alpha_SNR*", "TEO_a1")


# ---------------------------------------------------------------------------
# Oracle PSD -> moment function (production one-sided cyclic convention)
# ---------------------------------------------------------------------------

def build_oracle_moment(kind: str, params: dict, n_grid: int = 40001):
    """Return moment_fn(q)=M(q)=int_0^{fs/2} P(f)(2 pi f)^{2q} df.

    P(f) is the one-sided cyclic Welch-density convention (contract §2.3);
    S2 is normalized so int P df = E[n^2] = 1 (matches synth variance=1).
    """
    f = np.linspace(1e-6, FS / 2.0, n_grid)
    w = 2.0 * np.pi * f
    s2 = np.maximum(synth.noise_s2(kind, w, params), 0.0)
    dw = float(w[1] - w[0])
    second_moment = float(np.sum(s2) * dw / np.pi)  # (1/pi) int_0^inf S2 dw
    if second_moment > 0.0:
        s2 = s2 / second_moment
    P = 2.0 * s2
    df = float(f[1] - f[0])

    def moment_fn(q: float) -> float:
        integrand = P * (2.0 * np.pi * f) ** (2.0 * float(q))
        return float(np.sum(integrand) * df)

    return moment_fn, f, P


def select_orders(kind: str, params: dict) -> dict:
    """alpha_SNR* via common.baselines FOC/grid root; alpha_D* via deflection."""
    moment_fn, _, _ = build_oracle_moment(kind, params)
    snr_star = baselines.alpha_snr_star(moment_fn, OMEGA_S, a_s=A_S)
    d_star = baselines.alpha_d_star(moment_fn, OMEGA_S, a_s=A_S)
    return {
        "moment_fn": moment_fn,
        "alpha_snr": snr_star["alpha"],
        "alpha_d": d_star["alpha"],
        "alpha_teo": 1.0,
        "snr_curve": snr_star["snrs"],
        "D_curve": d_star["D_curve"],
        "snr_at_snrstar": snr_star["snr"],
        "D_at_dstar": d_star["D"],
    }


# ---------------------------------------------------------------------------
# Synthetic realizations
# ---------------------------------------------------------------------------

def _realization_seed(master_seed: int, tag: str, idx: int) -> int:
    h = abs(hash((master_seed, tag, idx))) % (1 << 30)
    return int(h)


def noise_variance(snr_db: float) -> float:
    """Operating noise variance for the cell's SNR (tone variance fixed)."""
    tone = synth.make_tone(N_WIN, FS, F_S_HZ, amplitude=A_S)
    var_s = float(np.var(tone))
    return var_s / (10.0 ** (snr_db / 10.0))


def gen_noise(kind: str, params: dict, seed: int,
              variance: float = 1.0) -> np.ndarray:
    """Noise realization with the common.synth PSD shape, renormalized on the
    E1 side to the measured target sample variance (data-integrity check:
    the common generator's global scale does not match discrete Parseval; the
    spectral shape is preserved, only the global amplitude is corrected).
    """
    n = synth.synthesize_noise(kind, N_WIN, fs=FS, seed=seed,
                               params=params, variance=1.0)
    cur = float(np.var(n))
    if cur > 1e-12:
        n = n * np.sqrt(variance / cur)
    return n


def gen_mixed(kind: str, params: dict, noise: np.ndarray, snr_db: float) -> np.ndarray:
    tone = synth.make_tone(N_WIN, FS, F_S_HZ, amplitude=A_S)
    return synth.mix_at_snr(tone, noise, snr_db)


def psi_at(x: np.ndarray, alpha: float) -> tuple[float, float]:
    """Return (interior-mean Psi, interior-median Psi). Mean is primary;
    median is the robustness aggregate (contract §1.3)."""
    inst, mean = core.psi_alpha(x, alpha, dt=DT, edge_frac=EDGE_FRAC)
    k = int(round(EDGE_FRAC * x.size))
    interior = inst[k:x.size - k] if k > 0 else inst
    return float(mean), float(np.median(interior))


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
    lo = 0.025
    return {"point": float(point),
            "ci_low": float(np.nanpercentile(boots, lo * 100)),
            "ci_high": float(np.nanpercentile(boots, (1 - lo) * 100)),
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


# ---------------------------------------------------------------------------
# Cell evaluation
# ---------------------------------------------------------------------------

def evaluate_cell(kind: str, params: dict, seed: int, snr_db: float,
                  orders: dict, r_per_class: int, r_dev: int) -> dict:
    """One (noise, seed, SNR) cell: dev calibration + test scores, 3 detectors."""
    alphas = {"alpha_D*": orders["alpha_d"],
              "alpha_SNR*": orders["alpha_snr"],
              "TEO_a1": orders["alpha_teo"]}

    # Operating noise variance at this SNR; dev noise-only is drawn at the same
    # background level so B_hat / sigma0 match the test operating point
    # (bias B scales quadratically with noise amplitude).
    v_n = noise_variance(snr_db)

    # --- dev noise-only: estimate B_hat(alpha) and sigma0(alpha) -------------
    dev_mean = {lab: [] for lab in alphas}
    dev_med = {lab: [] for lab in alphas}
    for r in range(r_dev):
        n = gen_noise(kind, params, _realization_seed(seed, "dev", r),
                      variance=v_n)
        for lab, a in alphas.items():
            m, md = psi_at(n, a)
            dev_mean[lab].append(m)
            dev_med[lab].append(md)
    dev_mean = {lab: np.asarray(v) for lab, v in dev_mean.items()}
    dev_med = {lab: np.asarray(v) for lab, v in dev_med.items()}
    B_hat = {lab: float(np.mean(v)) for lab, v in dev_mean.items()}
    B_med = {lab: float(np.median(v)) for lab, v in dev_med.items()}
    dev_Z = {lab: dev_mean[lab] - B_hat[lab] for lab in alphas}

    calib = {}
    for lab in alphas:
        calib[lab] = {beta: core.threshold_calib(dev_Z[lab], beta=beta,
                                                 method="gaussian")
                      for beta in BETAS}

    # --- test realizations: paired H0 / H1 on the same noise -----------------
    h0_mean = {lab: [] for lab in alphas}
    h1_mean = {lab: [] for lab in alphas}
    h0_med = {lab: [] for lab in alphas}
    h1_med = {lab: [] for lab in alphas}
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        for lab, a in alphas.items():
            m0, md0 = psi_at(n, a)
            m1, md1 = psi_at(x1, a)
            h0_mean[lab].append(m0); h1_mean[lab].append(m1)
            h0_med[lab].append(md0); h1_med[lab].append(md1)

    scores = {}
    scores_med = {}
    labels = None
    clusters = np.arange(r_per_class)
    for lab in alphas:
        z0 = np.asarray(h0_mean[lab]) - B_hat[lab]
        z1 = np.asarray(h1_mean[lab]) - B_hat[lab]
        scores[lab] = np.concatenate([z1, z0])
        zm0 = np.asarray(h0_med[lab]) - B_med[lab]
        zm1 = np.asarray(h1_med[lab]) - B_med[lab]
        scores_med[lab] = np.concatenate([zm1, zm0])
    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([clusters, clusters])

    rows = []
    per_det = {}
    for lab, a in alphas.items():
        s = scores[lab]
        # Anchor 6: alpha=0 operator is identically zero. Do not rank FFT
        # roundoff residuals; report the degenerate statistic at chance level.
        degenerate = abs(float(a)) < 1e-6
        if degenerate:
            s = np.zeros_like(s)
            scores[lab] = s
        auc_b = metrics.cluster_bootstrap(labels, s, clusters,
                                          n_boot=BOOT_N, seed=REAL_RNG,
                                          stat_fn=metrics.auc_rank)
        auc_ind = auc_pairwise(s, labels)
        s_med = scores_med[lab]
        if degenerate:
            s_med = np.zeros_like(s_med)
        auc_med = metrics.auc_rank(s_med, labels)
        dprime = metrics.dprime(s, labels)
        if degenerate or not np.isfinite(dprime):
            dprime = 0.0
        row = {
            "noise_kind": kind, "seed": seed, "snr_db": snr_db,
            "detector": lab, "alpha": round(float(a), 4),
            "n_h1": r_per_class, "n_h0": r_per_class,
            "n_utterances": 2 * r_per_class,
            "n_speakers": 0,  # synthetic: no speakers
            "n_noise_types": 1,
            "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
            "split": "test (dev noise-only used for B_hat/sigma0 only)",
            "realization_seed_base": seed,
            "auc": auc_b["point"],
            "auc_ci_low": auc_b["ci_low"],
            "auc_ci_high": auc_b["ci_high"],
            "eer": metrics.eer(s, labels),
            "pd_far01": metrics.pd_at_far(s, labels, 0.01),
            "pd_far05": metrics.pd_at_far(s, labels, 0.05),
            "dprime": dprime,
            "degenerate_alpha": bool(degenerate),
            "auc_median_aggregate": auc_med,
            "auc_indep_pairwise": auc_ind,
            "auc_indep_maxdiff": abs(auc_b["point"] - auc_ind),
            "emp_far_test_01": float(np.mean(s[labels == 0] > calib[lab][0.01]["tau"])),
            "emp_far_test_05": float(np.mean(s[labels == 0] > calib[lab][0.05]["tau"])),
            "tau_gauss_01": calib[lab][0.01]["tau"],
            "tau_gauss_05": calib[lab][0.05]["tau"],
            "B_hat": B_hat[lab],
            "sigma0_dev": calib[lab][0.05]["sigma0"],
            "control_tag": "main",
        }
        rows.append(row)
        per_det[lab] = {"scores": s, "scores_med": s_med,
                        "labels": labels, "clusters": clusters,
                        "alpha": float(a)}

    # paired differences: alpha_D* - alpha_SNR*, alpha_D* - TEO_a1
    paired = []
    for contrast, b in (("Dstar_minus_SNRstar", "alpha_SNR*"),
                        ("Dstar_minus_TEO_a1", "TEO_a1")):
        pb = paired_bootstrap_auc(per_det["alpha_D*"]["scores"],
                                  per_det[b]["scores"], labels, clusters)
        paired.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                       "contrast": contrast, "diff": pb["point"],
                       "ci_low": pb["ci_low"], "ci_high": pb["ci_high"],
                       "n_clusters": pb["n_clusters"], "n_boot": pb["n_boot"]})

    return {"rows": rows, "paired": paired, "per_det": per_det,
            "alphas": alphas, "B_hat": B_hat}


# ---------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------

def negative_controls(kind: str, params: dict, orders: dict,
                      seed: int, snr_db: float, r_per_class: int,
                      r_dev: int) -> list[dict]:
    """Shuffled-label AUC and random-alpha AUC; both expected near 0.5."""
    out = []
    # Reuse a D* cell for label shuffle
    cell = evaluate_cell(kind, params, seed, snr_db, orders,
                         r_per_class, r_dev)
    d = cell["per_det"]["alpha_D*"]
    rng = np.random.default_rng(REAL_RNG + seed)
    shuffled_labels = rng.permutation(d["labels"])
    auc_shuf = metrics.auc_rank(d["scores"], shuffled_labels)
    out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "detector": "control_shuffle_labels", "alpha": orders["alpha_d"],
                "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
                "split": "test", "realization_seed_base": seed,
                "auc": auc_shuf, "auc_ci_low": None, "auc_ci_high": None,
                "eer": None, "pd_far01": None, "pd_far05": None,
                "dprime": None, "auc_indep_pairwise": auc_pairwise(d["scores"], shuffled_labels),
                "auc_indep_maxdiff": abs(auc_shuf - auc_pairwise(d["scores"], shuffled_labels)),
                "emp_far_test_01": None, "emp_far_test_05": None,
                "tau_gauss_01": None, "tau_gauss_05": None,
                "B_hat": None, "sigma0_dev": None, "control_tag": "negative_control"})

    # Random alpha: per realization draw an alpha off the pre-registered grid
    v_n = noise_variance(snr_db)
    dev_noises = [gen_noise(kind, params, _realization_seed(seed, "dev", rr),
                            variance=v_n)
                  for rr in range(r_dev)]
    # Score test realizations with randomly assigned alpha
    h0, h1, lab_rand = [], [], []
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        ar = float(rng.choice(ALPHA_GRID))
        h0.append(psi_at(n, ar)[0])
        h1.append(psi_at(x1, ar)[0])
        lab_rand.append(ar)
    h0, h1 = np.asarray(h0), np.asarray(h1)
    # B_hat per drawn alpha estimated from the shared dev noise-only set
    B_rand = {}
    for ar in set(lab_rand):
        B_rand[ar] = float(np.mean([psi_at(n, ar)[0] for n in dev_noises]))
    z0 = np.array([h0[i] - B_rand[lab_rand[i]] for i in range(r_per_class)])
    z1 = np.array([h1[i] - B_rand[lab_rand[i]] for i in range(r_per_class)])
    s = np.concatenate([z1, z0])
    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    auc_rand = metrics.auc_rank(s, y)
    out.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                "detector": "control_random_alpha", "alpha": None,
                "n_h1": r_per_class, "n_h0": r_per_class,
                "n_utterances": 2 * r_per_class, "n_speakers": 0,
                "n_noise_types": 1,
                "duration_hours": round(2 * r_per_class * N_WIN / FS / 3600.0, 8),
                "split": "test", "realization_seed_base": seed,
                "auc": auc_rand, "auc_ci_low": None, "auc_ci_high": None,
                "eer": None, "pd_far01": None, "pd_far05": None,
                "dprime": None, "auc_indep_pairwise": auc_pairwise(s, y),
                "auc_indep_maxdiff": abs(auc_rand - auc_pairwise(s, y)),
                "emp_far_test_01": None, "emp_far_test_05": None,
                "tau_gauss_01": None, "tau_gauss_05": None,
                "B_hat": None, "sigma0_dev": None,
                "control_tag": "negative_control"})
    return out


# ---------------------------------------------------------------------------
# DT5 monotonicity sweep: empirical AUC(alpha) vs oracle deflection D(alpha)
# ---------------------------------------------------------------------------

def monotonicity_sweep(kind: str, params: dict, orders: dict,
                       seed: int, snr_db: float, r_per_class: int,
                       r_dev: int) -> list[dict]:
    moment_fn = orders["moment_fn"]
    v_n = noise_variance(snr_db)
    dev_psi = {a: [] for a in ALPHA_GRID}
    for rr in range(r_dev):
        n = gen_noise(kind, params, _realization_seed(seed, "dev", rr),
                      variance=v_n)
        for a in ALPHA_GRID:
            dev_psi[a].append(psi_at(n, float(a))[0])
    B_hat = {a: float(np.mean(dev_psi[a])) for a in ALPHA_GRID}

    h0 = {a: [] for a in ALPHA_GRID}
    h1 = {a: [] for a in ALPHA_GRID}
    for r in range(r_per_class):
        n = gen_noise(kind, params, _realization_seed(seed, "test", r),
                      variance=v_n)
        x1 = gen_mixed(kind, params, n, snr_db)
        for a in ALPHA_GRID:
            h0[a].append(psi_at(n, float(a))[0])
            h1[a].append(psi_at(x1, float(a))[0])

    rows = []
    y = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    for a in ALPHA_GRID:
        degenerate = abs(float(a)) < 1e-6
        z0 = np.asarray(h0[a]) - B_hat[a]
        z1 = np.asarray(h1[a]) - B_hat[a]
        s = np.concatenate([z1, z0])
        if degenerate:
            # Anchor 6: Psi_0 identically zero -> chance level, do not rank
            # FFT roundoff residuals.
            s = np.zeros_like(s)
        auc = metrics.auc_rank(s, y)
        # oracle deflection D(alpha) = c(a) a_s^2 w_s^{2a} / sigma0(a)
        var = core.null_variance_working(moment_fn, float(a))
        sigma0 = float(np.sqrt(max(var, 0.0)))
        c = core.signal_constant(float(a))
        mu = c * A_S ** 2 * OMEGA_S ** (2 * float(a))
        D = mu / sigma0 if sigma0 > 0 else None
        rows.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                     "alpha": float(a), "auc": auc, "deflection_D": D})
    return rows


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_roc(out_dir: pathlib.Path, noise_rows: dict, kinds: list[str]):
    for kind in kinds:
        fig, ax = plt.subplots(figsize=(6, 5))
        for lab in DETECTOR_LABELS:
            sub = [r for r in noise_rows[kind] if r["detector"] == lab]
            if not sub:
                continue
            scores = np.concatenate([r["_scores"] for r in sub])
            labels = np.concatenate([r["_labels"] for r in sub])
            far, tpr = metrics._roc(scores, labels)
            ax.plot(far, tpr, label=f"{lab} (AUC={metrics.auc_rank(scores, labels):.3f})")
        ax.plot([0, 1], [0, 1], "k--", lw=0.8)
        ax.set_xlabel("FAR")
        ax.set_ylabel("P_D")
        ax.set_title(f"E1 ROC — {kind} (pooled seeds/SNR)")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / f"roc_{kind}.png", dpi=150)
        plt.close(fig)


def plot_auc_vs_snr(out_dir: pathlib.Path, df: pd.DataFrame, kinds: list[str]):
    main = df[df["control_tag"] == "main"]
    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4),
                             sharey=True)
    if len(kinds) == 1:
        axes = [axes]
    for ax, kind in zip(axes, kinds):
        for lab in DETECTOR_LABELS:
            sub = main[(main["noise_kind"] == kind) & (main["detector"] == lab)]
            g = sub.groupby("snr_db")["auc"].mean().sort_index()
            ax.plot(g.index, g.values, marker="o", label=lab)
        ax.set_title(kind)
        ax.set_xlabel("SNR (dB)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("AUC")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "auc_vs_snr.png", dpi=150)
    plt.close(fig)


def plot_monotonicity(out_dir: pathlib.Path, sweep: pd.DataFrame, kinds: list[str]):
    # AUC vs alpha
    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4),
                             sharey=True)
    if len(kinds) == 1:
        axes = [axes]
    for ax, kind in zip(axes, kinds):
        sub = sweep[sweep["noise_kind"] == kind].sort_values("alpha")
        ax.plot(sub["alpha"], sub["auc"], label="empirical AUC")
        ax.axvline(orders_cache[kind]["alpha_d"], color="tab:red", ls="--",
                   label="alpha_D*")
        ax.axvline(orders_cache[kind]["alpha_snr"], color="tab:green", ls="--",
                   label="alpha_SNR*")
        ax.axvline(1.0, color="tab:gray", ls=":", label="TEO a=1")
        ax.set_title(kind)
        ax.set_xlabel("alpha")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("AUC")
    axes[-1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "auc_vs_alpha.png", dpi=150)
    plt.close(fig)

    # AUC vs deflection D (DT5)
    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4),
                             sharey=True)
    if len(kinds) == 1:
        axes = [axes]
    for ax, kind in zip(axes, kinds):
        sub = sweep[sweep["noise_kind"] == kind].dropna(subset=["deflection_D"])
        ax.scatter(sub["deflection_D"], sub["auc"], s=12, alpha=0.7)
        rho = float(stats_spearman(sub["deflection_D"], sub["auc"]))
        ax.set_title(f"{kind} (Spearman rho={rho:.3f})")
        ax.set_xlabel("deflection D(alpha)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("AUC")
    fig.tight_layout()
    fig.savefig(out_dir / "auc_vs_D.png", dpi=150)
    plt.close(fig)


def stats_spearman(x: np.ndarray, y: np.ndarray) -> float:
    from scipy import stats
    mask = np.isfinite(x) & np.isfinite(y)
    if mask.sum() < 3:
        return float("nan")
    return float(stats.spearmanr(x[mask], y[mask]).statistic)


orders_cache: dict = {}


def _sanitize_json(obj):
    """Recursively replace non-finite floats/NaN with None (strict JSON)."""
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
    """Long per-seed table: one row per (seed, noise, SNR, method).

    delta_vs_teo = AUC(method) - AUC(TEO_a1) in the same cell. Controls are
    excluded (their detector labels are not the three main methods).
    """
    main = df[df["control_tag"] == "main"].copy()
    teo = main[main["detector"] == "TEO_a1"][
        ["noise_kind", "seed", "snr_db", "auc"]].rename(
        columns={"auc": "auc_teo"})
    main = main.merge(teo, on=["noise_kind", "seed", "snr_db"], how="left")
    main["delta_vs_teo"] = main["auc"] - main["auc_teo"]
    out = main.rename(columns={"noise_kind": "noise_type",
                               "detector": "method"})
    cols = ["seed", "noise_type", "snr_db", "method", "auc", "eer",
            "pd_far01", "pd_far05", "dprime", "delta_vs_teo"]
    return out[cols].sort_values(
        ["noise_type", "snr_db", "seed", "method"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(mode: str) -> dict:
    cfg = PILOT if mode == "pilot" else FULL
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = HERE / f"run_{mode}_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Order selection per noise (oracle PSD, pre-registered grid)
    orders = {}
    for kind in cfg["noises"]:
        orders[kind] = select_orders(kind, NOISE_PARAMS[kind])
    global orders_cache
    orders_cache = orders

    all_rows: list[dict] = []
    all_paired: list[dict] = []
    all_sweep: list[dict] = []
    pooled_for_roc: dict[str, list] = {k: [] for k in cfg["noises"]}

    for kind in cfg["noises"]:
        params = NOISE_PARAMS[kind]
        for seed in cfg["seeds"]:
            for snr in cfg["snrs"]:
                cell = evaluate_cell(kind, params, seed, snr, orders[kind],
                                     cfg["r_per_class"], cfg["r_dev"])
                all_rows.extend(cell["rows"])
                all_paired.extend(cell["paired"])
                for lab in DETECTOR_LABELS:
                    pooled_for_roc[kind].append({
                        "detector": lab,
                        "_scores": cell["per_det"][lab]["scores"],
                        "_labels": cell["per_det"][lab]["labels"],
                    })
        # controls once per noise (seed 0, lowest SNR: controls must be tested
        # in the discriminating regime, not the AUC ceiling)
        ctrl = negative_controls(kind, params, orders[kind],
                                 cfg["seeds"][0], min(cfg["snrs"]),
                                 cfg["r_per_class"], cfg["r_dev"])
        all_rows.extend(ctrl)
        # DT5 sweep once per noise (seed 0, lowest SNR: at high SNR the whole
        # alpha grid pins at AUC=1.0 and monotonicity is untestable)
        sweep = monotonicity_sweep(kind, params, orders[kind],
                                   cfg["seeds"][0], min(cfg["snrs"]),
                                   cfg["r_per_class"], cfg["r_dev"])
        all_sweep.extend(sweep)

    df = pd.DataFrame(all_rows)
    paired_df = pd.DataFrame(all_paired)
    sweep_df = pd.DataFrame(all_sweep)

    # Per-seed long table (contract revision: every seed, every cell, reported)
    per_seed_df = build_per_seed(df)
    per_seed_df.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    # Figures
    plot_roc(run_dir, pooled_for_roc, cfg["noises"])
    plot_auc_vs_snr(run_dir, df, cfg["noises"])
    plot_monotonicity(run_dir, sweep_df, cfg["noises"])

    # Order-selection summary rows
    order_rows = []
    for kind, od in orders.items():
        order_rows.append({
            "noise_kind": kind,
            "alpha_D*": od["alpha_d"],
            "alpha_SNR*": od["alpha_snr"],
            "alpha_TEO": 1.0,
            "D_at_Dstar": od["D_at_dstar"],
            "SNR_at_SNRstar": od["snr_at_snrstar"],
        })
    order_df = pd.DataFrame(order_rows)

    # Persist via common.io_utils
    params = {
        "mode": mode, "fs": FS, "f_s_hz": F_S_HZ, "a_s": A_S,
        "n_win_samples": N_WIN, "window_ms": round(N_WIN / FS * 1000, 3),
        "edge_frac": EDGE_FRAC, "n_periods": N_PERIODS,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "seed_expansion": SEED_EXPANSION,
        "noises": cfg["noises"], "snr_db": cfg["snrs"],
        "r_per_class": cfg["r_per_class"], "r_dev": cfg["r_dev"],
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance/realization cluster",
        "betas": list(BETAS), "signal": "pure tone a cos(2 pi f_s t)",
        "noise_families": list(NOISE_PARAMS.keys()),
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Core operator/bias/root/baselines/metrics imported from common; "
                "B_hat and sigma0 estimated on dev noise-only; test never calibrated.",
    }
    io_utils.write_results(
        run_dir, "E1", _sanitize_json(all_rows), params,
        data_version="synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        contract_compliance=contract_compliance,
        extra=_sanitize_json({"paired": all_paired, "orders": order_rows,
               "sweep": all_sweep,
               "per_seed_rows": int(len(per_seed_df)),
               "per_seed_file": "per_seed.csv"}))

    paired_df.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")
    sweep_df.to_csv(run_dir / "monotonicity_sweep.csv", index=False, encoding="utf-8")

    # Verdict aggregation
    summary = summarize(df, paired_df, sweep_df, orders)
    summary["run_dir"] = str(run_dir)
    summary["mode"] = mode
    if summary.get("per_condition"):
        pd.DataFrame(summary["per_condition"]).to_csv(
            run_dir / "per_condition.csv", index=False, encoding="utf-8")
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        import json
        json.dump(_sanitize_json(summary), f, indent=2,
                  ensure_ascii=False, default=str)

    print(f"[E1:{mode}] run dir: {run_dir}")
    print(order_df.to_string(index=False))
    print(f"[E1:{mode}] verdict: {summary['verdict']}")
    print(f"[E1:{mode}] notes: {summary['notes']}")
    return summary


def summarize(df: pd.DataFrame, paired: pd.DataFrame, sweep: pd.DataFrame,
              orders: dict) -> dict:
    main = df[df["control_tag"] == "main"].copy()
    # Pooled paired-difference CIs across all cells
    def agg_contrast(name: str):
        sub = paired[paired["contrast"] == name]
        if sub.empty:
            return {}
        return {"mean_diff": float(sub["diff"].mean()),
                "ci_low_pooled": float(sub["ci_low"].mean()),
                "ci_high_pooled": float(sub["ci_high"].mean()),
                "n_cells": int(len(sub)),
                "frac_ci_above_0": float(np.mean(sub["ci_low"] > 0)),
                "frac_diff_gt_0": float(np.mean(sub["diff"] > 0))}

    d_snr = agg_contrast("Dstar_minus_SNRstar")
    d_teo = agg_contrast("Dstar_minus_TEO_a1")

    # Per-cell success thresholds
    if not main.empty:
        piv = main.pivot_table(index=["noise_kind", "seed", "snr_db"],
                               columns="detector", values="auc")
        gain_snr = piv["alpha_D*"] - piv["alpha_SNR*"]
        gain_teo = piv["alpha_D*"] - piv["TEO_a1"]
        cell_pass = (gain_snr >= 0.01) & (gain_teo >= 0.02)
        cell_stats = {
            "n_cells": int(len(piv)),
            "frac_gain_snr_ge_001": float(np.mean(gain_snr >= 0.01)),
            "frac_gain_teo_ge_002": float(np.mean(gain_teo >= 0.02)),
            "frac_cells_pass": float(np.mean(cell_pass)),
            "median_gain_snr": float(gain_snr.median()),
            "median_gain_teo": float(gain_teo.median()),
        }
    else:
        cell_stats = {}

    # Per-condition mean / SD / per-seed direction (contract: report all seeds)
    per_condition: list[dict] = []
    if not main.empty:
        grp = main.groupby(["noise_kind", "snr_db", "detector"])
        for (kind, snr, det), g in grp:
            per_condition.append({
                "noise_kind": kind, "snr_db": snr, "detector": det,
                "n_seeds": int(len(g)),
                "auc_mean": float(g["auc"].mean()),
                "auc_sd": float(g["auc"].std(ddof=1)) if len(g) > 1 else 0.0,
                "auc_ci_low_pooled": float(g["auc_ci_low"].mean()),
                "auc_ci_high_pooled": float(g["auc_ci_high"].mean()),
                "pd_far01_mean": float(g["pd_far01"].mean()),
                "pd_far05_mean": float(g["pd_far05"].mean()),
                "dprime_mean": float(g["dprime"].mean()),
            })
        piv2 = main.pivot_table(index=["noise_kind", "seed", "snr_db"],
                                columns="detector", values="auc")
        for (kind, snr), g in piv2.groupby(["noise_kind", "snr_db"]):
            per_condition.append({
                "noise_kind": kind, "snr_db": snr,
                "detector": "_direction",
                "n_seeds": int(len(g)),
                "frac_seeds_Dstar_gt_SNRstar": float(
                    np.mean(g["alpha_D*"] > g["alpha_SNR*"])),
                "frac_seeds_Dstar_gt_TEO": float(
                    np.mean(g["alpha_D*"] > g["TEO_a1"])),
                "mean_gain_Dstar_minus_SNRstar": float(
                    (g["alpha_D*"] - g["alpha_SNR*"]).mean()),
                "mean_gain_Dstar_minus_TEO": float(
                    (g["alpha_D*"] - g["TEO_a1"]).mean()),
            })

    # DT5 monotonicity per noise
    mono = {}
    for kind, sub in sweep.groupby("noise_kind"):
        sub = sub.dropna(subset=["deflection_D"])
        rho = stats_spearman(sub["deflection_D"].values, sub["auc"].values)
        mono[kind] = {"spearman_D_vs_AUC": rho,
                      "auc_argmax_alpha": float(sub.loc[sub["auc"].idxmax(), "alpha"])}

    # Controls near 0.5
    ctrl = df[df["control_tag"] == "negative_control"]
    ctrl_stats = {r["detector"]: float(r["auc"]) for _, r in ctrl.iterrows()}

    # Success line evaluation
    ci_snr_ok = bool(d_snr.get("ci_low_pooled", 1) > 0)
    ci_teo_ok = bool(d_teo.get("ci_low_pooled", 1) > 0)
    gain_snr_ok = bool(cell_stats.get("median_gain_snr", -1) >= 0.01)
    gain_teo_ok = bool(cell_stats.get("median_gain_teo", -1) >= 0.02)
    mono_ok = bool(all(v["spearman_D_vs_AUC"] >= 0.8 for v in mono.values()))
    verdict = "PASS" if (ci_snr_ok and ci_teo_ok and gain_snr_ok
                         and gain_teo_ok and mono_ok) else "FAIL"

    notes = []
    if not gain_snr_ok:
        notes.append("median alpha_D* - alpha_SNR* < 0.01")
    if not gain_teo_ok:
        notes.append("median alpha_D* - TEO < 0.02")
    if not ci_snr_ok:
        notes.append("paired CI D*-SNR* crosses 0")
    if not ci_teo_ok:
        notes.append("paired CI D*-TEO crosses 0")
    if not mono_ok:
        notes.append("DT5 AUC-vs-D monotonicity weak (Spearman < 0.8)")

    return {"verdict": verdict,
            "Dstar_minus_SNRstar": d_snr,
            "Dstar_minus_TEO_a1": d_teo,
            "cell_stats": cell_stats,
            "per_condition": per_condition,
            "monotonicity": mono,
            "negative_controls_auc": ctrl_stats,
            "notes": notes}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = ap.parse_args()
    res = run(args.mode)
    sys.exit(0 if res["verdict"] == "PASS" else 2)
