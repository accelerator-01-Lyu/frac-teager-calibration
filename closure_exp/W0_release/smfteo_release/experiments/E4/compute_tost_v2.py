# -*- coding: utf-8 -*-
"""
E4 full-scale TOST + utterance-cluster bootstrap (v2, vectorized).

Fixes over compute_tost.py:
  * The original `d.set_index('utt_id').loc[pick]` silently expands rows when
    the index has duplicates; here each contrast is aggregated to one scalar
    per utterance first (groupby mean, uniqueness asserted on the cell table),
    and the bootstrap resamples the utterance-level array directly.
  * Oracle baseline per bucket is selected from the full data by a fixed rule
    (best mean cell AUC among {fixed alpha=0.5, raw Psi, energy}), not hardcoded.
  * Point estimates come from all 13,100 cells; cluster unit = utterance.

Outputs:
  e4_cell_auc_full.csv   (13,100 rows: utt_id/speaker/snr_db + 5 cell AUCs)
  e4_tost_full.json      (per-bucket point / 95% CI / 90% CI / TOST decision)
"""
import os  # injected by release builder
import json
import time
import numpy as np
import pandas as pd
from scipy.stats import rankdata

CSV = (os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4\run_v2_20261121_123205\records_checkpoint.csv")
OUT_DIR = (os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4")
SEED = 20261122
N_BOOT = 2000
MARGIN = 0.01
CELL_KEYS = ["utt_id", "speaker", "snr_db"]

# output name -> raw score column
METHODS = {
    "d_star": "score_d_star",
    "teo_a1": "score_teo_a1",
    "raw_psi_d": "score_raw_psi_d",
    "fixed_05": "score_fixed_05",
    "energy": "score_energy",
}
ORACLE_CANDS = ["fixed_05", "raw_psi_d", "energy"]
SNR_ORDER = [-5.0, 0.0, 5.0, 10.0, 15.0]

t_start = time.perf_counter()

# ---------------------------------------------------------------- load
t0 = time.perf_counter()
usecols = ["utt_id", "speaker", "snr_db", "label"] + list(METHODS.values())
df = pd.read_csv(CSV, usecols=usecols)
t_load = time.perf_counter() - t0
print(f"[load] rows={len(df)} secs={t_load:.2f}", flush=True)

# ------------------------------------------------------- index assertions
n_rows = len(df)
n_utt = int(df["utt_id"].nunique())
n_speaker = int(df["speaker"].nunique())
spk_per_utt = df.groupby("utt_id")["speaker"].nunique()
utt_multi_spk = int((spk_per_utt > 1).sum())

# frame-level duplicate rows within a cell are expected (one cell = many frames);
# the uniqueness assertion applies to the aggregated cell table below.
frame_dup_cell = int(df.duplicated(subset=CELL_KEYS).sum())

# --------------------------------------------- vectorized cell-level AUC
t0 = time.perf_counter()
grp = df.groupby(CELL_KEYS, sort=False)
npos = grp["label"].sum()
nsize = grp["label"].size()

pos_rank_sum = {}
for name, col in METHODS.items():
    rk = grp[col].rank(method="average")
    prs = (rk * df["label"].to_numpy()).groupby(
        [df[k].to_numpy() for k in CELL_KEYS]).sum()
    pos_rank_sum[name] = prs.reindex(npos.index)

cells = pd.DataFrame(index=npos.index)
cells["n_frames"] = nsize.to_numpy()
cells["n_pos"] = npos.to_numpy()
for name in METHODS:
    pr = pos_rank_sum[name].to_numpy()
    p = cells["n_pos"].to_numpy()
    n = cells["n_frames"].to_numpy()
    cells[name] = (pr - p * (p + 1) / 2) / (p * (n - p))
cells = cells.reset_index()
t_auc = time.perf_counter() - t0
print(f"[auc] cells={len(cells)} secs={t_auc:.2f}", flush=True)

# ---- uniqueness assertions on the aggregated cell table (one row per cell)
per_snr = {}
for snr, g in cells.groupby("snr_db"):
    per_snr[str(snr)] = {
        "n_cells": int(len(g)),
        "n_utt": int(g["utt_id"].nunique()),
        "dup_utt_snr": int(g.duplicated(subset=["utt_id", "snr_db"]).sum()),
        "n_speaker": int(g["speaker"].nunique()),
    }
    assert int(g["utt_id"].nunique()) == int(len(g)), f"utt not unique within {snr}"
    assert int(g.duplicated(subset=["utt_id", "snr_db"]).sum()) == 0
assert utt_multi_spk == 0, "one utterance mapped to multiple speakers"
print("[assert] cell table: utt_id unique within every SNR bucket; "
      "one speaker per utt", flush=True)

# ----------------- brute-force cross-check on a random sample of cells
rng_check = np.random.default_rng(12345)
sample_cells = cells.sample(n=min(200, len(cells)), random_state=rng_check)
frame_idx = {k: np.asarray(v) for k, v in df.groupby(CELL_KEYS).indices.items()}
max_err = 0.0
for _, row in sample_cells.iterrows():
    key = (row["utt_id"], row["speaker"], row["snr_db"])
    g = df.iloc[frame_idx[key]]
    y = g["label"].values
    npos_b = int(y.sum())
    nneg_b = len(y) - npos_b
    for name, col in METHODS.items():
        r = rankdata(g[col].values)
        auc_bf = (r[y == 1].sum() - npos_b * (npos_b + 1) / 2) / (npos_b * nneg_b)
        max_err = max(max_err, abs(auc_bf - row[name]))
print(f"[check] brute-force AUC max abs err on sample = {max_err:.3e}", flush=True)
assert max_err < 1e-12

# ------------------------------------------------------------- bootstrap
t0 = time.perf_counter()
rng = np.random.default_rng(SEED)
results = {}

for snr in SNR_ORDER:
    sub = cells[cells["snr_db"] == snr].copy().reset_index(drop=True)
    means = {c: float(sub[c].mean()) for c in METHODS}
    # fixed oracle rule: highest mean cell AUC among the three fixed baselines
    baseline = max(ORACLE_CANDS, key=lambda k: means[k])

    contrasts = {"oracle": baseline, "fixed_05": "fixed_05", "teo_a1": "teo_a1"}
    per_utt = {}
    for cname, mcol in contrasts.items():
        d = (sub["d_star"] - sub[mcol]).groupby(sub["utt_id"], sort=False).mean()
        assert d.index.is_unique
        per_utt[cname] = d.to_numpy()

    n = len(per_utt["oracle"])
    idx = rng.integers(0, n, size=(N_BOOT, n))

    bucket = {
        "snr_db": snr,
        "n_utt": int(n),
        "n_cells": int(len(sub)),
        "oracle_rule": ("ex-post per-bucket argmax mean cell AUC among "
                        "{fixed alpha=0.5, raw Psi_d, energy}; oracle portfolio, "
                        "not a deployable method"),
        "oracle_baseline": baseline,
        "oracle_baseline_auc": means[baseline],
        "d_star_auc": means["d_star"],
        "method_mean_cell_auc": {k: means[k] for k in METHODS},
    }

    for cname, vals in per_utt.items():
        point = float(vals.mean())
        boot = vals[idx].mean(axis=1)
        lo95, hi95 = np.percentile(boot, [2.5, 97.5])
        lo90, hi90 = np.percentile(boot, [5, 95])
        bucket[cname] = {
            "point": point,
            "ci95": [float(lo95), float(hi95)],
            "ci90": [float(lo90), float(hi90)],
        }

    oracle = bucket["oracle"]
    oracle["tost_margin"] = MARGIN
    oracle["tost_pass_001"] = bool(oracle["ci90"][0] > -MARGIN and
                                   oracle["ci90"][1] < MARGIN)
    oracle["tost_note"] = ("TOST equivalence at margin 0.01: equivalent iff the "
                           "90% CI of the paired difference lies inside "
                           "(-0.01, 0.01); the 90% CI is the standard TOST "
                           "confidence level (two one-sided tests at alpha=0.05).")
    # point-estimate consistency: per-cell mean == per-utt aggregated mean
    cell_mean = float((sub["d_star"] - sub[baseline]).mean())
    assert abs(cell_mean - oracle["point"]) < 1e-12
    bucket["point_consistency_check"] = "cell-level mean == utterance-level mean"

    results[str(snr)] = bucket
    print(f"[boot] snr={snr:>5} n={n} oracle={baseline} "
          f"point={oracle['point']:+.4f} "
          f"ci95=[{oracle['ci95'][0]:+.4f},{oracle['ci95'][1]:+.4f}] "
          f"ci90=[{oracle['ci90'][0]:+.4f},{oracle['ci90'][1]:+.4f}] "
          f"tost={oracle['tost_pass_001']}", flush=True)

t_boot = time.perf_counter() - t0
t_total = time.perf_counter() - t_start

meta = {
    "source_csv": CSV,
    "n_frames": int(n_rows),
    "n_cells": int(len(cells)),
    "n_utts": n_utt,
    "n_speakers": n_speaker,
    "bootstrap_unit": "utt_id (cluster: all frames of one utterance resampled together)",
    "n_boot": N_BOOT,
    "seed": SEED,
    "tost_margin": MARGIN,
    "tost_rule": "equivalent iff 90% bootstrap CI of paired AUC difference is contained in (-0.01, 0.01)",
    "oracle_candidates": ORACLE_CANDS,
    "index_assertions": {
        "frame_level_dup_rows_within_cell": frame_dup_cell,
        "utt_with_multiple_speakers": utt_multi_spk,
        "per_snr": per_snr,
    },
    "timing_secs": {"load": round(t_load, 2), "cell_auc": round(t_auc, 2),
                    "bootstrap": round(t_boot, 2), "total": round(t_total, 2)},
    "brute_force_auc_max_err": float(max_err),
}

# ------------------------------------------------------------- write out
csv_path = OUT_DIR + r"\e4_cell_auc_full.csv"
json_path = OUT_DIR + r"\e4_tost_full.json"

cells_out = cells[CELL_KEYS + list(METHODS.keys())].copy()
cells_out.to_csv(csv_path, index=False)
print(f"[write] {csv_path} rows={len(cells_out)}", flush=True)

with open(json_path, "w", encoding="utf-8") as f:
    json.dump({"meta": meta, "snr": results}, f, indent=1, ensure_ascii=False)
print(f"[write] {json_path}", flush=True)
print(f"[done] total_secs={t_total:.2f}", flush=True)
