# -*- coding: utf-8 -*-
"""04_diagnostic: decompose the float-vs-Q15 AUC gap.

Scores compared on the 628,580-frame replay pool:
  float               : paper psi_alpha(0.20) - unwindowed 400-FFT, balanced
                        (D^a x)^2 - x D^{2a} x  -> scores_float.npy
  windowed_balanced   : float64 of the firmware's algorithm shape (Hann window,
                        512-FFT, interior 80..319) with TRUE multiplier tables
                        (weights 1:1) - isolates the window+512 change
  windowed_imbalanced : same but with the shipped block-exponent/headroom
                        weighting: da carries 1/512 forward-headroom and 2^4
                        exponent, d2a 2^6, while the raw frame x in the second
                        term carries none -> relative weights
                        (2^4/512)^2 : (2^6/512) = 1 : 128 instead of 1 : 1
                        (float64 replica of the shipped arithmetic, no Q15
                        rounding/saturation) - isolates the fixed-point DESIGN
                        (table normalization + headroom) from the Q15 noise
  q15                 : shipped mirror output (scores_q15.npy)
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
import q15replica as Q  # noqa: E402  (tables only)

EXP_ROOT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
sys.path.insert(0, EXP_ROOT)
from common import metrics  # noqa: E402

WIN = 400
NFFT = 512
K = 80
DT = 1.0 / 16000.0
ALPHA = 0.20
QSCALE = 8192.0
HANN = Q.TABLES["FTQ_WIN"].astype(np.float64) / 32767.0
MA = (Q.TABLES["FTQ_MA_RE"].astype(np.float64)
      + 1j * Q.TABLES["FTQ_MA_IM"].astype(np.float64)) / 32767.0
M2A = (Q.TABLES["FTQ_M2A_RE"].astype(np.float64)
       + 1j * Q.TABLES["FTQ_M2A_IM"].astype(np.float64)) / 32767.0
BATCH = 25000
SNR_ORDER = [-5.0, 0.0, 5.0, 10.0, 15.0]


def true_mult(omega, alpha):
    m = np.zeros_like(omega, dtype=complex)
    if alpha == 0.0:
        m[:] = 1.0
        return m
    pos = omega > 0
    neg = omega < 0
    m[pos] = omega[pos] ** alpha * np.exp(1j * alpha * np.pi / 2.0)
    m[neg] = (-omega[neg]) ** alpha * np.exp(-1j * alpha * np.pi / 2.0)
    return m


def windowed_scores(frames, imbalanced):
    """float64 replica of the firmware algorithm shape.

    imbalanced=False: true multipliers (1:1 weights).
    imbalanced=True : shipped headroom weighting - da = ifft(Xw*MA)*2^4/512,
                      d2a = ifft(Xw*M2A)*2^6/512, psi = mean(da^2 - x*d2a)."""
    x = frames.astype(np.float64)
    xw = x * HANN[None, :]
    xw = np.pad(xw, ((0, 0), (0, NFFT - WIN)))
    X = np.fft.fft(xw, axis=1)
    omega = 2.0 * np.pi * np.fft.fftfreq(NFFT, d=DT)
    if imbalanced:
        m1 = MA
        m2 = M2A
        da = np.real_if_close(np.fft.ifft(X * m1, axis=1)).real * (2.0 ** 4 / 512.0)
        d2a = np.real_if_close(np.fft.ifft(X * m2, axis=1)).real * (2.0 ** 6 / 512.0)
    else:
        m1 = true_mult(omega, ALPHA)
        m2 = true_mult(omega, 2.0 * ALPHA)
        da = np.real_if_close(np.fft.ifft(X * m1, axis=1)).real
        d2a = np.real_if_close(np.fft.ifft(X * m2, axis=1)).real
    inst = da[:, K:WIN - K] ** 2 - x[:, K:WIN - K] * d2a[:, K:WIN - K]
    return inst.mean(axis=1)


def auc_of(s, y):
    return metrics.auc_rank(np.asarray(s, float), np.asarray(y, int))


def main():
    t0 = time.perf_counter()
    meta = pd.read_csv(W6WORK / "frames_meta.csv")
    y = meta["label"].to_numpy()
    snr = meta["snr_db"].to_numpy(dtype=float)
    sf = np.load(RUN / "scores_float.npy")
    sq = np.load(RUN / "scores_q15.npy").astype(float)

    scores = {"float": sf, "q15": sq}
    for name, imb in [("windowed_balanced", False), ("windowed_imbalanced", True)]:
        out = np.empty(628580, dtype=np.float64)
        files = sorted(W6WORK.glob("frames_chunk_*.bin"),
                       key=lambda p: int(p.stem.rsplit("_", 1)[1]))
        n_read = 0
        for cf in files:
            raw = np.fromfile(cf, dtype="<i2")
            n = int(raw.size // WIN)
            fr = raw[:n * WIN].reshape(n, WIN).astype(np.float64) / QSCALE
            for s in range(0, n, BATCH):
                sub = fr[s:s + BATCH]
                out[n_read + s: n_read + s + sub.shape[0]] = windowed_scores(sub, imb)
            n_read += n
        np.save(RUN / f"scores_{name}.npy", out)
        scores[name] = out

    res = {"pooled": {}, "per_snr": {}, "correlations": {}, "deltas": {}}
    for name, s in scores.items():
        res["pooled"][name] = auc_of(s, y)
        res["per_snr"][name] = {str(sn): auc_of(s[snr == sn], y[snr == sn])
                                for sn in SNR_ORDER}
    pairs = [("float", "windowed_balanced"), ("windowed_balanced",
             "windowed_imbalanced"), ("windowed_imbalanced", "q15"),
             ("float", "q15"), ("float", "windowed_imbalanced")]
    for a, b in pairs:
        res["correlations"][f"{a}_vs_{b}"] = float(
            np.corrcoef(scores[a], scores[b])[0, 1])
    base = res["pooled"]["float"]
    for name in ("windowed_balanced", "windowed_imbalanced", "q15"):
        res["deltas"][f"{name}_minus_float"] = res["pooled"][name] - base
    res["elapsed_sec"] = round(time.perf_counter() - t0, 1)
    text = json.dumps(res, indent=1)
    print(text)
    (RUN / "04_diagnostic.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
