# -*- coding: utf-8 -*-
"""04b: validate the float64 transcription of the firmware algorithm against
the mirror psi on sample frames (both FFT conventions), then pick the right one."""
import os, sys, pathlib
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import numpy as np

RUN = pathlib.Path(__file__).resolve().parent
W6WORK = RUN.parent
SRC = W6WORK.parent / "src"
sys.path.insert(0, str(SRC))
import q15replica as Q  # noqa: E402

WIN = 400
NFFT = 512
K = 80
QSCALE = 8192.0
HANN = Q.TABLES["FTQ_WIN"].astype(np.float64) / 32767.0
MA = (Q.TABLES["FTQ_MA_RE"].astype(np.float64)
      + 1j * Q.TABLES["FTQ_MA_IM"].astype(np.float64)) / 32767.0
M2A = (Q.TABLES["FTQ_M2A_RE"].astype(np.float64)
       + 1j * Q.TABLES["FTQ_M2A_IM"].astype(np.float64)) / 32767.0


def model(frame, forward_fft, inverse_fft):
    x = frame.astype(np.float64) / QSCALE
    xw = np.pad(x * HANN, (0, NFFT - WIN))
    X = forward_fft(xw)
    da = np.real_if_close(inverse_fft(X * MA)).real * (2.0 ** 4)  # headroom 1/512
    d2a = np.real_if_close(inverse_fft(X * M2A)).real * (2.0 ** 6)
    inst = da[K:WIN - K] ** 2 - x[K:WIN - K] * d2a[K:WIN - K]
    return inst.mean()


det = Q.Detector()
rng = np.random.default_rng(7)
raw1 = np.fromfile(W6WORK / "frames_chunk_1.bin", dtype="<i2").reshape(-1, WIN)
rows = np.sort(rng.choice(len(raw1), 30, replace=False))
frames = raw1[rows]

mir = np.array([det.detect(fr.tolist())[0] for fr in frames], dtype=float)

variants = {
    "fft_then_ifft": (np.fft.fft, np.fft.ifft),
    "ifft_then_fft": (np.fft.ifft, np.fft.fft),
    "fft_then_fft": (np.fft.fft, np.fft.fft),
}
for name, (fw, inv) in variants.items():
    vals = np.array([model(fr, fw, inv) for fr in frames])
    corr = float(np.corrcoef(vals, mir)[0, 1])
    # regression slope (mir ~ a*vals + b)
    a, b = np.polyfit(vals, mir, 1)
    print(f"{name:>15}: corr(model,mirror)={corr:+.4f}  slope={a:+.6g}  "
          f"intercept={b:+.4g}")
