# -*- coding: utf-8 -*-
"""W11 B2 chain a: build the 1000-frame batch (240 frozen + 760 stratified
real) locally from W6 read-only inputs -> W11/work/batch_v7.npz."""
import csv, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
WORK = os.path.join(W11, "work")
W6W = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work"
AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"

rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"),
                            encoding="utf-8")))
frozen = np.array([[int(x) for x in r[1:]] for r in rows], dtype=np.int16)

meta = pd.read_csv(os.path.join(W6W, "frames_meta.csv"))
n_real = 760
sel = np.unique(np.linspace(0, len(meta) - 1, n_real).round().astype(int))
chunks = sorted((p for p in os.listdir(W6W) if p.startswith("frames_chunk_")),
                key=lambda p: int(p.rsplit("_", 1)[1].split(".")[0]))
pool = np.vstack([np.fromfile(os.path.join(W6W, p), dtype=np.int16).reshape(-1, 400)
                  for p in chunks])
assert pool.shape[0] == len(meta), (pool.shape, len(meta))
real = pool[sel]
all_frames = np.vstack([frozen, real])
np.savez_compressed(os.path.join(WORK, "batch_v7.npz"), frames=all_frames)
print("batch_v7.npz:", all_frames.shape, "frozen", len(frozen), "real", len(real))
