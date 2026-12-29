# -*- coding: utf-8 -*-
"""W11 B1, V0: float64 structural golden of the NEW 400-point mixed-radix
16x25 detector. Validates that the decomposition + headroom + block-exponent
recovery + inverse (unscaled, conjugate) reproduces core.psi_alpha.

Cooley-Tukey split (n = n2*16 + n1 natural; k = k1*25 + k2 natural):
  X[k1*25+k2] = sum_n1 W16^{n1*k1} [ W400^{n1*k2} sum_n2 x[n2*16+n1] W25^{n2*k2} ]

Structure (mirrors the C design for B2):
  forward:  16x 25-pt radix-5 DFT (stride-16 gathers; headroom /5 per stage)
            -> interstage W400^{-n1*k2} (elementwise, T[i], i = n1 + 16*k2)
            -> 25x 16-pt radix-4 DFT (headroom /4 per stage; stride-25 scatter)
            net headroom /400; output in NATURAL bin order (k = k1*25 + k2).
  frac:     X * multiplier (block mantissa * 2^exp recovery)
  inverse:  unscaled (x400) conjugate two-stage transform, no headroom:
            25x 16-pt conj radix-4 -> conj interstage -> 16x 25-pt conj radix-5.
  psi:      mean(da^2 - x*d2a) over interior 80:319.

V0a: true multipliers   -> must match core.psi_alpha to ~1e-12.
V0b: quantized tables   -> reports table-quantization noise (expect ~1e-5).
"""
import json, os, re, sys
import numpy as np

sys.path.insert(0, r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments")
from common import smfteo_core as core  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
VAL = os.path.join(W11, "validation")
TABLES_DRAFT = os.path.join(W11, "tables_draft")
FROZEN = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work\frozen240.bin"

N, N1, N2 = 400, 16, 25
DT = 1.0 / 16000.0
ALPHA = 0.20
EDGE = 0.20
K = int(round(EDGE * N))

# exact twiddles (same formulas as gen_tables_v7.py, pre-quantization)
W16 = np.exp(-1j * 2.0 * np.pi * np.arange(16) / 16.0)
W25 = np.exp(-1j * 2.0 * np.pi * np.arange(25) / 25.0)
W400T = np.empty(N, dtype=complex)
for n2 in range(N2):
    for k1 in range(N1):
        W400T[n2 * N1 + k1] = np.exp(-1j * 2.0 * np.pi * ((n2 * k1) % N) / N)


def parse_table(name, n):
    txt = open(os.path.join(TABLES_DRAFT, "ftq_tables_draft.c"), encoding="utf-8").read()
    m = re.search(r"const q15_t %s\[\s*\d*\s*\]\s*=\s*\{([^}]*)\}" % name, txt)
    return np.array([int(v) for v in re.findall(r"-?\d+", m.group(1))], dtype=np.int64)


def radix4_16(x, conj=False, headroom=True):
    """16-pt radix-4 DIT DFT in place. W4 = e^{-i2pi/4} = -i (conj: +i).
    headroom=True: exact /4 after each stage (forward); False: unscaled (inverse).
    Stage 1 writes to a scratch (the two in-place layouts are entangled), so
    both stages keep natural index order."""
    w4 = -1j if not conj else 1j
    div = 4.0 if headroom else 1.0
    s = np.empty(16, dtype=complex)
    for m in range(4):                       # stage 1: stride-4 sets -> scratch
        a, b, c, d = x[m], x[m + 4], x[m + 8], x[m + 12]
        s[m]      = (a + b + c + d) / div
        s[m + 4]  = (a + w4 * b - c - w4 * d) / div
        s[m + 8]  = (a - b + c - d) / div
        s[m + 12] = (a - w4 * b - c + w4 * d) / div
    for kp in range(4):                      # stage 2: blocks {4kp .. 4kp+3}
        v = [s[4 * kp + j] for j in range(4)]
        t = [W16[(j * kp) % 16] for j in range(4)]
        if conj:
            t = [np.conj(z) for z in t]
        for kpp in range(4):
            x[kp + 4 * kpp] = sum(
                v[j] * t[j] * (w4 ** (j * kpp)) for j in range(4)) / div


def radix5_25(x, conj=False, headroom=True):
    """25-pt radix-5 DIT DFT in place. headroom=True: exact /5 per stage.
    Stage 1 writes to a scratch (in-place layouts entangled)."""
    div = 5.0 if headroom else 1.0
    s = np.empty(25, dtype=complex)
    for m in range(5):                       # stage 1: stride-5 sets -> scratch
        v = [x[m + 5 * j] for j in range(5)]
        for kp in range(5):
            acc = 0.0
            for n1 in range(5):
                tw = W25[(5 * n1 * kp) % 25]
                if conj:
                    tw = np.conj(tw)
                acc += v[n1] * tw
            s[m + 5 * kp] = acc / div
    for kp in range(5):                      # stage 2: blocks {5kp .. 5kp+4}
        v = [s[5 * kp + j] for j in range(5)]
        for kpp in range(5):
            acc = 0.0
            for n0 in range(5):
                tw = W25[(n0 * (kp + 5 * kpp)) % 25]
                if conj:
                    tw = np.conj(tw)
                acc += v[n0] * tw
            x[kp + 5 * kpp] = acc / div


def forward_mixed(x):
    """x: complex128[400] natural order -> X: complex128[400] natural bin order,
    headroom net /400 (exact)."""
    y = x.copy()
    for n1 in range(N1):                     # stage 1: 25-pt DFTs over n2
        buf = y[n1::N1].copy()
        radix5_25(buf)
        y[n1::N1] = buf
    y = y * W400T                       # interstage
    X = np.empty(N, dtype=complex)
    for k2 in range(N2):                     # stage 3: 16-pt DFTs over n1
        buf = y[N1 * k2:N1 * k2 + N1].copy()   # A'[n1][k2] at n1 + 16*k2
        radix4_16(buf)
        X[k2::N2] = buf
    return X


def inverse_mixed(X):
    """X: complex128[400] natural bin order -> x: complex128[400] natural,
    unscaled (x400), conjugate twiddles, no headroom."""
    g = np.empty(N, dtype=complex)
    for k2 in range(N2):                     # stage A: 16-pt conj DFTs over k1
        buf = X[k2::N2].copy()
        radix4_16(buf, conj=True, headroom=False)
        g[N1 * k2:N1 * k2 + N1] = buf          # B[n1][k2] at n1 + 16*k2
    g = g * np.conj(W400T)              # interstage conjugate
    x = np.empty(N, dtype=complex)
    for n1 in range(N1):                     # stage C: 25-pt conj DFTs over k2
        buf = g[n1::N1].copy()
        radix5_25(buf, conj=True, headroom=False)
        x[n1::N1] = buf
    return x


def psi_mixed(fr, m1, m2):
    """Full detector statistic on float frame fr (len 400)."""
    X = forward_mixed(fr.astype(complex))
    da = inverse_mixed(X * m1).real
    d2a = inverse_mixed(X * m2).real
    inst = da * da - fr * d2a
    return float(inst[K:N - K].mean())


def true_mult(alpha):
    omega = core._freq_angular(N, DT)
    return core._multiplier(omega, alpha)


def quant_mult(tab_re, tab_im, exp):
    m = (tab_re.astype(np.float64) + 1j * tab_im.astype(np.float64)) / 32767.0
    return m * (2.0 ** exp)


def main():
    meta = json.load(open(os.path.join(TABLES_DRAFT, "table_meta.json"), encoding="utf-8"))
    ma_re = parse_table("FTQ_MA_RE", N); ma_im = parse_table("FTQ_MA_IM", N)
    m2a_re = parse_table("FTQ_M2A_RE", N); m2a_im = parse_table("FTQ_M2A_IM", N)
    exp_ma, exp_m2a = meta["exp_ma"], meta["exp_m2a"]

    m1t = true_mult(ALPHA); m2t = true_mult(2.0 * ALPHA)
    m1q = quant_mult(ma_re, ma_im, exp_ma)
    m2q = quant_mult(m2a_re, m2a_im, exp_m2a)

    rng = np.random.default_rng(20261121)
    frames = np.fromfile(FROZEN, dtype="<i2").reshape(-1, N)
    n_frames = frames.shape[0]
    fr = frames[:n_frames].astype(np.float64) / 8192.0

    # ---- structure check: forward vs np.fft.fft / 400 ----------------------
    x0 = rng.standard_normal(N)
    X_mixed = forward_mixed(x0.astype(complex))
    X_np = np.fft.fft(x0) / 400.0
    fwd_max_abs = float(np.max(np.abs(X_mixed - X_np)))

    # ---- inverse check: round trip -----------------------------------------
    rt = inverse_mixed(X_mixed)
    rt_max_abs = float(np.max(np.abs(rt - x0)))

    # ---- psi comparisons ----------------------------------------------------
    diffs_a, diffs_b = [], []
    refs = []
    for i in range(n_frames):
        ref = core.psi_alpha(fr[i], ALPHA, dt=DT, edge_frac=EDGE)[1]
        refs.append(ref)
        diffs_a.append(psi_mixed(fr[i], m1t, m2t) - ref)
        diffs_b.append(psi_mixed(fr[i], m1q, m2q) - ref)
    refs = np.array(refs)
    da_ = np.array(diffs_a); db_ = np.array(diffs_b)
    psi_std = float(refs.std())

    result = {
        "n_frames": int(n_frames),
        "fwd_vs_numpy_max_abs": fwd_max_abs,
        "roundtrip_max_abs": rt_max_abs,
        "v0a_true_tables": {
            "max_abs_diff": float(np.max(np.abs(da_))),
            "max_abs_over_psi_std": float(np.max(np.abs(da_)) / max(psi_std, 1e-300)),
            "rms": float(np.sqrt(np.mean(da_ ** 2))),
            "pass_1e-6_rel": bool(np.max(np.abs(da_)) <= 1e-6 * max(psi_std, 1e-9)),
        },
        "v0b_quant_tables": {
            "max_abs_diff": float(np.max(np.abs(db_))),
            "max_abs_over_psi_std": float(np.max(np.abs(db_)) / max(psi_std, 1e-300)),
            "rms": float(np.sqrt(np.mean(db_ ** 2))),
        },
        "psi_std": psi_std,
        "exp_ma": exp_ma, "exp_m2a": exp_m2a,
    }
    print(json.dumps(result, indent=1))
    with open(os.path.join(VAL, "v0_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)


if __name__ == "__main__":
    main()
