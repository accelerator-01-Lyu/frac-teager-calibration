# -*- coding: utf-8 -*-
"""02_q15_validate: recompute the shipped Q15 mirror (q15replica) on a sample
of replay frames and check bit-exactness against sat_perframe.csv (produced by
audit_host.exe, the instrumented C build whose equivalence to the shipped host
C is on record in work/audit_det_equivalence.json: 240/240 bit-exact).

Also validates the frame-alignment assumption: mirror(frame at global row r,
read via file-order concatenation of frames_chunk_*.bin) == sat_perframe row r.
"""
import os, sys, json, time, pathlib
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
N_FRAMES = 628580
N_SAMPLE = int(os.environ.get("N_SAMPLE", "150"))

# file-order concatenation offsets: chunk c contains rows [start_c, start_c + n_c)
chunk_files = sorted(W6WORK.glob("frames_chunk_*.bin"),
                     key=lambda p: int(p.stem.rsplit("_", 1)[1]))
starts = []
sizes = []
off = 0
for cf in chunk_files:
    n = int(cf.stat().st_size) // (WIN * 2)
    starts.append(off)
    sizes.append(n)
    off += n
assert off == N_FRAMES, off


def read_row(r):
    """Read global row r via file-order concatenation."""
    for cf, st, n in zip(chunk_files, starts, sizes):
        if st <= r < st + n:
            raw = np.fromfile(cf, dtype="<i2")
            return raw[(r - st) * WIN:(r - st + 1) * WIN].astype(np.int64)
    raise IndexError(r)


def main():
    rng = np.random.default_rng(20261229)
    rows = np.sort(rng.choice(N_FRAMES, N_SAMPLE, replace=False))
    # also force rows near chunk boundaries (incl. the off-by-one boundary 20000)
    boundary_rows = np.array([0, 1, 19999, 20000, 20001, 39999, 40000, 40001,
                              628578, 628579])
    rows = np.unique(np.concatenate([rows, boundary_rows]))

    sat = pd.read_csv(W6WORK / "sat_perframe.csv", usecols=["row", "psi"])
    sat_map = dict(zip(sat["row"].to_numpy(), sat["psi"].to_numpy()))

    det = Q.Detector()
    t0 = time.perf_counter()
    mismatches = []
    pairs = []
    for i, r in enumerate(rows):
        fr = read_row(int(r))
        psi_m, z_m, fire_m, _ = det.detect(fr)
        psi_csv = int(sat_map[int(r)])
        ok = (psi_m == psi_csv)
        pairs.append({"row": int(r), "mirror_psi": psi_m, "csv_psi": psi_csv,
                      "match": bool(ok)})
        if not ok:
            mismatches.append(int(r))
        if (i + 1) % 25 == 0:
            print(f"[q15val] {i+1}/{len(rows)} rows, "
                  f"elapsed={time.perf_counter()-t0:.1f}s", flush=True)

    res = {
        "n_checked": int(len(rows)),
        "n_mismatch": int(len(mismatches)),
        "mismatch_rows": mismatches,
        "per_frame_sec": round((time.perf_counter() - t0) / len(rows), 3),
        "note": ("mirror = q15replica.Detector().detect (shipped firmware "
                 "Python mirror, alpha tables in ROM); csv = sat_perframe.csv "
                 "psi column from audit_host.exe (instrumented C, bit-exact to "
                 "shipped host C per audit_det_equivalence.json)."),
    }
    text = json.dumps(res, indent=1)
    print(text)
    (RUN / "02_q15_validate.json").write_text(text, encoding="utf-8")
    pd.DataFrame(pairs).to_csv(RUN / "02_q15_validate_pairs.csv", index=False)


if __name__ == "__main__":
    main()
