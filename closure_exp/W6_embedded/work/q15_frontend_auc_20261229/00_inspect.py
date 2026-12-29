# -*- coding: utf-8 -*-
"""00_inspect: pool relationships + anchor verification from recorded checkpoint.

Read-only over existing artifacts. Writes nothing (prints + writes small JSON
snapshots under this run dir, which is the only permitted new-write location).
"""
import os, sys, json, pathlib
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd

RUN = pathlib.Path(__file__).resolve().parent
W6WORK = RUN.parent
EXP_ROOT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
sys.path.insert(0, EXP_ROOT)
sys.path.insert(0, os.path.join(EXP_ROOT, "common"))
from common import metrics  # noqa: E402

CKPT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\records_checkpoint.csv"
META = W6WORK / "frames_meta.csv"
SAT = W6WORK / "sat_perframe.csv"

out = {}

# ---- 1. replay meta ---------------------------------------------------------
meta = pd.read_csv(META)
out["replay"] = {
    "n_rows": int(len(meta)),
    "cols": list(meta.columns),
    "n_chunks": int(meta["chunk"].nunique()),
    "rows_per_chunk_min": int(meta.groupby("chunk").size().min()),
    "rows_per_chunk_max": int(meta.groupby("chunk").size().max()),
    "labels": meta["label"].value_counts().to_dict(),
    "snr_counts": {str(k): int(v) for k, v in meta["snr_db"].value_counts().items()},
}
# row ids unique & contiguous?
rows = meta["row"].to_numpy()
out["replay"]["row_unique"] = int(np.unique(rows).size)
out["replay"]["row_min_max"] = [int(rows.min()), int(rows.max())]
# chunk file sizes vs meta expectation
chunk_sizes = {}
for cid, g in meta.groupby("chunk"):
    p = W6WORK / f"frames_chunk_{cid}.bin"
    chunk_sizes[int(cid)] = [int(p.stat().st_size), int(len(g)), int(len(g)) * 800]
mismatch = {c: v for c, v in chunk_sizes.items() if v[0] != v[2]}
out["replay"]["chunk_size_mismatches"] = mismatch

# per label-cell counts (utt,snr,cat,label)
replay_cell = meta.groupby(["utt_id", "snr_db", "noise_cat", "label"]).size()
out["replay"]["n_label_cells"] = int(len(replay_cell))
out["replay"]["per_cell_count_stats"] = {
    "min": int(replay_cell.min()), "max": int(replay_cell.max()),
    "mean": float(replay_cell.mean()),
}

# ---- 2. recorded checkpoint -------------------------------------------------
use = ["utt_id", "speaker", "snr_db", "noise_cat", "label", "cluster",
       "score_d_star", "score_raw_psi_d"]
rec = pd.read_csv(CKPT, usecols=use)
out["recorded"] = {
    "n_rows": int(len(rec)),
    "snr_counts": {str(k): int(v) for k, v in rec["snr_db"].value_counts().items()},
    "labels": rec["label"].value_counts().to_dict(),
    "n_utts": int(rec["utt_id"].nunique()),
    "n_speakers": int(rec["speaker"].nunique()),
    "n_cats": int(rec["noise_cat"].nunique()),
}
rec_cell = rec.groupby(["utt_id", "snr_db", "noise_cat", "label"]).size()
out["recorded"]["n_label_cells"] = int(len(rec_cell))
out["recorded"]["per_cell_count_stats"] = {
    "min": int(rec_cell.min()), "max": int(rec_cell.max()),
    "mean": float(rec_cell.mean()),
}

# ---- 3. cell-count comparison replay vs recorded ----------------------------
cmp = pd.DataFrame({
    "replay": replay_cell,
    "recorded": rec_cell,
}).fillna(0).astype(int)
out["cell_compare"] = {
    "replay_gt_recorded": int((cmp["replay"] > cmp["recorded"]).sum()),
    "replay_eq_recorded": int((cmp["replay"] == cmp["recorded"]).sum()),
    "replay_lt_recorded": int((cmp["replay"] < cmp["recorded"]).sum()),
    "n_cells": int(len(cmp)),
}
# recorded per-cell H1 histogram (label==1)
rec_h1 = rec_cell.xs(1, level="label")
out["recorded"]["h1_hist"] = {int(k): int(v) for k, v in rec_h1.value_counts().items()}
replay_h1 = replay_cell.xs(1, level="label")
out["replay"]["h1_hist"] = {int(k): int(v) for k, v in replay_h1.value_counts().items()}

# ---- 4. anchor AUCs from recorded checkpoint (auc_rank, rank method) --------
def auc_of(scores, labels):
    return metrics.auc_rank(np.asarray(scores, float), np.asarray(labels, int))

pooled_d = auc_of(rec["score_d_star"], rec["label"])
pooled_raw = auc_of(rec["score_raw_psi_d"], rec["label"])
out["anchor_check"] = {
    "pooled_auc_score_d_star": pooled_d,
    "pooled_auc_score_raw_psi_d": pooled_raw,
    "pooled_vs_paper_08937": abs(pooled_d - 0.8937),
}
per_snr = {}
for snr, g in rec.groupby("snr_db"):
    per_snr[str(snr)] = {
        "auc_d_star": auc_of(g["score_d_star"], g["label"]),
        "n": int(len(g)),
        "n_null": int((g["label"] == 0).sum()),
        "n_sig": int((g["label"] == 1).sum()),
    }
out["anchor_check"]["per_snr"] = per_snr

# also pooled from per-SNR check (equal buckets -> weighted mean of same-bucket pairs)
# and the true pooled number including cross-bucket pairs:
# verify pooled via full auc_rank on concatenated scores == above.

# ---- 5. sat_perframe alignment ----------------------------------------------
sat = pd.read_csv(SAT, usecols=["row", "psi"])
out["sat"] = {
    "n_rows": int(len(sat)),
    "row_unique": int(sat["row"].nunique()),
    "row_min_max": [int(sat["row"].min()), int(sat["row"].max())],
    "psi_min": int(sat["psi"].min()),
    "psi_max": int(sat["psi"].max()),
}

text = json.dumps(out, indent=1, default=str)
print(text)
(RUN / "00_inspect.json").write_text(text, encoding="utf-8")
print("wrote", RUN / "00_inspect.json")
