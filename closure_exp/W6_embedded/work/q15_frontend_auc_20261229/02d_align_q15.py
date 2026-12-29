# -*- coding: utf-8 -*-
"""02d: build sat_perframe -> file-order alignment (lexicographic chunk order)
and verify with the mirror on boundary + random rows. Saves aligned Q15 scores.
"""
import os, sys, json, pathlib, hashlib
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
files_sorted = sorted(W6WORK.glob("frames_chunk_*.bin"),
                      key=lambda p: int(p.stem.rsplit("_", 1)[1]))
files_lex = sorted(files_sorted, key=lambda p: p.name)  # string sort
print("lex order:", [f.stem.rsplit('_',1)[1] for f in files_lex], flush=True)

# file-order frame offsets per chunk id
chunk_start = {}
off = 0
for cf in files_sorted:
    n = int(cf.stat().st_size) // (WIN * 2)
    chunk_start[int(cf.stem.rsplit("_", 1)[1])] = off
    off += n
assert off == 628580, off

# sat_row -> file_row mapping under lex-order concatenation
sat2file = np.empty(628580, dtype=np.int64)
sat_pos = 0
for cf in files_lex:
    cid = int(cf.stem.rsplit("_", 1)[1])
    n = int(cf.stat().st_size) // (WIN * 2)
    base = chunk_start[cid]
    sat2file[sat_pos:sat_pos + n] = np.arange(base, base + n)
    sat_pos += n
assert sat_pos == 628580

sat = pd.read_csv(W6WORK / "sat_perframe.csv", usecols=["row", "psi"])
sat_psi = sat["psi"].to_numpy()
q15_aligned = np.empty(628580, dtype=np.int64)
q15_aligned[sat2file] = sat_psi  # scatter: q15[file_row] = sat psi of that frame
np.save(RUN / "scores_q15.npy", q15_aligned.astype(np.int64))

# ---- verify with mirror ------------------------------------------------------
det = Q.Detector()
rng = np.random.default_rng(20261229)
rows = np.unique(np.concatenate([
    rng.choice(628580, 90, replace=False),
    np.arange(19998, 20004), np.arange(39998, 40004),
    np.arange(499999, 500004), np.arange(508577, 508583),
    np.arange(508577, 508583) + 20000,
    np.array([0, 628579, 180000, 160000, 160001]),
])).astype(int)
rows = rows[(rows >= 0) & (rows < 628580)]

def mirror_at(r):
    for cf in files_sorted:
        cid = int(cf.stem.rsplit("_", 1)[1])
        st = chunk_start[cid]
        n = int(cf.stat().st_size) // (WIN * 2)
        if st <= r < st + n:
            raw = np.fromfile(cf, dtype="<i2")
            fr = raw[(r - st) * WIN:(r - st + 1) * WIN].astype(np.int64)
            return det.detect(fr)[0]
    raise IndexError(r)

mism = []
for r in sorted(rows):
    m = mirror_at(int(r))
    q = int(q15_aligned[int(r)])
    if m != q:
        mism.append((int(r), m, q))
print(f"verified {len(rows)} rows, mismatches={len(mism)}", flush=True)
print("mismatch samples:", mism[:10], flush=True)

res = {
    "chunk_order_lex": [f.stem.rsplit('_',1)[1] for f in files_lex],
    "n_verified": int(len(rows)),
    "n_mismatch": int(len(mism)),
    "mismatch_samples": [list(m) for m in mism[:20]],
    "note": ("audit_host.exe enumerated frames_chunk_*.bin in lexicographic "
             "name order (NTFS/FindFirstFile order), not numeric; scores_q15.npy "
             "realigns sat_perframe psi to meta/file order."),
}
(RUN / "02d_align.json").write_text(json.dumps(res, indent=1))
h = hashlib.sha256()
with open(RUN / "scores_q15.npy", "rb") as f:
    for blk in iter(lambda: f.read(1 << 20), b""):
        h.update(blk)
print("scores_q15.npy sha256:", h.hexdigest(), flush=True)
print(json.dumps(res, indent=1), flush=True)
