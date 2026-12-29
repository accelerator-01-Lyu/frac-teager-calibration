# -*- coding: utf-8 -*-
"""Assemble the Unicorn batch frame set: 240 frozen v4 frames + a stratified
sample of regenerated real frames (target total >= 1000). Writes
work/batch_frames.npz (int16 N x 400) and work/batch_meta.csv.
"""
import csv, json, os, pathlib
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
W6 = HERE.parent
WORK = W6 / "work"
AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
CHUNK = 20000
N_WIN = 400

# ---- frozen 240 -----------------------------------------------------------
rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
frozen = np.array([[int(x) for x in r[1:]] for r in rows], dtype=np.int16)
frozen_id = [f"fz-{int(r[0])}" for r in rows]

# ---- stratified real sample ---------------------------------------------
meta = pd.read_csv(WORK / "frames_meta.csv")
n_real = 760
# even spacing across the whole pool, balanced label by construction of meta
sel = np.linspace(0, len(meta) - 1, n_real).round().astype(int)
sel = np.unique(sel)
meta_sel = meta.iloc[sel].reset_index(drop=True)

# concatenate chunks in order into one frame array (chunk boundaries are not
# assumed to be exactly CHUNK; the meta row index is the global row).
chunk_files = sorted(WORK.glob("frames_chunk_*.bin"),
                     key=lambda p: int(p.stem.split("_")[-1]))
chunks = [np.fromfile(p, dtype=np.int16).reshape(-1, N_WIN) for p in chunk_files]
pool = np.vstack(chunks)
assert pool.shape[0] == len(meta), (pool.shape, len(meta))
real = pool[sel]

all_frames = np.vstack([frozen, real])
ids = frozen_id + [f"real-{i}" for i in range(len(meta_sel))]
tags = ["frozen"] * len(frozen) + ["real"] * len(meta_sel)

np.savez_compressed(WORK / "batch_frames.npz", frames=all_frames)
out = pd.DataFrame({"id": ids, "tag": tags})
out = pd.concat([out, meta_sel[["label", "snr_db", "noise_cat", "utt_id"]].reset_index(drop=True)], axis=1)
# fill frozen rows label/snr/na
out.loc[out["tag"] == "frozen", "label"] = np.nan
out.to_csv(WORK / "batch_meta.csv", index=False, encoding="utf-8")

print("batch frames", all_frames.shape, "frozen", len(frozen), "real", len(real))
print("real label dist", meta_sel["label"].value_counts().to_dict())
print("real snr dist", meta_sel["snr_db"].value_counts().to_dict())
