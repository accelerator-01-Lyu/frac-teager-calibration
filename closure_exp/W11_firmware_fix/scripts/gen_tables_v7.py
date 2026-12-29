# -*- coding: utf-8 -*-
"""W11 firmware fix, B1: table generator for the 400-point mixed-radix 16x25
detector (draft tables only -- writes into tables_draft/, firmware/ untouched).

Design (approved in Phase A, corrected output order):
  * Cooley-Tukey N = 16 x 25: input  n = n2*16 + n1  (natural 0..399),
    output k = k1*25 + k2  (k1 in 0..15, k2 in 0..24).
  * Forward:  16x 25-pt radix-5 DFT (stride-16) -> interstage W400^{-n1*k2}
              -> 25x 16-pt radix-4 DFT (stride-25 scatter), headroom /4 per
              radix-4 stage and /5 per radix-5 stage (net /400);
              inverse unscaled (x400), conjugate twiddles.
  * Multiplier ROM: (i*w)^alpha, alpha = 0.20 / 0.40 on the 400-bin grid
    w = 2*pi*fftfreq(400, dt), stored in TRANSFORM OUTPUT ORDER k1*25+k2,
    peak-normalized Q15 mantissa m/2^exp + one block exponent per table;
    ftq_frac_deriv recovers the exponent with << exp in the wide int32 lane.

Tables emitted (all const q15_t, same format as shipped ftq_tables.c):
  FTQ_W16_RE/IM [16]      e^{-i2pi k/16},   k = 0..15
  FTQ_W25_RE/IM [25]      e^{-i2pi k/25},   k = 0..24
  FTQ_W400_RE/IM [400]    e^{-i2pi (n1*k2 mod 400)/400}, index i = n1 + 16*k2
                           (n1 = i mod 16, k2 = i div 16); inverse uses conj(T)
  FTQ_MA_RE/IM  [400]     (i w)^0.20 mantissa, order k1*25+k2, exp in meta
  FTQ_M2A_RE/IM [400]     (i w)^0.40 mantissa, order k1*25+k2, exp in meta
"""
import hashlib, json, math, os, sys
import numpy as np

sys.path.insert(0, r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments")
from common import smfteo_core as core  # noqa: E402  (read-only reference)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.normpath(os.path.join(HERE, "..", "tables_draft"))
N, N1, N2 = 400, 16, 25
DT = 1.0 / 16000.0
ALPHA = 0.20
Q15_MAX, Q15_MIN = 32767, -32768


def q15(v):
    return max(Q15_MIN, min(Q15_MAX, int(round(v))))


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Multiplier tables on the 400-bin grid, in transform output order k1*25+k2
# ---------------------------------------------------------------------------
omega = core._freq_angular(N, DT)                    # natural bin order
M1 = core._multiplier(omega, ALPHA)
M2 = core._multiplier(omega, 2.0 * ALPHA)
perm = np.array([k1 * N2 + k2 for k1 in range(N1) for k2 in range(N2)])
assert sorted(perm.tolist()) == list(range(N)), "perm must be a permutation"
M1o = M1[perm]                                       # order k1*25+k2
M2o = M2[perm]


def block_quant(M):
    """Peak-normalized Q15 mantissa m/2^exp + block exponent (v6 rule):
    p = max(|Re|, |Im|), exp = round(log2 p), bumped while any bin rails.
    The detector recovers the magnitude with << exp in the wide int32 lane."""
    p = float(max(np.max(np.abs(M.real)), np.max(np.abs(M.imag))))
    if p <= 0:
        return [0] * M.size, [0] * M.size, 0, p
    exp = int(round(math.log2(p)))

    def rails(e):
        sc = 32767.0 / (2.0 ** e)
        return int((np.abs(np.round(M.real * sc)) >= 32767).sum()
                   + (np.abs(np.round(M.imag * sc)) >= 32767).sum())

    while rails(exp) > 0 and exp < 12:
        exp += 1
    sc = 32767.0 / (2.0 ** exp)
    re = [q15(v) for v in (M.real * sc)]
    im = [q15(v) for v in (M.imag * sc)]
    return re, im, exp, p

ma_re, ma_im, exp_ma, peak_ma = block_quant(M1o)
m2a_re, m2a_im, exp_m2a, peak_m2a = block_quant(M2o)

# ---------------------------------------------------------------------------
# Twiddle tables
# ---------------------------------------------------------------------------
w16 = np.exp(-1j * 2.0 * np.pi * np.arange(16) / 16.0)
w25 = np.exp(-1j * 2.0 * np.pi * np.arange(25) / 25.0)
w400 = np.empty(400, dtype=complex)                  # index n1 + 16*k2
for k2 in range(N2):
    for n1 in range(N1):
        w400[n1 + N1 * k2] = np.exp(-1j * 2.0 * np.pi * ((n1 * k2) % N) / N)

tables = {
    "FTQ_W16_RE": [q15(v * 32767.0) for v in w16.real],
    "FTQ_W16_IM": [q15(v * 32767.0) for v in w16.imag],
    "FTQ_W25_RE": [q15(v * 32767.0) for v in w25.real],
    "FTQ_W25_IM": [q15(v * 32767.0) for v in w25.imag],
    "FTQ_W400_RE": [q15(v * 32767.0) for v in w400.real],
    "FTQ_W400_IM": [q15(v * 32767.0) for v in w400.imag],
    "FTQ_MA_RE": ma_re, "FTQ_MA_IM": ma_im,
    "FTQ_M2A_RE": m2a_re, "FTQ_M2A_IM": m2a_im,
}

body = (
    "/* AUTO-GENERATED v9 (W11 B1 draft): 400-point mixed-radix 16x25 tables.\n"
    " * Twiddles e^{-i2pi k/M} Q15 (scale 32767). FTQ_W400 index i = n1 + 16*k2.\n"
    " * Multiplier mantissas in TRANSFORM OUTPUT ORDER k1*25+k2, normalized\n"
    " * m/2^exp; ftq_frac_deriv recovers the magnitude with << FTQ_MA_EXP=%d /\n"
    " * FTQ_M2A_EXP=%d in the wide int32 lane.\n"
    " * No window table (reference detector is unwindowed).\n"
    " */\n#include \"ftq_fixed.h\"\n\n" % (exp_ma, exp_m2a)
)


def emit(name, vals):
    lines = [f"const q15_t {name}[{len(vals)}] = {{"]
    for i in range(0, len(vals), 8):
        lines.append("    " + ", ".join(str(v) for v in vals[i:i + 8]) + ",")
    lines.append("};\n")
    return "\n".join(lines)


for name, vals in tables.items():
    body += emit(name, vals) + "\n"

out_c = os.path.join(OUT_DIR, "ftq_tables_draft.c")
with open(out_c, "w", encoding="utf-8") as f:
    f.write(body)

meta = {
    "generator": "gen_tables_v7.py",
    "N": N, "N1": N1, "N2": N2,
    "transform_output_order": "k1*25+k2 (k1 in 0..15, k2 in 0..24)",
    "interstage_index": "i = n1 + 16*k2 (n1 = i mod 16, k2 = i div 16), "
                        "value exp(-i2pi*(n1*k2 mod 400)/400); "
                        "forward applies T[i], inverse applies conj(T[i])",
    "twiddle_scale": 32767,
    "exp_ma": exp_ma, "exp_m2a": exp_m2a,
    "normalization": "mantissa = m/2^exp; detector applies << exp (wide int32)",
    "peak_ma": peak_ma, "peak_m2a": peak_m2a,
    "ma_mantissa_peak": max(max(abs(v) for v in ma_re), max(abs(v) for v in ma_im)),
    "m2a_mantissa_peak": max(max(abs(v) for v in m2a_re), max(abs(v) for v in m2a_im)),
    "perm": perm.tolist(),
    "draft_c_sha256": sha256_text(body),
    "sizes": {k: len(v) for k, v in tables.items()},
    "rom_bytes": sum(len(v) * 2 for v in tables.values()),
}
out_j = os.path.join(OUT_DIR, "table_meta.json")
with open(out_j, "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=1)
print(json.dumps(meta, indent=1))
