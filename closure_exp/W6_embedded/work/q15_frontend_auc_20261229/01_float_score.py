# -*- coding: utf-8 -*-
"""01_float_score: chunked float64 psi(alpha=0.20) over all 628,580 replay frames.

Frame source: work/frames_chunk_*.bin (int16 LE, N x 400, K=2 headroom).
Dequantization: fr = q / 8192.0  (the exact input the shipped firmware sees).
Score: psi_alpha(fr, 0.20, dt=1/16000, edge_frac=0.20) interior mean,
implemented as the same batched FFT math as run_e4_v2.batch_psi (identical to
common.smfteo_core.psi_alpha; validated on a random batch inside this script).

Reading: the regen_frames chunk/meta bookkeeping has an off-by-one at flush
boundaries (file c holds the first frame of meta-chunk c+1). The safe,
verifiable layout is file-order concatenation: all 32 files in order give
exactly 628,580 frames in meta row order (verified byte count == 628580*800
and row-order alignment re-checked against the Q15 mirror in 02/03).

Output: scores_float.npy (float64, 628580) + scores_float.json (checksum,
timing, batch-vs-core validation).
"""
import os, sys, json, time, pathlib, hashlib
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np

RUN = pathlib.Path(__file__).resolve().parent
W6WORK = RUN.parent
EXP_ROOT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
sys.path.insert(0, EXP_ROOT)
from common import smfteo_core as core  # noqa: E402

FS = 16000
DT = 1.0 / FS
ALPHA = 0.20
EDGE_FRAC = 0.20
QSCALE = 8192.0
N_FRAMES = 628580
WIN = 400
BATCH = 25000


def batch_multiplier(omega, alpha):
    mult = np.zeros_like(omega, dtype=complex)
    if alpha == 0.0:
        mult[:] = 1.0
        return mult
    pos = omega > 0
    neg = omega < 0
    mult[pos] = omega[pos] ** alpha * np.exp(1j * alpha * np.pi / 2.0)
    mult[neg] = (-omega[neg]) ** alpha * np.exp(-1j * alpha * np.pi / 2.0)
    return mult


def batch_psi(frames, alpha):
    """Vectorized psi_alpha interior mean; math == common.smfteo_core.psi_alpha
    (same as run_e4_v2.batch_psi)."""
    frames = np.asarray(frames, dtype=float)
    F, N = frames.shape
    omega = 2.0 * np.pi * np.fft.fftfreq(N, d=DT)
    mult = batch_multiplier(omega, alpha)
    mult2 = batch_multiplier(omega, 2.0 * alpha)
    X = np.fft.fft(frames, axis=1)
    da = np.real_if_close(np.fft.ifft(X * mult, axis=1)).real
    d2a = np.real_if_close(np.fft.ifft(X * mult2, axis=1)).real
    inst = da ** 2 - frames * d2a
    k = int(round(EDGE_FRAC * N))
    if k > 0:
        inst = inst[:, k:N - k]
    return inst.mean(axis=1)


def main():
    t0 = time.perf_counter()
    out = np.empty(N_FRAMES, dtype=np.float64)
    n_read = 0
    chunk_files = sorted(W6WORK.glob("frames_chunk_*.bin"),
                         key=lambda p: int(p.stem.rsplit("_", 1)[1]))
    assert len(chunk_files) == 32, len(chunk_files)
    buf = None
    for cf in chunk_files:
        raw = np.fromfile(cf, dtype="<i2")
        n = int(raw.size // WIN)
        assert raw.size == n * WIN, (cf.name, raw.size)
        frames = raw[:n * WIN].reshape(n, WIN)
        # process in sub-batches to bound memory
        for s in range(0, n, BATCH):
            sub = frames[s:s + BATCH]
            fr = sub.astype(np.float64) / QSCALE
            out[n_read + s: n_read + s + sub.shape[0]] = batch_psi(fr, ALPHA)
        n_read += n
        print(f"[float] {cf.name}: {n} frames, cum={n_read}, "
              f"elapsed={time.perf_counter()-t0:.1f}s", flush=True)
    assert n_read == N_FRAMES, n_read

    np.save(RUN / "scores_float.npy", out)

    # ---- validation: vectorized batch vs core.psi_alpha on a random batch ---
    rng = np.random.default_rng(20261121)
    idx = np.sort(rng.choice(20000, 24, replace=False))  # chunk 1 rows only
    raw2 = np.fromfile(W6WORK / "frames_chunk_1.bin", dtype="<i2").reshape(-1, WIN)
    test_frames = raw2[idx].astype(np.float64) / QSCALE
    gold = np.array([core.psi_alpha(fr, ALPHA, dt=DT, edge_frac=EDGE_FRAC)[1]
                     for fr in test_frames])
    vec = batch_psi(test_frames, ALPHA)
    max_abs = float(np.max(np.abs(gold - vec)))
    # read the same rows from the saved scores
    saved = out[idx[:24]]
    max_abs_saved = float(np.max(np.abs(gold - saved)))

    res = {
        "n_frames": int(N_FRAMES),
        "alpha": ALPHA, "dt": DT, "edge_frac": EDGE_FRAC,
        "qscale": QSCALE, "win": WIN,
        "dequant_note": "fr = q_int16 / 8192.0 (same input the firmware sees)",
        "score_stats": {
            "min": float(out.min()), "max": float(out.max()),
            "mean": float(out.mean()), "std": float(out.std()),
            "n_finite": int(np.isfinite(out).sum()),
        },
        "validation": {
            "n_check": int(test_frames.shape[0]),
            "batch_vs_core_psi_alpha_max_abs_diff": max_abs,
            "saved_vs_core_psi_alpha_max_abs_diff": max_abs_saved,
        },
        "elapsed_sec": round(time.perf_counter() - t0, 1),
    }
    text = json.dumps(res, indent=1)
    print(text)
    (RUN / "scores_float.json").write_text(text, encoding="utf-8")
    # sha256 of scores file
    h = hashlib.sha256()
    with open(RUN / "scores_float.npy", "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    print("scores_float.npy sha256:", h.hexdigest())


if __name__ == "__main__":
    main()
