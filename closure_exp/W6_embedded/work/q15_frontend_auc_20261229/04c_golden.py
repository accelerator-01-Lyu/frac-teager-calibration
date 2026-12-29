# -*- coding: utf-8 -*-
"""04c_golden: exact float64 transcription of the shipped firmware arithmetic
(vectorized), validated against the scalar Q15 mirror on sample frames, then
scored over the whole replay pool.

Purpose: separate the fixed-point ALGORITHM (Hann window, 512-FFT, peak-
normalized tables, block exponents 4/6, per-stage headroom 1/2, interior
80..319) from the Q15 QUANTIZATION noise (rounding, truncation, saturation).

Everything is kept in Q15 units (floats in [-32768, 32767]) with clamps at the
same places as the mirror, but products/divisions are exact (no 15-bit
truncation). The scalar mirror is reproduced on a validation subset; if the
golden tracks the mirror tightly, the golden's AUC is the algorithm-only AUC.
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

EXP_ROOT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
sys.path.insert(0, EXP_ROOT)
from common import metrics  # noqa: E402

WIN, NFFT = 400, 512
K, INTERIOR = 80, 240
QSCALE = 8192.0
WIN_T = Q.TABLES["FTQ_WIN"].astype(np.float64)
COS_T = Q.TABLES["FTQ_TW_COS"].astype(np.float64)
SIN_T = Q.TABLES["FTQ_TW_SIN"].astype(np.float64)
MA_RE = Q.TABLES["FTQ_MA_RE"].astype(np.float64)
MA_IM = Q.TABLES["FTQ_MA_IM"].astype(np.float64)
M2A_RE = Q.TABLES["FTQ_M2A_RE"].astype(np.float64)
M2A_IM = Q.TABLES["FTQ_M2A_IM"].astype(np.float64)
Q15_MAX, Q15_MIN = 32767.0, -32768.0

# bit-reversal permutation (mirror _bitrev semantics)
def bitrev_perm(n):
    order = np.arange(n)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            order[i], order[j] = order[j], order[i]
    return order

BITREV = bitrev_perm(NFFT)
INV_BITREV = np.argsort(BITREV)


def golden_fft(spec, inverse):
    """Vectorized float64 mirror of ftq_fft. spec: (F, NFFT, 2) Q15-unit floats."""
    F = spec.shape[0]
    spec = spec[:, BITREV, :]
    n = NFFT
    stage = 2
    while stage <= n:
        half = stage >> 1
        step = n // stage
        vv = spec.reshape(F, n // stage, stage, 2).reshape(F, n // stage, 2, half, 2)
        u = vv[:, :, 0, :, :]  # (F, n/stage, half, 2): positions j
        v = vv[:, :, 1, :, :]  # positions j + half
        tw_idx = ((np.arange(half) * step) & (n // 2 - 1))[None, :]
        if inverse:
            tw_idx = (-tw_idx) & (n // 2 - 1)
        cw = COS_T[tw_idx]  # (1, half)
        sw = (-SIN_T[tw_idx]) if inverse else SIN_T[tw_idx]
        vr, vi = v[..., 0], v[..., 1]
        wr = (cw * vr - sw * vi) / 32768.0
        wi = (cw * vi + sw * vr) / 32768.0
        a = np.stack([u[..., 0] + wr, u[..., 1] + wi], axis=-1)
        b = np.stack([u[..., 0] - wr, u[..., 1] - wi], axis=-1)
        a = np.clip(a, Q15_MIN, Q15_MAX)
        b = np.clip(b, Q15_MIN, Q15_MAX)
        out = np.empty((F, n // stage, 2, half, 2), dtype=np.float64)
        out[:, :, 0, :, :] = a
        out[:, :, 1, :, :] = b
        spec = out.reshape(F, n, 2)
        if not inverse:
            spec = np.floor(spec / 2.0)
        stage <<= 1
    return spec


def golden_frac(spec, mre, mim, exp):
    F = spec.shape[0]
    re, im = spec[..., 0], spec[..., 1]
    re31 = (re * mre - im * mim) / 32768.0
    im31 = (re * mim + im * mre) / 32768.0
    if exp > 0:
        re31 *= 2.0 ** exp
        im31 *= 2.0 ** exp
    work = np.stack([re31, im31], axis=-1)
    work = np.clip(work, Q15_MIN, Q15_MAX)
    work = golden_fft(work, True)
    return work[..., 0]


def golden_detect(frames_q):
    """frames_q: (F, 400) int64 Q15 input (the shipped firmware input)."""
    F = frames_q.shape[0]
    x = frames_q.astype(np.float64)
    w = (x * WIN_T[None, :]) / 32768.0  # q15_mul without the +16384 rounding
    spec = np.zeros((F, NFFT, 2), dtype=np.float64)
    spec[:, :WIN, 0] = w
    spec = golden_fft(spec, False)
    da = golden_frac(spec, MA_RE, MA_IM, 4)
    d2a = golden_frac(spec, M2A_RE, M2A_IM, 6)
    # interior psi: (da^2 - x*d2a) >> 15, sum, /240, C-truncate toward zero
    acc = ((da[:, K:WIN - K] ** 2 - x[:, K:WIN - K] * d2a[:, K:WIN - K])
           / 32768.0).sum(axis=1)
    psi_raw = np.trunc(acc / INTERIOR)
    return psi_raw


def auc_of(s, y):
    return metrics.auc_rank(np.asarray(s, float), np.asarray(y, int))


def main():
    t0 = time.perf_counter()
    # ---- validation subset -------------------------------------------------
    rng = np.random.default_rng(7)
    raw1 = np.fromfile(W6WORK / "frames_chunk_1.bin", dtype="<i2").reshape(-1, WIN)
    rows = np.sort(rng.choice(len(raw1), 60, replace=False))
    frames = raw1[rows].astype(np.int64)
    det = Q.Detector()
    mir = np.array([det.detect(fr.tolist())[0] for fr in frames], dtype=float)
    gold = golden_detect(frames)
    corr = float(np.corrcoef(gold, mir)[0, 1])
    mae = float(np.mean(np.abs(gold - mir)))
    val = {"n": int(len(rows)), "corr_golden_vs_mirror": corr,
           "mae_q15_lsb": mae, "mirror_range": [float(mir.min()), float(mir.max())]}
    print("validation:", json.dumps(val), flush=True)

    # ---- full pool ----------------------------------------------------------
    meta = pd.read_csv(W6WORK / "frames_meta.csv")
    y = meta["label"].to_numpy()
    snr = meta["snr_db"].to_numpy(dtype=float)
    out = np.empty(628580, dtype=np.float64)
    files = sorted(W6WORK.glob("frames_chunk_*.bin"),
                   key=lambda p: int(p.stem.rsplit("_", 1)[1]))
    n_read = 0
    for cf in files:
        raw = np.fromfile(cf, dtype="<i2")
        n = int(raw.size // WIN)
        fr = raw[:n * WIN].reshape(n, WIN).astype(np.int64)
        B = 4000
        for s in range(0, n, B):
            sub = fr[s:s + B]
            out[n_read + s: n_read + s + sub.shape[0]] = golden_detect(sub)
        n_read += n
        print(f"[golden] {cf.name} cum={n_read} elapsed={time.perf_counter()-t0:.0f}s",
              flush=True)
    np.save(RUN / "scores_golden.npy", out)

    sq = np.load(RUN / "scores_q15.npy").astype(float)
    sf = np.load(RUN / "scores_float.npy")
    res = {
        "validation": val,
        "corr_golden_vs_q15_full": float(np.corrcoef(out, sq)[0, 1]),
        "corr_golden_vs_float_full": float(np.corrcoef(out, sf)[0, 1]),
        "pooled": {
            "float": auc_of(sf, y),
            "golden": auc_of(out, y),
            "q15": auc_of(sq, y),
        },
        "per_snr": {
            "float": {str(s): auc_of(sf[snr == s], y[snr == s])
                      for s in [-5.0, 0.0, 5.0, 10.0, 15.0]},
            "golden": {str(s): auc_of(out[snr == s], y[snr == s])
                       for s in [-5.0, 0.0, 5.0, 10.0, 15.0]},
            "q15": {str(s): auc_of(sq[snr == s], y[snr == s])
                    for s in [-5.0, 0.0, 5.0, 10.0, 15.0]},
        },
        "elapsed_sec": round(time.perf_counter() - t0, 1),
    }
    text = json.dumps(res, indent=1)
    print(text)
    (RUN / "04c_golden.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
