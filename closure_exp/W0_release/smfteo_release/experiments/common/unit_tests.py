# -*- coding: utf-8 -*-
"""
Phase 0 unit tests for SM-FTEO shared core.

Covers the six anchors locked in EXPERIMENT_DESIGN.md §3:
  1. Pure-tone response  Psi_a(a cos wt) = a^2 w^{2a} sin^2(pi a/2),
     relative error < 1e-8 (multiple alpha, multiple frequencies).
  2. alpha = 1 classical degeneration  Psi_1 = a^2 w^2, rel. err. < 1e-8.
  3. White-noise bias: MC mean ~ B(a) = 2 sin^2(pi a/2) M(a),
     R = 512, relative error < 2%.
  4. Detector sign / threshold direction: Z positive under H1; the dev
     calibrated threshold makes held-out noise-only exceedance ~= beta.
  5. PSD normalization: one-sided cyclic and two-sided moments agree
     (abs diff < 1e-6).
  6. alpha = 0 degeneration: Psi_0 == 0; the ratio uses the continuity
     limit, no 0/0 division.

Run:  python experiments/common/unit_tests.py
Exit code 0 only if every anchor PASSes.
"""

from __future__ import annotations

import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent  # experiments/  (so `common` is importable)
sys.path.insert(0, str(ROOT))

from common import smfteo_core as core  # noqa: E402
from common import synth  # noqa: E402
from common import metrics  # noqa: E402

FS = 512
N = 2048
DT = 1.0 / FS
EDGE = int(0.20 * N)
SEED = 20261120


def _rel_err(num, ana):
    if ana == 0:
        return float("nan")
    return abs(num - ana) / abs(ana)


# --- Anchor 1: pure-tone response ------------------------------------------
def test_tone_response() -> dict:
    alphas = [0.25, 0.50, 0.75, 1.00]
    freqs = [1.0, 2.0, 4.0]
    worst = 0.0
    details = []
    rng = np.random.default_rng(SEED)
    for f0 in freqs:
        t = np.arange(N) / FS
        phase = rng.uniform(0, 2 * np.pi)
        x = np.cos(2 * np.pi * f0 * t + phase)  # a = 1
        omega = 2 * np.pi * f0
        for a in alphas:
            _, psi = core.psi_alpha(x, a, dt=DT, edge_frac=0.20)
            ana = core.signal_constant(a) * omega ** (2 * a)
            err = _rel_err(psi, ana)
            worst = max(worst, err)
            details.append(f"f={f0}Hz a={a:.2f} rel.err={err:.3e}")
    passed = worst < 1e-8
    return {"name": "1. tone response Psi_a = a^2 w^{2a} sin^2(pi a/2)",
            "passed": passed, "worst_rel_err": worst, "details": details}


# --- Anchor 2: alpha = 1 classical limit -----------------------------------
def test_classical_limit() -> dict:
    worst = 0.0
    details = []
    for f0 in [1.0, 2.0, 4.0]:
        t = np.arange(N) / FS
        x = np.cos(2 * np.pi * f0 * t)
        omega = 2 * np.pi * f0
        _, psi = core.psi_alpha(x, 1.0, dt=DT, edge_frac=0.20)
        ana = omega ** 2  # a^2 omega^2, a = 1
        err = _rel_err(psi, ana)
        worst = max(worst, err)
        details.append(f"f={f0}Hz Psi1={psi:.6e} a2w2={ana:.6e} rel.err={err:.3e}")
    passed = worst < 1e-8
    return {"name": "2. alpha=1 degeneration Psi_1 = a^2 w^2",
            "passed": passed, "worst_rel_err": worst, "details": details}


# --- Anchor 3: white-noise bias Monte Carlo ---------------------------------
def test_noise_bias() -> dict:
    # Mirror the legacy v2 bias protocol: N=8192, T=10s, R=512, analytic
    # moment on a continuous angular grid (PROOF_NOTE.md §9.3).
    n3 = 8192
    T3 = 10.0
    dt3 = T3 / n3
    band_hz = 4.0
    Omega = 2 * np.pi * band_hz
    R = 512
    alphas = [0.25, 0.50, 0.75]
    rng = np.random.default_rng(SEED)

    wg = np.linspace(1e-4, 20.0 * np.pi, 200000)
    dw = wg[1] - wg[0]
    freqs = 2 * np.pi * np.fft.fftfreq(n3, d=dt3)

    def s2_cont(w):
        return np.where(np.abs(w) < Omega, 1.0, 0.0)

    def M_closed(a):
        return Omega ** (2 * a + 1) / (np.pi * (2 * a + 1))

    second_moment = float(2.0 * np.sum(s2_cont(wg)) * dw / (2 * np.pi))
    h = np.sqrt(np.maximum(s2_cont(freqs), 0.0))

    details = []
    worst = 0.0
    for a in alphas:
        psi_mc = []
        for _ in range(R):
            w = rng.standard_normal(n3)
            raw = np.fft.ifft(h * np.fft.fft(w)).real
            scale = np.sqrt(second_moment / max(float(np.var(raw)), 1e-12))
            n = raw * scale
            _, psi = core.psi_alpha(n, a, dt=dt3, edge_frac=0.20)
            psi_mc.append(psi)
        psi_mc = np.array(psi_mc)
        B_ana = core.bias_B(a, M_closed(a))
        err = _rel_err(psi_mc.mean(), B_ana)
        worst = max(worst, err)
        details.append(f"a={a:.2f} B_ana={B_ana:.4f} B_mc={psi_mc.mean():.4f} "
                       f"rel.err={err:.3e}")
    passed = worst < 0.02
    return {"name": "3. white-noise bias MC ~ B(a)=2 sin^2(pi a/2) M(a) (R=512, <2%)",
            "passed": passed, "worst_rel_err": worst, "details": details}


# --- Anchor 4: detector sign and threshold direction ------------------------
def test_detector_sign_threshold() -> dict:
    beta = 0.05
    f0 = 3.0
    band_hz = 4.0
    alpha = 0.50
    rng = np.random.default_rng(SEED + 1)

    def raw_psi(h1: bool) -> float:
        n = synth.synthesize_noise("white", N, fs=FS,
                                   seed=int(rng.integers(1 << 30)),
                                   params={"f_band_hz": band_hz}, variance=1.0)
        if h1:
            tone = synth.make_tone(N, FS, f0, amplitude=2.0)
            x = synth.mix_at_snr(tone, n, snr_db=10.0)
        else:
            x = n
        _, psi = core.psi_alpha(x, alpha, dt=DT, edge_frac=0.20)
        return psi

    # B_hat and sigma0 are estimated from dev noise-only only (protocol).
    dev_null_raw = np.array([raw_psi(False) for _ in range(300)])
    B_hat = float(np.mean(dev_null_raw))
    dev_null = dev_null_raw - B_hat
    held_null = np.array([raw_psi(False) - B_hat for _ in range(300)])
    h1_scores = np.array([raw_psi(True) - B_hat for _ in range(300)])

    calib = core.threshold_calib(dev_null, beta=beta, method="gaussian")
    tau = calib["tau"]
    far_emp = float(np.mean(held_null > tau))
    h1_mean = float(np.mean(h1_scores))
    sign_ok = h1_mean > 0.0
    far_ok = abs(far_emp - beta) < 0.03
    passed = sign_ok and far_ok
    details = [
        f"mean(Z|H1)={h1_mean:.4f} (>0: {sign_ok})",
        f"tau={tau:.4f} empirical FAR={far_emp:.4f} target beta={beta}",
    ]
    return {"name": "4. detector sign / threshold direction",
            "passed": passed, "details": details,
            "h1_mean": h1_mean, "empirical_far": far_emp}


# --- Anchor 5: PSD normalization consistency --------------------------------
def test_psd_consistency() -> dict:
    grid = np.linspace(-20.0, 20.0, 4001)
    Omega = 2 * np.pi * 4.0
    s2 = np.where(np.abs(grid) < Omega, 1.0, 0.0)
    worst = 0.0
    details = []
    for a in [0.2, 0.5, 0.9, 1.3]:
        chk = core.moment_consistency_check(s2, grid, a)
        diff = chk["abs_diff"]
        worst = max(worst, diff)
        details.append(f"a={a:.2f} M2={chk['M_two_sided']:.6e} "
                       f"Mc={chk['M_one_sided_cyclic']:.6e} diff={diff:.3e}")
    passed = worst < 1e-6
    return {"name": "5. one-sided / two-sided M(a) consistency (<1e-6)",
            "passed": passed, "worst_abs_diff": worst, "details": details}


# --- Anchor 6: alpha = 0 degeneration ---------------------------------------
def test_alpha_zero() -> dict:
    t = np.arange(N) / FS
    x = np.cos(2 * np.pi * 2.0 * t) + 0.3 * np.sin(2 * np.pi * 5.0 * t)
    inst, psi = core.psi_alpha(x, 0.0, dt=DT)
    zero_ok = np.allclose(inst, 0.0, atol=1e-10)
    score = core.detector_score(x, 0.0, B_hat=0.0, dt=DT)
    ratio_safe = np.isnan(score["R"])  # no 0/0; continuity limit handled downstream
    passed = bool(zero_ok and ratio_safe)
    details = [f"max |Psi_0|={np.max(np.abs(inst)):.3e}",
               f"R at B=0 is NaN (no division): {ratio_safe}"]
    return {"name": "6. alpha=0: Psi_0 == 0, ratio by continuity limit",
            "passed": passed, "details": details}


def main() -> int:
    tests = [test_tone_response(), test_classical_limit(), test_noise_bias(),
             test_detector_sign_threshold(), test_psd_consistency(),
             test_alpha_zero()]
    n_fail = 0
    print("=" * 78)
    print("SM-FTEO Phase 0 unit tests")
    print("=" * 78)
    for t in tests:
        status = "PASS" if t["passed"] else "FAIL"
        if not t["passed"]:
            n_fail += 1
        print(f"\n[{status}] {t['name']}")
        for d in t["details"]:
            print(f"    {d}")
        for key in ("worst_rel_err", "worst_abs_diff", "h1_mean", "empirical_far"):
            if key in t:
                print(f"    {key} = {t[key]:.6g}")
    print("\n" + "=" * 78)
    print(f"RESULT: {len(tests) - n_fail}/{len(tests)} PASS, {n_fail} FAIL")
    print("=" * 78)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
