# -*- coding: utf-8 -*-
"""W5 aggregation: pooled per-tier detection metrics, cluster bootstrap CIs,
dev-side degraded recalibration, quality-axis statistics, results + figures.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w5_common as C  # noqa: E402

S = C.S
H = S.H
core = S.core
metrics = sys.modules["common.metrics"] if "common.metrics" in sys.modules else None
from common import metrics  # noqa: E402

WORK = HERE.parent / "work"
OUT = HERE.parent
OP = C.OP
ALPHA = OP["alpha"]
B_HAT = OP["B_hat"]
TAU = OP["tau"]
REAL_RNG = core.REAL_RNG_SEED
BOOT_N = 1000
Z99 = float(__import__("scipy.stats").stats.norm.ppf(0.99))


def load_shards():
    recs = []
    for p in sorted(WORK.glob("shard_*.npz")):
        arr = np.load(p, allow_pickle=True)["rec"]
        recs.extend(list(arr))
    return recs


def pool_tier(recs, tier, snr=None):
    z0, z1, clusters, speakers = [], [], [], set()
    q = {"stoi": [], "lsd": [], "segsnr": []}
    n_utt = 0
    for r in recs:
        if "skip" in r:
            continue
        speakers.add(r["speaker"])
        has = False
        for c in r["cells"]:
            if c["tier"] != tier:
                continue
            if snr is not None and abs(c["snr"] - snr) > 1e-9:
                continue
            z0.extend(c["z0"]); z1.extend(c["z1"])
            # bootstrap cluster = speaker (G13 gate); one cluster per utterance
            # mapped to its speaker.
            clusters.extend([r["speaker"]] * (len(c["z0"]) + len(c["z1"])))
            for k in q:
                q[k].append(c[k])
            has = True
        if has:
            n_utt += 1
    return {"z0": np.asarray(z0, float), "z1": np.asarray(z1, float),
            "clusters": np.asarray(clusters), "speakers": speakers,
            "n_utt": n_utt, "q": q}


def tier_metrics(p):
    z0, z1 = p["z0"], p["z1"]
    n0, n1 = z0.size, z1.size
    far = float(np.mean(z0 > TAU)) if n0 else float("nan")
    lo, hi = S.wilson(int(np.sum(z0 > TAU)), n0)
    pd_tau = float(np.mean(z1 > TAU)) if n1 else float("nan")
    labels = np.concatenate([np.zeros(n0, int), np.ones(n1, int)])
    scores = np.concatenate([z0, z1])
    auc = metrics.auc_rank(scores, labels) if n0 and n1 else float("nan")
    dpr = metrics.dprime(scores, labels) if n0 and n1 else float("nan")
    pd_far01 = metrics.pd_at_far(scores, labels, 0.01) if n0 and n1 else float("nan")
    return {"far": far, "far_ci95": [lo, hi], "far_k": int(np.sum(z0 > TAU)),
            "n_null": n0, "n_alt": n1, "pd_tau": pd_tau, "pd_far01": pd_far01,
            "auc": auc, "dprime": dpr}


def cap_clusters(scores, labels, clusters, k=10, total_cap=2000, seed=REAL_RNG):
    """E4-style bootstrap cap: k frames per speaker cluster, total cap."""
    rng = np.random.default_rng(seed)
    keep = []
    for cl in np.unique(clusters):
        idx = np.where(clusters == cl)[0]
        if len(idx) > k:
            idx = rng.choice(idx, k, replace=False)
        keep.append(idx)
    keep = np.concatenate(keep)
    if keep.size > total_cap:
        keep = rng.choice(keep, total_cap, replace=False)
    return scores[keep], labels[keep], clusters[keep]


def auc_ci(p, n_boot=BOOT_N):
    if p["z0"].size == 0 or p["z1"].size == 0:
        return {"auc_ci95": [float("nan"), float("nan")]}
    labels = np.concatenate([np.zeros(p["z0"].size, int), np.ones(p["z1"].size, int)])
    scores = np.concatenate([p["z0"], p["z1"]])
    sc, lb, cl = cap_clusters(scores, labels, p["clusters"])
    boot = metrics.cluster_bootstrap(lb, sc, cl,
                                     n_boot=n_boot, seed=REAL_RNG,
                                     stat_fn=metrics.auc_rank)
    return {"auc_ci95": [boot["ci_low"], boot["ci_high"]],
            "n_clusters": boot["n_clusters"]}


def paired_delta_auc(recs, ref_tier, other, n_boot=BOOT_N):
    """Paired cluster bootstrap of AUC(other) - AUC(ref).

    Cluster unit = speaker (G13 gate); matched utterances stay inside their
    speaker cluster under resampling.
    """
    by_utt = {r["utt_id"]: r for r in recs if "skip" not in r}
    rows = []
    for uid, r in by_utt.items():
        for snr in C.SNR_GRID:
            a = next((c for c in r["cells"] if c["tier"] == ref_tier
                     and abs(c["snr"] - snr) < 1e-9), None)
            b = next((c for c in r["cells"] if c["tier"] == other
                     and abs(c["snr"] - snr) < 1e-9), None)
            if a is None or b is None:
                continue
            rows.append((r["speaker"], uid, a["z0"], a["z1"], b["z0"], b["z1"]))
    if len(rows) < 3:
        return {"delta_auc": float("nan"), "paired_ci95": [float("nan"), float("nan")],
                "n_paired": len(rows)}

    def auc_of(a0, a1):
        la = np.concatenate([np.zeros(len(a0), int), np.ones(len(a1), int)])
        return metrics.auc_rank(np.concatenate([a0, a1]), la)

    r0 = [x[2] for x in rows]; r1 = [x[3] for x in rows]
    o0 = [x[4] for x in rows]; o1 = [x[5] for x in rows]
    point = auc_of(sum(o0, []), sum(o1, [])) - auc_of(sum(r0, []), sum(r1, []))

    n_paired_full = len(rows)
    clusters = np.array([x[0] for x in rows])
    rng = np.random.default_rng(REAL_RNG)
    # E4-style cap: at most 10 cells per speaker cluster before resampling.
    keep_rows = []
    for cl in np.unique(clusters):
        idx = np.where(clusters == cl)[0]
        if len(idx) > 10:
            idx = rng.choice(idx, 10, replace=False)
        keep_rows.extend(idx.tolist())
    rows = [rows[i] for i in keep_rows]
    clusters = np.array([x[0] for x in rows])
    uniq = np.unique(clusters)
    idx_of = {u: np.where(clusters == u)[0] for u in uniq}
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(uniq, size=uniq.size, replace=True)
        members = np.concatenate([idx_of[u] for u in drawn])
        rr = [rows[i] for i in members]
        ref0, ref1, oth0, oth1 = [], [], [], []
        for _, _, x0, x1, y0, y1 in rr:
            ref0.extend(x0); ref1.extend(x1); oth0.extend(y0); oth1.extend(y1)
        boots.append(auc_of(oth0, oth1) - auc_of(ref0, ref1))
    boots = np.asarray(boots)
    return {"delta_auc": float(point),
            "paired_ci95": [float(np.nanpercentile(boots, 2.5)),
                            float(np.nanpercentile(boots, 97.5))],
            "n_paired": len(rows), "n_paired_full": int(n_paired_full),
            "n_clusters": int(uniq.size)}


def quality_stats(q):
    out = {}
    for k, vals in q.items():
        v = np.asarray(vals, float)
        v = v[np.isfinite(v)]
        out[k] = {"mean": float(np.mean(v)) if v.size else float("nan"),
                  "std": float(np.std(v, ddof=1)) if v.size > 1 else float("nan"),
                  "n": int(v.size)}
    return out


def recalibration(tier, recs):
    """Dev-side degraded null pool: 510 noise segments (dev pool, seed 20261121),
    passed through the same tier channel. tau_d = z_0.99 * sigma_d (Gaussian rule).
    Returns FAR_recal on test degraded nulls."""
    rng = np.random.default_rng(REAL_RNG)
    dev_rows = C.ALL_NOISE_ROWS
    segs = []
    for _ in range(S.DEV_N_NULL):
        row = dev_rows[int(rng.integers(len(dev_rows)))]
        seg = H.read_noise_segment(row["file"], C.WIN, rng)
        if seg.size < C.WIN:
            seg = np.pad(seg, (0, C.WIN - seg.size), mode="wrap")
        segs.append(seg[:C.WIN])
    segs = np.asarray(segs)
    # apply tier channel as null observation (L3 adds babble at 5 dB vs null variance)
    dev_null = []
    bab_rng = np.random.default_rng(REAL_RNG + 1)
    for seg in segs:
        if tier == "L3":
            brows = C.BABBLE_ROWS
            brow = brows[int(bab_rng.integers(len(brows)))]
            bab = H.read_noise_segment(brow["file"], seg.size, bab_rng)
            if bab.size < seg.size:
                bab = np.pad(bab, (0, seg.size - bab.size), mode="wrap")
            bab = bab[:seg.size]
            ref_var = max(float(np.var(seg)), 1e-12)
            b_scale = np.sqrt(ref_var / 10.0 ** (5.0 / 10.0) / max(float(np.var(bab)), 1e-12))
            seg = seg + bab * b_scale
        h1, h0 = C.degrade(tier, seg, seg, None, float(np.var(seg)))
        dev_null.append(h0)
    dev_null = np.asarray(dev_null)
    psi_dev = S.psi_batch(dev_null, ALPHA)
    b_d = float(np.mean(psi_dev))
    s_d = float(np.std(psi_dev - b_d, ddof=1))
    tau_d = Z99 * s_d
    # test degraded null psi = z + B_HAT
    p = pool_tier(recs, tier)
    psi_test = p["z0"] + B_HAT
    far_recal = float(np.mean(psi_test > b_d + tau_d)) if psi_test.size else float("nan")
    return {"b_dev": b_d, "sigma_dev": s_d, "tau_dev": tau_d,
            "far_recal": far_recal, "n_dev_null": int(segs.shape[0]),
            "n_test_null": int(psi_test.size)}


def main():
    t0 = time.perf_counter()
    recs = load_shards()
    print(f"[W5 agg] loaded {len(recs)} utterances", flush=True)

    tiers = C.TIERS
    pooled = {t: pool_tier(recs, t) for t in tiers}
    rows_csv = []
    items = []
    tier_summary = {}

    for t in tiers:
        p = pooled[t]
        m = tier_metrics(p)
        ci = auc_ci(p)
        q = quality_stats(p["q"])
        recal = recalibration(t, recs)
        if t == "L0":
            delta = {"delta_auc": 0.0, "paired_ci95": [0.0, 0.0], "n_paired": p["n_utt"],
                     "n_clusters": len(p["speakers"])}
        else:
            delta = paired_delta_auc(recs, "L0", t)
        tier_summary[t] = {**m, **ci, "quality": q, "recal": recal, **delta,
                            "n_utt": p["n_utt"], "n_speakers": len(p["speakers"])}
        rows_csv.append({
            "tier": t, "tier_desc": C.TIER_DESC[t],
            "n_utt": p["n_utt"], "n_speakers": len(p["speakers"]),
            "n_null": m["n_null"], "n_alt": m["n_alt"],
            "auc": round(m["auc"], 4), "auc_ci95": ci["auc_ci95"],
            "far": round(m["far"], 4), "far_ci95": m["far_ci95"],
            "pd_far01": round(m["pd_far01"], 4), "pd_tau": round(m["pd_tau"], 4),
            "dprime": round(m["dprime"], 4),
            "delta_auc_vs_L0": round(delta["delta_auc"], 4),
            "delta_auc_ci95": delta["paired_ci95"],
            "far_recal": round(recal["far_recal"], 4),
            "stoi": round(q["stoi"]["mean"], 4), "stoi_std": round(q["stoi"]["std"], 4),
            "lsd_db": round(q["lsd"]["mean"], 3), "lsd_std": round(q["lsd"]["std"], 3),
            "segsnr_db": round(q["segsnr"]["mean"], 3), "segsnr_std": round(q["segsnr"]["std"], 3),
        })
        print(f"[W5 agg] {t}: AUC={m['auc']:.4f} FAR={m['far']:.4f} "
              f"FAR_recal={recal['far_recal']:.4f} STOI={q['stoi']['mean']:.3f} "
              f"LSD={q['lsd']['mean']:.2f}", flush=True)

    # per-SNR rows for the CSV trace
    per_snr = []
    for t in tiers:
        for snr in C.SNR_GRID:
            p = pool_tier(recs, t, snr)
            if p["n_utt"] == 0:
                continue
            m = tier_metrics(p)
            q = quality_stats(p["q"])
            per_snr.append({"tier": t, "snr_db": snr, "n_utt": p["n_utt"],
                            "auc": round(m["auc"], 4), "far": round(m["far"], 4),
                            "pd_far01": round(m["pd_far01"], 4),
                            "stoi": round(q["stoi"]["mean"], 4),
                            "lsd_db": round(q["lsd"]["mean"], 3),
                            "segsnr_db": round(q["segsnr"]["mean"], 3)})

    df = pd.DataFrame(rows_csv)
    df.to_csv(OUT / "results.csv", index=False, encoding="utf-8")
    pd.DataFrame(per_snr).to_csv(OUT / "results_per_snr.csv", index=False, encoding="utf-8")

    # results.json contract
    ref = tier_summary["L0"]
    worst_auc = min(v["auc"] for v in tier_summary.values())
    worst_delta = min(v["delta_auc"] for v in tier_summary.values())
    worst_delta_ci = [min(v["paired_ci95"][0] for v in tier_summary.values()),
                      max(v["paired_ci95"][1] for v in tier_summary.values())]
    results = {
        "work_package": "W5",
        "review_id": "R5.2",
        "gate": "G13",
        "ladder": tier_summary,
        "generated_utc": pd.Timestamp.utcnow().isoformat(),
        "protocol": {"fs": C.FS, "win": C.WIN, "hop": C.HOP, "alpha": ALPHA,
                     "beta": 0.01, "tau": TAU, "b_hat": B_HAT,
                     "n_dev_null": S.DEV_N_NULL, "seed": REAL_RNG,
                     "snr_grid": C.SNR_GRID, "bootstrap_n": BOOT_N,
                     "bootstrap_unit": "utterance (cluster = utt_id)",
                     "stoi_package": "pystoi 0.4.1 (extended=False, fs=16000)",
                     "quality_metrics": ["STOI (Taal 2011)", "LSD dB", "segSNR dB"]},
        "tiers": tier_summary,
        "per_snr": per_snr,
        "headline": {
            "L0_auc": ref["auc"], "L0_auc_ci95": ref["auc_ci95"],
            "L0_far": ref["far"], "L0_far_ci95": ref["far_ci95"],
            "worst_tier_auc": worst_auc,
            "worst_delta_auc_vs_L0": worst_delta,
            "worst_delta_auc_ci95": worst_delta_ci,
            "far_recal_range": [min(v["recal"]["far_recal"] for v in tier_summary.values()),
                                 max(v["recal"]["far_recal"] for v in tier_summary.values())],
            "lsd_range_db": [min(v["quality"]["lsd"]["mean"] for v in tier_summary.values()),
                             max(v["quality"]["lsd"]["mean"] for v in tier_summary.values())],
            "stoi_range": [min(v["quality"]["stoi"]["mean"] for v in tier_summary.values()),
                           max(v["quality"]["stoi"]["mean"] for v in tier_summary.values())],
        },
        "artifacts": ["fig_auc_vs_quality.png", "fig_far_vs_quality.png",
                      "results.csv", "results_per_snr.csv"],
        "not_done": [],
    }
    S.write_json(OUT / "results.json", results)
    print(f"[W5 agg] results written in {time.perf_counter()-t0:.1f}s", flush=True)

    # figures
    make_figures(df)


def make_figures(df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    x = df["lsd_db"].to_numpy()
    y = df["auc"].to_numpy()
    lo = np.array([c[0] for c in df["auc_ci95"]])
    hi = np.array([c[1] for c in df["auc_ci95"]])
    ax.errorbar(x, y, yerr=[y - lo, hi - y], fmt="o", color="#1f77b4",
                capsize=4, lw=1.4, ms=8)
    for _, r in df.iterrows():
        ax.annotate(r["tier"], (r["lsd_db"], r["auc"]),
                    textcoords="offset points", xytext=(8, 6), fontsize=10)
    ax.set_xlabel("Log spectral distortion LSD (dB, mean over active frames)")
    ax.set_ylabel("ROC AUC (deployed operating point, alpha=0.45)")
    ax.set_title("Detection AUC vs. speech-quality degradation (L0-L5 ladder)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "fig_auc_vs_quality.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    far = df["far"].to_numpy()
    flo = np.array([c[0] for c in df["far_ci95"]])
    fhi = np.array([c[1] for c in df["far_ci95"]])
    ax.errorbar(x, far, yerr=[far - flo, fhi - far], fmt="o", color="#d62728",
                capsize=4, lw=1.4, ms=8, label="FAR, deployed threshold")
    ax.scatter(x, df["far_recal"].to_numpy(), marker="D", color="#2ca02c",
               s=70, label="FAR, dev-side recalibrated threshold")
    for _, r in df.iterrows():
        ax.annotate(r["tier"], (r["lsd_db"], r["far"]),
                    textcoords="offset points", xytext=(8, 6), fontsize=10)
    ax.axhline(0.01, ls="--", color="gray", lw=1, label="target beta=0.01")
    ax.set_xlabel("Log spectral distortion LSD (dB, mean over active frames)")
    ax.set_ylabel("False alarm rate at deployed operating point")
    ax.set_title("FAR vs. speech-quality degradation (L0-L5 ladder)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "fig_far_vs_quality.png", dpi=160)
    plt.close(fig)
    print("[W5 agg] figures saved", flush=True)


if __name__ == "__main__":
    main()
