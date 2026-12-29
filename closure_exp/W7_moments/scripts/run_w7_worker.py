# -*- coding: utf-8 -*-
"""
W7 R4.7 / P7 non-Gaussian null families, n=10,000 closure replay.

Reproduces the provenance audit (13_SMFTEO_Manuscript/out/rev_p7_v3.py,
rev_p7_ng_non_gaussian.py) under the closure protocol layer:
  * three zero-mean, unit-variance, flat-PSD families matched on second-order
    PSD: Gaussian, Laplace, compound-Gaussian (Gaussian scale mixture).
  * record-level operator Psi_alpha on N=2048 records at FS=512 Hz (provenance
    audit caliber; body P7 row states alpha=0.6), interior trim 0.10.
  * two arms: main (n_dev=n_test=2,000, verbatim replay of the body's quoted
    AUC caliber) and big (n_dev=n_test=10,000, the closure group).
  * thresholds: own-family dev empirical quantile 99% / 95% (body P7 row).
  * Pearson fourth standardized moment on a separate 10,000-record batch,
    200-resample frame-level bootstrap 95% CI.
  * bias residual = (E[Psi|family] - B_ana)/B_ana, white-noise analytic law.

Only reads the proof tree; writes this package's work/ recap only.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import numpy as np

EXP_ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp")
sys.path.insert(0, str(EXP_ROOT / "shared"))
sys.path.insert(0, r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\numerics")

import smfteo_shared as S          # noqa: E402  (shared protocol layer)
import adversarial_common as C      # noqa: E402  (read-only provenance anchors)

OUT = EXP_ROOT / "W7_moments" / "work"
OUT.mkdir(parents=True, exist_ok=True)

FS = C.FS                 # 512.0 Hz (provenance record rate)
N_LONG = C.N              # 2048 samples
EDGE = 0.10
ALPHA_PROV = 0.6          # body P7 row states alpha=0.6
ALPHA_DEPLOY = S.ALPHA_DEPLOY   # 0.45 deployment anchor
SEED = C.SEED             # 20261120
KURT_SEED = C.SEED + 1    # 20261121
F0 = 20.0
SIGMA = 1.0
Z = 1.959963984540054
FAMILIES = ["gaussian", "laplace", "compound_gauss"]
SMOKE = bool(int(__import__("os").environ.get("W7_SMOKE", "0")))
SETS = {"main": (200, 200), "big": (400, 400)} if SMOKE else \
    {"main": (2000, 2000), "big": (10000, 10000)}
BOOT = 200


def log(msg: str, fh) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    fh.write(line + "\n"); fh.flush()


def sample_family(kind: str, n: int, gen: np.random.Generator) -> np.ndarray:
    if kind == "gaussian":
        return SIGMA * gen.standard_normal(n)
    if kind == "laplace":
        b = SIGMA / np.sqrt(2.0)
        return gen.laplace(0.0, b, n)
    if kind == "compound_gauss":
        p, kappa = 0.10, 4.0
        z = gen.standard_normal(n)
        mix = gen.random(n) < p
        z[mix] *= kappa
        z *= SIGMA / np.std(z, ddof=1)
        return z
    raise ValueError(kind)


def psi_batch(frames: np.ndarray, alpha: float) -> np.ndarray:
    """Record-level Psi_alpha interior mean, vectorized over a (B, N) batch."""
    frames = np.asarray(frames, dtype=float)
    B, n = frames.shape
    dt = 1.0 / FS
    omega = 2.0 * np.pi * np.fft.fftfreq(n, d=dt)
    mult = np.zeros(n, dtype=complex)
    mult[omega > 0] = omega[omega > 0] ** alpha * np.exp(1j * alpha * np.pi / 2.0)
    mult[omega < 0] = (-omega[omega < 0]) ** alpha * np.exp(-1j * alpha * np.pi / 2.0)
    mult2 = np.zeros(n, dtype=complex)
    mult2[omega > 0] = omega[omega > 0] ** (2 * alpha) * np.exp(1j * 2 * alpha * np.pi / 2.0)
    mult2[omega < 0] = (-omega[omega < 0]) ** (2 * alpha) * np.exp(-1j * 2 * alpha * np.pi / 2.0)
    X = np.fft.fft(frames, axis=1)
    da = np.real_if_close(np.fft.ifft(X * mult, axis=1)).real
    d2a = np.real_if_close(np.fft.ifft(X * mult2, axis=1)).real
    inst = da ** 2 - frames * d2a
    k = int(round(EDGE * n))
    if k > 0:
        inst = inst[:, k:n - k]
    return inst.mean(axis=1)


def white_moment_discrete(alpha: float, sigma: float, fs: float) -> float:
    p = 2.0 * sigma ** 2 / fs
    return float(p * (2 * np.pi) ** (2 * alpha)
                 * (fs / 2.0) ** (2 * alpha + 1) / (2 * alpha + 1))


def b_analytic(alpha: float) -> float:
    return float(2.0 * C.ANALYTIC_SIN2(alpha) * white_moment_discrete(alpha, SIGMA, FS))


def wilson(k: int, n: int) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z / d * np.sqrt(p * (1 - p) / n + Z * Z / (4 * n ** 2))
    return (max(0.0, c - h), min(1.0, c + h))


def auc_rank(h1: np.ndarray, h0: np.ndarray) -> float:
    s = np.concatenate([np.asarray(h1, float), np.asarray(h0, float)])
    y = np.array([1] * len(h1) + [0] * len(h0))
    n1, n0 = len(h1), len(h0)
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty_like(s, dtype=float)
    ranks[order] = np.arange(1, len(s) + 1)
    return float(ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def run_family(kind: str, logfh) -> dict:
    gen = C.rng(SEED)
    rows: list[dict] = {}

    for set_name, (n_dev, n_test) in SETS.items():
        log(f"{kind} {set_name} n_dev={n_dev} n_test={n_test}", logfh)
        dev_null_raw = np.array([sample_family(kind, N_LONG, gen) for _ in range(n_dev)])
        test_null_raw = np.array([sample_family(kind, N_LONG, gen) for _ in range(n_test)])
        test_tone_noise = np.array([sample_family(kind, N_LONG, gen) for _ in range(n_test)])
        tone = C.cosine(1.0, F0, n=N_LONG, fs=FS)
        test_tone_raw = test_tone_noise + tone[None, :]

        dev_null = psi_batch(dev_null_raw, ALPHA_PROV)
        test_null = psi_batch(test_null_raw, ALPHA_PROV)
        test_tone = psi_batch(test_tone_raw, ALPHA_PROV)

        tau01 = float(np.quantile(dev_null, 0.99))
        tau05 = float(np.quantile(dev_null, 0.95))

        def rate(stat: np.ndarray, tau: float):
            k = int(np.sum(stat > tau))
            lo, hi = wilson(k, len(stat))
            return k / len(stat), lo, hi, k

        far01, f01_lo, f01_hi, k01 = rate(test_null, tau01)
        far05, f05_lo, f05_hi, k05 = rate(test_null, tau05)
        pd01, p01_lo, p01_hi, pk01 = rate(test_tone, tau01)
        pd05, p05_lo, p05_hi, pk05 = rate(test_tone, tau05)
        auc = auc_rank(test_tone, test_null)

        # deployment-order auxiliary (alpha=0.45) on the same big arm
        dev_null_d = psi_batch(dev_null_raw, ALPHA_DEPLOY)
        test_null_d = psi_batch(test_null_raw, ALPHA_DEPLOY)
        test_tone_d = psi_batch(test_tone_raw, ALPHA_DEPLOY)
        auc_d = auc_rank(test_tone_d, test_null_d)

        rows[set_name] = {
            "n_dev": n_dev, "n_test": n_test,
            "tau01": tau01, "tau05": tau05,
            "far01": far01, "far01_lo": f01_lo, "far01_hi": f01_hi, "far01_k": k01,
            "far05": far05, "far05_lo": f05_lo, "far05_hi": f05_hi,
            "pd01": pd01, "pd01_lo": p01_lo, "pd01_hi": p01_hi,
            "pd05": pd05, "pd05_lo": p05_lo, "pd05_hi": p05_hi,
            "auc": auc,
            "E_psi_null": float(test_null.mean()),
            "E_psi_dev": float(dev_null.mean()),
            "psi_sd_null": float(test_null.std(ddof=1)),
            "E_psi_null_d": float(test_null_d.mean()),
            "auc_alpha045": auc_d,
            "null_sample_var": float(test_null_raw.var(ddof=1)),
        }
        log(f"  far01={far01:.4f} auc={auc:.4f} Epsi={test_null.mean():.2f}", logfh)

    # Pearson fourth standardized moment, separate 10k batch (provenance v3)
    gen_k = C.rng(KURT_SEED)
    kur = []
    for chunk in range(0, 10000, 1000):
        raw = np.array([sample_family(kind, N_LONG, gen_k) for _ in range(1000)])
        z = (raw - raw.mean(axis=1, keepdims=True)) / raw.std(axis=1, ddof=1, keepdims=True)
        kur.append((z ** 4).mean(axis=1))
    kur = np.concatenate(kur)
    moment = float(kur.mean())
    b = gen_k.integers(0, len(kur), size=(BOOT, len(kur)))
    boot = kur[b].mean(axis=1)
    ci = [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]

    B_ana = b_analytic(ALPHA_PROV)
    big = rows["big"]
    # pooled dev + test null pool (20k records) for the second-moment residual
    n_pool = big["n_dev"] + big["n_test"]
    E_pool = (big["E_psi_dev"] * big["n_dev"] + big["E_psi_null"] * big["n_test"]) / n_pool
    bias = float((E_pool - B_ana) / B_ana)
    bias_test_only = float((big["E_psi_null"] - B_ana) / B_ana)

    return {
        "family": kind,
        "alpha_provenance": ALPHA_PROV,
        "alpha_deploy": ALPHA_DEPLOY,
        "fs": FS, "n_record": N_LONG, "edge_frac": EDGE,
        "seed_score": SEED, "seed_kurtosis": KURT_SEED, "tone_f0": F0,
        "B_analytic_alpha06": B_ana,
        "sets": rows,
        "moment_mu4_over_sigma4": moment,
        "moment_ci95": ci,
        "excess_kappa4": moment - 3.0,
        "bias_residual_alpha06": bias,
        "bias_residual_alpha06_test_only": bias_test_only,
        "E_psi_null_pooled": E_pool,
        "n_bias_pool": n_pool,
        "n_moment": int(len(kur)),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True, choices=FAMILIES)
    ap.add_argument("--tag", default="big")
    args = ap.parse_args()

    log_path = EXP_ROOT / "W7_moments" / "work" / f"worker_{args.family}.log"
    with open(log_path, "w", encoding="utf-8") as logfh:
        t0 = time.time()
        rec = run_family(args.family, logfh)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        op = S.op_point()
        rec["deployed_op_point"] = {"alpha": op["alpha"], "B_hat": op["B_hat"],
                                    "sigma0": op["sigma0"], "tau": op["tau"], "beta": op["beta"]}
        out = OUT / f"recap_{args.family}.json"
        out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
        log(f"done -> {out}", logfh)


if __name__ == "__main__":
    main()
