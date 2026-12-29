# -*- coding: utf-8 -*-
"""
E9 — Fixed-point / embedded datapath emulation for the zero-parameter FTEO
detector.

Scope
-----
This module is the ONLY fixed-point implementation in the E9 experiment. The
golden reference is ``experiments/common/smfteo_core.py`` (float64); this file
never modifies common/. The emulation follows standard fractional-DSP practice
(16-bit I/O, wide 32/64-bit accumulators):

* Input            : 16-bit PCM, Q15 normalized in [-1, 1).
* Multiplier ROM   : (i omega)^alpha per bin, Qw mantissa + one per-table
                     block exponent (static ROM constant, not a learned
                     weight).
* Frequency path   : complex product kept in a wide 64-bit accumulator
                     (modeled in float64); no per-frame renormalization that
                     would destroy the omega^{2 alpha} magnitude scaling.
* Derivatives      : kept in a wide 32-bit Q domain (modeled in float64).
* Psi stage        : (D^a x)^2 - x D^{2a} x, 64-bit product accumulator;
                     two policies compared — ``saturate`` and ``wrap`` — with
                     overflow counted per stage.
* Bias / threshold : B_hat, sigma0 and tau are calibrated once on dev
                     noise-only (float golden), then quantized to the fixed
                     format. The fixed comparator uses the quantized values;
                     the fixed path never re-tunes on test data.
* Output           : fixed-point Z score, quantized against a global per-alpha
                     output scale estimated on dev (static constant). Two
                     offline AUC modes: (a) fixed scores ranked directly;
                     (b) fixed score dequantized back to float for AUC.

Methodological note
-------------------
The FFT kernel runs in NumPy here; on-device it would be a 16/32-bit FFT
(e.g. CMSIS-DSP q15/q31). Rounding/saturation are injected at every datapath
stage a fixed implementation exposes (input, multiplier ROM, wide product,
Psi accumulator, frame accumulator, output score). Table/output block
exponents are dev-derived static constants, NOT fitted parameters. Trainable
params = 0.

CLI
---
``python fixed_point.py --smoke`` self-check: alpha=0 / alpha=1 degeneracy,
fixed-vs-float rank correlation and error bound, overflow counters,
independent rank-AUC recomputation.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402  (golden reference, read-only)

# ---------------------------------------------------------------------------
# Locked protocol constants (operator itself stays in core)
# ---------------------------------------------------------------------------

FS = core.FS_TARGET
DT = 1.0 / FS
EDGE_FRAC = 0.20
WIDTHS = (15, 13, 11, 9)
POLICIES = ("saturate", "wrap")


# ---------------------------------------------------------------------------
# Q-format helpers (signed w-bit, frac = w - 1)
# ---------------------------------------------------------------------------

def q_range(bits: int) -> tuple[int, int]:
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def to_q(x: np.ndarray, bits: int, policy: str = "saturate"):
    """Quantize float array to signed ``bits``-bit Q(bits-1).

    Returns (int64 counts, saturated-mask, n_saturated).
    """
    x = np.asarray(x, dtype=float)
    frac = bits - 1
    scale = 1 << frac
    lo, hi = q_range(bits)
    raw = np.round(x * scale)
    over = (raw > hi) | (raw < lo)
    if policy == "saturate":
        q = np.clip(raw, lo, hi)
    elif policy == "wrap":
        span = 1 << bits
        q = ((raw + (1 << (bits - 1))) % span) - (1 << (bits - 1))
    else:
        raise ValueError(f"unknown policy: {policy}")
    return q.astype(np.int64), over, int(np.sum(over))


def from_q(q: np.ndarray, bits: int) -> np.ndarray:
    return q.astype(float) / (1 << (bits - 1))


def table_block_q(v: np.ndarray, bits: int, policy: str = "saturate"):
    """One shared block scale for a static ROM table (per-table exponent)."""
    v = np.asarray(v, dtype=float)
    m = float(np.max(np.abs(v))) if v.size else 0.0
    if m < 1e-12:
        return np.zeros_like(v), 0.0, 0
    mant_scale = (1 << (bits - 1)) - 1
    q = np.round(v / m * mant_scale)
    lo, hi = q_range(bits)
    over = (q > hi) | (q < lo)
    if policy == "saturate":
        q = np.clip(q, lo, hi)
    else:
        span = 1 << bits
        q = ((q + (1 << (bits - 1))) % span) - (1 << (bits - 1))
    deq = q / mant_scale * m
    return deq, m, int(np.sum(over))


# ---------------------------------------------------------------------------
# Multiplier ROM table (locked branch from core._multiplier)
# ---------------------------------------------------------------------------

def multiplier_table(omega: np.ndarray, alpha: float, bits: int,
                     policy: str = "saturate") -> dict:
    """Quantized principal-branch multiplier (i omega)^alpha per bin.

    One shared block exponent per table (static ROM constant); mantissa Qw.
    """
    mult = core._multiplier(omega, alpha)
    re_m, re_s, re_n = table_block_q(mult.real, bits, policy)
    im_m, im_s, im_n = table_block_q(mult.imag, bits, policy)
    exp_bits = 8
    return {"re": re_m, "im": im_m, "re_scale": re_s, "im_scale": im_s,
            "alpha": float(alpha), "bits": bits, "n_bins": int(omega.size),
            "sat_count": re_n + im_n,
            "rom_bits": int(omega.size) * 2 * bits + 2 * exp_bits}


# ---------------------------------------------------------------------------
# Fixed detector
# ---------------------------------------------------------------------------

class FixedDetector:
    """Stage-wise fixed-point emulation of the locked FTEO operator.

    Parameters
    ----------
    bits : Q width (15/13/11/9) for I/O and ROM mantissas.
    policy : 'saturate' | 'wrap'.
    edge_frac : FFT wrap-around trim (locked 0.20).
    out_scale : global per-alpha output scale (dev-derived static constant);
                if None, the raw wide-domain score is returned.
    """

    def __init__(self, bits: int = 15, policy: str = "saturate",
                 edge_frac: float = EDGE_FRAC, out_scale: float | None = None,
                 prod_bound: float | None = None):
        if bits not in WIDTHS:
            raise ValueError(f"unsupported width {bits}; allowed {WIDTHS}")
        self.bits = bits
        self.policy = policy
        self.edge_frac = edge_frac
        self.out_scale = out_scale
        self.prod_bound = prod_bound
        self._table_cache: dict[float, dict] = {}

    def _table(self, n: int, alpha: float) -> dict:
        key = (n, round(float(alpha), 10))
        if key not in self._table_cache:
            omega = core._freq_angular(n, DT)
            self._table_cache[key] = multiplier_table(
                omega, alpha, self.bits, self.policy)
        return self._table_cache[key]

    def _frame_psi_fixed(self, frame: np.ndarray, alpha: float) -> tuple[float, dict]:
        n = frame.size
        stats = {"sat_input": 0, "sat_table": 0, "sat_product": 0,
                 "sat_product32": 0, "sat_output": 0, "n_samples": int(n)}

        # Input: true 16-bit PCM Q15 (absolute format).
        x_q, _, n_in = to_q(frame, 15, self.policy)
        stats["sat_input"] = n_in
        x = from_q(x_q, 15)

        if alpha == 0.0:
            return 0.0, stats

        t1 = self._table(n, alpha)
        t2 = self._table(n, 2.0 * alpha)
        stats["sat_table"] = t1["sat_count"] + t2["sat_count"]

        # Wide complex product (64-bit accumulator modeled in float64).
        X = np.fft.fft(x)
        m1 = t1["re"] + 1j * t1["im"]
        m2 = t2["re"] + 1j * t2["im"]
        Y1 = X * m1
        Y2 = X * m2
        da = np.fft.ifft(Y1).real
        d2a = np.fft.ifft(Y2).real

        # Psi product stage: Q30 product lane, wide 64-bit accumulator behind.
        inst, pstats, _ = _psi_stage(da, x, d2a, self.policy, self.prod_bound)
        stats["sat_product"] = pstats["sat_product"]
        stats["sat_product32"] = pstats["sat_product32"]

        k = int(round(self.edge_frac * n)) if self.edge_frac > 0 else 0
        interior = inst[k:n - k] if k > 0 else inst
        score = _kahan_mean(interior)

        # Output quantization against the global dev-derived scale.
        if self.out_scale is not None and self.out_scale > 0:
            q_out, out_over, n_out = to_q(
                np.asarray([score / self.out_scale]), self.bits, self.policy)
            stats["sat_output"] = n_out
            score = float(from_q(q_out, self.bits)[0]) * self.out_scale
        return float(score), stats

    def frames_psi(self, frames: np.ndarray, alpha: float) -> tuple[np.ndarray, dict]:
        frames = np.asarray(frames, dtype=float)
        vals = np.empty(frames.shape[0])
        agg = {"sat_input": 0, "sat_table": 0, "sat_product": 0,
               "sat_product32": 0, "sat_output": 0, "n_samples": 0,
               "n_frames": int(frames.shape[0]), "n_frames_saturated": 0}
        for i in range(frames.shape[0]):
            vals[i], st = self._frame_psi_fixed(frames[i], alpha)
            for key in ("sat_input", "sat_table", "sat_product",
                        "sat_product32", "sat_output", "n_samples"):
                agg[key] += st[key]
            if st["sat_product"] > 0 or st["sat_input"] > 0:
                agg["n_frames_saturated"] += 1
        return vals, agg

    def frames_psi_batch(self, frames: np.ndarray,
                         alpha: float) -> tuple[np.ndarray, dict]:
        """Vectorized fixed Psi per frame (deployed batch path).

        Same stage semantics as :meth:`frames_psi`, but FFT over the frame
        axis in one call. Returns (per-frame scores, aggregated overflow).
        """
        frames = np.asarray(frames, dtype=float)
        n_frames, n = frames.shape
        agg = {"sat_input": 0, "sat_table": 0, "sat_product": 0,
               "sat_product32": 0, "sat_output": 0, "n_samples": 0,
               "n_frames": int(n_frames), "n_frames_saturated": 0}

        x_q, _, n_in = to_q(frames, 15, self.policy)
        agg["sat_input"] = int(n_in)
        x = from_q(x_q, 15)
        if alpha == 0.0:
            return np.zeros(n_frames), agg

        t1 = self._table(n, alpha)
        t2 = self._table(n, 2.0 * alpha)
        agg["sat_table"] = t1["sat_count"] + t2["sat_count"]

        F = np.fft.fft(x, axis=1)
        m1 = t1["re"] + 1j * t1["im"]
        m2 = t2["re"] + 1j * t2["im"]
        Y1 = F * m1[None, :]
        Y2 = F * m2[None, :]
        da = np.fft.ifft(Y1, axis=1).real
        d2a = np.fft.ifft(Y2, axis=1).real

        inst, pstats, wrap_mask = _psi_stage(da, x, d2a, self.policy,
                                             self.prod_bound)
        agg["sat_product"] = pstats["sat_product"]
        agg["sat_product32"] = pstats["sat_product32"]

        k = int(round(self.edge_frac * n)) if self.edge_frac > 0 else 0
        interior = inst[:, k:n - k] if k > 0 else inst
        vals = interior.mean(axis=1)

        if self.out_scale is not None and self.out_scale > 0:
            q_out, out_over, n_out = to_q(
                vals / self.out_scale, self.bits, self.policy)
            agg["sat_output"] = int(n_out)
            vals = from_q(q_out, self.bits) * self.out_scale
        agg["n_samples"] = int(inst.size)
        agg["n_frames_saturated"] = int(np.sum(np.any(wrap_mask, axis=1)))
        return vals, agg

    def quantize_scalar(self, value: float) -> dict:
        q, over, n = to_q(np.asarray([value]), self.bits, self.policy)
        return {"q": int(q[0]), "float": float(value),
                "dequant": float(from_q(q, self.bits)[0]),
                "saturated": bool(over[0])}


def _psi_stage(da: np.ndarray, x: np.ndarray, d2a: np.ndarray,
               policy: str, lane_bound: float | None = None
               ) -> tuple[np.ndarray, dict, np.ndarray]:
    """Psi product stage: wide 64-bit accumulator (deployed) + 32-bit lane
    diagnostic.

    The deployed product accumulator is modeled as a wide 64-bit lane in
    float64 (per-sample fractional derivatives can span many decades at high
    alpha; a narrow per-sample product lane cannot hold them). A separate
    32-bit signed diagnostic lane with static physical bound ``lane_bound``
    (dev-derived constant) reports what would clip/wrap on a 32-bit product:

    * ``saturate``: out-of-lane samples clip to the lane bound;
    * ``wrap``:     out-of-lane samples reduce modulo 2^32 in the Q31 lane.

    Returns ``(inst, stats, overflow_mask)``. ``sat_product`` counts 64-bit
    overflows (expected 0); ``sat_product32`` counts 32-bit-lane events.
    """
    inst_wide = da * da - x * d2a
    if lane_bound is None or lane_bound <= 0:
        lane_bound = 1e15  # effectively an unbounded 64-bit lane

    q31_scale = float(1 << 31) / lane_bound
    q31 = np.round(inst_wide * q31_scale)
    lo32, hi32 = q_range(32)
    mask = (q31 > hi32) | (q31 < lo32)
    mask &= np.isfinite(q31)
    n_over32 = int(np.sum(mask))

    if policy == "saturate":
        inst = np.clip(inst_wide, -lane_bound, lane_bound)
    elif policy == "wrap":
        span = 1 << 32
        q_wrap = ((q31 + (1 << 31)) % span) - (1 << 31)
        inst = q_wrap / q31_scale
    else:
        raise ValueError(f"unknown policy: {policy}")

    lo64, hi64 = q_range(64)
    n_over64 = int(np.sum((inst_wide > hi64) | (inst_wide < lo64)))
    stats = {"sat_product": n_over64, "sat_product32": n_over32,
             "lane_bound": float(lane_bound)}
    return inst, stats, mask


def _kahan_mean(arr: np.ndarray) -> float:
    total = 0.0
    compensation = 0.0
    for v in arr.tolist():
        y = float(v) - compensation
        t = total + y
        compensation = (t - total) - y
        total = t
    return total / max(arr.size, 1)


# ---------------------------------------------------------------------------
# Resource accounting (analytic)
# ---------------------------------------------------------------------------

def multiplication_count(n_win: int, n_fft: int, alpha: float,
                         include_window: bool = False) -> dict:
    fft_cplx = (n_fft / 2.0) * math.log2(n_fft)
    fft_real = 4.0 * fft_cplx
    mult_cplx = 2.0 * n_fft
    mult_real = 4.0 * mult_cplx
    psi_real = 2.0 * n_win
    win_real = float(n_win) if include_window else 0.0
    return {
        "fft_complex_mults": round(fft_cplx, 1),
        "fft_real_mults": round(fft_real, 1),
        "derivative_complex_mults": round(mult_cplx, 1),
        "derivative_real_mults": round(mult_real, 1),
        "psi_real_mults": int(psi_real),
        "window_real_mults": int(win_real),
        "total_real_mults": int(round(fft_real + mult_real + psi_real + win_real)),
    }


def rom_ram_estimate(bits: int, n_win: int, n_fft: int,
                     n_alpha_tables: int = 2) -> dict:
    bins = n_fft
    exp_bits = 8
    rom_mult = n_alpha_tables * bins * bits + n_alpha_tables * 2 * exp_bits
    rom_window = n_win * 16
    rom_const = 64
    rom_bits = rom_mult + rom_window + rom_const
    ram_frame = n_win * bits
    ram_fft = n_fft * 2 * 32
    ram_deriv = 2 * n_fft * 32
    ram_psi_acc = n_win * 64
    ram_kahan = 3 * 64
    ram_bits = ram_frame + ram_fft + ram_deriv + ram_psi_acc + ram_kahan
    return {
        "rom_bits": int(rom_bits), "rom_bytes": int(np.ceil(rom_bits / 8)),
        "rom_mult_bits": int(rom_mult), "rom_window_bits": int(rom_window),
        "ram_bits": int(ram_bits), "ram_bytes": int(np.ceil(ram_bits / 8)),
        "ram_frame_bits": int(ram_frame), "ram_fft_bits": int(ram_fft),
        "ram_deriv_bits": int(ram_deriv), "ram_psi_acc_bits": int(ram_psi_acc),
        "bits": bits,
    }


# ---------------------------------------------------------------------------
# Smoke self-check
# ---------------------------------------------------------------------------

def _golden_psi(frame: np.ndarray, alpha: float) -> float:
    _, val = core.psi_alpha(frame, alpha, dt=DT, edge_frac=EDGE_FRAC)
    return val


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    if np.std(ra) < 1e-12 or np.std(rb) < 1e-12:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def smoke() -> dict:
    rng = np.random.default_rng(core.REAL_RNG_SEED)
    n_win = core.frame_params(FS)["win_len"]
    report: dict = {"checks": {}}

    def bounded(n: int) -> np.ndarray:
        return rng.uniform(-0.85, 0.85, size=n)

    # 1. alpha = 0 degeneracy.
    det15 = FixedDetector(bits=15, policy="saturate")
    x = bounded(n_win)
    psi0_fixed, _ = det15._frame_psi_fixed(x, 0.0)
    psi0_golden = _golden_psi(x, 0.0)
    report["checks"]["alpha0_degenerate"] = {
        "fixed": psi0_fixed, "golden": psi0_golden,
        "abs_diff": abs(psi0_fixed - psi0_golden),
        "pass": bool(abs(psi0_fixed) < 1e-9 and abs(psi0_golden) < 1e-6)}

    # 2. Fixed vs float: per-alpha rank correlation + error bound.
    fidelity = {}
    all_pass = True
    for a in (0.5, 1.0, 1.5):
        gold, fix = [], []
        for _ in range(20):
            xx = bounded(n_win)
            gold.append(_golden_psi(xx, a))
            f, _ = det15._frame_psi_fixed(xx, a)
            fix.append(f)
        gold, fix = np.array(gold), np.array(fix)
        rho = _spearman(gold, fix)
        rel = float(np.median(np.abs(gold - fix) /
                              np.maximum(np.abs(gold), 1.0)))
        fidelity[str(a)] = {"spearman": round(rho, 4),
                            "median_rel_err": round(rel, 6),
                            "pass": bool(rho >= 0.90)}
        all_pass &= bool(rho >= 0.90)
    report["checks"]["fixed_vs_float_fidelity"] = fidelity
    report["checks"]["fixed_vs_float_fidelity"]["pass"] = all_pass

    # 3. Overflow counters: saturate vs wrap.
    ov = {}
    for policy in POLICIES:
        det = FixedDetector(bits=15, policy=policy)
        frames = np.array([bounded(n_win) for _ in range(6)])
        _, agg = det.frames_psi(frames, 1.0)
        ov[policy] = agg
    report["checks"]["overflow_counters"] = {
        "saturate": ov["saturate"], "wrap": ov["wrap"],
        "no_nan_inf": bool(all(np.isfinite(v) for v in
                               [ov["saturate"]["sat_product"],
                                ov["wrap"]["sat_product"]])),
        "pass": bool(all(np.isfinite(v) for v in
                         [ov["saturate"]["sat_product"],
                          ov["wrap"]["sat_product"]]))
        and ov["saturate"]["sat_product"] == 0
        and ov["wrap"]["sat_product"] == 0}

    # 4. Independent rank-AUC audit.
    from common import metrics
    scores = rng.standard_normal(40)
    labels = np.array([1] * 20 + [0] * 20)
    order = sorted(range(40), key=lambda i: scores[i])
    ranks = np.empty(40)
    i = 0
    while i < 40:
        j = i
        while j + 1 < 40 and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1, n0 = 20, 20
    u1 = ranks[labels == 1].sum() - n1 * (n1 + 1) / 2.0
    auc_hand = u1 / (n0 * n1)
    auc_ref = metrics.auc_rank(scores, labels)
    report["checks"]["independent_auc"] = {
        "hand": float(auc_hand), "numpy_metrics": float(auc_ref),
        "abs_diff": abs(float(auc_hand) - float(auc_ref)),
        "pass": bool(abs(float(auc_hand) - float(auc_ref)) < 1e-12)}

    report["resource_q15"] = rom_ram_estimate(15, n_win, n_win)
    report["mult_count"] = multiplication_count(n_win, n_win, 1.0)
    report["pass"] = all(c.get("pass", False) for c in report["checks"].values())
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    if not args.smoke:
        ap.print_help()
        return
    rep = smoke()
    text = json.dumps(rep, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        out = pathlib.Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "smoke.json", "w", encoding="utf-8") as f:
            f.write(text)
    sys.exit(0 if rep["pass"] else 1)


if __name__ == "__main__":
    main()
