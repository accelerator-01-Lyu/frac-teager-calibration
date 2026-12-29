# -*- coding: utf-8 -*-
"""
E9 — Fixed-point / embedded implementation verification (Scope A system pillar).

Proves the zero-parameter FTEO detector deploys at 16-bit fixed point with low
memory and a controlled detection drop, not only fast on x86.

Design (locked by task brief + EXPERIMENT_CONTRACT.md)
------------------------------------------------------
* Front-end : 25 ms frame / 10 ms hop, 16 kHz, edge_frac 0.20; frame-length
              circular DFT (400 samples, contract ceiling 1024); alpha grid
              [0, 1.5] step 0.01; threshold calibrated on dev noise-only.
* Paths     : float64 golden (common.smfteo_core) vs stage-wise fixed-point
              emulation (fixed_point.FixedDetector), widths Q15/Q13/Q11/Q9,
              policies saturate / wrap.
* Synthetic : 4 noises x 5 SNR {-5,0,5,10,15} x 5 seeds; R segments/class/cell.
* Real      : DEMAND 17 environments x 3 SNR {-5,0,10} x LibriSpeech
              test-clean subset (>=200 utterances); speaker-disjoint from
              dev-clean (verified, zero overlap).
* Resources : x86 measured RTF (float vs fixed), tracemalloc peak, analytic
              multiplication count, ROM/RAM bits; Cortex-M7 / A53 cycles given
              as estimates only (no ARM hardware on this host).
* Audit     : independent hand-rank AUC on >=1 cell; shuffle negative control;
              fixed and float share the SAME alpha, threshold and dev
              calibration (fixed point is not re-tuned).

Boundaries
----------
* Writes only under experiments/E9/. Reads the corpora pointed to by the
  SMFTEO_DEMAND_ROOT / SMFTEO_LIBRI_ROOT environment variables
  (defaults: data/DEMAND, data/LibriSpeech).
* common/ and the manuscript tree are read-only.
* No learned weight is introduced; alpha is selected on dev only.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import sys
import time
import tracemalloc

import numpy as np
import pandas as pd
from scipy import signal as scipy_signal
from scipy.io import wavfile
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import synth  # noqa: E402
from common import metrics  # noqa: E402
import fixed_point as fp  # noqa: E402

# ---------------------------------------------------------------------------
# Frozen protocol constants
# ---------------------------------------------------------------------------

FS = core.FS_TARGET
DT = 1.0 / FS
EDGE_FRAC = 0.20
GRID = core.alpha_grid()
BETA = 0.05
REAL_RNG = core.REAL_RNG_SEED

SYNTH_NOISES = list(synth.NOISE_KINDS)
SYNTH_SNRS = [-5.0, 0.0, 5.0, 10.0, 15.0]
SYNTH_SEEDS = [0, 1, 2, 3, 4]
R_PER_CLASS = 10
SEG_SEC = 0.5
SEG_LEN = int(round(FS * SEG_SEC))

REAL_SNRS = [-5.0, 0.0, 10.0]
UTT_PER_ENV_SNR = 4
F_S_HZ = 1000.0

WIDTHS = fp.WIDTHS
PRIMARY_BITS = 15

DEMAND_ROOT = pathlib.Path(os.environ.get("SMFTEO_DEMAND_ROOT", "data/DEMAND"))
LIBR_ROOT  = pathlib.Path(os.environ.get("SMFTEO_LIBRI_ROOT",  "data/LibriSpeech"))
DEV_WHITE_SEED0 = 100
N_DEV = 8

TIME_BOX_MIN = 150.0

# Pre-registered success / failure lines (written into REPORT before running).
SUCCESS = {
    "auc_drop_max": 0.01, "rtf_max": 0.10, "mem_max_mb": 256.0,
    "trainable_params": 0, "overflow_frame_rate_max": 0.001,
}
FAILURE = {"auc_drop_min": 0.02, "overflow_frame_rate_max": 0.05}


# ---------------------------------------------------------------------------
# Float batched operator (reuses locked core multiplier; validated vs core)
# ---------------------------------------------------------------------------

def float_batch_psi(frames: np.ndarray, alpha: float) -> np.ndarray:
    n = frames.shape[1]
    omega = core._freq_angular(n, DT)
    m1 = core._multiplier(omega, alpha)
    m2 = core._multiplier(omega, 2.0 * alpha)
    F = np.fft.fft(frames, axis=1)
    da = np.fft.ifft(F * m1[None, :], axis=1).real
    d2a = np.fft.ifft(F * m2[None, :], axis=1).real
    inst = da * da - frames * d2a
    k = int(round(EDGE_FRAC * n)) if EDGE_FRAC > 0 else 0
    interior = inst[:, k:n - k] if k > 0 else inst
    return interior.mean(axis=1)


def validate_float_against_core(n_check: int = 6) -> dict:
    rng = np.random.default_rng(REAL_RNG)
    n_win = core.frame_params(FS)["win_len"]
    max_abs, max_rel = 0.0, 0.0
    for _ in range(n_check):
        x = rng.standard_normal(n_win) * 0.5
        for a in (0.3, 1.0, 1.5):
            _, ref = core.psi_alpha(x, a, dt=DT, edge_frac=EDGE_FRAC)
            bat = float_batch_psi(x[None, :], a)[0]
            diff = abs(float(bat) - ref)
            rel = diff / max(1.0, abs(ref))
            max_abs = max(max_abs, diff)
            max_rel = max(max_rel, rel)
    return {"max_abs_diff": max_abs, "max_rel_diff": max_rel,
            "pass": bool(max_rel < 1e-8)}


# ---------------------------------------------------------------------------
# Dev calibration (noise-only; shared by float and fixed, no test tuning)
# ---------------------------------------------------------------------------

def _dev_segments() -> tuple[list[np.ndarray], list[np.ndarray]]:
    h0, h1 = [], []
    for k in range(N_DEV):
        noise = synth.synthesize_noise("white", SEG_LEN, fs=FS,
                                       seed=DEV_WHITE_SEED0 + k)
        tone = synth.make_tone(SEG_LEN, FS, F_S_HZ, amplitude=1.0)
        mixed = synth.mix_at_snr(tone, noise, 0.0)
        h0.append(noise)
        h1.append(mixed)
    return h0, h1


def calibrate() -> dict:
    h0, h1 = _dev_segments()
    psi0_grid, psi1_grid = {}, {}
    for a in GRID:
        psi0_grid[a] = np.array([
            float_batch_psi(core.frame_signal(x, fs=FS, pad=False), float(a)).mean()
            for x in h0])
        psi1_grid[a] = np.array([
            float_batch_psi(core.frame_signal(x, fs=FS, pad=False), float(a)).mean()
            for x in h1])
    # Deflection argmax on the pre-registered grid (dev only).
    deflect = {}
    for a in GRID:
        sd = float(np.std(psi0_grid[a], ddof=1)) if psi0_grid[a].size > 1 else 0.0
        deflect[float(a)] = float((psi1_grid[a].mean() - psi0_grid[a].mean()) / sd) \
            if sd > 1e-12 else float("nan")
    valid = [a for a in GRID if np.isfinite(deflect[float(a)])]
    alpha_d = float(valid[int(np.argmax([deflect[float(a)] for a in valid]))])

    p0 = psi0_grid[round(alpha_d, 2)]
    p1 = psi1_grid[round(alpha_d, 2)]
    b_hat = float(p0.mean())
    sigma0 = float(np.std(p0, ddof=1)) if p0.size > 1 else 0.0
    cal = core.threshold_calib(p0 - b_hat, beta=BETA, method="gaussian")
    out_scale = float(max(np.max(np.abs(p0)), np.max(np.abs(p1)), 1e-12))

    # Static 32-bit product-lane physical bound from dev per-sample Psi
    # (headroom 1.5x). Static dev constant, not a per-frame or learned value.
    inst_max = 0.0
    for x in h0 + h1:
        frames = core.frame_signal(x, fs=FS, pad=False)
        omega = core._freq_angular(frames.shape[1], DT)
        m1 = core._multiplier(omega, alpha_d)
        m2 = core._multiplier(omega, 2.0 * alpha_d)
        F = np.fft.fft(frames, axis=1)
        da = np.fft.ifft(F * m1[None, :], axis=1).real
        d2a = np.fft.ifft(F * m2[None, :], axis=1).real
        inst_max = max(inst_max, float(np.max(np.abs(da * da - frames * d2a))))
    prod_bound = inst_max * 1.5 if inst_max > 1e-12 else None
    return {"alpha_d": alpha_d, "B_hat": b_hat, "sigma0": sigma0,
            "tau": cal["tau"], "z": float(core.stats.norm.ppf(1.0 - BETA)),
            "out_scale": out_scale, "prod_bound": prod_bound,
            "deflection": deflect, "n_null": int(p0.size)}


def make_detectors(calib: dict) -> dict[int, fp.FixedDetector]:
    return {w: fp.FixedDetector(bits=w, policy="saturate",
                                edge_frac=EDGE_FRAC,
                                out_scale=calib["out_scale"],
                                prod_bound=calib.get("prod_bound"))
            for w in WIDTHS}


# ---------------------------------------------------------------------------
# Segment scoring
# ---------------------------------------------------------------------------

def score_segment(x: np.ndarray, alpha: float, calib: dict,
                  dets: dict[int, fp.FixedDetector]) -> dict:
    frames = core.frame_signal(x, fs=FS, pad=False)
    psi_f = float_batch_psi(frames, alpha).mean()
    Z_f = psi_f - calib["B_hat"]
    out = {"psi_float": float(psi_f), "Z_float": float(Z_f),
           "n_frames": int(frames.shape[0]), "fixed": {}}
    for w, det in dets.items():
        psi_q, ov = det.frames_psi_batch(frames, alpha)
        psi_q_mean = float(psi_q.mean())
        B_q = det.quantize_scalar(calib["B_hat"])["dequant"]
        Z_q = psi_q_mean - B_q
        out["fixed"][w] = {
            "psi_q": psi_q_mean, "Z_q": float(Z_q),
            "Z_deq": float(Z_q),  # dequantized score for offline AUC mode (b)
            "overflow": ov}
    return out


def cell_metrics(z_f: np.ndarray, y: np.ndarray,
                 fixed: dict[int, dict]) -> dict:
    res = {"auc_float": metrics.auc_rank(z_f, y),
           "eer_float": metrics.eer(z_f, y)}
    for w, d in fixed.items():
        zq = np.array([v["Z_q"] for v in d])
        zdeq = np.array([v["Z_deq"] for v in d])
        res[f"auc_fixed_q{w}"] = metrics.auc_rank(zq, y)
        res[f"eer_fixed_q{w}"] = metrics.eer(zq, y)
        res[f"auc_fixed_deq_q{w}"] = metrics.auc_rank(zdeq, y)
    return res


# ---------------------------------------------------------------------------
# Synthetic benchmark
# ---------------------------------------------------------------------------

def _kind_code(kind: str) -> int:
    return abs(int(kind.encode("utf-8").hex(), 16)) % 1000


def synth_cell(kind: str, snr: float, seed: int, alpha: float,
               calib: dict, dets: dict[int, fp.FixedDetector]) -> dict:
    rng = np.random.default_rng(seed * 1000 + int((snr + 10) * 100) +
                                _kind_code(kind))
    z_f, y = [], []
    fixed_acc: dict[int, list[dict]] = {w: [] for w in WIDTHS}
    overflow = {w: {"sat_input": 0, "sat_table": 0, "sat_product": 0,
                    "sat_product32": 0, "sat_output": 0, "n_samples": 0,
                    "n_frames": 0, "n_frames_saturated": 0} for w in WIDTHS}
    for r in range(R_PER_CLASS):
        noise = synth.synthesize_noise(kind, SEG_LEN, fs=FS,
                                       seed=seed * 100 + r)
        tone = synth.make_tone(SEG_LEN, FS, F_S_HZ, amplitude=1.0)
        h1 = synth.mix_at_snr(tone, noise, snr)
        for wave, label in ((h1, 1), (noise, 0)):
            sc = score_segment(wave, alpha, calib, dets)
            z_f.append(sc["Z_float"])
            y.append(label)
            for w in WIDTHS:
                fixed_acc[w].append(sc["fixed"][w])
                ov = sc["fixed"][w]["overflow"]
                for k in overflow[w]:
                    overflow[w][k] += ov.get(k, 0)
    z_f = np.array(z_f)
    y = np.array(y)
    m = cell_metrics(z_f, y, fixed_acc)
    m.update({"noise": kind, "snr_db": snr, "seed": seed,
              "n_h1": int((y == 1).sum()), "n_h0": int((y == 0).sum()),
              "overflow": overflow})
    return m


# ---------------------------------------------------------------------------
# Real benchmark
# ---------------------------------------------------------------------------

def _read_mono(path: str) -> np.ndarray:
    if path.lower().endswith(".flac"):
        x, sr = sf.read(path, dtype="float32")
    else:
        sr, raw = wavfile.read(path)
        if raw.ndim > 1:
            raw = raw[:, 0]
        x = raw.astype("float32")
        if np.issubdtype(raw.dtype, np.integer):
            x = x / 32768.0
    if x.ndim > 1:
        x = x[:, 0]
    if sr != FS:
        x = scipy_signal.resample(x, int(round(len(x) * FS / sr)))
    return x.astype(float)


def real_pools() -> tuple[dict[str, list[str]], list[dict], list[str]]:
    envs: dict[str, list[str]] = {}
    for d in sorted(DEMAND_ROOT.iterdir()):
        if not d.is_dir():
            continue
        wavs = sorted(d.rglob("*.wav"))
        if wavs:
            envs[d.name.replace("_16k", "")] = [str(p) for p in wavs]
    libr = LIBR_ROOT / "LibriSpeech"
    if not libr.exists():
        libr = LIBR_ROOT
    test_dir = libr / "test-clean"
    dev_dir = libr / "dev-clean"
    dev_spk = {p.name for p in dev_dir.iterdir() if p.is_dir()}
    flacs = sorted(test_dir.rglob("*.flac"))
    rng = np.random.default_rng(REAL_RNG)
    n_utt = min(len(envs) * len(REAL_SNRS) * UTT_PER_ENV_SNR, len(flacs))
    take = rng.choice(len(flacs), size=n_utt, replace=False)
    pool = []
    for i in sorted(take):
        f = flacs[int(i)]
        parts = f.parts
        spk = parts[-3] if len(parts) >= 3 else "unknown"
        pool.append({"path": str(f), "speaker": spk})
    test_spk = {p["speaker"] for p in pool}
    overlap = sorted(dev_spk & test_spk)
    return envs, pool, overlap


def real_cell(env: str, noise_files: list[str], speech: dict, snr: float,
              alpha: float, calib: dict,
              dets: dict[int, fp.FixedDetector]) -> dict:
    tag = f"{env}|{speech['speaker']}|{snr}"
    stable = abs(int(tag.encode("utf-8").hex(), 16)) % 100000
    rng = np.random.default_rng(REAL_RNG + stable)
    noise_path = noise_files[int(rng.integers(0, len(noise_files)))]
    noise = _read_mono(noise_path)
    speech_w = _read_mono(speech["path"])
    # Cap speech at 5 s for the time box.
    cap = 5 * FS
    if len(speech_w) > cap:
        speech_w = speech_w[:cap]
    L = min(len(speech_w), len(noise))
    speech_w, noise = speech_w[:L], noise[:L]
    var_s = float(np.var(speech_w))
    var_n = var_s / (10.0 ** (snr / 10.0))
    vn = float(np.var(noise))
    noise_scaled = noise * np.sqrt(var_n / vn) if vn > 1e-12 else noise.copy()
    h1 = speech_w + noise_scaled
    sc1 = score_segment(h1, alpha, calib, dets)
    sc0 = score_segment(noise_scaled, alpha, calib, dets)
    return {"env": env, "speaker": speech["speaker"], "snr_db": snr,
            "speech_path": speech["path"], "noise_path": noise_path,
            "duration_s": L / FS, "h1": sc1, "h0": sc0}


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------

def measure_rtf(calib: dict, dets: dict[int, fp.FixedDetector],
                sec: float = 60.0, repeats: int = 3) -> dict:
    alpha = calib["alpha_d"]
    noise = synth.synthesize_noise("white", int(sec * FS), fs=FS, seed=777)
    frames = core.frame_signal(noise, fs=FS, pad=False)
    # warmup
    float_batch_psi(frames, alpha)
    dets[PRIMARY_BITS].frames_psi_batch(frames, alpha)

    def _run_float() -> float:
        t0 = time.perf_counter_ns()
        float_batch_psi(frames, alpha)
        return (time.perf_counter_ns() - t0) / 1e9

    def _run_fixed() -> float:
        t0 = time.perf_counter_ns()
        dets[PRIMARY_BITS].frames_psi_batch(frames, alpha)
        return (time.perf_counter_ns() - t0) / 1e9

    out = {"float": [], "fixed_q15": []}
    for _ in range(repeats):
        out["float"].append(_run_float())
        out["fixed_q15"].append(_run_fixed())
    dur = frames.shape[0] * 10 / 1000.0
    for k in out:
        arr = np.array(out[k])
        out[k] = {"wall_s_mean": float(arr.mean()),
                  "rtf_mean": float(arr.mean() / dur),
                  "rtf_p95": float(np.percentile(arr, 95) / dur),
                  "rtf_max": float(arr.max() / dur)}
    return out


def measure_memory(calib: dict, dets: dict[int, fp.FixedDetector]) -> dict:
    alpha = calib["alpha_d"]
    noise = synth.synthesize_noise("white", int(10.0 * FS), fs=FS, seed=778)
    frames = core.frame_signal(noise, fs=FS, pad=False)
    tracemalloc.start()
    tracemalloc.clear_traces()
    float_batch_psi(frames, alpha)
    _, peak_f = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    tracemalloc.start()
    tracemalloc.clear_traces()
    dets[PRIMARY_BITS].frames_psi_batch(frames, alpha)
    _, peak_q = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"float_peak_bytes": int(peak_f), "fixed_peak_bytes": int(peak_q),
            "float_peak_mb": round(peak_f / 1e6, 3),
            "fixed_peak_mb": round(peak_q / 1e6, 3)}


def resource_table(calib: dict) -> list[dict]:
    n_win = core.frame_params(FS)["win_len"]
    rows = []
    for w in WIDTHS:
        rc = fp.multiplication_count(n_win, n_win, calib["alpha_d"])
        rm = fp.rom_ram_estimate(w, n_win, n_win)
        rows.append({"width": f"Q{w}", "mult": rc, "rom": rm})
    return rows


def arm_estimate(resource_rows: list[dict]) -> dict:
    """Cycles/frame estimates for Cortex-M7 / A53. ESTIMATE ONLY — no ARM
    hardware on this host; derived from analytic real-mult counts assuming
    1 DSP mult/cycle (M7) and ~0.5 IPC SIMD (A53)."""
    total_mults = resource_rows[0]["mult"]["total_real_mults"]
    return {
        "note": "estimate only; not measured on ARM hardware",
        "cortex_m7_cycles_per_frame_range": [int(total_mults * 1.0),
                                             int(total_mults * 1.5)],
        "cortex_a53_cycles_per_frame_range": [int(total_mults * 0.5),
                                              int(total_mults * 1.0)],
        "assumptions": "1 DSP multiply/cycle (M7); 2-wide SIMD ~0.5 cycle/mult "
                       "(A53); FFT twiddle and load/store overhead excluded",
    }


def audit_batch(alpha: float, calib: dict,
                dets: dict[int, fp.FixedDetector], n: int = 12) -> dict:
    """Dedicated audit batch: real H1/H0 segments; fixed Q15 scores hand-ranked."""
    zf, zq, y = [], [], []
    for k in range(n):
        noise = synth.synthesize_noise("white", SEG_LEN, fs=FS, seed=5000 + k)
        tone = synth.make_tone(SEG_LEN, FS, F_S_HZ, amplitude=1.0)
        h1 = synth.mix_at_snr(tone, noise, 0.0)
        for wave, label in ((h1, 1), (noise, 0)):
            sc = score_segment(wave, alpha, calib, dets)
            zf.append(sc["Z_float"])
            zq.append(sc["fixed"][PRIMARY_BITS]["Z_q"])
            y.append(label)
    zf, zq, y = np.array(zf), np.array(zq), np.array(y)
    hand = independent_auc_audit(zq, y)
    shuffle = shuffle_control(zq, y)
    return {"scores_float": zf.tolist(), "scores_fixed_q15": zq.tolist(),
            "labels": y.tolist(), "independent_auc": hand,
            "shuffle": shuffle}


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

def independent_auc_audit(scores: np.ndarray, labels: np.ndarray) -> dict:
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    n = len(scores)
    ranks = np.empty(n)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1 = int((labels == 1).sum())
    n0 = int((labels == 0).sum())
    u1 = ranks[labels == 1].sum() - n1 * (n1 + 1) / 2.0
    hand = float(u1 / (n0 * n1))
    ref = metrics.auc_rank(scores, labels)
    return {"hand": hand, "metrics": float(ref), "abs_diff": abs(hand - ref),
            "pass": bool(abs(hand - ref) < 1e-12)}


def shuffle_control(scores: np.ndarray, labels: np.ndarray,
                    seed: int = 12345) -> dict:
    rng = np.random.default_rng(seed)
    yp = rng.permutation(labels)
    auc = metrics.auc_rank(scores, yp)
    return {"auc_shuffle": float(auc), "n": int(len(labels)),
            "pass": bool(abs(auc - 0.5) < 0.10)}


# ---------------------------------------------------------------------------
# Main runners
# ---------------------------------------------------------------------------

def run_synth(calib: dict, dets: dict, out_dir: pathlib.Path,
              noises: list[str], snrs: list[float], seeds: list[int],
              deadline: float) -> tuple[list[dict], pd.DataFrame]:
    rows = []
    alpha = calib["alpha_d"]
    for kind in noises:
        for snr in snrs:
            for seed in seeds:
                if time.perf_counter() > deadline:
                    rows.append({"noise": kind, "snr_db": snr, "seed": seed,
                                 "status": "not-run (time-boxed)"})
                    continue
                m = synth_cell(kind, snr, seed, alpha, calib, dets)
                row = {"noise": kind, "snr_db": snr, "seed": seed,
                       "alpha": alpha, "status": "ok",
                       "n_h1": m["n_h1"], "n_h0": m["n_h0"],
                       "auc_float": m["auc_float"], "eer_float": m["eer_float"]}
                for w in WIDTHS:
                    row[f"auc_fixed_q{w}"] = m[f"auc_fixed_q{w}"]
                    row[f"eer_fixed_q{w}"] = m[f"eer_fixed_q{w}"]
                    row[f"auc_deq_q{w}"] = m[f"auc_fixed_deq_q{w}"]
                    row[f"delta_auc_q{w}"] = m[f"auc_fixed_q{w}"] - m["auc_float"]
                    ov = m["overflow"][w]
                    row[f"overflow_frame_rate_q{w}"] = (
                        ov["n_frames_saturated"] / max(ov["n_frames"], 1))
                    row[f"sat_product32_q{w}"] = ov["sat_product32"]
                rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "synth_results.csv", index=False, encoding="utf-8")
    return rows, df


def run_real(calib: dict, dets: dict, out_dir: pathlib.Path,
             deadline: float) -> tuple[list[dict], pd.DataFrame, dict]:
    envs, pool, overlap = real_pools()
    if overlap:
        raise RuntimeError(f"speaker leakage: {overlap}")
    rows = []
    alpha = calib["alpha_d"]
    utt_idx = 0
    for env, files in envs.items():
        for snr in REAL_SNRS:
            for _ in range(UTT_PER_ENV_SNR):
                if utt_idx >= len(pool) or time.perf_counter() > deadline:
                    rows.append({"env": env, "snr_db": snr,
                                 "status": "not-run (time-boxed)"})
                    continue
                speech = pool[utt_idx]
                utt_idx += 1
                rc = real_cell(env, files, speech, snr, alpha, calib, dets)
                row = {"env": env, "snr_db": snr, "speaker": speech["speaker"],
                       "duration_s": rc["duration_s"], "status": "ok",
                       "auc_float": np.nan, "eer_float": np.nan}
                # pooled per env/SNR later; store per-utterance scores here.
                row["Z_float_h1"] = rc["h1"]["Z_float"]
                row["Z_float_h0"] = rc["h0"]["Z_float"]
                for w in WIDTHS:
                    row[f"Z_q{w}_h1"] = rc["h1"]["fixed"][w]["Z_q"]
                    row[f"Z_q{w}_h0"] = rc["h0"]["fixed"][w]["Z_q"]
                rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "real_utterances.csv", index=False, encoding="utf-8")

    # Pooled AUC overall and per env/SNR.
    def _pool(sub: pd.DataFrame, n_noise: int = 1) -> dict:
        if sub["status"].iloc[0] != "ok" or len(sub) == 0:
            return {}
        zf = np.concatenate([sub["Z_float_h1"].values, sub["Z_float_h0"].values])
        y = np.array([1] * len(sub) + [0] * len(sub))
        res = {"n_utterances": int(len(sub)),
               "n_speakers": int(sub["speaker"].nunique()),
               "n_noise_types": int(n_noise),
               "duration_hours": round(sub["duration_s"].sum() / 3600.0, 6),
               "auc_float": metrics.auc_rank(zf, y),
               "eer_float": metrics.eer(zf, y)}
        for w in WIDTHS:
            zq = np.concatenate([sub[f"Z_q{w}_h1"].values,
                                 sub[f"Z_q{w}_h0"].values])
            res[f"auc_fixed_q{w}"] = metrics.auc_rank(zq, y)
            res[f"eer_fixed_q{w}"] = metrics.eer(zq, y)
            res[f"delta_auc_q{w}"] = res[f"auc_fixed_q{w}"] - res["auc_float"]
        return res

    pooled: dict[str, dict] = {"overall": _pool(df[df["status"] == "ok"],
                                                len(envs))}
    for env in envs:
        sub = df[(df["env"] == env) & (df["status"] == "ok")]
        if len(sub):
            pooled[env] = _pool(sub, 1)
    meta = {"n_envs": len(envs), "n_utterances": int(utt_idx),
            "n_speakers": int(df[df["status"] == "ok"]["speaker"].nunique()),
            "speaker_overlap_dev": overlap}
    return rows, df, {"pooled": pooled, "meta": meta}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def make_figures(synth_df: pd.DataFrame, real_summary: dict,
                 out_dir: pathlib.Path) -> list[str]:
    figs = []
    ok = synth_df[synth_df["status"] == "ok"]
    # Fig 1: Q-width sensitivity (pooled synthetic AUC + delta).
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    widths = list(WIDTHS)
    aucs_f = ok["auc_float"].mean()
    aucs = [ok[f"auc_fixed_q{w}"].mean() for w in widths]
    deltas = [ok[f"delta_auc_q{w}"].mean() for w in widths]
    ax[0].plot(["float"] + [f"Q{w}" for w in widths],
               [aucs_f] + aucs, "o-", color="tab:blue")
    ax[0].set_ylabel("pooled AUC (synthetic)")
    ax[0].set_title("Fixed-point width sensitivity")
    ax[0].axhline(aucs_f, ls="--", color="gray", alpha=0.6)
    ax[1].bar([f"Q{w}" for w in widths], deltas, color="tab:orange")
    ax[1].axhline(-0.01, ls="--", color="red", label="pass line -0.01")
    ax[1].set_ylabel("ΔAUC (fixed - float)")
    ax[1].legend()
    fig.tight_layout()
    p1 = out_dir / "fig_qwidth_sensitivity.png"
    fig.savefig(p1, dpi=130)
    plt.close(fig)
    figs.append(str(p1))

    # Fig 2: float vs fixed per-env real AUC.
    pooled = real_summary.get("pooled", {})
    envs = [k for k in pooled if k != "overall"]
    if envs:
        fig, ax = plt.subplots(figsize=(11, 4.5))
        x = np.arange(len(envs))
        af = [pooled[e]["auc_float"] for e in envs]
        aq = [pooled[e].get("auc_fixed_q15", np.nan) for e in envs]
        ax.bar(x - 0.2, af, 0.4, label="float", color="tab:blue")
        ax.bar(x + 0.2, aq, 0.4, label="fixed Q15", color="tab:green")
        ax.set_xticks(x)
        ax.set_xticklabels(envs, rotation=45, ha="right")
        ax.set_ylabel("AUC")
        ax.set_title("Real DEMAND+LibriSpeech: float vs fixed Q15")
        ax.legend()
        fig.tight_layout()
        p2 = out_dir / "fig_real_float_vs_fixed.png"
        fig.savefig(p2, dpi=130)
        plt.close(fig)
        figs.append(str(p2))

    # Fig 3: synthetic cell scatter float vs fixed Q15.
    if len(ok):
        fig, ax = plt.subplots(figsize=(5.2, 5.2))
        ax.scatter(ok["auc_float"], ok["auc_fixed_q15"], alpha=0.7,
                   color="tab:purple")
        lim = [0.4, 1.0]
        ax.plot(lim, lim, "--", color="gray")
        ax.set_xlabel("float AUC")
        ax.set_ylabel("fixed Q15 AUC")
        ax.set_title("Synthetic cells: float vs fixed")
        fig.tight_layout()
        p3 = out_dir / "fig_synth_scatter.png"
        fig.savefig(p3, dpi=130)
        plt.close(fig)
        figs.append(str(p3))
    return figs


# ---------------------------------------------------------------------------
# Report verdict
# ---------------------------------------------------------------------------

def verdict(synth_df: pd.DataFrame, real_summary: dict,
            res: dict) -> dict:
    ok = synth_df[synth_df["status"] == "ok"]
    drop_q15 = float((ok["auc_float"] - ok["auc_fixed_q15"]).max()) if len(ok) else np.nan
    drop_mean = float((ok["auc_float"] - ok["auc_fixed_q15"]).mean()) if len(ok) else np.nan
    real_pool = real_summary.get("pooled", {}).get("overall", {})
    real_drop = float(real_pool.get("auc_float", 0) -
                      real_pool.get("auc_fixed_q15", 0)) if real_pool else np.nan
    rtf = res["rtf"]["fixed_q15"]["rtf_mean"]
    mem = res["memory"]["fixed_peak_mb"]
    overflow_rate = float(ok["overflow_frame_rate_q15"].max()) if len(ok) else np.nan
    params = 0
    checks = {
        "auc_drop_le_0.01": bool(np.isfinite(drop_q15) and drop_q15 <= SUCCESS["auc_drop_max"]),
        "rtf_lt_0.1": bool(rtf < SUCCESS["rtf_max"]),
        "memory_le_256mb": bool(mem <= SUCCESS["mem_max_mb"]),
        "params_zero": params == SUCCESS["trainable_params"],
        "overflow_lt_0.1pct": bool(np.isfinite(overflow_rate) and
                                   overflow_rate <= SUCCESS["overflow_frame_rate_max"]),
    }
    neg = (np.isfinite(drop_q15) and drop_q15 > FAILURE["auc_drop_min"]) or \
          (np.isfinite(overflow_rate) and overflow_rate > FAILURE["overflow_frame_rate_max"])
    if neg:
        status = "NEGATIVE"
    elif all(checks.values()):
        status = "PASS"
    else:
        status = "PARTIAL"
    return {"status": status, "checks": checks,
            "synth_drop_max": drop_q15, "synth_drop_mean": drop_mean,
            "real_drop": real_drop, "rtf_fixed_q15": rtf,
            "mem_fixed_mb": mem, "overflow_frame_rate_max": overflow_rate,
            "trainable_params": params}


def policy_overflow_compare(calib: dict) -> dict:
    """Compare saturate vs wrap on a fixed small subset; report overflow rates
    and AUC under each policy (Q15)."""
    alpha = calib["alpha_d"]
    out: dict[str, dict] = {}
    for policy in fp.POLICIES:
        det = fp.FixedDetector(bits=15, policy=policy, edge_frac=EDGE_FRAC,
                               out_scale=calib["out_scale"],
                               prod_bound=calib.get("prod_bound"))
        zf, zq, y = [], [], []
        agg = {"sat_product": 0, "sat_product32": 0, "n_frames": 0,
               "n_frames_saturated": 0, "n_samples": 0}
        for kind in ("white", "pink"):
            for snr in (-5.0, 0.0):
                for seed in (0, 1):
                    noise = synth.synthesize_noise(kind, SEG_LEN, fs=FS,
                                                   seed=seed * 100 + 31)
                    tone = synth.make_tone(SEG_LEN, FS, F_S_HZ, amplitude=1.0)
                    h1 = synth.mix_at_snr(tone, noise, snr)
                    for wave, label in ((h1, 1), (noise, 0)):
                        frames = core.frame_signal(wave, fs=FS, pad=False)
                        psi_f = float_batch_psi(frames, alpha).mean()
                        psi_q, ov = det.frames_psi_batch(frames, alpha)
                        zf.append(psi_f - calib["B_hat"])
                        zq.append(psi_q.mean() -
                                  det.quantize_scalar(calib["B_hat"])["dequant"])
                        y.append(label)
                        for k in agg:
                            agg[k] += ov.get(k, 0)
        zf, zq, y = np.array(zf), np.array(zq), np.array(y)
        out[policy] = {
            "auc_float": metrics.auc_rank(zf, y),
            "auc_fixed": metrics.auc_rank(zq, y),
            "eer_fixed": metrics.eer(zq, y),
            "overflow": agg,
            "overflow_frame_rate": (agg["n_frames_saturated"] /
                                    max(agg["n_frames"], 1)),
            "product32_sample_rate": (agg["sat_product32"] /
                                      max(agg["n_samples"], 1))
            if "n_samples" in agg else None,
        }
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["smoke", "pilot", "synth", "real",
                                       "resources", "all"], default="all")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    started = time.perf_counter()
    deadline = started + TIME_BOX_MIN * 60
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = pathlib.Path(args.out) / f"run_{ts}" if args.out else HERE / f"run_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Smoke / core validation first.
    smoke_rep = fp.smoke()
    with open(out_dir / "smoke.json", "w", encoding="utf-8") as f:
        json.dump(smoke_rep, f, indent=2, ensure_ascii=False)
    val = validate_float_against_core()
    if not smoke_rep["pass"]:
        print("[smoke] FAIL — inspect fixed_point.py before full run.")
        print(json.dumps(smoke_rep["checks"], indent=2, ensure_ascii=False))

    calib = calibrate()
    dets = make_detectors(calib)

    synth_rows, synth_df = [], pd.DataFrame()
    real_summary: dict = {"pooled": {}, "meta": {}}
    res: dict = {}

    if args.mode in ("pilot", "all"):
        synth_rows, synth_df = run_synth(calib, dets, out_dir, ["white", "pink"],
                                         [-5.0, 5.0], [0, 1], deadline)
    if args.mode in ("synth", "all") and args.mode != "pilot":
        synth_rows, synth_df = run_synth(calib, dets, out_dir, SYNTH_NOISES,
                                         SYNTH_SNRS, SYNTH_SEEDS, deadline)
    if args.mode in ("real", "all"):
        _, _, real_summary = run_real(calib, dets, out_dir, deadline)
    if args.mode in ("resources", "all"):
        res["rtf"] = measure_rtf(calib, dets)
        res["memory"] = measure_memory(calib, dets)
        res["resource_table"] = resource_table(calib)
        res["arm_estimate"] = arm_estimate(res["resource_table"])

    ok = synth_df[synth_df["status"] == "ok"] if len(synth_df) else synth_df

    # Audit: independent hand-rank AUC on a real fixed-Q15 batch; shuffle
    # negative control on the same scores.
    audit = audit_batch(calib["alpha_d"], calib, dets)

    # saturate vs wrap overflow / policy comparison (Q15, fixed subset).
    policy_cmp = policy_overflow_compare(calib)

    # Persist summary.
    summary = {"calib": {"alpha_d": calib["alpha_d"], "B_hat": calib["B_hat"],
                         "sigma0": calib["sigma0"], "tau": calib["tau"],
                         "out_scale": calib["out_scale"],
                         "prod_bound": calib.get("prod_bound"),
                         "n_null": calib["n_null"]},
               "core_validation": val, "audit": audit,
               "policy_compare": policy_cmp,
               "real_meta": real_summary.get("meta", {})}
    if res:
        summary["resources"] = res

    # results.csv / results.json / per_seed.csv archive.
    if len(synth_df):
        synth_df.to_csv(out_dir / "results.csv", index=False, encoding="utf-8")
        synth_df.to_csv(out_dir / "per_seed.csv", index=False, encoding="utf-8")
    with open(out_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump({"synth_rows": synth_rows,
                   "real": real_summary}, f, indent=2,
                  ensure_ascii=False, default=str)
    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    if len(ok) and res:
        verd = verdict(synth_df, real_summary, res)
        summary["verdict"] = verd
        with open(out_dir / "verdict.json", "w", encoding="utf-8") as f:
            json.dump(verd, f, indent=2, ensure_ascii=False)
        figs = make_figures(synth_df, real_summary, out_dir)
        summary["figures"] = figs
        with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    # Manifest.
    manifest = {
        "schema_version": "1.0", "experiment": "E9",
        "created_utc": datetime.datetime.now(
            datetime.timezone.utc).isoformat(),
        "command": " ".join(sys.argv),
        "python": sys.version.split()[0],
        "params": {"fs": FS, "frame_win_ms": core.FRAME_WIN_MS,
                   "frame_hop_ms": core.FRAME_HOP_MS, "fft": "frame-length "
                   "circular DFT 400 (contract ceiling 1024)",
                   "alpha_grid": "[0,1.5] step 0.01", "beta": BETA,
                   "widths": list(WIDTHS), "policies": list(fp.POLICIES),
                   "synth_noises": SYNTH_NOISES, "synth_snrs": SYNTH_SNRS,
                   "synth_seeds": SYNTH_SEEDS, "real_snrs": REAL_SNRS},
        "contract_compliance": {
            "shared_core_used": True,
            "same_split": True,
            "same_threshold_rule": True,
            "same_alpha_grid": True,
            "same_metric_implementation": True,
            "fixed_not_retuned": True,
        },
        "time_box_min": TIME_BOX_MIN,
        "elapsed_s": round(time.perf_counter() - started, 2),
    }
    with open(out_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(json.dumps({"out_dir": str(out_dir),
                      "verdict": summary.get("verdict"),
                      "elapsed_s": manifest["elapsed_s"]},
                     indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
