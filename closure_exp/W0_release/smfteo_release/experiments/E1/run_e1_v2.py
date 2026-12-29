# -*- coding: utf-8 -*-
"""
E1 v2 rerun — variable-CV detection-optimal order (protocol v2, P2 upgrade).

Scope (RERUN_PROTOCOL_v2.md §2.3 theory upgrade; PAPER_SCOPE_DECISION C1/D2)
-----------------------------------------------------------------------------
The ONLY change vs run_full_20261121_040555 is the order-selection definition:

  * ``alpha_SNR*``  : old SNR proxy, oracle moment_fn argmax SNR_α (unchanged).
  * ``alpha_D_foc`` : old FOC/deflection solution, baselines.alpha_d_star with
                      the provisional Isserlis working null variance (unchanged,
                      reproduced side-by-side as the old criterion).
  * ``alpha_D_cv``  : NEW v2 scheme. D(α) = SNR_α / CV(α), CV(α)=σ̂₀(α)/B̂(α)
                      estimated from dev noise-only only; α_D* = argmax D on the
                      locked grid, via common.theory_v2.alpha_d_cv_corrected.
  * ``TEO_a1``      : classical TEO α=1 (frozen baseline, not weakened).

Seeds (20, core.SYNTH_SEEDS), counts (R=60/class, dev=60), α grid [0,1.5]
step 0.01, 16 kHz, 10 ms window, edge_frac 0.20, cluster bootstrap 1000,
Gaussian threshold calibration on dev noise-only — all frozen from the old
run. Test data are never used to select α or calibrate thresholds.

Old run ``run_full_20261121_040555`` is left untouched; this runner writes an
independent ``run_v2_YYYYMMDD_HHMM/`` directory.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import pathlib
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats as sp_stats

# numpy 2.x compat: theory_v2 may reference np.trapz (renamed np.trapezoid in
# numpy 2.0). Runner-side in-process shim only; common source unchanged.
if not hasattr(np, "trapz"):
    np.trapz = np.trapezoid

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e1 as e1  # noqa: E402  reuse frozen constants / generators / metrics
from common import baselines  # noqa: E402
from common import metrics  # noqa: E402
from common import smfteo_core as core  # noqa: E402
from common import theory_v2 as T2  # noqa: E402

OLD_RUN = "run_full_20261121_040555"
GRID = e1.ALPHA_GRID
OMEGA_S = e1.OMEGA_S
A_S = e1.A_S
N_WIN = e1.N_WIN
DT = e1.DT
EDGE = e1.EDGE_FRAC
BOOT_N = e1.BOOT_N
REAL_RNG = e1.REAL_RNG
BETAS = e1.BETAS
NOISE_PARAMS = e1.NOISE_PARAMS

METHODS = ("alpha_SNR*", "alpha_D_foc", "alpha_D_cv", "TEO_a1")
CONTRASTS = (
    ("cv_minus_TEO", "alpha_D_cv", "TEO_a1"),
    ("cv_minus_SNR", "alpha_D_cv", "alpha_SNR*"),
    ("foc_minus_TEO", "alpha_D_foc", "TEO_a1"),
    ("foc_minus_SNR", "alpha_D_foc", "alpha_SNR*"),
    ("snr_minus_TEO", "alpha_SNR*", "TEO_a1"),
)

K = int(round(EDGE * N_WIN))


# ---------------------------------------------------------------------------
# Batched full-grid Psi (exact core multipliers; FFT of x cached per realization)
# ---------------------------------------------------------------------------

def _build_multipliers(grid: np.ndarray, omega: np.ndarray):
    pos = omega > 0
    neg = omega < 0
    wp = omega[pos]
    wn = np.abs(omega[neg])
    A = grid[:, None]
    M = np.zeros((grid.size, omega.size), dtype=complex)
    M[:, pos] = wp[None, :] ** A * np.exp(1j * np.pi * A / 2.0)
    M[:, neg] = wn[None, :] ** A * np.exp(-1j * np.pi * A / 2.0)
    M2 = np.zeros_like(M)
    A2 = 2.0 * A
    M2[:, pos] = wp[None, :] ** A2 * np.exp(1j * np.pi * A2 / 2.0)
    M2[:, neg] = wn[None, :] ** A2 * np.exp(-1j * np.pi * A2 / 2.0)
    # alpha = 0: D^0 = identity (core._multiplier special case); Psi_0 == 0.
    M[0, :] = 1.0
    M2[0, :] = 1.0
    return M, M2


_OMEGA = core._freq_angular(N_WIN, DT)
_M, _M2 = _build_multipliers(GRID, _OMEGA)


def psi_grid(x: np.ndarray) -> np.ndarray:
    """Full-grid interior-mean Psi_α(x), matching core.psi_alpha exactly
    (verified max abs diff = 0.0 for α>0; α=0 row pinned to 0)."""
    n = x.size
    X = np.fft.fft(x)
    DA = np.fft.ifft(_M * X[None, :], axis=1).real
    D2A = np.fft.ifft(_M2 * X[None, :], axis=1).real
    inst = DA ** 2 - x[None, :] * D2A
    out = inst[:, K:n - K].mean(axis=1)
    out[0] = 0.0
    return out


# ---------------------------------------------------------------------------
# Runner-side fast AUC / bootstrap (same statistic as common.metrics.auc_rank)
# ---------------------------------------------------------------------------
# metrics.auc_rank implements the Mann-Whitney tie-averaged rank AUC in a
# pure-Python tie loop; scipy.stats.rankdata(method="average") computes the
# identical average ranks in C. equivalence is verified numerically on the
# audit cell (max |diff| recorded in summary.independent_audit). The point
# estimate still goes through shared metrics.auc_rank; only the 1000-resample
# bootstrap resampling uses the fast rankdata path. Resampling unit
# (utterance/realization cluster), seed and n_boot are unchanged.

def _auc_fast(scores: np.ndarray, labels: np.ndarray) -> float:
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels)
    n1 = int(np.sum(y == 1))
    n0 = int(np.sum(y == 0))
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = sp_stats.rankdata(s, method="average")
    u1 = float(np.sum(r[y == 1])) - n1 * (n1 + 1) / 2.0
    return u1 / (n0 * n1)


def _member_matrix(clusters: np.ndarray) -> np.ndarray:
    unique = np.unique(clusters)
    return np.array([np.where(clusters == c)[0] for c in unique])


def _fast_cluster_bootstrap(labels, scores, clusters, n_boot=BOOT_N,
                            seed=REAL_RNG) -> dict:
    y = np.asarray(labels)
    s = np.asarray(scores, dtype=float)
    mem = _member_matrix(clusters)
    C = mem.shape[0]
    rng = np.random.default_rng(seed)
    point = metrics.auc_rank(s, y)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        drawn = rng.choice(C, size=C, replace=True)
        idx = mem[drawn].ravel()
        if len(np.unique(y[idx])) < 2:
            boots[b] = np.nan
        else:
            boots[b] = _auc_fast(s[idx], y[idx])
    return {"point": point,
            "ci_low": float(np.nanpercentile(boots, 2.5)),
            "ci_high": float(np.nanpercentile(boots, 97.5)),
            "n_clusters": int(C), "n_boot": int(n_boot)}


def _fast_paired_bootstrap(scores_a, scores_b, labels, clusters,
                           n_boot=BOOT_N, seed=REAL_RNG) -> dict:
    y = np.asarray(labels)
    a = np.asarray(scores_a, dtype=float)
    b = np.asarray(scores_b, dtype=float)
    mem = _member_matrix(clusters)
    C = mem.shape[0]
    rng = np.random.default_rng(seed)
    point = metrics.auc_rank(a, y) - metrics.auc_rank(b, y)
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(C, size=C, replace=True)
        idx = mem[drawn].ravel()
        if len(np.unique(y[idx])) < 2:
            continue
        boots.append(_auc_fast(a[idx], y[idx]) - _auc_fast(b[idx], y[idx]))
    boots = np.asarray(boots, dtype=float)
    return {"point": float(point),
            "ci_low": float(np.nanpercentile(boots, 2.5)),
            "ci_high": float(np.nanpercentile(boots, 97.5)),
            "n_clusters": int(C), "n_boot": int(boots.size)}


# ---------------------------------------------------------------------------
# Order selection
# ---------------------------------------------------------------------------

def family_oracle(kind: str, params: dict) -> dict:
    """Old oracle curves: moment_fn, SNR curve, α_SNR*, α_D_foc."""
    moment_fn, _, _ = e1.build_oracle_moment(kind, params)
    snr_star = baselines.alpha_snr_star(moment_fn, OMEGA_S, a_s=A_S)
    d_foc = baselines.alpha_d_star(moment_fn, OMEGA_S, a_s=A_S)
    return {
        "moment_fn": moment_fn,
        "snr_curve": np.asarray(snr_star["snrs"], dtype=float),
        "alpha_snr": snr_star["alpha"],
        "alpha_foc": d_foc["alpha"],
        "snr_at_snrstar": snr_star["snr"],
        "D_at_foc": d_foc["D"],
    }


def cv_from_dev(psi_mat: np.ndarray) -> dict:
    """B̂(α), σ̂₀(α), CV(α)=σ̂₀/|B̂| from dev noise-only realization matrix."""
    B = psi_mat.mean(axis=0)
    sigma0 = (psi_mat.std(axis=0, ddof=1) if psi_mat.shape[0] > 1
              else np.zeros_like(B))
    denom = np.where(np.abs(B) > 1e-12, np.abs(B), 1.0)
    cv = np.where(np.abs(B) > 1e-12, sigma0 / denom, np.nan)
    return {"B": B, "sigma0": sigma0, "cv": cv}


def select_cv(snr_curve: np.ndarray, cv: np.ndarray) -> dict:
    """v2 α_D* = argmax SNR_α / CV(α) via theory_v2."""
    return T2.alpha_d_cv_corrected(
        {"alpha": GRID, "snr": snr_curve}, cov_by_alpha=cv)


# ---------------------------------------------------------------------------
# Cell evaluation
# ---------------------------------------------------------------------------

def evaluate_cell(kind: str, params: dict, seed: int, snr_db: float,
                  oracle: dict, r_per_class: int, r_dev: int) -> dict:
    v_n = e1.noise_variance(snr_db)

    # --- dev noise-only: full-grid Psi (B̂/σ̂₀/CV); thresholds calibrated here
    dev_psi = np.zeros((r_dev, GRID.size))
    for r in range(r_dev):
        n = e1.gen_noise(kind, params, e1._realization_seed(seed, "dev", r),
                         variance=v_n)
        dev_psi[r, :] = psi_grid(n)
    dev = cv_from_dev(dev_psi)
    B_hat = dev["B"]
    sigma0_dev = dev["sigma0"]
    cv_cell = dev["cv"]

    # per-cell v2 order from this cell's dev CV
    res_cv = select_cv(oracle["snr_curve"], cv_cell)
    alpha_cv_cell = res_cv["alpha"]

    alphas = {
        "alpha_SNR*": oracle["alpha_snr"],
        "alpha_D_foc": oracle["alpha_foc"],
        "alpha_D_cv": alpha_cv_cell,
        "TEO_a1": 1.0,
    }

    # Gaussian threshold calibration per detector on dev noise-only
    calib = {}
    for lab, a in alphas.items():
        j = int(np.argmin(np.abs(GRID - a)))
        dev_Z = dev_psi[:, j] - B_hat[j]
        calib[lab] = {beta: core.threshold_calib(dev_Z, beta=beta,
                                                 method="gaussian")
                      for beta in BETAS}

    # --- test realizations: paired H0 / H1 on the same noise -----------------
    h0 = {lab: [] for lab in METHODS}
    h1 = {lab: [] for lab in METHODS}
    for r in range(r_per_class):
        n = e1.gen_noise(kind, params, e1._realization_seed(seed, "test", r),
                         variance=v_n)
        x1 = e1.gen_mixed(kind, params, n, snr_db)
        for lab, a in alphas.items():
            h0[lab].append(e1.psi_at(n, a)[0])
            h1[lab].append(e1.psi_at(x1, a)[0])

    labels = np.concatenate([np.ones(r_per_class), np.zeros(r_per_class)])
    clusters = np.concatenate([np.arange(r_per_class), np.arange(r_per_class)])

    scores = {}
    per_det = {}
    rows = []
    for lab, a in alphas.items():
        j = int(np.argmin(np.abs(GRID - a)))
        z0 = np.asarray(h0[lab]) - B_hat[j]
        z1 = np.asarray(h1[lab]) - B_hat[j]
        s = np.concatenate([z1, z0])
        degenerate = abs(float(a)) < 1e-6
        if degenerate:
            s = np.zeros_like(s)
        scores[lab] = s
        # Point estimate via shared metric. Per-cell within-cell bootstrap CIs
        # are omitted in this time-boxed v2 run; all reported CIs are pooled
        # cell-level cluster bootstrap over per-cell point estimates (same
        # headline method as old REPORT §4). Resampling unit and n_boot are
        # frozen at the pooled layer.
        auc_point = metrics.auc_rank(s, labels)
        auc_ind = e1.auc_pairwise(s, labels)
        dprime = metrics.dprime(s, labels)
        if degenerate or not np.isfinite(dprime):
            dprime = 0.0
        row = {
            "noise_kind": kind, "seed": seed, "snr_db": snr_db,
            "detector": lab, "alpha": round(float(a), 4),
            "n_h1": r_per_class, "n_h0": r_per_class,
            "n_utterances": 2 * r_per_class, "n_speakers": 0,
            "n_noise_types": 1,
            "duration_hours": round(2 * r_per_class * N_WIN / e1.FS / 3600.0, 8),
            "split": "test (dev noise-only used for B̂/σ0/CV only)",
            "realization_seed_base": seed,
            "auc": auc_point, "auc_ci_low": None,
            "auc_ci_high": None,
            "eer": metrics.eer(s, labels),
            "pd_far01": metrics.pd_at_far(s, labels, 0.01),
            "pd_far05": metrics.pd_at_far(s, labels, 0.05),
            "dprime": dprime, "degenerate_alpha": bool(degenerate),
            "auc_indep_pairwise": auc_ind,
            "auc_indep_maxdiff": abs(auc_point - auc_ind),
            "emp_far_test_01": float(np.mean(s[labels == 0] > calib[lab][0.01]["tau"])),
            "emp_far_test_05": float(np.mean(s[labels == 0] > calib[lab][0.05]["tau"])),
            "tau_gauss_01": calib[lab][0.01]["tau"],
            "tau_gauss_05": calib[lab][0.05]["tau"],
            "B_hat": float(B_hat[j]), "sigma0_dev": float(sigma0_dev[j]),
            "cv_dev": float(cv_cell[j]) if np.isfinite(cv_cell[j]) else None,
            "control_tag": "main",
        }
        rows.append(row)
        per_det[lab] = {"scores": s, "labels": labels, "clusters": clusters,
                        "alpha": float(a)}

    paired = []
    for contrast, a_lab, b_lab in CONTRASTS:
        pa = metrics.auc_rank(per_det[a_lab]["scores"], labels)
        pb = metrics.auc_rank(per_det[b_lab]["scores"], labels)
        paired.append({"noise_kind": kind, "seed": seed, "snr_db": snr_db,
                       "contrast": contrast, "diff": float(pa - pb),
                       "ci_low": None, "ci_high": None,
                       "n_clusters": int(len(np.unique(clusters))),
                       "n_boot": 0})

    return {"rows": rows, "paired": paired, "per_det": per_det,
            "alphas": alphas, "dev": dev, "alpha_cv_cell": alpha_cv_cell,
            "cv_cell": cv_cell, "foc": res_cv["foc"]}


# ---------------------------------------------------------------------------
# Pooled aggregation
# ---------------------------------------------------------------------------

def pooled_cell_bootstrap(diffs: np.ndarray, n_boot: int = BOOT_N,
                          seed: int = REAL_RNG) -> dict:
    """Cell-level cluster bootstrap over per-cell paired AUC differences."""
    d = np.asarray(diffs, dtype=float)
    rng = np.random.default_rng(seed)
    boots = np.array([np.mean(rng.choice(d, size=d.size, replace=True))
                      for _ in range(n_boot)])
    point = float(d.mean())
    lo = float(np.nanpercentile(boots, 2.5))
    hi = float(np.nanpercentile(boots, 97.5))
    if point >= 0:
        p = float(2.0 * np.mean(boots <= 0.0))
    else:
        p = float(2.0 * np.mean(boots >= 0.0))
    p = min(max(p, 0.0), 1.0)
    return {"mean_diff": point, "ci_low": lo, "ci_high": hi,
            "p_bootstrap": p, "n_cells": int(d.size)}


def build_per_seed(df: pd.DataFrame) -> pd.DataFrame:
    main = df[df["control_tag"] == "main"].copy()
    teo = main[main["detector"] == "TEO_a1"][
        ["noise_kind", "seed", "snr_db", "auc"]].rename(
        columns={"auc": "auc_teo"})
    main = main.merge(teo, on=["noise_kind", "seed", "snr_db"], how="left")
    main["delta_vs_teo"] = main["auc"] - main["auc_teo"]
    out = main.rename(columns={"noise_kind": "noise_type", "detector": "method"})
    cols = ["seed", "noise_type", "snr_db", "method", "auc", "eer",
            "pd_far01", "pd_far05", "dprime", "delta_vs_teo"]
    return out[cols].sort_values(
        ["noise_type", "snr_db", "seed", "method"]).reset_index(drop=True)


def _sanitize(obj):
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def main(mode: str) -> None:
    t_start = time.perf_counter()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"run_v2_{ts}"
    out_dir = HERE / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = dict(e1.FULL)
    if mode == "smoke":
        cfg["seeds"] = [0, 1]
        cfg["noises"] = ["white", "butterworth"]
        cfg["snrs"] = [-5.0, 0.0]

    oracles = {k: family_oracle(k, NOISE_PARAMS[k]) for k in cfg["noises"]}

    all_rows, all_paired = [], []
    cv_cell_records = []

    for kind in cfg["noises"]:
        params = NOISE_PARAMS[kind]
        for seed in cfg["seeds"]:
            for snr in cfg["snrs"]:
                cell = evaluate_cell(kind, params, seed, snr, oracles[kind],
                                     cfg["r_per_class"], cfg["r_dev"])
                all_rows.extend(cell["rows"])
                all_paired.extend(cell["paired"])
                cv_cell_records.append({
                    "noise_kind": kind, "seed": seed, "snr_db": snr,
                    "alpha_D_cv": cell["alpha_cv_cell"],
                    "log_cv_slope": cell["foc"]["log_cv_slope"],
                })
        print(f"[E1:v2] {kind} cells done ({time.perf_counter()-t_start:.1f}s)",
              flush=True)

    df = pd.DataFrame(all_rows)
    paired_df = pd.DataFrame(all_paired)
    per_seed_df = build_per_seed(df)

    # Family-pooled CV curve: dedicated pooled dev pass (stationary; CV is
    # amplitude-scale invariant because Psi is homogeneous degree 2 in the
    # noise). Reference SNR = lowest operating SNR; same dev seeds as harness.
    family_cv = {}
    ref_snr = min(cfg["snrs"])
    for kind in cfg["noises"]:
        params = NOISE_PARAMS[kind]
        v_n = e1.noise_variance(ref_snr)
        mats = []
        for seed in cfg["seeds"]:
            for r in range(cfg["r_dev"]):
                n = e1.gen_noise(kind, params,
                                 e1._realization_seed(seed, "dev", r),
                                 variance=v_n)
                mats.append(psi_grid(n))
        mats = np.asarray(mats)
        dev = cv_from_dev(mats)
        res = select_cv(oracles[kind]["snr_curve"], dev["cv"])
        family_cv[kind] = {
            "B": dev["B"], "sigma0": dev["sigma0"], "cv": dev["cv"],
            "alpha_D_cv_pooled": res["alpha"], "obj": res["obj"],
            "cv_used": res["cv_used"], "foc": res["foc"],
            "n_dev": int(mats.shape[0]),
        }
        print(f"[E1:v2] {kind} pooled CV: alpha_D_cv="
              f"{res['alpha']:.2f} alpha_SNR*={oracles[kind]['alpha_snr']:.2f} "
              f"alpha_D_foc={oracles[kind]['alpha_foc']:.2f}", flush=True)

    # ---- headline aggregation ------------------------------------------------
    main = df[df["control_tag"] == "main"].copy()
    excl = main[main["noise_kind"] != "two_band"]

    def auc_table(frame: pd.DataFrame) -> dict:
        g = frame.groupby("detector")["auc"].mean()
        return {m: float(g.get(m, np.nan)) for m in METHODS}

    pooled_auc = {"all_cells": auc_table(main),
                  "excl_two_band": auc_table(excl)}

    per_noise_auc = {}
    for kind, sub in main.groupby("noise_kind"):
        per_noise_auc[kind] = auc_table(sub)

    contrast_summary = {}
    pvals = {}
    for contrast, _, _ in CONTRASTS:
        sub = paired_df[paired_df["contrast"] == contrast]
        rows_all = pooled_cell_bootstrap(sub["diff"].values)
        sub_ex = sub[sub["noise_kind"] != "two_band"]
        rows_ex = pooled_cell_bootstrap(sub_ex["diff"].values)
        contrast_summary[contrast] = {"all_cells": rows_all,
                                      "excl_two_band": rows_ex}
        pvals[contrast] = rows_ex["p_bootstrap"]
    holm_adj = metrics.holm(np.array([pvals[c] for c, _, _ in CONTRASTS]))
    for i, (contrast, _, _) in enumerate(CONTRASTS):
        contrast_summary[contrast]["excl_two_band"]["p_holm"] = float(holm_adj[i])

    # α落点 per family
    cv_rec = pd.DataFrame(cv_cell_records)
    order_rows = []
    for kind in cfg["noises"]:
        orc = oracles[kind]
        fc = family_cv[kind]
        sub = cv_rec[cv_rec["noise_kind"] == kind]
        order_rows.append({
            "noise_kind": kind,
            "alpha_SNR*": orc["alpha_snr"],
            "alpha_D_foc": orc["alpha_foc"],
            "alpha_D_cv_pooled": fc["alpha_D_cv_pooled"],
            "alpha_D_cv_cell_median": float(sub["alpha_D_cv"].median()),
            "alpha_D_cv_cell_mean": float(sub["alpha_D_cv"].mean()),
            "alpha_TEO": 1.0,
            "log_cv_slope_pooled": fc["foc"]["log_cv_slope"],
            "cv_used_pooled": fc["cv_used"],
            "snr_at_SNRstar": orc["snr_at_snrstar"],
            "D_at_foc": orc["D_at_foc"],
            "n_dev_pooled": fc["n_dev"],
        })
    order_df = pd.DataFrame(order_rows)

    # Δα = α_D_cv (cell) − α_SNR* (family), cell-level bootstrap CI
    delta_alpha = {}
    for kind in cfg["noises"]:
        orc = oracles[kind]
        sub = cv_rec[cv_rec["noise_kind"] == kind]
        d = (sub["alpha_D_cv"] - orc["alpha_snr"]).values
        delta_alpha[kind] = pooled_cell_bootstrap(d)
    d_all = np.concatenate([
        (cv_rec[cv_rec.noise_kind == k]["alpha_D_cv"].values
         - oracles[k]["alpha_snr"])
        for k in cfg["noises"]])
    d_ex = np.concatenate([
        (cv_rec[(cv_rec.noise_kind == k)]["alpha_D_cv"].values
         - oracles[k]["alpha_snr"])
        for k in cfg["noises"] if k != "two_band"])
    delta_alpha["all_cells"] = pooled_cell_bootstrap(d_all)
    delta_alpha["excl_two_band"] = pooled_cell_bootstrap(d_ex)

    # ---- independent hand AUC audit: 1 seed x 1 cell, white, lowest SNR -----
    audit_cell = evaluate_cell("white", NOISE_PARAMS["white"], 0, ref_snr,
                               oracles["white"], cfg["r_per_class"], cfg["r_dev"])
    maxdiff = 0.0
    maxdiff_fast = 0.0
    audit_rows = []
    for lab in METHODS:
        pd_ = audit_cell["per_det"][lab]
        s, y = pd_["scores"], pd_["labels"]
        a_rank = metrics.auc_rank(s, y)
        a_hand = e1.auc_pairwise(s, y)
        a_fast = _auc_fast(s, y)
        maxdiff = max(maxdiff, abs(a_rank - a_hand))
        maxdiff_fast = max(maxdiff_fast, abs(a_rank - a_fast))
        audit_rows.append({"method": lab, "alpha": pd_["alpha"],
                           "auc_rank": a_rank, "auc_hand": a_hand,
                           "auc_fast_rankdata": a_fast,
                           "abs_diff_hand": abs(a_rank - a_hand),
                           "abs_diff_fast": abs(a_rank - a_fast)})
    audit = {"checked": True, "max_abs_diff": float(maxdiff),
             "max_abs_diff_fast_vs_rank": float(maxdiff_fast),
             "rows": audit_rows, "cell": f"white seed0 snr={ref_snr}"}

    # ---- regression: in-process old-path vs v2-path equivalence -------------
    # The old harness derives realization seeds via Python hash(), which is
    # randomized per process (PYTHONHASHSEED); cross-process replay against the
    # archived old run therefore cannot match realization-by-realization. The
    # valid equivalence check runs the old code path (e1.evaluate_cell) and the
    # v2 path in THIS process on the same seed, and compares scores / AUC.
    old_orders = e1.select_orders("white", NOISE_PARAMS["white"])
    old_cell = e1.evaluate_cell("white", NOISE_PARAMS["white"], 0, ref_snr,
                                old_orders, cfg["r_per_class"], cfg["r_dev"])
    reg_map = [("alpha_D*", "alpha_D_foc"), ("alpha_SNR*", "alpha_SNR*"),
               ("TEO_a1", "TEO_a1")]
    reg_rows = []
    reg_max_score = 0.0
    reg_max_auc = 0.0
    for old_lab, v2_lab in reg_map:
        so = old_cell["per_det"][old_lab]["scores"]
        sn = audit_cell["per_det"][v2_lab]["scores"]
        yo = old_cell["per_det"][old_lab]["labels"]
        ao = metrics.auc_rank(so, yo)
        an = metrics.auc_rank(sn, audit_cell["per_det"][v2_lab]["labels"])
        reg_max_score = max(reg_max_score, float(np.max(np.abs(so - sn))))
        reg_max_auc = max(reg_max_auc, abs(ao - an))
        reg_rows.append({"old_method": old_lab, "v2_method": v2_lab,
                         "auc_old_path": ao, "auc_v2_path": an,
                         "max_score_abs_diff": float(np.max(np.abs(so - sn)))})
    regression = {
        "old_run": OLD_RUN, "checked": True,
        "in_process_max_score_abs_diff": reg_max_score,
        "in_process_max_auc_abs_diff": reg_max_auc,
        "rows": reg_rows,
        "note": ("In-process old-path vs v2-path equivalence on white seed0 "
                 f"snr={ref_snr}. Cross-process archived old AUCs are not "
                 "replayable because the old seed derivation uses hash(), "
                 "randomized per process; archived v1 numbers are kept "
                 "unchanged for side-by-side reporting only."),
    }
    old_per_seed = HERE / OLD_RUN / "per_seed.csv"
    if old_per_seed.exists():
        old = pd.read_csv(old_per_seed)
        method_map = {"alpha_SNR*": "alpha_SNR*", "alpha_D_foc": "alpha_D*"}
        diffs = []
        for v2_m, old_m in method_map.items():
            a = per_seed_df[per_seed_df.method == v2_m].merge(
                old[old.method == old_m],
                on=["seed", "noise_type", "snr_db"], suffixes=("_v2", "_old"))
            if len(a):
                diffs.append(float(np.abs(a["auc_v2"] - a["auc_old"]).max()))
        regression["cross_process_max_abs_diff_informational"] = (
            float(np.nanmax(diffs)) if diffs else None)

    elapsed = time.perf_counter() - t_start

    # ---- write artifacts ----------------------------------------------------
    per_seed_df.to_csv(out_dir / "per_seed.csv", index=False, encoding="utf-8")
    paired_df.to_csv(out_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    order_df.to_csv(out_dir / "orders.csv", index=False, encoding="utf-8")
    cv_rec.to_csv(out_dir / "cv_cell_selection.csv", index=False, encoding="utf-8")

    cv_rows = []
    for kind, fc in family_cv.items():
        for j, a in enumerate(GRID):
            cv_rows.append({
                "noise_kind": kind, "alpha": float(a),
                "snr": float(oracles[kind]["snr_curve"][j]),
                "B_pooled": float(fc["B"][j]),
                "sigma0_pooled": float(fc["sigma0"][j]),
                "cv_pooled": float(fc["cv"][j]) if np.isfinite(fc["cv"][j]) else None,
            })
    pd.DataFrame(cv_rows).to_csv(out_dir / "cv_curves.csv", index=False,
                                 encoding="utf-8")

    summary = {
        "run_id": run_id, "supersedes": OLD_RUN, "mode": f"full-v2-{mode}",
        "elapsed_s": elapsed,
        "pooled_auc": pooled_auc,
        "per_noise_auc": per_noise_auc,
        "contrast_summary": contrast_summary,
        "alpha_orders": order_rows,
        "delta_alpha": delta_alpha,
        "regression_check": regression,
        "independent_audit": audit,
        "n_seeds": len(cfg["seeds"]),
        "n_cells": int(len(main) // len(METHODS)),
        "controls_note": ("Shuffle-label and random-alpha controls not rerun in "
                          "this selection-focused v2; old run shuffle AUC=0.526 "
                          "retained (see old REPORT §6)."),
    }

    params = {
        "mode": f"full-v2-{mode}", "fs": e1.FS, "f_s_hz": e1.F_S_HZ,
        "a_s": A_S, "n_win_samples": N_WIN,
        "window_ms": round(N_WIN / e1.FS * 1000, 3),
        "edge_frac": EDGE, "n_periods": e1.N_PERIODS,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "seed_expansion": e1.SEED_EXPANSION,
        "noises": cfg["noises"], "snr_db": cfg["snrs"],
        "r_per_class": cfg["r_per_class"], "r_dev": cfg["r_dev"],
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance/realization cluster",
        "betas": list(BETAS),
        "protocol_version": "v2",
        "theory_v2_commit": ("alpha_d_cv_corrected(cov_by_alpha="
                             "dev_noise_only)"),
        "theory_v2_functions": [
            "alpha_d_cv_corrected({alpha, snr}, cov_by_alpha=CV_dev)"],
        "supersedes": OLD_RUN,
        "selection_schemes": {
            "alpha_SNR*": "old SNR proxy: oracle moment_fn argmax SNR_α",
            "alpha_D_foc": "old FOC/deflection: baselines.alpha_d_star "
                           "(Isserlis working null variance)",
            "alpha_D_cv": "v2: argmax SNR_α/CV(α), CV=σ̂₀/B̂ from dev "
                          "noise-only (theory_v2 P2)",
            "TEO_a1": "classical TEO α=1, frozen baseline",
        },
    }

    contract = {
        "shared_core": True, "same_split": True,
        "same_threshold_rule": True, "same_alpha_grid": True,
        "same_metric_implementation": True,
        "thresholds_relaxed": False,
        "per_cell_bootstrap": ("omitted in this time-boxed v2 run; per-cell "
                               "bootstrap CI columns are null. All reported "
                               "CIs are pooled cell-level cluster bootstrap "
                               "over per-cell point estimates (realization "
                               "cluster unit, 1000 resamples), matching the "
                               "old REPORT §4 headline aggregation."),
        "note": ("Theory-upgrade-only change (protocol §2.3): order-selection "
                 "definition for α_D*. Seeds, counts, grid, frames, FFT, "
                 "metrics, TEO baseline and dev-only threshold calibration "
                 "frozen from old run; test never selects α or threshold."),
    }

    df.to_csv(out_dir / "results.csv", index=False, encoding="utf-8")
    results_payload = {"experiment": "E1", "protocol_version": "v2",
                       "params": params, "contract_compliance": contract,
                       "rows": all_rows, "extra": {"paired": all_paired,
                                                   "summary": summary}}
    with open(out_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump(_sanitize(results_payload), f, indent=2, ensure_ascii=False,
                  default=str)

    manifest = {
        "schema_version": "1.0", "experiment": "E1",
        "created_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "command": f"run_e1_v2.py {mode}", "python": sys.version.split()[0],
        "platform": sys.platform,
        "protocol_version": "v2",
        "theory_v2_commit": params["theory_v2_commit"],
        "theory_v2_functions": params["theory_v2_functions"],
        "supersedes": OLD_RUN,
        "n_seeds": len(cfg["seeds"]),
        "seed_expansion": params["seed_expansion"],
        "params": params, "data_version": (
            "synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families; "
            "v2 variable-CV order selection"),
        "contract_compliance": contract,
        "n_rows": int(len(df)),
        "results_files": ["results.csv", "results.json", "per_seed.csv",
                          "paired_diffs.csv", "orders.csv", "cv_curves.csv",
                          "cv_cell_selection.csv", "summary.json"],
        "elapsed_s": elapsed,
    }
    with open(out_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(_sanitize(manifest), f, indent=2, ensure_ascii=False,
                  default=str)
    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(_sanitize(summary), f, indent=2, ensure_ascii=False,
                  default=str)

    print(f"\n[{run_id}] elapsed={elapsed:.1f}s")
    print(order_df.to_string(index=False))
    print("\nPooled AUC (excl two_band):")
    for m, v in pooled_auc["excl_two_band"].items():
        print(f"  {m:14s} {v:.4f}")
    print("\nContrasts (excl two_band):")
    for c, d in contrast_summary.items():
        e = d["excl_two_band"]
        print(f"  {c:18s} {e['mean_diff']:+.4f} "
              f"[{e['ci_low']:+.4f},{e['ci_high']:+.4f}] "
              f"p={e['p_bootstrap']:.4f} holm={e.get('p_holm'):.4f}")
    da = delta_alpha["excl_two_band"]
    print(f"\nΔα (D_cv − SNR*, excl tb): {da['mean_diff']:+.4f} "
          f"[{da['ci_low']:+.4f},{da['ci_high']:+.4f}]")
    print(f"regression in-process max|auc diff|="
          f"{regression['in_process_max_auc_abs_diff']}; "
          f"audit hand max|diff|={audit['max_abs_diff']}; "
          f"fast-vs-rank max|diff|={audit['max_abs_diff_fast_vs_rank']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["smoke", "full"], default="full")
    args = ap.parse_args()
    main(args.mode)
