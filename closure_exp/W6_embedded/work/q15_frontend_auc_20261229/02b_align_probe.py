# -*- coding: utf-8 -*-
"""Probe: find the frame-alignment offset between sat_perframe.csv rows and
file-order concatenation of frames_chunk_*.bin."""
import os, sys, pathlib
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import numpy as np
import pandas as pd

RUN = pathlib.Path(__file__).resolve().parent
W6WORK = RUN.parent
SRC = W6WORK.parent / "src"
sys.path.insert(0, str(SRC))
import q15replica as Q  # noqa: E402

WIN = 400
files = sorted(W6WORK.glob("frames_chunk_*.bin"),
               key=lambda p: int(p.stem.rsplit("_", 1)[1]))
starts, sizes = [], []
off = 0
for cf in files:
    n = int(cf.stat().st_size) // (WIN * 2)
    starts.append(off); sizes.append(n); off += n


def mirror_at(r):
    for cf, st, n in zip(files, starts, sizes):
        if st <= r < st + n:
            raw = np.fromfile(cf, dtype="<i2")
            fr = raw[(r - st) * WIN:(r - st + 1) * WIN].astype(np.int64)
            return Q.Detector().detect(fr)[0]
    return None


sat = pd.read_csv(W6WORK / "sat_perframe.csv", usecols=["row", "psi"])
sat_map = dict(zip(sat["row"].to_numpy(), sat["psi"].to_numpy()))

# window around chunk-1/chunk-2 boundary in sat row space
probe_rows = list(range(19995, 20012))
print(f"{'sat_row':>8} {'sat_psi':>8} | file-order mirror psi for offsets -2..+2")
for r in probe_rows:
    vals = [mirror_at(r + d) if 0 <= r + d < 628580 else None for d in range(-2, 3)]
    print(f"{r:>8} {sat_map[r]:>8} | {vals}")

# check sat rows near the END
print("tail:")
for r in [628574, 628575, 628576, 628577, 628578, 628579]:
    vals = [mirror_at(r + d) if 0 <= r + d < 628580 else None for d in range(-2, 3)]
    print(f"{r:>8} {sat_map[r]:>8} | {vals}")

# hypothesis: audit read chunk 1 as 20000 frames (dropping the 20001st), so
# sat row r (r>=20000) = file-order r+1 shifted per chunk... test specific:
print("cross tests:")
print("sat[20000] vs mirror(20000):", sat_map[20000], mirror_at(20000))
print("sat[20001] vs mirror(20001):", sat_map[20001], mirror_at(20001))
print("sat[20001] vs mirror(20002):", sat_map[20001], mirror_at(20002))
print("sat[20001] vs mirror(20003):", sat_map[20001], mirror_at(20003))
