# -*- coding: utf-8 -*-
"""Line-for-line Python mirror of the shipped Cortex-M4 fixed-point detector
(firmware/ftq_detector.c, sha256 43c0cdf6...). Q15 signed 16-bit arithmetic.

The mirror is transcribed from the shipped C source; the tables are parsed
directly from ftq_tables.c so the mirror cannot drift from the firmware ROM.

Instrumentation (G10 saturation audit):
  counters[stage]          : number of sat_q15 clamps at that stage
  clamp_frames[stage]      : number of frames with >=1 clamp there
  max_ratio[stage]          : max |pre-clamp value|/32767 observed
  no_sat lane              : skips the q15 clamp (keeps the wider value);
                             decision difference against the saturated lane is
                             reported by the caller.
"""
import re, os
import numpy as np

N_WIN = 400
N_PAD = 112
N_INTERIOR = 240
N_FFT = 512
EDGE_FRAC = 0.20
K_EDGE = int(EDGE_FRAC * N_WIN)          # 80
INTERIOR = N_WIN - 2 * K_EDGE            # 240
Q15_MAX = 32767
Q15_MIN = -32768

FIRM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware")


def sat_q15(x):
    if x > Q15_MAX:
        return Q15_MAX, True
    if x < Q15_MIN:
        return Q15_MIN, True
    return x, False


def q15_mul(a, b):
    prod = int(a) * int(b)
    prod += 16384
    return prod >> 15


def _parse_tables():
    txt = open(os.path.join(FIRM, "ftq_tables.c"), encoding="utf-8").read()
    out = {}
    for name in ["FTQ_WIN", "FTQ_TW_COS", "FTQ_TW_SIN",
                 "FTQ_MA_RE", "FTQ_MA_IM", "FTQ_M2A_RE", "FTQ_M2A_IM"]:
        m = re.search(r"const q15_t %s\[\s*\d*\s*\]\s*=\s*\{([^}]*)\}" % name, txt)
        vals = [int(v) for v in re.findall(r"-?\d+", m.group(1))]
        out[name] = np.array(vals, dtype=np.int64)
    return out


TABLES = _parse_tables()


def _bitrev(x, n):
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            xi = x[i].copy()
            x[i] = x[j]
            x[j] = xi


def _fft(spec, inverse, counters=None, prefix="", max_ratio=None,
         clamp_frames=None, report_frames=False):
    """Mirror of ftq_fft. spec: int64 array shape (512,2)."""
    n = N_FFT
    _bitrev(spec, n)
    cos = TABLES["FTQ_TW_COS"]
    sin = TABLES["FTQ_TW_SIN"]
    tag = prefix + "fft_" + ("inv" if inverse else "fwd")
    stage = 2
    while stage <= n:
        half = stage >> 1
        step = n // stage
        for k in range(0, n, stage):
            for j in range(half):
                tw = (j * step) & (n // 2 - 1)
                if inverse:
                    tw = (-tw) & (n // 2 - 1)
                cw = int(cos[tw])
                sw = int(-sin[tw]) if inverse else int(sin[tw])
                u_re, u_im = spec[k + j]
                vr, vi = spec[k + j + half]
                wr = (cw * vr - sw * vi) >> 15
                wi = (cw * vi + sw * vr) >> 15

                def clamp(v):
                    if counters is not None:
                        if max_ratio is not None:
                            max_ratio[tag] = max(max_ratio.get(tag, 0), abs(v) / 32767.0)
                    v2, cl = sat_q15(v)
                    if cl:
                        counters[tag] = counters.get(tag, 0) + 1
                        if clamp_frames is not None:
                            clamp_frames[tag] = True
                    return v2

                spec[k + j] = [clamp(u_re + wr), clamp(u_im + wi)]
                spec[k + j + half] = [clamp(u_re - wr), clamp(u_im - wi)]
        if not inverse:
            for k in range(n):
                spec[k][0] >>= 1
                spec[k][1] >>= 1
        stage <<= 1
    return spec


class Detector:
    """Mirror of ftq_detect_frame. b_hat/tau are deployment slots (0 in skeleton)."""

    def __init__(self, b_hat_q15=0, tau_q15=0, counters=None, max_ratio=None,
                 clamp_frames=None, no_sat=False, exp_ma=4, exp_m2a=6):
        self.b_hat = b_hat_q15
        self.tau = tau_q15
        self.counters = counters if counters is not None else {}
        self.max_ratio = max_ratio if max_ratio is not None else {}
        self.clamp_frames = clamp_frames if clamp_frames is not None else {}
        self.no_sat = no_sat
        self.exp_ma = exp_ma
        self.exp_m2a = exp_m2a

    def detect(self, frame_in):
        frame = np.array(frame_in, dtype=np.int64)
        win = TABLES["FTQ_WIN"]
        spec = np.zeros((N_FFT, 2), dtype=np.int64)
        for i in range(N_WIN):
            spec[i] = [q15_mul(frame[i], int(win[i])), 0]
        spec[N_WIN:N_FFT] = 0

        _fft(spec, False, self.counters, "", self.max_ratio, self.clamp_frames)

        da = self._frac(spec, TABLES["FTQ_MA_RE"], TABLES["FTQ_MA_IM"],
                        self.exp_ma, "ma")
        d2a = self._frac(spec, TABLES["FTQ_M2A_RE"], TABLES["FTQ_M2A_IM"],
                         self.exp_m2a, "m2a")

        psi_acc = 0
        for i in range(K_EDGE, N_WIN - K_EDGE):
            da_q30 = da[i] * da[i]
            xd2a = frame[i] * d2a[i]
            psi_acc += (da_q30 - xd2a) >> 15

        psi_raw = int(psi_acc / INTERIOR)  # C truncation toward zero
        if self.no_sat:
            psi = psi_raw
            cl = False
        else:
            psi, cl = sat_q15(psi_raw)
            if cl:
                self.counters["output"] = self.counters.get("output", 0) + 1
                self.clamp_frames["output"] = True
            self.max_ratio["output"] = max(self.max_ratio.get("output", 0),
                                           abs(psi_raw) / 32767.0)
        z = psi - self.b_hat
        fire = 1 if z > self.tau else 0
        return int(psi), int(z), fire, int(psi_acc)

    def _frac(self, spec, mre, mim, exp, tag):
        work = spec.copy()
        out = np.zeros(N_FFT, dtype=np.int64)
        key = "mult_" + tag
        for i in range(N_FFT):
            re, im = spec[i]
            re31 = (re * mre[i] - im * mim[i]) >> 15
            im31 = (re * mim[i] + im * mre[i]) >> 15
            if exp > 0:
                re31 <<= exp
                im31 <<= exp
            if self.no_sat:
                work[i] = [re31, im31]
            else:
                self.max_ratio[key] = max(
                    self.max_ratio.get(key, 0),
                    abs(re31) / 32767.0, abs(im31) / 32767.0)
                re_s, cl1 = sat_q15(re31)
                im_s, cl2 = sat_q15(im31)
                if cl1 or cl2:
                    self.counters[key] = self.counters.get(key, 0) + 1
                    self.clamp_frames[key] = True
                work[i] = [re_s, im_s]
        _fft(work, True, self.counters, "", self.max_ratio, self.clamp_frames)
        for i in range(N_FFT):
            out[i] = work[i][0]
        return out
