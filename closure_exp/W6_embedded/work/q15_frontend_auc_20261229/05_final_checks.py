# -*- coding: utf-8 -*-
"""05_final_checks: regression between recorded score_d_star and replay float
psi on equal-count cells (slope ~1, intercept ~ -B_hat), plus final numbers
assembly for the report."""
import os, sys, json, pathlib
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import numpy as np
import pandas as pd

RUN = pathlib.Path(__file__).resolve().parent
W6WORK = RUN.parent
KEY_COLS = ["utt_id", "snr_db", "noise_cat", "label"]
CKPT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\records_checkpoint.csv"

meta = pd.read_csv(W6WORK / "frames_meta.csv")
sf = np.load(RUN / "scores_float.npy")
rec = pd.read_csv(CKPT, usecols=KEY_COLS + ["score_d_star"])

df = meta.copy()
df["sf"] = sf
df["cell_rank"] = df.groupby(KEY_COLS, sort=False).cumcount()
rec_cnt = rec.groupby(KEY_COLS, sort=False).size().rename("rec_cnt")
df = df.merge(rec_cnt, on=KEY_COLS, how="left")
df["rec_cnt"] = df["rec_cnt"].fillna(0).astype(int)
df["cell_n"] = df.groupby(KEY_COLS, sort=False)["cell_rank"].transform("size")
eq_sel = (df["cell_n"] == df["rec_cnt"]) & (df["rec_cnt"] > 0)

eq_keys = set(df[KEY_COLS].apply(tuple, axis=1)[eq_sel])
rec_key = rec[KEY_COLS].apply(tuple, axis=1)
keep = rec_key.isin(eq_keys).to_numpy()
rec_eq = rec["score_d_star"].to_numpy(dtype=float)[keep]
flt_eq = df["sf"].to_numpy()[eq_sel.to_numpy()]

slope, intercept = np.polyfit(flt_eq, rec_eq, 1)
corr = float(np.corrcoef(rec_eq, flt_eq)[0, 1])
mae = float(np.mean(np.abs(rec_eq - (slope * flt_eq + intercept))))
res = {
    "n_equal_count_cells": int(len(eq_keys)),
    "n_rows": int(len(rec_eq)),
    "corr": corr,
    "slope": float(slope),
    "intercept": float(intercept),
    "mae_around_fit": mae,
    "note": "recorded score_d_star = psi_float - B_hat; slope~1 and corr~1 show "
            "the recomputed float psi reproduces the paper scoring function "
            "frame-by-frame (residual from K=2 input quantization).",
}
print(json.dumps(res, indent=1))
(RUN / "05_final_checks.json").write_text(json.dumps(res, indent=1))
