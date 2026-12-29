# -*- coding: utf-8 -*-
"""W2 B(alpha) normalization diagnostic ablation (G1 / R1.7).

Locates what the division by B(alpha) does to the relative diagnostic
R_alpha = Z_alpha / B(alpha), compared with the primary corrected statistic
Z_alpha = psi_alpha - Bhat.

Checks on the real test frame pool (pool_scores.npz):
  * in-cell frame-order change fraction, per cell (H1 vs H0 pairwise);
  * cross-cell pooled rank agreement (Spearman/Kendall);
  * AUC / FAR@1% / Pd@1% / Pd@5% with paired speaker-cluster bootstrap CI
    for the differences.

Mathematical identity checked numerically: Bhat > 0, so R = Z / Bhat is a
positive constant scale; it preserves every within-cell and cross-cell order,
and the decision R > tau/Bhat is identical to Z > tau.

Re-run: python analyze_bias_norm.py
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
from scipy import stats as scipy_stats

HERE = pathlib.Path(__file__).resolve().parent
SHARED = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
sys.path.insert(0, str(SHARED))
sys.path.insert(0, str(pathlib.Path(
    r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments")))

import smfteo_shared as S  # noqa: E402
from common import metrics  # noqa: E402

SNR_GRID = [-5.0, 0.0, 5.0, 10.0, 15.0]
BETA = 0.01
BOOT_N = 1000
SEED = 20261121
K_PER_CLUSTER = 10
BOOT_TOTAL_CAP = 800


def _cap_idx(clusters):
    rng = np.random.default_rng(SEED)
    keep = []
    for cl in np.unique(clusters):
        idx = np.where(clusters == cl)[0]
        if len(idx) > K_PER_CLUSTER:
            idx = rng.choice(idx, K_PER_CLUSTER, replace=False)
        keep.append(idx)
    keep = np.concatenate(keep)
    if keep.size > BOOT_TOTAL_CAP:
        keep = rng.choice(keep, BOOT_TOTAL_CAP, replace=False)
    return keep


def _paired_delta(a, b, labels, clusters, stat_fn):
    keep = _cap_idx(clusters)
    a, b, y, c = a[keep], b[keep], labels[keep], clusters[keep]
    rng = np.random.default_rng(SEED)
    unique = np.unique(c)
    index_of = {cl: np.where(c == cl)[0] for cl in unique}
    point = stat_fn(a, y) - stat_fn(b, y)
    boots = []
    for _ in range(BOOT_N):
        drawn = rng.choice(unique, size=unique.size, replace=True)
        members = np.concatenate([index_of[cl] for cl in drawn])
        if len(np.unique(y[members])) < 2:
            continue
        boots.append(stat_fn(a[members], y[members])
                     - stat_fn(b[members], y[members]))
    boots = np.asarray(boots, dtype=float)
    return {"point": float(point),
            "ci95": [float(np.nanpercentile(boots, 2.5)),
                     float(np.nanpercentile(boots, 97.5))],
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


def main() -> None:
    t0 = time.perf_counter()
    pool = np.load(HERE / "pool_scores.npz")
    psia = pool["psia"]
    labels = pool["label"].astype(int)
    clusters = pool["speaker"]
    utt = pool["utt_id"]
    snr = pool["snr_db"]

    op = S.op_point()
    Bhat, s0, tau = op["B_hat"], op["sigma0"], op["tau"]

    Z = psia - Bhat
    R = Z / Bhat  # relative diagnostic, division by B(alpha)

    # ---- per-cell in-frame order check (H1 vs H0 pairwise) ----------------
    cell_keys = np.char.add(np.char.add(utt.astype(str), "|"), snr.astype(str))
    cells = np.unique(cell_keys)
    total_pairs = 0
    flipped_pairs = 0
    cells_with_flip = 0
    cell_auc_diff = []
    for ck in cells:
        m = cell_keys == ck
        zc, rc, yc = Z[m], R[m], labels[m]
        if len(np.unique(yc)) < 2:
            continue
        h1 = yc == 1
        h0 = yc == 0
        z1, z0, r1, r0 = zc[h1], zc[h0], rc[h1], rc[h0]
        # pairwise sign comparison
        dz = z1[:, None] - z0[None, :]
        dr = r1[:, None] - r0[None, :]
        total_pairs += dz.size
        flip = int(np.sum(np.sign(dz) != np.sign(dr)))
        flipped_pairs += flip
        if flip > 0:
            cells_with_flip += 1
        cell_auc_diff.append(metrics.auc_rank(zc, yc) - metrics.auc_rank(rc, yc))

    cell_auc_diff = np.asarray(cell_auc_diff)
    rank_check = {
        "n_cells": int(cells.size),
        "n_pairwise_pairs": int(total_pairs),
        "flipped_pairs": int(flipped_pairs),
        "flipped_pair_fraction": float(flipped_pairs / total_pairs),
        "cells_with_flip": int(cells_with_flip),
        "cells_with_flip_fraction": float(cells_with_flip / len(cell_auc_diff)),
        "per_cell_auc_diff_mean": float(np.mean(cell_auc_diff)),
        "per_cell_auc_diff_max_abs": float(np.max(np.abs(cell_auc_diff))),
    }

    # ---- pooled rank agreement --------------------------------------------
    rho, _ = scipy_stats.spearmanr(Z, R)
    tau_k, _ = scipy_stats.kendalltau(Z, R)

    # ---- pooled metrics: Z vs R -------------------------------------------
    def far_pd_at(scores, labels, t):
        fp = S.far_pd(scores[labels == 0], scores[labels == 1], t)
        return fp

    z_fp = far_pd_at(Z, labels, tau)
    r_fp = far_pd_at(R, labels, tau / Bhat)  # decision-equivalent threshold

    pooled = {
        "Z": {"auc": float(metrics.auc_rank(Z, labels)),
              "eer": float(metrics.eer(Z, labels)),
              "pd_far01": float(metrics.pd_at_far(Z, labels, 0.01)),
              "pd_far05": float(metrics.pd_at_far(Z, labels, 0.05)),
              "far_dev": float(z_fp["far"]), "far_dev_ci95": list(z_fp["far_ci95"]),
              "pd_dev": float(z_fp["pd"])},
        "R": {"auc": float(metrics.auc_rank(R, labels)),
              "eer": float(metrics.eer(R, labels)),
              "pd_far01": float(metrics.pd_at_far(R, labels, 0.01)),
              "pd_far05": float(metrics.pd_at_far(R, labels, 0.05)),
              "far_dev": float(r_fp["far"]), "far_dev_ci95": list(r_fp["far_ci95"]),
              "pd_dev": float(r_fp["pd"])},
    }
    delta_auc = _paired_delta(R, Z, labels, clusters, metrics.auc_rank)
    delta_pd01 = _paired_delta(R, Z, labels, clusters,
                                lambda s, y: metrics.pd_at_far(s, y, 0.01))

    # supplementary: raw psi vs Z (bias subtraction) rank check
    rho_raw, _ = scipy_stats.spearmanr(psia, Z)

    out = {
        "work_package": "W2",
        "review_id": "R1.7",
        "protocol": {"B_hat": Bhat, "sigma0": s0, "tau": tau,
                     "beta": BETA, "bootstrap_n": BOOT_N,
                     "bootstrap_unit": "speaker", "seed": SEED},
        "n_frames": int(labels.size),
        "n_utterances": int(np.unique(utt).size),
        "n_speakers": int(np.unique(clusters).size),
        "rank_check": rank_check,
        "pooled_rank": {"spearman_Z_R": float(rho), "kendall_Z_R": float(tau_k),
                        "spearman_psi_Z": float(rho_raw)},
        "pooled_metrics": pooled,
        "paired_delta": {"auc_R_minus_Z": delta_auc,
                         "pd01_R_minus_Z": delta_pd01},
    }
    (HERE / "bias_norm_metrics.json").write_text(
        json.dumps(out, indent=1, default=float), encoding="utf-8")

    # small CSV table: metric | without B(alpha) division (Z) | with (R) | delta
    rows = []
    for m, key in [("AUC", "auc"), ("EER", "eer"), ("Pd@1%", "pd_far01"),
                    ("Pd@5%", "pd_far05"), ("dev FAR", "far_dev"),
                    ("Pd@dev tau", "pd_dev")]:
        rows.append({"metric": m, "Z_without_division": pooled["Z"][key],
                     "R_with_division": pooled["R"][key],
                     "delta_R_minus_Z": pooled["R"][key] - pooled["Z"][key]})
    import pandas as pd
    pd.DataFrame(rows).to_csv(HERE / "bias_norm_metrics.csv", index=False,
                              encoding="utf-8")

    print(f"[analyze_bias_norm] {time.perf_counter()-t0:.1f}s")
    print(json.dumps(rank_check, indent=1))
    print("pooled:", json.dumps(pooled, indent=1))
    print("delta AUC:", delta_auc)


if __name__ == "__main__":
    main()
