# -*- coding: utf-8 -*-
"""
E4 v2 — speaker-independent frame-level VAD benchmark (LibriSpeech 80 spk +
DEMAND/MS-SNSD noise), replacing the v1 60-utterance utterance-level tie.

Protocol: RERUN_PROTOCOL_v2.md; benchmark spec: CONSTRUCTED_VAD_BENCHMARK.md.
Old run `run_full_20261121_065830` is preserved untouched; this harness writes
only under a fresh `run_v2_<timestamp>/` directory inside experiments/E4/.

Split (speaker-disjoint, proven by script):
  * dev-clean 40 spk -> calibration only (alpha / B_hat / sigma0 / tau);
  * test-clean 40 spk -> evaluation only; dev/test speaker-id intersection = 0.

Hypotheses (frame-level):
  H1 = mixed frame (clean speech active region + scaled noise realization);
  H0 = pure-noise frame from the SAME noise recording, SAME SNR scaling level
       distribution. Test speech is never used to estimate the noise level.

Frame: 25 ms window / 10 ms hop, 16 kHz (core.frame_signal); edge_frac 0.20.
Operator / bias law / grid / thresholds / metrics imported from common.
theory_v2: n_eff, null_variance, alpha_d_cv_corrected (recorded in manifest).

Modes:
  pilot : 200 test utterances x 3 SNR {-5,0,10}, per-cell timing logged.
  full  : all test-clean utterances; SNR grid from --snrs (default 5);
          checkpoint per (noise, SNR) cell; unfinished cells marked not-run.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pathlib
import sys
import time
import hashlib

# Pin BLAS/OpenMP to one thread before numpy import (avoid pool oversubscription).
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal as scipy_signal
from scipy import stats as scipy_stats

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import baselines  # noqa: E402
from common import metrics  # noqa: E402
from common import io_utils  # noqa: E402
from common import theory_v2  # noqa: E402

# ---------------------------------------------------------------------------
# Locked protocol constants
# ---------------------------------------------------------------------------

FS = core.FS_TARGET
DT = 1.0 / FS
EDGE_FRAC = 0.20
GRID = core.alpha_grid()
BOOT_N = core.BOOTSTRAP_N
REAL_RNG = core.REAL_RNG_SEED
BETAS = (0.01, 0.05)
# Fallback three (-5,0,10) are scored first per utterance; 5 and 15 follow so
# a deadline preserves the guaranteed 3-SNR grid on every completed utterance.
SNR_FULL = [-5.0, 0.0, 10.0, 5.0, 15.0]
SNR_FALLBACK = [-5.0, 0.0, 10.0]

LIBRI_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\LibriSpeech\LibriSpeech"))
MSNSD_NOISE_DIR = pathlib.Path(
    (os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\MS-SNSD_full\MS-SNSD-master\noise_train"))
DEMAND_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\DEMAND"))

# 14 canonical noise classes (MS-SNSD paper, arXiv:1909.08050) with disk
# prefixes; DEMAND scenes mapped to the matching class contribute ch01..ch04.
NOISE_CLASSES = {
    "air_conditioner": {"ms": ["AirConditioner"], "demand": []},
    "announcements": {"ms": ["AirportAnnouncement", "AirportAnnouncements"],
                       "demand": []},
    "appliance_washer_dryer": {"ms": ["WasherDryer", "Washing"],
                                "demand": ["DWASHING"]},
    "car_noise": {"ms": ["Car"], "demand": ["TCAR"]},
    "copy_machine": {"ms": ["CopyMachine"], "demand": []},
    "door_shutting": {"ms": ["ShuttingDoor"], "demand": []},
    "eating_munching": {"ms": ["Munching"], "demand": []},
    "multi_talker_babble": {"ms": ["Babble"], "demand": []},
    "neighbor_speaking": {"ms": ["NeighborSpeaking", "Neighbor"], "demand": []},
    "squeaky_chair": {"ms": ["SqueakyChair"], "demand": []},
    "traffic": {"ms": ["Traffic"], "demand": ["STRAFFIC"]},
    "road_transport": {"ms": ["Bus", "Metro", "Station"],
                       "demand": ["TBUS", "TMETRO", "PSTATION"]},
    "typing": {"ms": ["Typing"], "demand": []},
    "vacuum_cleaner": {"ms": ["VacuumCleaner"], "demand": []},
}
# DEMAND scenes present on disk but outside the 14-class mapping (recorded,
# not mixed in v2).
DEMAND_UNMAPPED = ["DKITCHEN", "DLIVING", "NFIELD", "NPARK", "NRIVER",
                   "OHALLWAY", "OMEETING", "OOFFICE", "PCAFETER", "PRESTO",
                   "SPSQUARE"]

MAX_ACTIVE_PER_UTT = 18      # H1 frame cap per utterance-cell
MAX_NULL_PER_UTT = 18        # H0 frame cap per utterance-cell
K_FRAMES_PER_CLUSTER = 10
BOOT_TOTAL_CAP = 800
DEV_N_UTT = 120
DEV_NULL_SEGMENTS = 120
PILOT_N_UTT = 200

DETECTORS = ["energy", "teo_a1", "d_star", "raw_psi_d", "fixed_05",
             "fixed_15", "snr_star", "hf_energy"]
CONTRAST_BASELINES = ["energy", "teo_a1", "raw_psi_d", "fixed_05",
                      "fixed_15", "snr_star", "hf_energy"]

SCORE_COLS = {
    "energy": "score_energy", "teo_a1": "score_teo_a1",
    "d_star": "score_d_star", "raw_psi_d": "score_raw_psi_d",
    "fixed_05": "score_fixed_05", "fixed_15": "score_fixed_15",
    "snr_star": "score_snr_star", "hf_energy": "score_hf_energy",
}


# ---------------------------------------------------------------------------
# Inventory: speech splits + noise pools (read-only scan)
# ---------------------------------------------------------------------------

def _scan_libri_split(split: str) -> dict[str, list[pathlib.Path]]:
    d = LIBRI_ROOT / split
    out: dict[str, list[pathlib.Path]] = {}
    for spk_dir in sorted(d.iterdir()):
        if not spk_dir.is_dir():
            continue
        flacs = sorted(spk_dir.rglob("*.flac"))
        if flacs:
            out[spk_dir.name] = flacs
    return out


def _demand_scene_dir(scene: str) -> pathlib.Path | None:
    flat = DEMAND_ROOT / scene
    if flat.is_dir() and list(flat.glob("ch*.wav")):
        return flat
    nested = DEMAND_ROOT / f"{scene}_16k" / scene
    if nested.is_dir() and list(nested.glob("ch*.wav")):
        return nested
    return None


def build_inventory() -> dict:
    dev = _scan_libri_split("dev-clean")
    test = _scan_libri_split("test-clean")
    dev_spk, test_spk = set(dev), set(test)
    intersection = sorted(dev_spk & test_spk)

    speech: dict[str, list[dict]] = {"dev": [], "test": []}
    for split_name, spk_map in (("dev", dev), ("test", test)):
        orig_idx = 0
        for spk, files in sorted(spk_map.items()):
            for f in files:
                speech[split_name].append({
                    "utt_id": f.stem, "speaker": spk, "path": str(f),
                    "orig_idx": orig_idx,
                })
                orig_idx += 1

    # Noise pools per canonical class.
    noise_pool: dict[str, list[dict]] = {c: [] for c in NOISE_CLASSES}
    ms_files = sorted(MSNSD_NOISE_DIR.glob("*.wav"))
    for cls, spec in NOISE_CLASSES.items():
        for f in ms_files:
            stem = f.stem
            prefix = stem.split("_")[0]
            if any(stem.startswith(prefix + "_") or stem == prefix
                   for prefix in spec["ms"]):
                noise_pool[cls].append(
                    {"source": "MS-SNSD", "file": str(f), "stem": f.stem})
        for scene in spec["demand"]:
            sdir = _demand_scene_dir(scene)
            if sdir is not None:
                for ch in ("ch01.wav", "ch02.wav", "ch03.wav", "ch04.wav"):
                    cf = sdir / ch
                    if cf.exists():
                        noise_pool[cls].append(
                            {"source": "DEMAND", "scene": scene,
                             "file": str(cf), "stem": cf.stem})

    # Unmapped DEMAND scenes (recorded for the manifest, not mixed).
    demand_available: dict[str, int] = {}
    for scene in DEMAND_UNMAPPED:
        sdir = _demand_scene_dir(scene)
        demand_available[scene] = len(list(sdir.glob("ch*.wav"))) if sdir else 0

    inv = {
        "dev_speakers": sorted(dev_spk),
        "test_speakers": sorted(test_spk),
        "n_dev_speakers": len(dev_spk),
        "n_test_speakers": len(test_spk),
        "speaker_intersection": intersection,
        "n_speaker_intersection": len(intersection),
        "dev_utterances": speech["dev"],
        "test_utterances": speech["test"],
        "n_dev_utterances": len(speech["dev"]),
        "n_test_utterances": len(speech["test"]),
        "noise_pool": noise_pool,
        "n_noise_classes": len(NOISE_CLASSES),
        "noise_class_counts": {c: len(v) for c, v in noise_pool.items()},
        "demand_unmapped": demand_available,
    }
    return inv


# ---------------------------------------------------------------------------
# Audio IO (small cache; sequential utterance processing keeps memory low)
# ---------------------------------------------------------------------------

_WAV_CACHE: dict[str, np.ndarray] = {}


def _read_any(path: str) -> tuple[np.ndarray, int]:
    try:
        x, sr = sf.read(path, dtype="float32")
        return np.asarray(x, dtype=float), int(sr)
    except Exception:
        from scipy.io import wavfile as _wav
        sr, y = _wav.read(path)
        y = np.asarray(y)
        if y.dtype == np.int16:
            y = y.astype(float) / 32768.0
        elif y.dtype == np.int32:
            y = y.astype(float) / 2147483648.0
        else:
            y = y.astype(float)
        return y, int(sr)


def load_audio(path: str) -> np.ndarray:
    if path in _WAV_CACHE:
        return _WAV_CACHE[path]
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            x, sr = _read_any(path)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            time.sleep(0.4 * (attempt + 1))
    if last_exc is not None:
        raise last_exc
    if x.ndim > 1:
        x = x[:, 0]
    if sr != FS:
        x = scipy_signal.resample(x, int(round(len(x) * FS / sr)))
    x = np.asarray(x, dtype=np.float32)
    if len(_WAV_CACHE) > 32:
        _WAV_CACHE.clear()
    _WAV_CACHE[path] = x
    return x


def read_noise_segment(path: str, length: int,
                       rng: np.random.Generator) -> np.ndarray:
    """Seek-read only the needed noise segment (avoids decoding full 300 s
    DEMAND recordings per utterance). Falls back to full read if seek fails."""
    try:
        info = sf.info(path)
        sr = int(info.samplerate)
        nframes = int(info.frames)
        if nframes >= length:
            start = int(rng.integers(0, nframes - length + 1))
            seg, sr = sf.read(path, start=start, stop=start + length,
                              dtype="float32")
        else:
            full, sr = sf.read(path, dtype="float32")
            full = np.asarray(full, dtype=float)
            if full.ndim > 1:
                full = full[:, 0]
            reps = int(np.ceil(length / len(full)))
            seg = np.tile(full, reps)[:length]
    except Exception:
        n = load_audio(path)
        if len(n) >= length:
            start = int(rng.integers(0, len(n) - length + 1))
            seg = n[start:start + length]
        else:
            seg = np.tile(n, int(np.ceil(length / len(n))))[:length]
        return np.asarray(seg, dtype=float)
    seg = np.asarray(seg, dtype=float)
    if seg.ndim > 1:
        seg = seg[:, 0]
    if sr != FS:
        seg = scipy_signal.resample(seg, int(round(len(seg) * FS / sr)))
    return seg


def draw_noise(noise_rows: list[dict], length: int,
               rng: np.random.Generator) -> tuple[np.ndarray, str, str]:
    row = noise_rows[int(rng.integers(len(noise_rows)))]
    seg = read_noise_segment(row["file"], length, rng)
    return seg.astype(float), row.get("stem", row["file"]), row["source"]


def mix_at_snr(s: np.ndarray, n: np.ndarray, snr_db: float
               ) -> tuple[np.ndarray, np.ndarray, float]:
    var_s = float(np.var(s))
    var_n = float(np.var(n))
    if var_n <= 1e-12 or var_s <= 1e-12:
        return s.copy(), n.copy(), float("nan")
    target_n = var_s / (10.0 ** (snr_db / 10.0))
    scale = math.sqrt(target_n / var_n)
    n_scaled = n * scale
    realized = 10.0 * math.log10(var_s / (var_n * scale ** 2))
    return s + n_scaled, n_scaled, realized


# ---------------------------------------------------------------------------
# Frame mask: clean-speech active regions; edge + silence exclusion
# ---------------------------------------------------------------------------

def active_mask(frames: np.ndarray, edge: int = 2, rel_thr: float = 0.05
                ) -> np.ndarray:
    n = frames.shape[0]
    if n == 0:
        return np.zeros(0, dtype=bool)
    e = np.mean(frames ** 2, axis=1)
    emax = float(e.max())
    if emax <= 1e-12:
        return np.zeros(n, dtype=bool)
    thr = rel_thr * emax
    act = e >= thr
    if n > 2 * edge:
        act[:edge] = False
        act[-edge:] = False
    # keep active runs of >= 3 frames (drop transient single-frame blips)
    out = np.zeros(n, dtype=bool)
    i = 0
    while i < n:
        if act[i]:
            j = i
            while j + 1 < n and act[j + 1]:
                j += 1
            if j - i + 1 >= 3:
                out[i:j + 1] = True
            i = j + 1
        else:
            i += 1
    return out


def _even_pick(idx: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    if idx.size <= k:
        return idx
    return np.sort(rng.choice(idx, k, replace=False))


# ---------------------------------------------------------------------------
# Dev-only calibration
# ---------------------------------------------------------------------------

def welch_psd(records: list[np.ndarray], n_win: int
              ) -> tuple[np.ndarray, np.ndarray, float]:
    rec = np.asarray(records, dtype=float)
    nperseg = min(256, n_win)
    f, Pxx = scipy_signal.welch(rec, fs=FS, window="hann", nperseg=nperseg,
                                noverlap=nperseg // 2, scaling="density",
                                axis=1, detrend="constant")
    P = Pxx.mean(axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean(np.var(rec, axis=1, ddof=1)))
    integ = float(np.sum(P) * df)
    if integ > 0:
        P = P * e_n2 / integ
    return f, P, e_n2


def frame_peak_hz(fr: np.ndarray, lo: float = 70.0, hi: float = 400.0) -> float:
    n = fr.size
    X = np.abs(np.fft.rfft(fr * np.hanning(n)))
    f = np.fft.rfftfreq(n, d=1.0 / FS)
    mask = (f >= lo) & (f <= hi)
    if not np.any(mask):
        return 150.0
    return float(f[mask][int(np.argmax(X[mask]))])


def calibrate(inv: dict, run_dir: pathlib.Path) -> dict:
    rng = np.random.default_rng(REAL_RNG)
    p = core.frame_params(FS)
    n_win = p["win_len"]
    all_noise_rows = [r for rows in inv["noise_pool"].values() for r in rows]

    # Dev null segments (dev noise pool only; test speech never enters).
    dev_null: list[np.ndarray] = []
    for _ in range(DEV_NULL_SEGMENTS):
        seg, _, _ = draw_noise(all_noise_rows, n_win, rng)
        dev_null.append(seg)
    f, P, e_n2 = welch_psd(dev_null, n_win)

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))

    # Dev mixed frames from dev-clean utterances (calibration split only).
    dev_utt = inv["dev_utterances"][:DEV_N_UTT]
    h1_frames: list[np.ndarray] = []
    for r in dev_utt:
        s = load_audio(r["path"])
        if len(s) < n_win:
            continue
        n, _, _ = draw_noise(all_noise_rows, len(s), rng)
        mixed, _, _ = mix_at_snr(s, n, 0.0)
        frames = core.frame_signal(mixed, FS)
        clean_frames = core.frame_signal(s, FS)
        act = active_mask(clean_frames)
        idx = np.where(act)[0]
        if idx.size == 0:
            continue
        idx = _even_pick(idx, 8, rng)
        h1_frames.extend(list(frames[idx]))
        if len(h1_frames) >= 240:
            break
    h0_frames = dev_null[:len(h1_frames)]

    # Representative carrier: median pitch-band peak on dev mixed frames.
    peaks = [frame_peak_hz(fr) for fr in h1_frames[::max(1, len(h1_frames) // 60)]]
    omega_s_hz = float(np.median(peaks)) if peaks else 220.0

    d_star = baselines.alpha_d_star(moment_fn, 2 * np.pi * omega_s_hz,
                                    a_s=1.0, grid=GRID)
    snr_star = baselines.alpha_snr_star(moment_fn, 2 * np.pi * omega_s_hz,
                                        a_s=1.0, grid=GRID)
    a_d = float(d_star["alpha"])
    a_s = float(snr_star["alpha"])

    # Empirical dev deflection / SNR curves on the dev frame pool (batch FFT).
    emp: list[dict] = []
    B_hat: dict[float, float] = {}
    sigma0: dict[float, float] = {}
    h1_arr = np.asarray(h1_frames, dtype=float)
    h0_arr = np.asarray(h0_frames, dtype=float)
    for a in GRID:
        af = float(a)
        psi1 = batch_psi(h1_arr, af)
        psi0 = batch_psi(h0_arr, af)
        b = float(np.mean(psi0))
        z0 = psi0 - b
        s0 = float(np.std(z0, ddof=1)) if z0.size > 1 else 0.0
        mu1, mu0 = float(np.mean(psi1)), float(np.mean(psi0))
        D = (mu1 - mu0) / s0 if s0 > 1e-12 else float("nan")
        snr_emp = (mu1 - b) / b if abs(b) > 1e-12 else float("nan")
        cv = s0 / b if abs(b) > 1e-12 else float("nan")
        B_hat[af] = b
        sigma0[af] = s0
        emp.append({"alpha": af, "mu1": mu1, "mu0": mu0, "B_hat": b,
                    "sigma0": s0, "cv": cv, "deflection": D, "snr_emp": snr_emp})
    emp_df = pd.DataFrame(emp)
    emp_df.to_csv(run_dir / "dev_order_curve.csv", index=False, encoding="utf-8")

    # v2 variable-CV corrected order on the dev empirical deflection curve.
    cv_arr = emp_df["cv"].to_numpy(dtype=float)
    cv_arr = np.where(np.isfinite(cv_arr), cv_arr, np.nanmedian(cv_arr))
    cv_corr = theory_v2.alpha_d_cv_corrected(
        {"alpha": emp_df["alpha"].to_numpy(),
         "deflection": emp_df["deflection"].to_numpy()},
        cov_by_alpha=cv_arr)

    # Dev null Z arrays for threshold calibration (dev only).
    tau: dict[float, dict] = {}
    for af in (a_d, a_s, 1.0):
        psi0 = np.array([core.psi_alpha(fr, af, dt=DT, edge_frac=EDGE_FRAC)[1]
                         for fr in dev_null])
        z0 = psi0 - B_hat[af]
        tau[af] = {beta: core.threshold_calib(z0, beta=beta, method="gaussian")
                   for beta in BETAS}

    # theory_v2 N_eff / null_variance record (frame-level correction inputs).
    p = core.frame_params(FS)
    neff, kappa = theory_v2.n_eff(a_d, p["win_len"], p["win_len"], p["hop_len"])
    nv = theory_v2.null_variance(a_d, neff, B_hat[a_d])

    orders = {
        "alpha_d": a_d, "alpha_snr": a_s, "omega_s_hz": omega_s_hz,
        "B_hat": {a_d: B_hat[a_d], a_s: B_hat[a_s], 1.0: B_hat[1.0]},
        "sigma0": {a_d: sigma0[a_d], a_s: sigma0[a_s], 1.0: sigma0[1.0]},
        "tau": tau,
        "emp_d_argmax": float(emp_df.loc[emp_df["deflection"].idxmax(), "alpha"]),
        "emp_snr_argmax": float(emp_df.loc[emp_df["snr_emp"].idxmax(), "alpha"]),
        "cv_corrected_alpha": float(cv_corr["alpha"]),
        "cv_corrected_mode": cv_corr["mode"],
        "cv_log_slope": cv_corr["foc"].get("log_cv_slope"),
        "n_dev_h1_frames": len(h1_frames),
        "n_dev_h0_frames": len(h0_frames),
        "e_n2_null": e_n2,
        "n_eff": neff, "kappa_var": kappa,
        "null_variance": nv,
        "psd_f": f.tolist(), "psd_P": P.tolist(),
    }
    return orders


# ---------------------------------------------------------------------------
# Per-utterance cell scoring
# ---------------------------------------------------------------------------

def _psi(fr: np.ndarray, alpha: float) -> float:
    return core.psi_alpha(fr, alpha, dt=DT, edge_frac=EDGE_FRAC)[1]


def atomic_write_csv(df: pd.DataFrame, path: pathlib.Path) -> None:
    """Write CSV via temp+replace with retry (Windows replace can hit a
    transient read lock from indexer/AV/another reader). Falls back to direct
    write after retries so a flush never aborts the scoring loop."""
    tmp = path.with_suffix(".csv.tmp")
    df.to_csv(tmp, index=False, encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.6 * (attempt + 1))
    try:
        df.to_csv(path, index=False, encoding="utf-8")
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    except PermissionError:
        # Last resort: keep the temp file alongside; scoring continues.
        pass


# ---------------------------------------------------------------------------
# Batched frame scoring (batch FFT along frame axis; same operator as core)
# ---------------------------------------------------------------------------

def _batch_multiplier(omega: np.ndarray, alpha: float) -> np.ndarray:
    mult = np.zeros_like(omega, dtype=complex)
    if alpha == 0.0:
        mult[:] = 1.0
        return mult
    pos = omega > 0
    neg = omega < 0
    mult[pos] = omega[pos] ** alpha * np.exp(1j * alpha * np.pi / 2.0)
    mult[neg] = (-omega[neg]) ** alpha * np.exp(-1j * alpha * np.pi / 2.0)
    return mult


def batch_psi(frames: np.ndarray, alpha: float) -> np.ndarray:
    """Vectorized Psi_alpha interior mean over a (F, N) frame batch.

    Math matches common.smfteo_core.psi_alpha; FFT is batched over frames to
    avoid per-frame plan overhead.
    """
    frames = np.asarray(frames, dtype=float)
    F, N = frames.shape
    omega = 2.0 * np.pi * np.fft.fftfreq(N, d=DT)
    mult = _batch_multiplier(omega, alpha)
    mult2 = _batch_multiplier(omega, 2.0 * alpha)
    X = np.fft.fft(frames, axis=1)
    da = np.real_if_close(np.fft.ifft(X * mult, axis=1)).real
    d2a = np.real_if_close(np.fft.ifft(X * mult2, axis=1)).real
    inst = da ** 2 - frames * d2a
    k = int(round(EDGE_FRAC * N))
    if k > 0:
        inst = inst[:, k:N - k]
    return inst.mean(axis=1)


def batch_hf(frames: np.ndarray, cutoff_hz: float = 3000.0) -> np.ndarray:
    F, N = frames.shape
    X = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    f = np.fft.rfftfreq(N, d=1.0 / FS)
    total = X.sum(axis=1)
    hf = X[:, f >= cutoff_hz].sum(axis=1)
    return np.divide(hf, total, out=np.zeros_like(hf), where=total > 0)


def score_batch(frames: np.ndarray, orders: dict) -> dict:
    a_d, a_s = orders["alpha_d"], orders["alpha_snr"]
    B = orders["B_hat"]
    psi_d = batch_psi(frames, a_d)
    psi_s = batch_psi(frames, a_s)
    psi_1 = batch_psi(frames, 1.0)
    psi_05 = batch_psi(frames, 0.5)
    psi_15 = batch_psi(frames, 1.5)
    energy = np.mean(frames ** 2, axis=1)
    return {
        "score_energy": energy,
        "score_teo_a1": psi_1 - B[1.0],
        "score_d_star": psi_d - B[a_d],
        "score_raw_psi_d": psi_d,
        "score_fixed_05": psi_05,
        "score_fixed_15": psi_15,
        "score_snr_star": psi_s - B[a_s],
        "score_hf_energy": batch_hf(frames),
    }


def score_utterance_cell(s: np.ndarray, clean_frames: np.ndarray,
                         act: np.ndarray, n_base: np.ndarray,
                         noise_stem: str, noise_src: str,
                         snr_db: float, utt: dict, noise_cat: str,
                         orders: dict, rng: np.random.Generator) -> list[dict]:
    mixed, n_scaled, realized = mix_at_snr(s, n_base, snr_db)
    mixed_frames = core.frame_signal(mixed, FS)
    null_frames = core.frame_signal(n_scaled, FS)

    h1_idx = np.where(act)[0]
    h1_idx = _even_pick(h1_idx, MAX_ACTIVE_PER_UTT, rng)
    h1_idx = h1_idx[h1_idx < mixed_frames.shape[0]]
    n_h1 = h1_idx.size
    h0_pool = np.where(np.ones(null_frames.shape[0], dtype=bool))[0]
    h0_idx = _even_pick(h0_pool, max(n_h1, 1), rng)
    h0_idx = h0_idx[h0_idx < null_frames.shape[0]]

    common = {"utt_id": utt["utt_id"], "speaker": utt["speaker"],
              "snr_db": snr_db, "noise_cat": noise_cat,
              "noise_file": noise_stem, "noise_source": noise_src,
              "cluster": utt["utt_id"], "realized_snr_db": realized}

    rows: list[dict] = []
    if h1_idx.size:
        h1_frames = mixed_frames[h1_idx]
        sc = score_batch(h1_frames, orders)
        for i in range(h1_idx.size):
            rec = dict(common)
            rec["label"] = 1
            for col, arr in sc.items():
                rec[col] = float(arr[i])
            rows.append(rec)
    if h0_idx.size:
        h0_frames = null_frames[h0_idx]
        sc = score_batch(h0_frames, orders)
        for i in range(h0_idx.size):
            rec = dict(common)
            rec["label"] = 0
            for col, arr in sc.items():
                rec[col] = float(arr[i])
            rows.append(rec)
    return rows


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def auc_pairwise(scores: np.ndarray, labels: np.ndarray,
                 cap: int = 400) -> float:
    s1 = scores[labels == 1]
    s0 = scores[labels == 0]
    if s1.size == 0 or s0.size == 0:
        return float("nan")
    # Independent audit pairwise AUC on a capped subset; the outer-difference
    # matrix on the pooled group (40k+ frames) would allocate >1.5 GiB.
    rng_pw = np.random.default_rng(REAL_RNG)
    if s1.size > cap:
        s1 = rng_pw.choice(s1, cap, replace=False)
    if s0.size > cap:
        s0 = rng_pw.choice(s0, cap, replace=False)
    diff = s1[:, None] - s0[None, :]
    wins = float(np.sum(diff > 0))
    ties = float(np.sum(diff == 0))
    return (wins + 0.5 * ties) / (s1.size * s0.size)


def cap_per_cluster(scores: np.ndarray, labels: np.ndarray, clusters: np.ndarray,
                    max_per_cluster: int, seed: int = REAL_RNG):
    rng = np.random.default_rng(seed)
    keep: list[np.ndarray] = []
    for cl in np.unique(clusters):
        idx = np.where(clusters == cl)[0]
        if len(idx) > max_per_cluster:
            idx = rng.choice(idx, max_per_cluster, replace=False)
        keep.append(idx)
    keep = np.concatenate(keep)
    if keep.size > BOOT_TOTAL_CAP:
        keep = rng.choice(keep, BOOT_TOTAL_CAP, replace=False)
    return scores[keep], labels[keep], clusters[keep]


def condition_metrics(df: pd.DataFrame, detector: str,
                      bootstrap: bool = True) -> dict:
    col = SCORE_COLS[detector]
    sub = df.dropna(subset=[col])
    if sub.empty:
        return {}
    scores = sub[col].to_numpy(dtype=float)
    labels = sub["label"].to_numpy()
    clusters = sub["cluster"].to_numpy()
    if len(np.unique(labels)) < 2:
        return {}
    n_clusters = int(np.unique(clusters).size)
    auc_ind = auc_pairwise(scores, labels)
    if bootstrap and n_clusters >= 3:
        sc_b, lb_b, cl_b = cap_per_cluster(scores, labels, clusters,
                                           K_FRAMES_PER_CLUSTER)
        boot = metrics.cluster_bootstrap(lb_b, sc_b, cl_b, n_boot=BOOT_N,
                                         seed=REAL_RNG, stat_fn=metrics.auc_rank)
        auc_pt = boot["point"]
        ci_low, ci_high = boot["ci_low"], boot["ci_high"]
    else:
        auc_pt, ci_low, ci_high = auc_ind, float("nan"), float("nan")
    return {
        "auc": auc_pt, "auc_ci_low": ci_low, "auc_ci_high": ci_high,
        "eer": metrics.eer(scores, labels),
        "pd_far01": metrics.pd_at_far(scores, labels, 0.01),
        "pd_far05": metrics.pd_at_far(scores, labels, 0.05),
        "dprime": metrics.dprime(scores, labels),
        "auc_indep_pairwise": auc_ind,
        "n_frames": int(len(sub)), "n_clusters": n_clusters,
    }


def paired_bootstrap(scores_a: np.ndarray, scores_b: np.ndarray,
                     labels: np.ndarray, clusters: np.ndarray,
                     n_boot: int = BOOT_N) -> dict:
    rng_cap = np.random.default_rng(REAL_RNG)
    keep: list[np.ndarray] = []
    for cl in np.unique(clusters):
        idx = np.where(clusters == cl)[0]
        if len(idx) > K_FRAMES_PER_CLUSTER:
            idx = rng_cap.choice(idx, K_FRAMES_PER_CLUSTER, replace=False)
        keep.append(idx)
    keep = np.concatenate(keep)
    if keep.size > BOOT_TOTAL_CAP:
        keep = rng_cap.choice(keep, BOOT_TOTAL_CAP, replace=False)
    sa, sb, yb, cb = scores_a[keep], scores_b[keep], labels[keep], clusters[keep]
    unique = np.unique(cb)
    index_of = {cl: np.where(cb == cl)[0] for cl in unique}
    rng = np.random.default_rng(REAL_RNG)
    point = metrics.auc_rank(scores_a, labels) - metrics.auc_rank(scores_b, labels)
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(unique, size=unique.size, replace=True)
        members = np.concatenate([index_of[cl] for cl in drawn])
        if len(np.unique(yb[members])) < 2:
            continue
        boots.append(metrics.auc_rank(sa[members], yb[members])
                     - metrics.auc_rank(sb[members], yb[members]))
    boots = np.asarray(boots, dtype=float)
    return {"point": float(point),
            "ci_low": float(np.nanpercentile(boots, 2.5)),
            "ci_high": float(np.nanpercentile(boots, 97.5)),
            "n_clusters": int(unique.size), "n_boot": int(boots.size)}


def per_utt_auc_diff(sub: pd.DataFrame, col_a: str, col_b: str) -> list[float]:
    diffs: list[float] = []
    for _, g in sub.groupby("cluster"):
        if len(np.unique(g["label"])) < 2:
            continue
        a = g[col_a].to_numpy(dtype=float)
        b = g[col_b].to_numpy(dtype=float)
        y = g["label"].to_numpy()
        if np.all(np.isnan(a)) or np.all(np.isnan(b)):
            continue
        diffs.append(metrics.auc_rank(a, y) - metrics.auc_rank(b, y))
    return diffs


# ---------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------

def run(mode: str, snrs: list[float] | None = None,
        deadline_min: float = 170.0, run_dir_name: str | None = None) -> dict:
    t0 = time.perf_counter()
    deadline = t0 + deadline_min * 60.0
    started_at = datetime.datetime.now().isoformat()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = HERE / run_dir_name if run_dir_name else HERE / f"run_v2_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    snr_grid = snrs or (SNR_FALLBACK if mode == "pilot" else SNR_FULL)
    print(f"[E4:v2:{mode}] run_dir={run_dir.name} SNR={snr_grid}")

    inv = build_inventory()
    assert inv["n_speaker_intersection"] == 0, "dev/test speaker intersection != 0"
    with open(run_dir / "inventory.json", "w", encoding="utf-8") as f:
        json.dump(inv, f, indent=2, ensure_ascii=False)

    # Noise class / seed derive from the fixed original sorted index (stable
    # under traversal reordering and checkpoint resume). Traversal interleaves
    # speakers round-robin so any time-boxed prefix still covers all 40 test
    # speakers.
    test_utt = inv["test_utterances"]
    if mode == "pilot":
        test_utt = test_utt[:PILOT_N_UTT]
    class_names = list(NOISE_CLASSES.keys())
    by_spk: dict[str, list[dict]] = {}
    for u in test_utt:
        by_spk.setdefault(u["speaker"], []).append(u)
    spk_order = sorted(by_spk)
    interleaved: list[dict] = []
    i = 0
    while any(by_spk[s] for s in spk_order):
        s = spk_order[i % len(spk_order)]
        if by_spk[s]:
            interleaved.append(by_spk[s].pop(0))
        i += 1
    test_utt = interleaved
    for u in test_utt:
        oi = int(u["orig_idx"])
        u["noise_cat"] = class_names[oi % len(class_names)]
        u["seed_off"] = oi

    t_sel = time.perf_counter()
    orders = calibrate(inv, run_dir)
    t_select = time.perf_counter() - t_sel
    print(f"[E4:v2:{mode}] calibration {t_select:.1f}s; "
          f"D*={orders['alpha_d']:.2f} SNR*={orders['alpha_snr']:.2f} "
          f"f0={orders['omega_s_hz']:.1f}Hz "
          f"cv_corr={orders['cv_corrected_alpha']:.2f}")

    vad_avail = {
        "webrtcvad": bool(baselines.AVAILABILITY["webrtcvad"]),
        "silero_vad": baselines.AVAILABILITY["silero_vad"],
        "torch": bool(baselines.AVAILABILITY["torch"]),
        "librosa": bool(baselines.AVAILABILITY["librosa"]),
    }

    # Per-frame operator micro-benchmark.
    _frm = np.random.default_rng(0).standard_normal(
        core.frame_params(FS)["win_len"])
    _t0 = time.perf_counter()
    for _ in range(50):
        _psi(_frm, orders["alpha_d"])
    psi_ms = (time.perf_counter() - _t0) / 50 * 1000.0

    checkpoint = run_dir / "records_checkpoint.csv"
    done_keys: set[tuple[str, float, str]] = set()
    records: list[dict] = []
    if checkpoint.exists() and checkpoint.stat().st_size > 0:
        old = pd.read_csv(checkpoint)
        if len(old):
            records = old.to_dict("records")
            done_keys = {(r["utt_id"], float(r["snr_db"]), r["noise_cat"])
                         for r in records}
            print(f"[E4:v2:{mode}] resumed {len(records)} cached records")

    t_score = time.perf_counter()
    n_mix = 0
    dur_sec = 0.0
    flush_counter = 0
    FLUSH_EVERY = 10
    cell_times: list[float] = []
    by_cat: dict[str, list[dict]] = {c: [] for c in class_names}
    deadline_hit = False

    for u in test_utt:
        if time.perf_counter() > deadline:
            deadline_hit = True
            print(f"[E4:v2:{mode}] deadline {deadline_min}min reached; "
                  f"remaining cells marked not-run")
            break
        cat = u["noise_cat"]
        noise_rows = inv["noise_pool"][cat]
        if not noise_rows:
            continue
        pending = [snr for snr in snr_grid
                   if (u["utt_id"], float(snr), cat) not in done_keys]
        if not pending:
            continue
        rng = np.random.default_rng(REAL_RNG + int(u["seed_off"]))
        s = load_audio(u["path"])
        if len(s) < core.frame_params(FS)["win_len"]:
            continue
        dur_sec += len(s) / FS
        clean_frames = core.frame_signal(s, FS)
        act = active_mask(clean_frames)
        if int(act.sum()) == 0:
            continue
        # One noise realization per utterance, reused across the SNR grid.
        n_base, noise_stem, noise_src = draw_noise(noise_rows, len(s), rng)
        for snr in pending:
            if time.perf_counter() > deadline:
                deadline_hit = True
                break
            tc = time.perf_counter()
            recs = score_utterance_cell(s, clean_frames, act, n_base,
                                        noise_stem, noise_src, snr, u,
                                        cat, orders, rng)
            records.extend(recs)
            by_cat[cat].extend(recs)
            n_mix += 1
            cell_times.append(time.perf_counter() - tc)
        # Flush in batches: rewriting the full CSV every utterance was an
        # O(N^2) CSV sink under the CPU quota. Persist every FLUSH_EVERY utt.
        flush_counter += 1
        if flush_counter >= FLUSH_EVERY:
            atomic_write_csv(pd.DataFrame(records), checkpoint)
            flush_counter = 0
        if n_mix % 50 == 0:
            el = time.perf_counter() - t_score
            last_cell = f"{cell_times[-1]:.3f}s" if cell_times else "n/a"
            print(f"[E4:v2:{mode}] mixes={n_mix} records={len(records)} "
                  f"elapsed={el:.1f}s last_cell={last_cell}")

    t_scoring = time.perf_counter() - t_score
    if records:
        atomic_write_csv(pd.DataFrame(records), checkpoint)
    df = pd.DataFrame(records)
    print(f"[E4:v2:{mode}] scoring {t_scoring:.1f}s, {len(df)} frames, "
          f"psi {psi_ms:.2f} ms/frame")

    # ---- per-cell (noise, SNR) aggregation --------------------------------
    main_rows: list[dict] = []
    if not df.empty:
        for (snr, cat), g in df.groupby(["snr_db", "noise_cat"]):
            for det in DETECTORS:
                m = condition_metrics(g, det, bootstrap=False)
                if not m:
                    continue
                main_rows.append({
                    "snr_db": snr, "noise_cat": cat, "detector": det,
                    "alpha": {"d_star": orders["alpha_d"],
                              "snr_star": orders["alpha_snr"],
                              "teo_a1": 1.0}.get(det),
                    "n_utterances": int(g["cluster"].nunique()),
                    "n_speakers": int(g["speaker"].nunique()),
                    "n_noise_types": 1, **m,
                })
    main = pd.DataFrame(main_rows)

    # ---- pooled per (SNR, detector) with utterance-cluster CI --------------
    pooled_rows: list[dict] = []
    if not df.empty:
        for snr, g in df.groupby("snr_db"):
            for det in DETECTORS:
                m = condition_metrics(g, det, bootstrap=True)
                if not m:
                    continue
                pooled_rows.append({"snr_db": snr, "detector": det, **m})
    pooled = pd.DataFrame(pooled_rows)

    # ---- paired contrasts, pooled per SNR ---------------------------------
    paired_rows: list[dict] = []
    if not df.empty:
        for snr, g in df.groupby("snr_db"):
            for base in CONTRAST_BASELINES:
                ca, cb = SCORE_COLS["d_star"], SCORE_COLS[base]
                sub = g.dropna(subset=[ca, cb])
                if sub.empty or len(np.unique(sub["label"])) < 2:
                    continue
                pb = paired_bootstrap(sub[ca].to_numpy(), sub[cb].to_numpy(),
                                      sub["label"].to_numpy(),
                                      sub["cluster"].to_numpy())
                paired_rows.append({"snr_db": snr,
                                    "contrast": f"d_star_minus_{base}", **pb})
    paired = pd.DataFrame(paired_rows)

    # ---- Holm: per-SNR one-sample t-test on per-utterance AUC diffs --------
    holm_rows: list[dict] = []
    if not df.empty:
        for snr, g in df.groupby("snr_db"):
            contrasts = [c for c in CONTRAST_BASELINES]
            diff_store: dict[str, list[float]] = {c: [] for c in contrasts}
            for base in contrasts:
                ca, cb = SCORE_COLS["d_star"], SCORE_COLS[base]
                sub = g.dropna(subset=[ca, cb])
                diff_store[base] = per_utt_auc_diff(sub, ca, cb)
            pvals: list[float] = []
            for base in contrasts:
                d = np.asarray(diff_store[base], dtype=float)
                d = d[np.isfinite(d)]
                if d.size >= 2 and np.std(d, ddof=1) > 0:
                    _, p = scipy_stats.ttest_1samp(d, 0.0)
                    p = float(p)
                elif d.size >= 1 and np.allclose(d, 0.0):
                    p = 1.0
                else:
                    p = float("nan")
                pvals.append(p)
                holm_rows.append({"snr_db": snr,
                                  "contrast": f"d_star_minus_{base}",
                                  "mean_diff": float(np.mean(d)) if d.size else None,
                                  "n_utts": int(d.size), "p_raw": p})
            adj = metrics.holm(pvals) if pvals else []
            for r, pa in zip(holm_rows[-len(contrasts):], adj):
                r["p_holm"] = float(pa) if np.isfinite(pa) else None
    holm_df = pd.DataFrame(holm_rows)

    # ---- negative control: shuffle labels ---------------------------------
    controls: list[dict] = []
    if not df.empty:
        rng_ctrl = np.random.default_rng(REAL_RNG)
        for det in ["d_star", "teo_a1", "energy"]:
            col = SCORE_COLS[det]
            sub = df.dropna(subset=[col])
            shuffled = rng_ctrl.permutation(sub["label"].to_numpy())
            controls.append({"detector": det, "control": "shuffle_labels",
                             "auc": metrics.auc_rank(sub[col].to_numpy(), shuffled)})

    # ---- independent recompute: one cell, manual rank AUC -----------------
    recompute: dict = {}
    if not df.empty:
        cell0 = df[df["snr_db"] == float(snr_grid[0])]
        if not cell0.empty:
            cat0 = sorted(cell0["noise_cat"].unique())[0]
            sub = cell0[cell0["noise_cat"] == cat0]
            col = SCORE_COLS["d_star"]
            s = sub[col].to_numpy(dtype=float)
            y = sub["label"].to_numpy()
            auc_rank_impl = metrics.auc_rank(s, y)
            auc_manual = auc_pairwise(s, y)
            recompute = {"noise_cat": cat0, "snr_db": float(snr_grid[0]),
                         "n_frames": int(len(sub)),
                         "auc_core_rank": auc_rank_impl,
                         "auc_manual_pairwise": auc_manual,
                         "abs_diff": abs(auc_rank_impl - auc_manual)}

    # ---- write artifacts ---------------------------------------------------
    main.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
    pooled.to_csv(run_dir / "pooled_by_snr.csv", index=False, encoding="utf-8")
    paired.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    holm_df.to_csv(run_dir / "holm.csv", index=False, encoding="utf-8")
    df.to_csv(run_dir / "frames.csv", index=False, encoding="utf-8")

    # Cells not completed inside the time box (recorded, not imputed).
    not_run: list[dict] = []
    observed: set[tuple[float, str]] = set()
    if not df.empty:
        observed = {(float(r["snr_db"]), r["noise_cat"])
                    for _, r in df[["snr_db", "noise_cat"]].drop_duplicates().iterrows()}
    for cat in class_names:
        for snr in snr_grid:
            if (float(snr), cat) not in observed:
                not_run.append({"noise_cat": cat, "snr_db": float(snr),
                                "reason": "deadline" if deadline_hit else "empty"})

    n_test_utt = int(df["cluster"].nunique()) if not df.empty else 0
    n_test_spk = int(df["speaker"].nunique()) if not df.empty else 0
    n_noise = int(df["noise_cat"].nunique()) if not df.empty else 0

    params = {
        "protocol_version": "v2",
        "supersedes": "run_full_20261121_065830",
        "mode": mode,
        "fs": FS, "frame_win_ms": core.FRAME_WIN_MS,
        "frame_hop_ms": core.FRAME_HOP_MS,
        "fft": "512-1024 (core.stft; frame win 400 @16k)",
        "edge_frac": EDGE_FRAC,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "snr_db": snr_grid,
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance cluster",
        "psi_ms_per_frame": round(psi_ms, 3),
        "select_sec": round(t_select, 2),
        "scoring_sec": round(t_scoring, 2),
        "betas": list(BETAS), "detectors": DETECTORS,
        "vad_backends": vad_avail,
        "split": "speaker-disjoint dev-clean(40) / test-clean(40); "
                 "speaker intersection proven 0 by build_inventory()",
        "theory_v2_commit": {
            "functions": ["theory_v2.n_eff", "theory_v2.null_variance",
                          "theory_v2.alpha_d_cv_corrected"],
            "n_eff": orders["n_eff"], "kappa_var": orders["kappa_var"],
            "null_variance_std0": orders["null_variance"]["std0"],
            "cv_corrected_alpha": orders["cv_corrected_alpha"],
        },
        "data_counts": {
            "n_utterances": n_test_utt,
            "n_speakers": inv["n_dev_speakers"] + inv["n_test_speakers"],
            "n_dev_speakers": inv["n_dev_speakers"],
            "n_test_speakers": n_test_spk,
            "n_noise_types": n_noise,
            "duration_hours": round(dur_sec / 3600.0, 4),
            "n_dev_utterances": inv["n_dev_utterances"],
            "n_test_utterances_available": inv["n_test_utterances"],
            "noise_class_files": inv["noise_class_counts"],
        },
        "not_run": not_run,
        "deadline_min": deadline_min,
        "deadline_hit": bool(deadline_hit),
    }

    contract_compliance = {
        "shared_core": True, "same_split": True,
        "same_threshold_rule": True, "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Operator/bias/grid/threshold/metrics/baselines imported from "
                "common; alpha/B_hat/sigma0/tau calibrated on dev-clean + dev "
                "noise pool only; test-clean never calibrated; cluster bootstrap "
                "1000 resamples seed 20261121; old run_full_20261121_065830 "
                "preserved unchanged; missing VAD backends recorded unavailable.",
    }
    data_version = ("LibriSpeech dev/test-clean (OpenSLR 12, CC-BY-4.0); "
                    "MS-SNSD noise_train (MIT code, Freesound CC0/DEMAND "
                    "CC BY-SA 3.0 noise); DEMAND Zenodo 1227121 cc-by-4.0; "
                    "inventory.json per-file list in this run dir.")

    io_utils.write_results(run_dir, "E4", main_rows, params, data_version,
                           contract_compliance,
                           extra={"paired": paired_rows, "holm": holm_rows,
                                  "controls": controls, "recompute": recompute,
                                  "orders": {
                                      "alpha_D*": orders["alpha_d"],
                                      "alpha_SNR*": orders["alpha_snr"],
                                      "omega_s_hz": orders["omega_s_hz"],
                                      "emp_d_argmax": orders["emp_d_argmax"],
                                      "emp_snr_argmax": orders["emp_snr_argmax"],
                                      "cv_corrected_alpha": orders["cv_corrected_alpha"]},
                                  "data_counts": params["data_counts"]})

    summary = build_summary(main, pooled, paired, holm_df, controls,
                            recompute, orders, params)
    summary["run_dir"] = str(run_dir)
    summary["started_at"] = started_at
    summary["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    summary["cell_time_mean_sec"] = float(np.mean(cell_times)) if cell_times else None
    summary["cell_time_p95_sec"] = (float(np.percentile(cell_times, 95))
                                    if cell_times else None)
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    print(f"[E4:v2:{mode}] run dir: {run_dir}")
    print(f"[E4:v2:{mode}] records={len(df)} utt={n_test_utt} spk={n_test_spk} "
          f"noise={n_noise}")
    print(f"[E4:v2:{mode}] verdict={summary['verdict']}")
    return summary


def build_summary(main: pd.DataFrame, pooled: pd.DataFrame, paired: pd.DataFrame,
                  holm: pd.DataFrame, controls: list[dict], recompute: dict,
                  orders: dict, params: dict) -> dict:
    notes: list[str] = []
    verdict = "EXPLORATORY"

    # Best non-FTEO baseline per pooled SNR (by AUC).
    baseline_dets = [d for d in CONTRAST_BASELINES]
    best_base_auc: dict[float, str] = {}
    if not pooled.empty:
        for snr, g in pooled.groupby("snr_db"):
            gb = g[g["detector"].isin(baseline_dets)]
            if not gb.empty:
                best_base_auc[float(snr)] = gb.loc[gb["auc"].idxmax(), "detector"]

    dstar = pooled[pooled["detector"] == "d_star"] if not pooled.empty else pd.DataFrame()
    gain_rows: list[dict] = []
    if not dstar.empty:
        for _, r in dstar.iterrows():
            snr = float(r["snr_db"])
            bdet = best_base_auc.get(snr)
            brow = pooled[(pooled["snr_db"] == snr) &
                          (pooled["detector"] == bdet)]
            if brow.empty:
                continue
            brow = brow.iloc[0]
            auc_gain = float(r["auc"] - brow["auc"])
            eer_drop = (float(brow["eer"]) - float(r["eer"])) / float(brow["eer"]) \
                if brow["eer"] > 0 else float("nan")
            gain_rows.append({"snr_db": snr, "best_baseline": bdet,
                              "auc_dstar": float(r["auc"]),
                              "auc_baseline": float(brow["auc"]),
                              "auc_gain": auc_gain,
                              "eer_dstar": float(r["eer"]),
                              "eer_baseline": float(brow["eer"]),
                              "eer_rel_drop": eer_drop})

    # Pre-registered success line (pooled, vs best baseline), OR rule:
    # AUC gain >= 0.02  OR  EER rel drop >= 10%; paired 95% CI excludes 0;
    # Holm-adjusted p < 0.05 for at least one contrast. Both metrics reported.
    auc_pass = eer_pass = ci_pass = holm_pass = False
    best_base_ci: dict[float, float] = {}
    if gain_rows:
        auc_pass = all(g["auc_gain"] >= 0.02 for g in gain_rows)
        eer_pass = all(np.isfinite(g["eer_rel_drop"]) and g["eer_rel_drop"] >= 0.10
                       for g in gain_rows)
        # Best-baseline paired CI per SNR (AUC diff).
        for g in gain_rows:
            snr = g["snr_db"]
            contrast = f"d_star_minus_{g['best_baseline']}"
            if not paired.empty:
                prow = paired[(paired["snr_db"] == snr) &
                              (paired["contrast"] == contrast)]
                if not prow.empty:
                    best_base_ci[snr] = float(prow.iloc[0]["ci_low"])
        ci_vals = [v for v in best_base_ci.values()]
        ci_pass = bool(all(v > 0 for v in ci_vals)) if ci_vals else False
        if not holm.empty:
            ph = holm.dropna(subset=["p_holm"])
            holm_pass = bool((ph["p_holm"] < 0.05).any()) if not ph.empty else False

    ctrl_ok = all(abs(c["auc"] - 0.5) <= 0.10 for c in controls) if controls else True
    if not ctrl_ok:
        notes.append("shuffle-label control outside [0.4,0.6] (possible leakage)")

    scope_b = (params["data_counts"]["n_utterances"] >= 2000
               and params["data_counts"]["n_speakers"] == 80
               and params["data_counts"]["n_noise_types"] >= 14)
    sig_main = auc_pass or eer_pass
    if scope_b and sig_main and ci_pass and holm_pass:
        verdict = "CONFIRMATORY (Scope B met)"
    else:
        if not scope_b:
            notes.append("Scope B coverage not met (utt/spk/noise threshold)")
        if not sig_main:
            notes.append("neither AUC >=0.02 nor EER >=10% vs best baseline")
        if not ci_pass:
            notes.append("best-baseline paired CI crosses 0")
        if not holm_pass:
            notes.append("no Holm-adjusted p <0.05 contrast")

    return {
        "verdict": verdict,
        "scope_b_met": bool(scope_b),
        "success_line": {
            "rule": "OR: AUC gain >=0.02 OR EER rel drop >=10%; CI excludes 0; "
                    "Holm >=1 contrast p<0.05",
            "auc_gain_ge_0.02_vs_best_baseline": auc_pass,
            "eer_rel_drop_ge_10pct_vs_best_baseline": eer_pass,
            "paired_ci_excludes_0": ci_pass,
            "holm_p_lt_0.05_at_least_one": holm_pass,
            "best_baseline_ci_low": best_base_ci,
        },
        "dstar_vs_best_baseline": gain_rows,
        "paired": paired.to_dict("records") if not paired.empty else [],
        "holm": holm.to_dict("records") if not holm.empty else [],
        "negative_controls": controls,
        "controls_ok": ctrl_ok,
        "independent_recompute": recompute,
        "orders": {"alpha_D*": orders["alpha_d"],
                   "alpha_SNR*": orders["alpha_snr"],
                   "omega_s_hz": orders["omega_s_hz"]},
        "data_counts": params["data_counts"],
        "notes": notes,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    ap.add_argument("--snrs", nargs="+", type=float, default=None)
    ap.add_argument("--deadline-min", type=float, default=170.0)
    ap.add_argument("--run-dir", type=str, default=None)
    args = ap.parse_args()
    run(args.mode, args.snrs, args.deadline_min, args.run_dir)
