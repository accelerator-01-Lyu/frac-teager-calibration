# -*- coding: utf-8 -*-
"""W2 five-config ablation analysis (G1 / R4.18).

Reads pool_scores.npz (built by build_pool.py) and the dev-null pool
(shared/dev_pool.npz), scores the five locked configurations on the SAME test
frame pool, and reports pooled + per-SNR AUC / EER / Pd@1% / Pd@5% / d' plus
the dev-frozen Gaussian FAR (tau calibrated on the 510 dev-null frames only).

Configurations (each row states exactly which step is present/removed):
  C1  classical fixed TEO: alpha=1.0, no bias correction, offline fixed point
  C2  adaptive order alpha=0.45, raw psi (no bias subtraction)
  C3  adaptive order, bias-subtracted Z=psi-Bhat (no sigma0 scaling)
  C4  adaptive order, z-score Z/sigma0 (standardized; no dev-frozen Gaussian
      threshold rule attached in this arm; native decision at zero)
  C5  full deployment: order + bias + dev-null Gaussian threshold tau=z_{1-beta} sigma0

Gate G1: every row carries AUC / EER / Pd@1% / Pd@5% / d' / dev-frozen FAR /
n_frames; n_frames identical across configs; pairwise resolvability
(|dAUC|>=0.002 or |dFAR|>=0.2 pp) is checked and non-resolvable pairs are
flagged rank-equivalent with the analytic proof recorded in results.json.

Re-run: python analyze_ablation.py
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
K_PER_CLUSTER = 10          # E4 rule: frames kept per cluster in bootstrap
BOOT_TOTAL_CAP = 800
AUC_TOL = 0.002
FAR_TOL_PP = 0.2  # percentage points

CONFIG_LABELS = {
    "C1": "Classical fixed TEO (alpha=1, no bias correction, offline fixed threshold)",
    "C2": "Adaptive order, raw psi (no bias subtraction)",
    "C3": "Adaptive order, bias-subtracted Z=psi-Bhat (no sigma0 scaling)",
    "C4": "Adaptive order, z-score Z/sigma0 (no dev-frozen threshold rule)",
    "C5": "Full deployment: order + bias + dev-null Gaussian threshold",
}
CONFIG_STEPS = {
    "C1": {"order": "fixed alpha=1.0", "bias": "none", "scale": "none",
           "threshold": "offline fixed (dev-null Gaussian)"},
    "C2": {"order": "adaptive alpha=0.45", "bias": "none", "scale": "none",
           "threshold": "fixed zero (no calibration)"},
    "C3": {"order": "adaptive alpha=0.45", "bias": "subtract Bhat",
           "scale": "none", "threshold": "fixed zero (no calibration)"},
    "C4": {"order": "adaptive alpha=0.45", "bias": "subtract Bhat",
           "scale": "divide sigma0", "threshold": "fixed zero (no dev-frozen rule)"},
    "C5": {"order": "adaptive alpha=0.45", "bias": "subtract Bhat",
           "scale": "divide sigma0", "threshold": "dev-null Gaussian tau=z_{1-beta} sigma0"},
}


def _score(cfg: str, psi1: np.ndarray, psia: np.ndarray,
           Bhat: float, s0: float) -> np.ndarray:
    if cfg == "C1":
        return psi1
    if cfg == "C2":
        return psia
    if cfg == "C3":
        return psia - Bhat
    return (psia - Bhat) / s0  # C4, C5


def _cap_idx(clusters):
    """E4 bootstrap frame cap: <=K_PER_CLUSTER frames per cluster, total cap."""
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


def _group_metrics(scores: np.ndarray, labels: np.ndarray,
                   clusters: np.ndarray, tau: float) -> dict:
    n1 = int((labels == 1).sum())
    n0 = int((labels == 0).sum())
    keep = _cap_idx(clusters)
    cs, cl, cc = scores[keep], labels[keep], clusters[keep]
    boot = metrics.cluster_bootstrap(cl, cs, cc, n_boot=BOOT_N,
                                      seed=SEED, stat_fn=metrics.auc_rank)
    fp = S.far_pd(scores[labels == 0], scores[labels == 1], tau)
    return {
        "n_frames": int(labels.size), "n_h1": n1, "n_h0": n0,
        "auc": float(metrics.auc_rank(scores, labels)),
        "auc_ci95": [float(boot["ci_low"]), float(boot["ci_high"])],
        "eer": float(metrics.eer(scores, labels)),
        "pd_far01": float(metrics.pd_at_far(scores, labels, 0.01)),
        "pd_far05": float(metrics.pd_at_far(scores, labels, 0.05)),
        "dprime": float(metrics.dprime(scores, labels)),
        "dev_far": float(fp["far"]), "dev_far_ci95": list(fp["far_ci95"]),
        "dev_far_k": int(fp["far_k"]), "dev_pd": float(fp["pd"]),
        "tau": float(tau),
    }


def _native_metrics(scores: np.ndarray, labels: np.ndarray, tau: float) -> dict:
    fp = S.far_pd(scores[labels == 0], scores[labels == 1], tau)
    return {"native_tau": float(tau), "native_far": float(fp["far"]),
            "native_far_ci95": list(fp["far_ci95"]),
            "native_pd": float(fp["pd"])}


def _paired_auc_delta(a: np.ndarray, b: np.ndarray, labels: np.ndarray,
                      clusters: np.ndarray, n_boot: int = BOOT_N) -> dict:
    keep = _cap_idx(clusters)
    a, b, yb, clb = a[keep], b[keep], labels[keep], clusters[keep]
    rng = np.random.default_rng(SEED)
    unique = np.unique(clb)
    index_of = {cl: np.where(clb == cl)[0] for cl in unique}
    point = metrics.auc_rank(a, yb) - metrics.auc_rank(b, yb)
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(unique, size=unique.size, replace=True)
        members = np.concatenate([index_of[cl] for cl in drawn])
        if len(np.unique(yb[members])) < 2:
            continue
        boots.append(metrics.auc_rank(a[members], yb[members])
                     - metrics.auc_rank(b[members], yb[members]))
    boots = np.asarray(boots, dtype=float)
    return {"point": float(point),
            "ci95": [float(np.nanpercentile(boots, 2.5)),
                     float(np.nanpercentile(boots, 97.5))],
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


def main() -> None:
    t0 = time.perf_counter()
    pool = np.load(HERE / "pool_scores.npz")
    psi1, psia = pool["psi1"], pool["psia"]
    labels = pool["label"].astype(int)
    clusters = pool["speaker"]          # gate G1: cluster = speaker
    utt = pool["utt_id"]
    snr = pool["snr_db"]
    speakers = pool["speaker"]

    op = S.op_point()
    Bhat, s0, tau_deploy = op["B_hat"], op["sigma0"], op["tau"]
    dev = np.load(SHARED / "dev_pool.npz")
    null = dev["null"].astype(np.float64)
    p1_null = S.psi_batch(null, 1.0)
    pa_null = S.psi_batch(null, 0.45)
    z99 = float(scipy_stats.norm.ppf(1.0 - BETA))

    # Dev-frozen Gaussian thresholds, one per arm's own score transform.
    taus = {
        "C1": float(p1_null.mean() + z99 * p1_null.std(ddof=1)),
        "C2": float(pa_null.mean() + z99 * pa_null.std(ddof=1)),
        "C3": float(z99 * s0),
        "C4": z99,
        "C5": z99,
    }
    # Native (arm own) operating thresholds: C1 offline dev-Gaussian;
    # C2/C3/C4 fixed zero (no calibration); C5 dev-Gaussian.
    native_tau = {"C1": taus["C1"], "C2": 0.0, "C3": 0.0,
                   "C4": 0.0, "C5": taus["C5"]}

    scores = {c: _score(c, psi1, psia, Bhat, s0) for c in CONFIG_LABELS}

    rows = []

    def record(snr_label, mask):
        for cfg in CONFIG_LABELS:
            m = _group_metrics(scores[cfg][mask], labels[mask],
                                clusters[mask], taus[cfg])
            nat = _native_metrics(scores[cfg][mask], labels[mask],
                                  native_tau[cfg])
            rows.append({"snr_db": snr_label, "config": cfg,
                         "config_label": CONFIG_LABELS[cfg],
                         "steps": CONFIG_STEPS[cfg], **m, **nat})

    record("pooled", np.ones(labels.size, dtype=bool))
    for s in SNR_GRID:
        record(s, np.isclose(snr, s))

    # ---- rank invariance diagnostics among adaptive arms -------------------
    rank_diag = {}
    adap = ["C2", "C3", "C4", "C5"]
    for i, ca in enumerate(adap):
        for cb in adap[i + 1:]:
            rho, _ = scipy_stats.spearmanr(scores[ca], scores[cb])
            tau_k, _ = scipy_stats.kendalltau(scores[ca], scores[cb])
            rank_diag[f"{ca}_vs_{cb}"] = {
                "spearman_rho": float(rho), "kendall_tau": float(tau_k),
                "auc_delta": float(metrics.auc_rank(scores[ca], labels)
                                   - metrics.auc_rank(scores[cb], labels)),
            }

    # ---- pairwise discriminability (pooled) --------------------------------
    pooled = {r["config"]: r for r in rows if r["snr_db"] == "pooled"}
    pairs = []
    keys = list(CONFIG_LABELS)
    for i, ca in enumerate(keys):
        for cb in keys[i + 1:]:
            da = abs(pooled[ca]["auc"] - pooled[cb]["auc"])
            df = abs(pooled[ca]["dev_far"] - pooled[cb]["dev_far"]) * 100.0
            resolvable = (da >= AUC_TOL) or (df >= FAR_TOL_PP)
            dn = abs(pooled[ca]["native_far"] - pooled[cb]["native_far"]) * 100.0
            resolvable_native = dn >= FAR_TOL_PP
            pairs.append({
                "a": ca, "b": cb, "abs_auc_delta": float(da),
                "abs_far_delta_pp": float(df),
                "abs_native_far_delta_pp": float(dn),
                "resolvable": bool(resolvable or resolvable_native),
                "resolvable_by": "auc" if da >= AUC_TOL else
                                  ("dev_far" if df >= FAR_TOL_PP else
                                   ("native_far" if resolvable_native else "none")),
                "equivalence": ("rank-equivalent: constant shift/positive "
                                "scale of the same psi_alpha; AUC and ROC "
                                "operating points are invariant"
                                if not resolvable else "distinct"),
            })

    contrasts = {}
    for ca, cb in [("C5", "C1"), ("C5", "C2"), ("C3", "C2"),
                   ("C4", "C3"), ("C5", "C4")]:
        contrasts[f"{ca}_minus_{cb}"] = _paired_auc_delta(
            scores[ca], scores[cb], labels, clusters)

    out = {
        "work_package": "W2",
        "review_id": "R4.18",
        "protocol": {"fs": 16000, "win": 400, "hop": 160,
                     "alpha_deploy": 0.45, "alpha_ref": 1.0, "beta": BETA,
                     "B_hat": Bhat, "sigma0": s0, "tau_deploy": tau_deploy,
                     "n_dev_null": int(null.shape[0]), "seed": SEED,
                     "bootstrap_n": BOOT_N, "bootstrap_unit": "speaker",
                     "auc_tol": AUC_TOL, "far_tol_pp": FAR_TOL_PP},
        "n_frames": int(labels.size), "n_h1": int((labels == 1).sum()),
        "n_h0": int((labels == 0).sum()),
        "n_utterances": int(np.unique(utt).size),
        "n_speakers": int(np.unique(speakers).size),
        "n_noise_classes": int(np.unique(pool["noise_cat"]).size),
        "dev_taus": taus, "native_taus": native_tau,
        "rank_diagnostics": rank_diag, "pairwise_discriminability": pairs,
        "paired_auc_contrasts": contrasts, "rows": rows,
    }
    (HERE / "ablation_metrics.json").write_text(
        json.dumps(out, indent=1, default=float), encoding="utf-8")

    import pandas as pd
    df = pd.DataFrame(rows)
    cols = ["snr_db", "config", "n_frames", "n_h1", "n_h0", "auc",
            "auc_ci95", "eer", "pd_far01", "pd_far05", "dprime",
            "dev_far", "dev_far_ci95", "dev_far_k", "dev_pd", "tau",
            "native_tau", "native_far", "native_pd"]
    df[cols].to_csv(HERE / "ablation_metrics.csv", index=False, encoding="utf-8")

    print(f"[analyze_ablation] {len(rows)} rows, {time.perf_counter()-t0:.1f}s")
    for r in rows:
        if r["snr_db"] == "pooled":
            print(r["config"], f"AUC={r['auc']:.4f}",
                  f"devFAR={r['dev_far']*100:.2f}%",
                  f"nativeFAR={r['native_far']*100:.2f}%",
                  f"Pd@1%={r['pd_far01']:.4f}")
    for p in pairs:
        print(p["a"], p["b"], f"dAUC={p['abs_auc_delta']:.4f}",
              f"dFAR={p['abs_far_delta_pp']:.2f}pp",
              "resolvable" if p["resolvable"] else "equivalent")


if __name__ == "__main__":
    main()
