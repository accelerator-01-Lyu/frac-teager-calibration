# -*- coding: utf-8 -*-
"""02c: recover the chunk permutation used by audit_host.exe when it produced
sat_perframe.csv. Signature = mirror psi of the first SIG frames of each chunk
(file-order), matched against sat rows at chunk boundaries."""
import os, sys, json, pathlib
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
SIG = 4
files = sorted(W6WORK.glob("frames_chunk_*.bin"),
               key=lambda p: int(p.stem.rsplit("_", 1)[1]))
starts, sizes = [], []
off = 0
for cf in files:
    n = int(cf.stat().st_size) // (WIN * 2)
    starts.append(off); sizes.append(n); off += n

det = Q.Detector()


def mirror_at(r):
    for cf, st, n in zip(files, starts, sizes):
        if st <= r < st + n:
            raw = np.fromfile(cf, dtype="<i2")
            fr = raw[(r - st) * WIN:(r - st + 1) * WIN].astype(np.int64)
            return det.detect(fr)[0]
    return None


sat = pd.read_csv(W6WORK / "sat_perframe.csv", usecols=["row", "psi"])
sat_psi = sat["psi"].to_numpy()

# chunk signatures in file order
chunk_sig = {}
for ci, st in enumerate(starts):
    sig = tuple(mirror_at(st + j) for j in range(SIG))
    chunk_sig[ci + 1] = sig
    print(f"chunk {ci+1:2d} start={st:7d} sig={sig}", flush=True)

# sat-space chunk boundaries: chunk 1 = rows 0..20000 (20,001 frames),
# then 30 chunks of 20,000 and the last of 8,579.
sat_bounds = [20001 + k * 20000 for k in range(30)]
sat_bounds.append(20001 + 30 * 20000)  # 620001 (start of last chunk, 8579 rows)
print("sat boundaries:", sat_bounds)

mapping = {}
used = set()
for bi, b in enumerate(sat_bounds):
    sig = tuple(int(sat_psi[b + j]) for j in range(SIG))
    hits = [c for c, s in chunk_sig.items() if s == sig and c not in used]
    print(f"sat_boundary {b}: sig={sig} -> chunks {hits}", flush=True)
    if len(hits) == 1:
        mapping[bi] = hits[0]
        used.add(hits[0])
print("mapping (position -> chunk):", mapping)
print("missing:", [c for c in range(1, 33) if c not in used])

# persist full per-row mapping sat_row -> file_row if fully resolved
res = {"mapping": {str(k): v for k, v in mapping.items()},
       "unmatched": [c for c in range(1, 33) if c not in used]}
(RUN / "02c_permute.json").write_text(json.dumps(res, indent=1))
