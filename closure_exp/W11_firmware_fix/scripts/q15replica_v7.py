# -*- coding: utf-8 -*-
"""W11 B1: q15replica_v7 -- line-for-line Q15 mirror of the NEW 400-point
mixed-radix 16x25 detector (C design for B2), v8 wide-domain datapath, plus a
float64 Transcriber of the same arithmetic.

Datapath (v8):
  forward:  16x 25-pt radix-5 DFT (stride-16) -> interstage W400 multiply ->
            25x 16-pt radix-4 DFT, all in WIDE int32 (no per-stage headroom,
            products rounded at 2^-15); ONE end normalization to the 2^30
            spectrum scale (X' = DFT(q_val)/400 * 2^30 via (pr*83886+512)>>10,
            err 1.5e-6, <= 1.07e9 fits int32). The fine spectrum keeps the
            quantization floor 2^15 below the Q15 output scale.
  frac:     spectrum * mantissa in one COMBINED shift: prod >> (30 - exp)
            (block-exponent recovery folded into the truncation so the
            per-bin noise stays +-0.5; mantissa normalized m/2^exp; the
            exponent cancels -> da = 32768 * D^alpha x).
  inverse:  unscaled (x400), conjugate twiddles, NO headroom, NO saturation:
            int32 intermediates (butterfly products computed as 64-bit).
  psi:      term64 = da^2 - x*d2a;
            acc64 = sum(term64) = 15 * 2^30 * psi_float;
            score = sat15( round_half( (round_half(acc >> 19)) / 15 ) )
            == round( psi_float * 2048 ).

Q15 conventions (must be reproduced in C, B2):
  * mul15(a,b) = (a*b + 16384) >> 15          (round half up; 64-bit product
    in wide stages, smull on Cortex-M4)
  * forward stores saturate to [-32768, 32767]
  * W4 factor in radix-4: -1j forward / +1j conjugate (sign/swap only)
  * tables scaled by 32767; "1" entries multiply as 32767 (no skip branch)
"""
import os, re
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DRAFT = os.path.normpath(os.path.join(HERE, "..", "tables_draft", "ftq_tables_draft.c"))

N, N1, N2 = 400, 16, 25
K_EDGE, INTERIOR = 80, 240
Q15_MAX, Q15_MIN = 32767, -32768
E_MA, E_M2A = 4, 6            # from table_meta.json (asserted at load)


def _parse(name, n):
    txt = open(DRAFT, encoding="utf-8").read()
    m = re.search(r"const q15_t %s\[\s*\d*\s*\]\s*=\s*\{([^}]*)\}" % name, txt)
    vals = np.array([int(v) for v in re.findall(r"-?\d+", m.group(1))], dtype=np.int64)
    assert vals.size == n, (name, vals.size)
    return vals


W16_R, W16_I = _parse("FTQ_W16_RE", 16), _parse("FTQ_W16_IM", 16)
W25_R, W25_I = _parse("FTQ_W25_RE", 25), _parse("FTQ_W25_IM", 25)
W400_R, W400_I = _parse("FTQ_W400_RE", 400), _parse("FTQ_W400_IM", 400)
MA_R, MA_I = _parse("FTQ_MA_RE", 400), _parse("FTQ_MA_IM", 400)
M2A_R, M2A_I = _parse("FTQ_M2A_RE", 400), _parse("FTQ_M2A_IM", 400)


def sat15(x):
    return Q15_MAX if x > Q15_MAX else (Q15_MIN if x < Q15_MIN else x)


def mul15(a, b):
    """(a*b + 16384) >> 15, round half up, no saturation (64-bit product)."""
    return (a * b + 16384) >> 15


def div5(v):
    """Headroom 1/5 approx: (v * 6554 + 16384) >> 15."""
    return (v * 6554 + 16384) >> 15


def _check32(cnt, tag, *vals):
    """Audit: count int32 overflow events (must stay 0 in the wide path)."""
    for v in vals:
        if v > 2147483647 or v < -2147483648:
            cnt[tag] = cnt.get(tag, 0) + 1


# ---------------------------------------------------------------------------
# radix-4 (16-pt) -- x: list of (re, im) ints, in place, scratch inside
# wide=True: no saturation, int32 stores (inverse path)
# ---------------------------------------------------------------------------
def r4_16(x, conj, headroom, cnt=None, tag="", wide=False):
    s = [(0, 0)] * 16
    for m in range(4):
        a, b, c, d = x[m], x[m + 4], x[m + 8], x[m + 12]
        if not conj:
            mb = (b[1], -b[0]); md = (d[1], -d[0])
        else:
            mb = (-b[1], b[0]); md = (-d[1], d[0])
        y = [
            (a[0] + b[0] + c[0] + d[0], a[1] + b[1] + c[1] + d[1]),
            (a[0] + mb[0] - c[0] - md[0], a[1] + mb[1] - c[1] - md[1]),
            (a[0] - b[0] + c[0] - d[0], a[1] - b[1] + c[1] - d[1]),
            (a[0] - mb[0] - c[0] + md[0], a[1] - mb[1] - c[1] + md[1]),
        ]
        if headroom:
            y = [((v[0] + 2) >> 2, (v[1] + 2) >> 2) for v in y]
        if not wide:
            y = [(sat15(v[0]), sat15(v[1])) for v in y]
        else:
            _check32(cnt, tag + "_wide32", *(v[0] for v in y), *(v[1] for v in y))
        for kp in range(4):
            s[m + 4 * kp] = y[kp]
    for kp in range(4):
        v = [s[4 * kp + j] for j in range(4)]
        for kpp in range(4):
            acc_r, acc_i = 0, 0
            for j in range(4):
                pr, pi = v[j]
                idx = (j * kp) % 16
                tr = int(W16_R[idx]); ti = int(W16_I[idx])
                if conj:
                    ti = -ti
                qr = mul15(pr, tr) - mul15(pi, ti)
                qi = mul15(pr, ti) + mul15(pi, tr)
                w = (j * kpp) % 4
                if w == 1:
                    qr, qi = (qi, -qr) if not conj else (-qi, qr)
                elif w == 2:
                    qr, qi = -qr, -qi
                elif w == 3:
                    qr, qi = (-qi, qr) if not conj else (qi, -qr)
                acc_r += qr; acc_i += qi
            if headroom:
                acc_r = (acc_r + 2) >> 2
                acc_i = (acc_i + 2) >> 2
            if not wide:
                or_ = sat15(acc_r); oi = sat15(acc_i)
                if cnt is not None and (or_ != acc_r or oi != acc_i):
                    cnt[tag] = cnt.get(tag, 0) + 1
            else:
                or_, oi = acc_r, acc_i
                _check32(cnt, tag + "_wide32", or_, oi)
            x[kp + 4 * kpp] = (or_, oi)
    return x


# ---------------------------------------------------------------------------
# radix-5 (25-pt)
# ---------------------------------------------------------------------------
def r5_25(x, conj, headroom, cnt=None, tag="", wide=False):
    s = [(0, 0)] * 25
    for m in range(5):
        v = [x[m + 5 * j] for j in range(5)]
        for kp in range(5):
            acc_r, acc_i = 0, 0
            for j in range(5):
                idx = (5 * j * kp) % 25
                tr = int(W25_R[idx]); ti = int(W25_I[idx])
                if conj:
                    ti = -ti
                acc_r += mul15(v[j][0], tr) - mul15(v[j][1], ti)
                acc_i += mul15(v[j][0], ti) + mul15(v[j][1], tr)
            if headroom:
                acc_r = div5(acc_r); acc_i = div5(acc_i)
            if not wide:
                or_ = sat15(acc_r); oi = sat15(acc_i)
                if cnt is not None and (or_ != acc_r or oi != acc_i):
                    cnt[tag] = cnt.get(tag, 0) + 1
            else:
                or_, oi = acc_r, acc_i
                _check32(cnt, tag + "_wide32", or_, oi)
            s[m + 5 * kp] = (or_, oi)
    for kp in range(5):
        v = [s[5 * kp + j] for j in range(5)]
        for kpp in range(5):
            acc_r, acc_i = 0, 0
            for j in range(5):
                idx = (j * (kp + 5 * kpp)) % 25
                tr = int(W25_R[idx]); ti = int(W25_I[idx])
                if conj:
                    ti = -ti
                acc_r += mul15(v[j][0], tr) - mul15(v[j][1], ti)
                acc_i += mul15(v[j][0], ti) + mul15(v[j][1], tr)
            if headroom:
                acc_r = div5(acc_r); acc_i = div5(acc_i)
            if not wide:
                or_ = sat15(acc_r); oi = sat15(acc_i)
                if cnt is not None and (or_ != acc_r or oi != acc_i):
                    cnt[tag] = cnt.get(tag, 0) + 1
            else:
                or_, oi = acc_r, acc_i
                _check32(cnt, tag + "_wide32", or_, oi)
            x[kp + 5 * kpp] = (or_, oi)
    return x


# ---------------------------------------------------------------------------
# mixed-radix 400-pt transforms
# ---------------------------------------------------------------------------
def fwd_mixed(y, cnt=None, tag=""):
    """y: list of 400 (re,im) ints -> X: natural bin order. WIDE int32 stages,
    single end normalization /400, sat Q15."""
    for n1 in range(N1):
        buf = [y[n1 + N1 * n2] for n2 in range(N2)]
        r5_25(buf, False, False, cnt, tag, wide=True)
        for n2 in range(N2):
            y[n1 + N1 * n2] = buf[n2]
    for i in range(N):
        pr, pi = y[i]
        qr = mul15(pr, int(W400_R[i])) - mul15(pi, int(W400_I[i]))
        qi = mul15(pr, int(W400_I[i])) + mul15(pi, int(W400_R[i]))
        _check32(cnt, tag + "_wide32", qr, qi)
        y[i] = (qr, qi)
    X = [(0, 0)] * N
    for k2 in range(N2):
        buf = [y[N1 * k2 + n1] for n1 in range(N1)]
        r4_16(buf, False, False, cnt, tag, wide=True)
        for k1 in range(N1):
            X[k2 + N2 * k1] = buf[k1]
    # end normalization to the 2^30 spectrum scale:
    #   X' = (pr * 83886 + 512) >> 10  (83886/1024 = 2^30/(32768*400))
    for i in range(N):
        pr, pi = X[i]
        qr = (pr * 83886 + 512) >> 10
        qi = (pi * 83886 + 512) >> 10
        _check32(cnt, tag + "_spec", qr, qi)
        X[i] = (qr, qi)
    return X


def inv_mixed(X, cnt=None, tag=""):
    """X: natural bin order -> x: natural order, unscaled, conj twiddles,
    WIDE int32 datapath (no saturation)."""
    g = [(0, 0)] * N
    for k2 in range(N2):
        buf = [X[k2 + N2 * k1] for k1 in range(N1)]
        r4_16(buf, True, False, cnt, tag, wide=True)
        for n1 in range(N1):
            g[N1 * k2 + n1] = buf[n1]
    for i in range(N):
        pr, pi = g[i]
        qr = mul15(pr, int(W400_R[i])) - mul15(pi, -int(W400_I[i]))
        qi = mul15(pr, -int(W400_I[i])) + mul15(pi, int(W400_R[i]))
        _check32(cnt, tag + "_wide32", qr, qi)
        g[i] = (qr, qi)
    x = [(0, 0)] * N
    for n1 in range(N1):
        buf = [g[n1 + N1 * k2] for k2 in range(N2)]
        r5_25(buf, True, False, cnt, tag, wide=True)
        for n2 in range(N2):
            x[n1 + N1 * n2] = buf[n2]
    return x


# ---------------------------------------------------------------------------
# detector (mirror of ftq_detect_frame)
# ---------------------------------------------------------------------------
class Detector:
    def __init__(self, counters=None):
        self.cnt = counters if counters is not None else {}

    def _frac(self, spec, mre, mim, E, tag):
        work = [(0, 0)] * N
        sh = 30 - E
        rnd = 1 << (sh - 1)
        for i in range(N):
            pr, pi = spec[i]
            prd_r = pr * int(mre[i]) - pi * int(mim[i])
            prd_i = pr * int(mim[i]) + pi * int(mre[i])
            qr = (prd_r + rnd) >> sh
            qi = (prd_i + rnd) >> sh
            _check32(self.cnt, "mult_" + tag, qr, qi)
            work[i] = (qr, qi)
        t = inv_mixed(work, self.cnt, "inv_" + tag)
        return [t[i][0] for i in range(N)]

    def detect(self, frame):
        spec = [(int(v), 0) for v in frame]
        X = fwd_mixed(spec, self.cnt, "fwd")
        da = self._frac(X, MA_R, MA_I, E_MA, "ma")
        d2a = self._frac(X, M2A_R, M2A_I, E_M2A, "m2a")
        acc = 0
        for i in range(K_EDGE, N - K_EDGE):
            term = da[i] * da[i] - int(frame[i]) * d2a[i]
            acc += term
        # acc = 15 * 2^30 * psi_float; score = round(psi_float*2048)
        #     = round(acc / (15 * 2^19))
        s1 = (acc + (1 << 18)) >> 19
        rnd = 7 if s1 >= 0 else -7
        score = int((s1 + rnd) / 15)              # C truncation toward zero
        out = sat15(score)
        if out != score:
            self.cnt["output"] = self.cnt.get("output", 0) + 1
        return out


# ---------------------------------------------------------------------------
# float64 transcription of the same datapath (Q15-unit floats, floor/clip at
# the same places) -- cross-check target for the Q15 mirror.
# ---------------------------------------------------------------------------
class Transcriber:
    def __init__(self):
        self.cnt = {}

    @staticmethod
    def mul15t(a, b):
        return np.floor((a * b + 16384.0) / 32768.0)

    @staticmethod
    def sat15t(v):
        return float(max(Q15_MIN, min(Q15_MAX, v)))

    def r4_16t(self, x, conj, headroom, wide=False):
        s = [(0.0, 0.0)] * 16
        for m in range(4):
            a, b, c, d = x[m], x[m + 4], x[m + 8], x[m + 12]
            if not conj:
                mb = (b[1], -b[0]); md = (d[1], -d[0])
            else:
                mb = (-b[1], b[0]); md = (-d[1], d[0])
            y = [
                (a[0] + b[0] + c[0] + d[0], a[1] + b[1] + c[1] + d[1]),
                (a[0] + mb[0] - c[0] - md[0], a[1] + mb[1] - c[1] - md[1]),
                (a[0] - b[0] + c[0] - d[0], a[1] - b[1] + c[1] - d[1]),
                (a[0] - mb[0] - c[0] + md[0], a[1] - mb[1] - c[1] + md[1]),
            ]
            if headroom:
                y = [(np.floor((v[0] + 2.0) / 4.0), np.floor((v[1] + 2.0) / 4.0))
                     for v in y]
            if not wide:
                y = [(self.sat15t(v[0]), self.sat15t(v[1])) for v in y]
            for kp in range(4):
                s[m + 4 * kp] = y[kp]
        for kp in range(4):
            v = [s[4 * kp + j] for j in range(4)]
            for kpp in range(4):
                acc_r, acc_i = 0.0, 0.0
                for j in range(4):
                    pr, pi = v[j]
                    idx = (j * kp) % 16
                    tr = float(W16_R[idx]); ti = float(W16_I[idx])
                    if conj:
                        ti = -ti
                    qr = self.mul15t(pr, tr) - self.mul15t(pi, ti)
                    qi = self.mul15t(pr, ti) + self.mul15t(pi, tr)
                    w = (j * kpp) % 4
                    if w == 1:
                        qr, qi = (qi, -qr) if not conj else (-qi, qr)
                    elif w == 2:
                        qr, qi = -qr, -qi
                    elif w == 3:
                        qr, qi = (-qi, qr) if not conj else (qi, -qr)
                    acc_r += qr; acc_i += qi
                if headroom:
                    acc_r = np.floor((acc_r + 2.0) / 4.0)
                    acc_i = np.floor((acc_i + 2.0) / 4.0)
                if not wide:
                    acc_r = self.sat15t(acc_r); acc_i = self.sat15t(acc_i)
                x[kp + 4 * kpp] = (acc_r, acc_i)
        return x

    def r5_25t(self, x, conj, headroom, wide=False):
        s = [(0.0, 0.0)] * 25
        for m in range(5):
            v = [x[m + 5 * j] for j in range(5)]
            for kp in range(5):
                acc_r, acc_i = 0.0, 0.0
                for j in range(5):
                    idx = (5 * j * kp) % 25
                    tr = float(W25_R[idx]); ti = float(W25_I[idx])
                    if conj:
                        ti = -ti
                    acc_r += self.mul15t(v[j][0], tr) - self.mul15t(v[j][1], ti)
                    acc_i += self.mul15t(v[j][0], ti) + self.mul15t(v[j][1], tr)
                if headroom:
                    acc_r = np.floor((acc_r * 6554.0 + 16384.0) / 32768.0)
                    acc_i = np.floor((acc_i * 6554.0 + 16384.0) / 32768.0)
                if not wide:
                    acc_r = self.sat15t(acc_r); acc_i = self.sat15t(acc_i)
                s[m + 5 * kp] = (acc_r, acc_i)
        for kp in range(5):
            v = [s[5 * kp + j] for j in range(5)]
            for kpp in range(5):
                acc_r, acc_i = 0.0, 0.0
                for j in range(5):
                    idx = (j * (kp + 5 * kpp)) % 25
                    tr = float(W25_R[idx]); ti = float(W25_I[idx])
                    if conj:
                        ti = -ti
                    acc_r += self.mul15t(v[j][0], tr) - self.mul15t(v[j][1], ti)
                    acc_i += self.mul15t(v[j][0], ti) + self.mul15t(v[j][1], tr)
                if headroom:
                    acc_r = np.floor((acc_r * 6554.0 + 16384.0) / 32768.0)
                    acc_i = np.floor((acc_i * 6554.0 + 16384.0) / 32768.0)
                if not wide:
                    acc_r = self.sat15t(acc_r); acc_i = self.sat15t(acc_i)
                x[kp + 5 * kpp] = (acc_r, acc_i)
        return x

    def fwd_mixedt(self, y):
        for n1 in range(N1):
            buf = [y[n1 + N1 * n2] for n2 in range(N2)]
            self.r5_25t(buf, False, False, wide=True)
            for n2 in range(N2):
                y[n1 + N1 * n2] = buf[n2]
        for i in range(N):
            pr, pi = y[i]
            qr = self.mul15t(pr, float(W400_R[i])) - self.mul15t(pi, float(W400_I[i]))
            qi = self.mul15t(pr, float(W400_I[i])) + self.mul15t(pi, float(W400_R[i]))
            y[i] = (qr, qi)
        X = [(0.0, 0.0)] * N
        for k2 in range(N2):
            buf = [y[N1 * k2 + n1] for n1 in range(N1)]
            self.r4_16t(buf, False, False, wide=True)
            for k1 in range(N1):
                X[k2 + N2 * k1] = buf[k1]
        for i in range(N):
            pr, pi = X[i]
            qr = np.floor((pr * 83886.0 + 512.0) / 1024.0)
            qi = np.floor((pi * 83886.0 + 512.0) / 1024.0)
            X[i] = (qr, qi)
        return X

    def inv_mixedt(self, X):
        g = [(0.0, 0.0)] * N
        for k2 in range(N2):
            buf = [X[k2 + N2 * k1] for k1 in range(N1)]
            self.r4_16t(buf, True, False, wide=True)
            for n1 in range(N1):
                g[N1 * k2 + n1] = buf[n1]
        for i in range(N):
            pr, pi = g[i]
            qr = self.mul15t(pr, float(W400_R[i])) - self.mul15t(pi, -float(W400_I[i]))
            qi = self.mul15t(pr, -float(W400_I[i])) + self.mul15t(pi, float(W400_R[i]))
            g[i] = (qr, qi)
        x = [(0.0, 0.0)] * N
        for n1 in range(N1):
            buf = [g[n1 + N1 * k2] for k2 in range(N2)]
            self.r5_25t(buf, True, False, wide=True)
            for n2 in range(N2):
                x[n1 + N1 * n2] = buf[n2]
        return x

    def _fract(self, spec, mre, mim, E):
        work = [(0.0, 0.0)] * N
        sh = 30 - E
        rnd = float(1 << (sh - 1))
        den = float(1 << sh)
        for i in range(N):
            pr, pi = spec[i]
            prd_r = pr * float(mre[i]) - pi * float(mim[i])
            prd_i = pr * float(mim[i]) + pi * float(mre[i])
            qr = np.floor((prd_r + rnd) / den)
            qi = np.floor((prd_i + rnd) / den)
            work[i] = (qr, qi)
        t = self.inv_mixedt(work)
        return [t[i][0] for i in range(N)]

    def detect(self, frame):
        spec = [(float(v), 0.0) for v in frame]
        X = self.fwd_mixedt(spec)
        da = self._fract(X, MA_R, MA_I, E_MA)
        d2a = self._fract(X, M2A_R, M2A_I, E_M2A)
        acc = 0.0
        for i in range(K_EDGE, N - K_EDGE):
            acc += da[i] * da[i] - float(frame[i]) * d2a[i]
        s1 = np.floor((acc + float(1 << 18)) / float(1 << 19))
        rnd = 7.0 if s1 >= 0 else -7.0
        score = np.trunc((s1 + rnd) / 15.0)
        return self.sat15t(score)
