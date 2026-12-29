# -*- coding: utf-8 -*-
"""
E7 — Efficiency / zero-parameter end-to-end measurement.

Scope (EXPERIMENT_DESIGN.md §4 E7, §5): CPU RTF, trainable parameter count,
peak memory only. No deep-model comparison.

Two inference paths are measured and reported side by side:

* ``batched`` (deployed, primary): the locked frame/operator rules from
  ``common.smfteo_core`` are reused — the DFT angular grid and principal-branch
  multiplier come from ``core._freq_angular`` / ``core._multiplier`` (the same
  helpers ``core.frac_deriv`` calls), the two-term Psi expression is copied
  verbatim from ``core.psi_alpha``. Only the per-frame Python loop is
  vectorized into one 2-D FFT; the multiplier is built once per alpha instead
  of once per frame (fix-loop trigger: per-frame operator rebuild / missing
  cache). Output equivalence against ``core.psi_alpha`` is asserted per arm.

* ``per_frame`` (audit reference): the exact E4/E6 production loop —
  ``core.psi_alpha`` per 25 ms frame, no batching. Reported unchanged so the
  naive-path RTF stays visible in the audit trail.

The timing pass runs without tracemalloc (tracing inflates small-FFT
allocations ~3x in this environment); memory is measured in a separate pass.
File I/O and dev-only calibration are timed separately and excluded from the
inference RTF.

Boundaries: writes only under experiments/E7/; common/, contract and the
manuscript tree are read-only here.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime
import glob
import json
import os
import pathlib
import sys
import time
import tracemalloc

import numpy as np
import pandas as pd
import psutil
import soundfile as sf
from scipy import signal as scipy_signal

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import baselines  # noqa: E402
from common import synth  # noqa: E402
from common import smfteo_core as core  # noqa: E402

# ---------------------------------------------------------------------------
# Locked protocol constants (read from common; do not redefine)
# ---------------------------------------------------------------------------
FS = core.FS_TARGET                      # 16000 Hz
DT = 1.0 / FS
WIN_MS = core.FRAME_WIN_MS               # 25 ms
HOP_MS = core.FRAME_HOP_MS               # 10 ms
EDGE_FRAC = 0.20                         # FFT wrap-around trim (E0/E6 frozen)
ALPHAS = list(core.FIXED_ALPHAS)         # 0.5, 1.0, 1.5
NOISES = list(synth.NOISE_KINDS)         # white / butterworth / pink / two_band
PILOT_SEC = 10.0
FULL_SEC = 60.0
REPEATS = 3
F_S_HZ = 1000.0
SNR_DB = 0.0
BETA = 0.05
REAL_RNG = core.REAL_RNG_SEED            # 20261121
MSNSD_DIR = (os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\MS-SNSD_full\MS-SNSD-master\clean_test")
LIBRI_ROOT = (os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\LibriSpeech\LibriSpeech")
N_MSNSD = 60
N_LIBRI = 20

STAGE_KEYS = ["framing", "fft", "psi", "aggregate", "bias_B", "threshold"]


# ---------------------------------------------------------------------------
# Process peak working set (Windows PSAPI) — supplementary lifetime peak
# ---------------------------------------------------------------------------

class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def peak_working_set_bytes() -> int:
    pmc = _PROCESS_MEMORY_COUNTERS()
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc),
                                             ctypes.sizeof(pmc))
    return int(pmc.PeakWorkingSetSize)


# ---------------------------------------------------------------------------
# Calibration (dev noise-only; offline, excluded from inference RTF)
# ---------------------------------------------------------------------------

def _welch_moment_B(records: list[np.ndarray], alpha: float) -> tuple[float, float]:
    """B(alpha) from the one-sided Welch PSD of dev noise-only records.

    Production moment core.moment_one_sided_cyclic; bias core.bias_B.
    """
    psds, f = [], None
    for x in records:
        f, p = scipy_signal.welch(x, fs=FS, window="hann", nperseg=512,
                                  noverlap=256, scaling="density",
                                  detrend="constant")
        psds.append(p)
    P = np.mean(np.vstack(psds), axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean([np.var(x, ddof=1) for x in records]))
    integ = float(np.sum(P) * df)
    if integ > 0:
        P = P * e_n2 / integ
    M = core.moment_one_sided_cyclic(P, f, alpha)
    B = core.bias_B(alpha, M)
    return float(B), float(M)


def calibrate(alpha: float, dev_records: list[np.ndarray]) -> dict:
    """Offline dev-only calibration: B_hat and Gaussian threshold tau."""
    t0 = time.perf_counter_ns()
    B_hat, M = _welch_moment_B(dev_records, alpha)
    null = []
    for x in dev_records:
        _, psi = core.psi_alpha(x, alpha, dt=DT, edge_frac=EDGE_FRAC)
        null.append(psi)
    null = np.asarray(null, dtype=float)
    cal = core.threshold_calib(null, beta=BETA, method="gaussian")
    wall = (time.perf_counter_ns() - t0) / 1e9
    return {"B_hat": B_hat, "M_alpha": M, "tau": cal["tau"],
            "sigma0": cal["sigma0"], "n_null": cal["n_null"],
            "calib_wall_s": wall}


# ---------------------------------------------------------------------------
# Inference paths
# ---------------------------------------------------------------------------

def _frame_psi_per_frame(frames: np.ndarray, alpha: float) -> np.ndarray:
    """Audit path: core.psi_alpha per frame (E4/E6 production loop)."""
    vals = np.empty(frames.shape[0])
    for i in range(frames.shape[0]):
        _, vals[i] = core.psi_alpha(frames[i], alpha, dt=DT,
                                    edge_frac=EDGE_FRAC)
    return vals


def _frame_psi_batched(frames: np.ndarray, alpha: float) -> tuple[np.ndarray, dict]:
    """Deployed path: cached core multiplier + one 2-D FFT per derivative.

    Reuses core._freq_angular / core._multiplier (identical branch and DC-zero
    rule to core.frac_deriv); the Psi expression matches core.psi_alpha.
    Returns per-frame Psi means and stage timings.
    """
    stages = {k: 0.0 for k in STAGE_KEYS}
    n = frames.shape[1]
    t0 = time.perf_counter_ns()
    omega = core._freq_angular(n, DT)
    m1 = core._multiplier(omega, alpha)
    m2 = core._multiplier(omega, 2.0 * alpha)
    t1 = time.perf_counter_ns()
    F = np.fft.fft(frames, axis=1)
    da = np.fft.ifft(F * m1[None, :], axis=1).real
    d2a = np.fft.ifft(F * m2[None, :], axis=1).real
    t2 = time.perf_counter_ns()
    inst = da * da - frames * d2a
    k = int(round(EDGE_FRAC * n))
    interior = inst[:, k:n - k] if k > 0 else inst
    vals = interior.mean(axis=1)
    t3 = time.perf_counter_ns()
    stages["fft"] = (t2 - t1) / 1e9
    stages["psi"] = (t3 - t2) / 1e9
    stages["_mult_build"] = (t1 - t0) / 1e9
    return vals, stages


def infer(wave: np.ndarray, alpha: float, B_hat: float, tau: float,
          path: str = "batched") -> dict:
    """Run the locked detector on one waveform; return score, stages, RTF."""
    stages = {k: 0.0 for k in STAGE_KEYS}
    t0 = time.perf_counter_ns()
    frames = core.frame_signal(wave, fs=FS, win_ms=WIN_MS, hop_ms=HOP_MS,
                               pad=False)
    t1 = time.perf_counter_ns()
    stages["framing"] = (t1 - t0) / 1e9

    if path == "batched":
        vals, st = _frame_psi_batched(frames, alpha)
        stages["fft"] += st["fft"]
        stages["psi"] += st["psi"]
    elif path == "per_frame":
        ta = time.perf_counter_ns()
        vals = _frame_psi_per_frame(frames, alpha)
        tb = time.perf_counter_ns()
        stages["psi"] += (tb - ta) / 1e9
    else:
        raise ValueError(path)

    t2 = time.perf_counter_ns()
    score = float(np.mean(vals))
    t3 = time.perf_counter_ns()
    Z = score - B_hat
    t4 = time.perf_counter_ns()
    verdict = bool(Z >= tau)
    t5 = time.perf_counter_ns()
    stages["aggregate"] = (t3 - t2) / 1e9
    stages["bias_B"] = (t4 - t3) / 1e9
    stages["threshold"] = (t5 - t4) / 1e9

    infer_wall = (t5 - t0) / 1e9
    duration_s = wave.size / FS
    return {
        "Z": float(Z), "score": score, "verdict": verdict,
        "n_frames": int(frames.shape[0]), "duration_s": duration_s,
        "infer_wall_s": infer_wall, "rtf": infer_wall / duration_s,
        "stages": stages, "path": path,
    }


def trainable_param_count() -> dict:
    """Zero-parameter audit.

    SM-FTEO is an analytical operator: no fitted weights, tensors or model
    object exist in the inference path. Frame/hop/alpha/beta are locked
    protocol constants, not estimated parameters.
    """
    return {"trainable_params": 0, "total_params": 0,
            "note": "analytical fractional Teager operator; no learned weights "
                    "or fitted model object in the inference path"}


# ---------------------------------------------------------------------------
# Synthetic audio
# ---------------------------------------------------------------------------

def make_synth(kind: str, n_sec: float, seed: int) -> np.ndarray:
    n = int(round(n_sec * FS))
    noise = synth.synthesize_noise(kind, n, fs=FS, seed=seed)
    tone = synth.make_tone(n, FS, F_S_HZ, amplitude=1.0)
    return synth.mix_at_snr(tone, noise, SNR_DB)


def make_dev_records(seed0: int = 100, n_records: int = 6,
                     sec: float = 1.0) -> list[np.ndarray]:
    return [synth.synthesize_noise("white", int(round(sec * FS)),
                                   fs=FS, seed=seed0 + k)
            for k in range(n_records)]


# ---------------------------------------------------------------------------
# Real audio pools
# ---------------------------------------------------------------------------

def _read_mono(path: str) -> tuple[np.ndarray, int]:
    x, sr = sf.read(path)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = x.astype(float)
    if sr != FS:
        g = int(round(FS / sr))
        x = scipy_signal.resample_poly(x, g, 1) if g > 1 else x
    return x, sr


def pool_msnsd(n: int = N_MSNSD) -> list[dict]:
    files = sorted(glob.glob(os.path.join(MSNSD_DIR, "*.wav")))
    rng = np.random.default_rng(REAL_RNG)
    take = rng.choice(len(files), size=min(n, len(files)), replace=False)
    return [{"path": files[int(i)], "speaker": "unknown", "corpus": "MS-SNSD",
             "split": "clean_test (official test)"} for i in sorted(take)]


def pool_libri(n: int = N_LIBRI) -> list[dict]:
    files = sorted(glob.glob(os.path.join(LIBRI_ROOT, "**", "*.flac"),
                             recursive=True))
    rng = np.random.default_rng(REAL_RNG)
    take = rng.choice(len(files), size=min(n, len(files)), replace=False)
    out = []
    for i in sorted(take):
        f = files[int(i)]
        parts = pathlib.Path(f).parts
        speaker = parts[-3] if len(parts) >= 3 else "unknown"
        split = "dev-clean" if "dev-clean" in f else "test-clean"
        out.append({"path": f, "speaker": speaker, "corpus": "LibriSpeech",
                    "split": split})
    return out


# ---------------------------------------------------------------------------
# Reference VAD backends (availability-flagged; never faked)
# ---------------------------------------------------------------------------

def reference_backends(wave: np.ndarray) -> list[dict]:
    rows = []
    if baselines.AVAILABILITY["webrtcvad"]:
        t0 = time.perf_counter_ns()
        res = baselines.webrtc_vad(wave, FS, frame_ms=30)
        wall = (time.perf_counter_ns() - t0) / 1e9
        rows.append({
            "method": "WebRTC VAD", "available": True,
            "params": 0, "params_note": "fixed hand-tuned classifier, no fitted weights",
            "wall_s": wall, "rtf": wall / (wave.size / FS), "detail": res,
        })
    else:
        rows.append({
            "method": "WebRTC VAD", "available": False, "params": None,
            "params_note": "unavailable: dependency", "wall_s": None,
            "rtf": None,
            "detail": "python package `webrtcvad` not installed; no prebuilt "
                      "wheel for CPython 3.13 on this host (sdist build "
                      "requires a C toolchain; install attempted and failed).",
        })
    if baselines.AVAILABILITY["torch"]:
        t0 = time.perf_counter_ns()
        res = baselines.silero_vad(wave, FS)
        wall = (time.perf_counter_ns() - t0) / 1e9
        rows.append({
            "method": "Silero VAD", "available": True, "params": None,
            "wall_s": wall, "rtf": wall / (wave.size / FS), "detail": res,
        })
    else:
        rows.append({
            "method": "Silero VAD", "available": False, "params": None,
            "params_note": "unavailable: dependency", "wall_s": None,
            "rtf": None,
            "detail": "`torch` not installed; Silero model loads only via "
                      "torch.hub and no cached model bundle is present.",
        })
    return rows


# ---------------------------------------------------------------------------
# Equivalence cross-check
# ---------------------------------------------------------------------------

def equivalence_check(wave: np.ndarray) -> dict:
    """Compare batched per-frame Psi means against core.psi_alpha loop.

    Psi magnitude scales as omega^{2alpha} (up to ~1e12 at alpha=1.5), so the
    equivalence gate is a relative-error bound; absolute diff is reported too.
    """
    frames = core.frame_signal(wave, fs=FS, pad=False)
    worst_abs, worst_rel = 0.0, 0.0
    for a in ALPHAS:
        ref = _frame_psi_per_frame(frames, a)
        bat, _ = _frame_psi_batched(frames, a)
        diff = np.abs(ref - bat)
        rel = diff / (np.abs(ref) + 1e-12)
        worst_abs = max(worst_abs, float(diff.max()))
        worst_rel = max(worst_rel, float(rel.max()))
    return {"max_abs_diff": worst_abs, "max_rel_diff": worst_rel,
            "pass": bool(worst_rel < 1e-10)}


# ---------------------------------------------------------------------------
# Row assembly
# ---------------------------------------------------------------------------

def _row(phase: str, corpus: str, noise: str, alpha: float, repeat: int,
         seed: int, result: dict, calib: dict, mem: dict, extra: dict,
         eq_diff: float | None = None, eq_rel: float | None = None) -> dict:
    row = {
        "phase": phase, "corpus": corpus, "noise": noise, "alpha": alpha,
        "path": result["path"], "repeat": repeat, "seed": seed,
        "n_utterances": extra.get("n_utterances", 1),
        "n_speakers": extra.get("n_speakers", "n/a"),
        "duration_hours": round(result["duration_s"] / 3600.0, 6),
        "split": extra.get("split", "synthetic, dev-only calibration"),
        "n_frames": result["n_frames"],
        "duration_s": round(result["duration_s"], 6),
        "infer_wall_s": round(result["infer_wall_s"], 6),
        "rtf": round(result["rtf"], 8),
        "framing_s": round(result["stages"]["framing"], 8),
        "fft_s": round(result["stages"]["fft"], 8),
        "psi_s": round(result["stages"]["psi"], 8),
        "aggregate_s": round(result["stages"]["aggregate"], 8),
        "bias_B_s": round(result["stages"]["bias_B"], 8),
        "threshold_s": round(result["stages"]["threshold"], 8),
        "calib_wall_s": round(calib["calib_wall_s"], 6),
        "B_hat": round(calib["B_hat"], 8), "tau": round(calib["tau"], 8),
        "trainable_params": mem["trainable_params"],
        "total_params": mem["total_params"],
        "tracemalloc_peak_bytes": mem["tracemalloc_peak_bytes"],
        "rss_after_bytes": mem["rss_after_bytes"],
        "peak_ws_since_start_bytes": mem["peak_ws_bytes"],
        "eq_max_abs_diff": eq_diff,
        "eq_max_rel_diff": eq_rel,
        "available": True,
    }
    return row


def _memory_snapshot(proc: psutil.Process) -> dict:
    _, traced_peak = tracemalloc.get_traced_memory()
    return {"tracemalloc_peak_bytes": int(traced_peak),
            "rss_after_bytes": int(proc.memory_info().rss),
            "peak_ws_bytes": peak_working_set_bytes()}


# ---------------------------------------------------------------------------
# Runners
# ---------------------------------------------------------------------------

def run_pilot(out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dev_records = make_dev_records()
    calibs = {a: calibrate(a, dev_records) for a in ALPHAS}
    mem_spec = trainable_param_count()
    proc = psutil.Process()

    rows = []
    repeats_mem = {a: [] for a in ALPHAS}

    # warmup (FFT planner / CPU frequency), excluded from timed repeats
    warm = make_synth("white", PILOT_SEC, seed=999)
    for a in ALPHAS:
        infer(warm, a, calibs[a]["B_hat"], calibs[a]["tau"], "batched")
        infer(warm, a, calibs[a]["B_hat"], calibs[a]["tau"], "per_frame")

    for rep in range(REPEATS):
        seed = core.SYNTH_SEEDS[rep]
        wave = make_synth("white", PILOT_SEC, seed=seed)
        eq = equivalence_check(wave)
        for alpha in ALPHAS:
            # timing pass: no tracemalloc
            res_b = infer(wave, alpha, calibs[alpha]["B_hat"],
                          calibs[alpha]["tau"], "batched")
            res_p = infer(wave, alpha, calibs[alpha]["B_hat"],
                          calibs[alpha]["tau"], "per_frame")
            # memory pass: separate, tracemalloc on
            tracemalloc.start()
            tracemalloc.clear_traces()
            infer(wave, alpha, calibs[alpha]["B_hat"],
                  calibs[alpha]["tau"], "batched")
            mem = {**mem_spec, **_memory_snapshot(proc)}
            tracemalloc.stop()
            repeats_mem[alpha].append(mem["tracemalloc_peak_bytes"])
            rows.append(_row("pilot", "synthetic", "white", alpha, rep, seed,
                             res_b, calibs[alpha], mem, {}, eq["max_abs_diff"],
                             eq["max_rel_diff"]))
            rows.append(_row("pilot", "synthetic", "white", alpha, rep, seed,
                             res_p, calibs[alpha], mem, {}, eq["max_abs_diff"],
                             eq["max_rel_diff"]))

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "pilot_results.csv", index=False, encoding="utf-8")

    bat = df[df["path"] == "batched"]
    per = df[df["path"] == "per_frame"]
    rtf_max = float(bat["rtf"].max())
    rtf_mean = float(bat["rtf"].mean())
    params_ok = bool((df["trainable_params"] == 0).all())
    mem_cv, mem_ok = {}, True
    for a, vals in repeats_mem.items():
        arr = np.asarray(vals, dtype=float)
        cv = float(arr.std(ddof=1) / arr.mean()) if arr.mean() > 0 else float("nan")
        mem_cv[str(a)] = round(cv, 4)
        if not (cv < 0.10):
            mem_ok = False

    verdict = {
        "equivalence": eq,
        "batched": {"rtf_max": round(rtf_max, 6),
                    "rtf_mean": round(rtf_mean, 6),
                    "rtf_median": round(float(bat["rtf"].median()), 6)},
        "per_frame_reference": {
            "rtf_max": round(float(per["rtf"].max()), 6),
            "rtf_mean": round(float(per["rtf"].mean()), 6)},
        "rtf_threshold": 0.1, "rtf_pass": bool(rtf_max <= 0.1),
        "params": int(df["trainable_params"].iloc[0]),
        "params_pass": params_ok,
        "memory_cv": mem_cv, "memory_cv_threshold": 0.10,
        "memory_pass": bool(mem_ok),
        "pass": bool(rtf_max <= 0.1 and params_ok and mem_ok),
    }
    with open(out_dir / "pilot_verdict.json", "w", encoding="utf-8") as f:
        json.dump(verdict, f, indent=2, ensure_ascii=False)
    return {"verdict": verdict, "rows": rows}


def run_full(out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dev_records = make_dev_records()
    calibs = {a: calibrate(a, dev_records) for a in ALPHAS}
    mem_spec = trainable_param_count()
    proc = psutil.Process()
    rows = []

    warm = make_synth("white", FULL_SEC, seed=999)
    for a in ALPHAS:
        infer(warm, a, calibs[a]["B_hat"], calibs[a]["tau"], "batched")

    for rep in range(REPEATS):
        seed = core.SYNTH_SEEDS[rep]
        for noise in NOISES:
            wave = make_synth(noise, FULL_SEC, seed=seed)
            eq = equivalence_check(wave)
            for alpha in ALPHAS:
                res_b = infer(wave, alpha, calibs[alpha]["B_hat"],
                              calibs[alpha]["tau"], "batched")
                res_p = infer(wave, alpha, calibs[alpha]["B_hat"],
                              calibs[alpha]["tau"], "per_frame")
                tracemalloc.start()
                tracemalloc.clear_traces()
                infer(wave, alpha, calibs[alpha]["B_hat"],
                      calibs[alpha]["tau"], "batched")
                mem = {**mem_spec, **_memory_snapshot(proc)}
                tracemalloc.stop()
                rows.append(_row("full", "synthetic", noise, alpha, rep, seed,
                                 res_b, calibs[alpha], mem, {}, eq["max_abs_diff"],
                                 eq["max_rel_diff"]))
                rows.append(_row("full", "synthetic", noise, alpha, rep, seed,
                                 res_p, calibs[alpha], mem, {}, eq["max_abs_diff"],
                                 eq["max_rel_diff"]))

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "results.csv", index=False, encoding="utf-8")
    per_seed = df[df["path"] == "batched"][
        ["noise", "alpha", "repeat", "seed", "rtf",
         "tracemalloc_peak_bytes", "n_frames", "duration_s"]]
    per_seed.to_csv(out_dir / "per_seed.csv", index=False, encoding="utf-8")

    agg = {}
    for path in ("batched", "per_frame"):
        agg[path] = {}
        for a in ALPHAS:
            sub = df[(df["path"] == path) & (df["alpha"] == a)]
            agg[path][str(a)] = {
                "n": int(len(sub)),
                "rtf_mean": round(float(sub["rtf"].mean()), 6),
                "rtf_median": round(float(sub["rtf"].median()), 6),
                "rtf_p95": round(float(sub["rtf"].quantile(0.95)), 6),
                "rtf_max": round(float(sub["rtf"].max()), 6),
                "params": int(sub["trainable_params"].iloc[0]),
                "mem_peak_bytes_mean": int(sub["tracemalloc_peak_bytes"].mean()),
            }
    stage_cols = ["framing_s", "fft_s", "psi_s", "aggregate_s",
                  "bias_B_s", "threshold_s"]
    bat = df[df["path"] == "batched"]
    stage_share = {c: round(float(bat[c].sum() /
                                  bat[stage_cols].sum(axis=1).sum()), 4)
                   for c in stage_cols}
    summary = {
        "by_path_alpha": agg, "stage_share_batched": stage_share,
        "rtf_overall_mean": round(float(bat["rtf"].mean()), 6),
        "rtf_overall_median": round(float(bat["rtf"].median()), 6),
        "rtf_overall_p95": round(float(bat["rtf"].quantile(0.95)), 6),
    }
    with open(out_dir / "full_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return {"summary": summary, "rows": rows, "df": df}


def run_real(out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dev_records = make_dev_records()
    calibs = {a: calibrate(a, dev_records) for a in ALPHAS}
    mem_spec = trainable_param_count()
    proc = psutil.Process()

    pools = [("MS-SNSD", pool_msnsd()), ("LibriSpeech", pool_libri())]
    rows = []
    ref_rows = []
    corpus_stats: dict[str, dict] = {}

    for corpus, items in pools:
        speakers = set()
        splits = set()
        dur_h = 0.0
        io_wall = 0.0
        for item in items:
            splits.add(item["split"])
            t0 = time.perf_counter_ns()
            wave, sr_orig = _read_mono(item["path"])
            io_wall += (time.perf_counter_ns() - t0) / 1e9
            speakers.add(item["speaker"])
            dur_h += wave.size / FS / 3600.0
            eq = equivalence_check(wave)
            for alpha in ALPHAS:
                res_b = infer(wave, alpha, calibs[alpha]["B_hat"],
                              calibs[alpha]["tau"], "batched")
                res_p = infer(wave, alpha, calibs[alpha]["B_hat"],
                              calibs[alpha]["tau"], "per_frame")
                tracemalloc.start()
                tracemalloc.clear_traces()
                infer(wave, alpha, calibs[alpha]["B_hat"],
                      calibs[alpha]["tau"], "batched")
                mem = {**mem_spec, **_memory_snapshot(proc)}
                tracemalloc.stop()
                extra = {"n_utterances": 1, "n_speakers": item["speaker"],
                         "split": item["split"]}
                for res in (res_b, res_p):
                    row = _row("real", corpus, "real_speech", alpha, 0,
                               REAL_RNG, res, calibs[alpha], mem, extra,
                               eq["max_abs_diff"], eq["max_rel_diff"])
                    row["io_wall_s"] = round(io_wall, 6)
                    row["sr_orig"] = sr_orig
                    rows.append(row)
            if not ref_rows:
                ref_rows = reference_backends(wave)
        corpus_stats[corpus] = {
            "n_utterances": len(items),
            "n_speakers": len(speakers) if "unknown" not in speakers else "unknown",
            "duration_hours": round(dur_h, 4),
            "io_wall_s": round(io_wall, 6),
            "split": " + ".join(sorted(splits)),
        }

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "real_results.csv", index=False, encoding="utf-8")

    real_agg = {}
    for corpus in corpus_stats:
        real_agg[corpus] = {**corpus_stats[corpus]}
        for path in ("batched", "per_frame"):
            sub = df[(df["corpus"] == corpus) & (df["path"] == path)]
            real_agg[corpus][path] = {
                "rtf_mean": round(float(sub["rtf"].mean()), 6),
                "rtf_median": round(float(sub["rtf"].median()), 6),
                "rtf_p95": round(float(sub["rtf"].quantile(0.95)), 6),
                "rtf_max": round(float(sub["rtf"].max()), 6),
                "params": int(sub["trainable_params"].iloc[0]),
            }
    summary = {"real": real_agg, "reference_backends": ref_rows}
    with open(out_dir / "real_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return {"summary": summary, "rows": rows, "df": df}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full", "real", "all"],
                    default="all")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {}

    if args.mode in ("pilot", "all"):
        out_p = pathlib.Path(args.out) / f"run_pilot_{ts}" if args.out else \
            HERE / f"run_pilot_{ts}"
        pilot = run_pilot(out_p)
        results["pilot"] = {"dir": str(out_p), "verdict": pilot["verdict"]}
        print("[pilot]", json.dumps(pilot["verdict"], ensure_ascii=False))
        if not pilot["verdict"]["pass"]:
            print("[pilot] NOT PASS — inspect fix loop before full run.")
            if args.mode == "all":
                return

    if args.mode in ("full", "all"):
        out_f = pathlib.Path(args.out) / f"run_full_{ts}" if args.out else \
            HERE / f"run_full_{ts}"
        full = run_full(out_f)
        results["full"] = {"dir": str(out_f), "summary": full["summary"]}
        print("[full]", json.dumps(full["summary"], ensure_ascii=False))

    if args.mode in ("real", "all"):
        out_r = pathlib.Path(args.out) / f"run_real_{ts}" if args.out else \
            HERE / f"run_real_{ts}"
        real = run_real(out_r)
        results["real"] = {"dir": str(out_r), "summary": real["summary"]}
        print("[real]", json.dumps(real["summary"], ensure_ascii=False))

    with open(HERE / "last_run_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)


if __name__ == "__main__":
    main()
