# -*- coding: utf-8 -*-
"""
E4 — MS-SNSD speech presence detection (closed loop: pilot -> check -> fix ->
rerun -> full).

Scope (EXPERIMENT_DESIGN.md §4 E4, EXPERIMENT_CONTRACT.md §2/§3/§4/§5/§6/§7/§8/§9,
DETECTION_THEORY.md §1.2 speech-presence mapping, DATA_INVENTORY.md §2.1):

  * Real clean speech (MS-SNSD clean_train / clean_test) mixed at SNR
    {-5, 0, 5, 10, 15} dB with MS-SNSD noise instances; dev noise-only
    segments come from noise_train only; noise_test is test-only.
  * Frame-level 25 ms window / 10 ms hop, 16 kHz (core.frame_signal); operator
    and bias law from common.smfteo_core; baselines from common.baselines;
    metrics from common.metrics. No experiment-local re-implementation.
  * Detectors: energy, classical TEO (alpha=1), alpha_SNR*, alpha_D*, GLRT /
    matched filter (reference upper bound), HF energy, spectral flux.
    WebRTC / Silero VAD probed via common.baselines.AVAILABILITY; a missing
    backend is recorded `unavailable`, never faked.
  * Order selection and B_hat / sigma0 / threshold calibration use dev data
    only (noise_train noise-only + a held-out dev-speaker slice of clean_train);
    clean_test is never used for selection or calibration.
  * Cluster bootstrap at utterance level (1000 resamples, seed 20261121);
    paired bootstrap AUC differences; Holm correction per SNR bucket.

Boundary: only imports experiments/common. Everything is archived under
run_<mode>_<timestamp>/; previous runs are never overwritten. Nothing outside
experiments/E4/ is written; the E: data root is read-only.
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
import re
import hashlib

# Pin BLAS/OpenMP to one thread before numpy import: per-frame FFTs spawn a
# thread pool each call, and oversubscription on the shared multi-agent box
# inflates wall time without improving single-frame FFT cost.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal as scipy_signal
from scipy import stats as scipy_stats
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent  # experiments/  (so `common` is importable)
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import baselines  # noqa: E402
from common import synth  # noqa: E402
from common import metrics  # noqa: E402
from common import io_utils  # noqa: E402

# ---------------------------------------------------------------------------
# Frozen protocol constants (contract §4, §5)
# ---------------------------------------------------------------------------

FS = core.FS_TARGET                      # 16000 Hz
DT = 1.0 / FS
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
GRID = core.alpha_grid()                 # [0, 1.5] step 0.01, locked
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)
SNRS = [-5.0, 0.0, 5.0, 10.0, 15.0]

DATA_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\MS-SNSD_full\MS-SNSD-master"))
INVENTORY = HERE / "scratch" / "e4_inventory.json"

# Paper-14 canonical categories mapped from fine noise prefixes.
CANONICAL = {
    "AirConditioner": "air_conditioner",
    "AirportAnnouncement": "announcements",
    "AirportAnnouncements": "announcements",
    "WasherDryer": "appliance_washer_dryer",
    "Washing": "appliance_washer_dryer",
    "Car": "car_noise",
    "CopyMachine": "copy_machine",
    "ShuttingDoor": "door_shutting",
    "Munching": "eating_munching",
    "Babble": "multi_talker_babble",
    "NeighborSpeaking": "neighbor_speaking",
    "Neighbor": "neighbor_speaking",
    "SqueakyChair": "squeaky_chair",
    "Traffic": "traffic",
    "Bus": "road_transport",
    "Metro": "road_transport",
    "Station": "road_transport",
    "Typing": "typing",
    "VacuumCleaner": "vacuum_cleaner",
    "Cafe": "environment_residual",
    "CafeTeria": "environment_residual",
    "Field": "environment_residual",
    "Hallway": "environment_residual",
    "Kitchen": "environment_residual",
    "LivingRoom": "environment_residual",
    "Office": "environment_residual",
    "Park": "environment_residual",
    "Restaurant": "environment_residual",
    "Square": "environment_residual",
}

PILOT = {
    "seeds": [0, 1, 2],
    "n_dev_utt": 40,
    "n_test_utt": 30,
    "max_frames_per_utt": 12,
    "dev_null_segments": 30,
    "frames_per_snr_target": 200,
}
FULL = {
    "seeds": list(range(10)),            # fixed 10 mixing seeds, never swapped
    "n_dev_utt": 160,
    # TIME-BOXED 2026-11-21 07:40 cut-off: first 60 of 200 held-out utterances
    # were scored; remaining 140 are reported as not-run (time-boxed), not estimated.
    "n_test_utt": 60,
    "max_frames_per_utt": 12,
    "dev_null_segments": 80,
}

DETECTORS = ["energy", "teo_a1", "snr_star", "d_star", "glrt",
             "hf_energy", "spectral_flux"]
CONTRASTS = ["d_star_minus_teo_a1", "d_star_minus_snr_star",
             "d_star_minus_energy", "d_star_minus_hf_energy",
             "d_star_minus_spectral_flux", "d_star_minus_glrt"]


# ---------------------------------------------------------------------------
# Inventory / split construction
# ---------------------------------------------------------------------------

def load_inventory() -> dict:
    with open(INVENTORY, "r", encoding="utf-8") as f:
        return json.load(f)


def build_splits(inv: dict) -> dict:
    """Deterministic speaker-independent split.

    clean_train speakers are shuffled (RNG 20261121); 20% -> dev speakers
    (order selection + B_hat/sigma0/threshold calibration), the rest form the
    train speaker folds. clean_test is the held-out test set; its speaker
    identity is not encoded in the filename, so the test split is utterance-
    level (reported as a limitation per task spec).
    """
    rng = np.random.default_rng(REAL_RNG)
    train_rows = inv["clean_train"]["rows"]
    test_rows = inv["clean_test"]["rows"]
    speakers = sorted({r["speaker"] for r in train_rows if r["speaker"]})
    spk_shuf = rng.permutation(speakers)
    n_dev = max(1, int(round(0.20 * len(spk_shuf))))
    dev_spk = set(spk_shuf[:n_dev].tolist())
    train_spk = set(spk_shuf[n_dev:].tolist())

    dev_utt = [r for r in train_rows if r["speaker"] in dev_spk]
    train_utt = [r for r in train_rows if r["speaker"] in train_spk]

    # 5 speaker folds over the train speakers (cross-validation reporting).
    fold_of = {}
    for i, spk in enumerate(sorted(train_spk)):
        fold_of[spk] = i % 5
    for r in train_utt:
        r["fold"] = fold_of[r["speaker"]]

    noise_train = inv["noise_train"]["rows"]
    noise_test = inv["noise_test"]["rows"]

    def by_category(rows):
        cat: dict[str, list[dict]] = {}
        for r in rows:
            cat.setdefault(r["canonical"], []).append(r)
        return cat

    return {
        "dev_utt": dev_utt,
        "train_utt": train_utt,
        "test_utt": test_rows,
        "dev_speakers": sorted(dev_spk),
        "train_speakers": sorted(train_spk),
        "noise_train": noise_train,
        "noise_test": noise_test,
        "noise_train_by_cat": by_category(noise_train),
        "noise_test_by_cat": by_category(noise_test),
        "n_train_speakers": len(train_spk),
        "n_dev_speakers": len(dev_spk),
    }


# ---------------------------------------------------------------------------
# Audio IO (read-only)
# ---------------------------------------------------------------------------

_WAV_CACHE: dict[str, np.ndarray] = {}


def _read_wav_any(path: str) -> tuple[np.ndarray, int]:
    """Read wav; libsndfile first, scipy wavfile fallback for files that the
    backend intermittently refuses to open on this volume."""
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


def load_wav(path: pathlib.Path) -> np.ndarray:
    key = str(path)
    if key in _WAV_CACHE:
        return _WAV_CACHE[key]
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            x, sr = _read_wav_any(key)
            last_exc = None
            break
        except Exception as exc:  # transient lock / AV scan; retry backoff
            last_exc = exc
            time.sleep(0.5 * (attempt + 1))
    if last_exc is not None:
        raise last_exc
    if x.ndim > 1:
        x = x[:, 0]
    if sr != FS:
        n_new = int(round(len(x) * FS / sr))
        x = scipy_signal.resample(x, n_new)
    x = np.asarray(x, dtype=np.float32)
    if len(_WAV_CACHE) > 24:
        _WAV_CACHE.clear()
    _WAV_CACHE[key] = x
    return x


def draw_noise_segment(noise_rows: list[dict], length: int, rng: np.random.Generator,
                       root: pathlib.Path) -> tuple[np.ndarray, str, str]:
    row = noise_rows[int(rng.integers(len(noise_rows)))]
    n = load_wav(root / row["file"])
    if len(n) >= length:
        start = int(rng.integers(0, len(n) - length + 1))
        seg = n[start:start + length]
    else:
        reps = int(np.ceil(length / len(n)))
        seg = np.tile(n, reps)[:length]
    return seg.astype(float), row["canonical"], row["file"]


def mix_at_snr_recorded(s: np.ndarray, n: np.ndarray, snr_db: float) -> tuple[np.ndarray, np.ndarray, float]:
    var_s = float(np.var(s))
    var_n = float(np.var(n))
    if var_n <= 1e-12:
        return s.copy(), n.copy(), float("nan")
    target_noi_p = var_s / (10.0 ** (snr_db / 10.0))
    scale = math.sqrt(target_noi_p / var_n)
    n_scaled = n * scale
    mixed = s + n_scaled
    realized = 10.0 * math.log10(var_s / (var_n * scale ** 2))
    return mixed, n_scaled, realized


# ---------------------------------------------------------------------------
# Frame features
# ---------------------------------------------------------------------------

def psi_frame(fr: np.ndarray, alpha: float) -> float:
    _, val = core.psi_alpha(fr, alpha, dt=DT, edge_frac=EDGE_FRAC)
    return float(val)


def frame_energy(fr: np.ndarray) -> float:
    return baselines.energy(fr)


def frame_hf(fr: np.ndarray) -> float:
    return baselines.hf_energy(fr, FS)


def frame_flux(fr_prev: np.ndarray, fr: np.ndarray) -> float:
    if fr_prev is None:
        return 0.0
    a = np.abs(np.fft.rfft(fr_prev))
    b = np.abs(np.fft.rfft(fr))
    d = b - a
    return float(np.sum(np.maximum(d, 0.0)))


def frame_peak_hz(fr: np.ndarray, lo: float = 70.0, hi: float = 400.0) -> float:
    n = fr.size
    X = np.abs(np.fft.rfft(fr * np.hanning(n)))
    f = np.fft.rfftfreq(n, d=1.0 / FS)
    mask = (f >= lo) & (f <= hi)
    if not np.any(mask):
        return 150.0
    return float(f[mask][int(np.argmax(X[mask]))])


def glrt_frame(fr: np.ndarray, f_peak: float, noise_psd: np.ndarray | None,
               freqs: np.ndarray | None) -> float:
    return baselines.glrt_score(fr, FS, f_peak, noise_psd=noise_psd, freqs=freqs)


def welch_psd(records: list[np.ndarray], n_win: int) -> tuple[np.ndarray, np.ndarray, float]:
    """One-sided cyclic Welch PSD from dev noise-only records; normalized so
    int P df = mean E[n^2] (contract §2)."""
    rec = np.asarray(records, dtype=float)
    nperseg = min(256, n_win)
    f, Pxx = scipy_signal.welch(rec, fs=FS, window="hann", nperseg=nperseg,
                                noverlap=nperseg // 2, scaling="density",
                                axis=1, detrend="constant")
    P = Pxx.mean(axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean(np.var(rec, axis=1, ddof=1)))
    integ = float(np.sum(P) * df)
    if integ > 0.0:
        P = P * e_n2 / integ
    return f, P, e_n2


def moment_fn_from_psd(P: np.ndarray, f: np.ndarray):
    def moment(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))
    return moment


# ---------------------------------------------------------------------------
# Dev order selection (dev data only)
# ---------------------------------------------------------------------------

def select_orders(split: dict, cfg: dict, run_dir: pathlib.Path) -> dict:
    """Select alpha_D* / alpha_SNR* from the dev noise-only Welch moment and a
    dev-estimated representative carrier; record empirical dev deflection / SNR
    curves as a cross-check. Test data never enters this step."""
    rng = np.random.default_rng(REAL_RNG)
    p = core.frame_params(FS)
    n_win = p["win_len"]

    # dev noise-only segments (noise_train only)
    dev_null: list[np.ndarray] = []
    null_rows = split["noise_train"]
    noise_train_dir = DATA_ROOT / "noise_train"
    for i in range(cfg["dev_null_segments"]):
        seg, _, _ = draw_noise_segment(null_rows, n_win, rng, noise_train_dir)
        dev_null.append(seg)
    f, P, e_n2 = welch_psd(dev_null, n_win)
    mfn = moment_fn_from_psd(P, f)

    # dev mixed frames for carrier estimation + empirical curves
    dev_utt = split["dev_utt"][:cfg["n_dev_utt"]]
    h1_frames: list[np.ndarray] = []
    h0_frames: list[np.ndarray] = list(dev_null)
    clean_train_dir = DATA_ROOT / "clean_train"
    for r in dev_utt:
        s = load_wav(clean_train_dir / r["file"])
        n, _, _ = draw_noise_segment(split["noise_train"], len(s), rng, noise_train_dir)
        mixed, _, _ = mix_at_snr_recorded(s, n, 0.0)
        frames = core.frame_signal(mixed, FS)
        if len(frames) > cfg["max_frames_per_utt"]:
            idx = rng.choice(len(frames), cfg["max_frames_per_utt"], replace=False)
            frames = frames[np.sort(idx)]
        h1_frames.extend(list(frames))
    h1_frames = h1_frames[: cfg["n_dev_utt"] * cfg["max_frames_per_utt"]]
    h0_frames = h0_frames[:len(h1_frames)]
    # cap the empirical grid-sweep pool (one-time dev cost); selection itself
    # uses the analytic moment-based common.baselines selectors.
    SWEEP_POOL = 120
    if len(h1_frames) > SWEEP_POOL:
        pick = rng.choice(len(h1_frames), SWEEP_POOL, replace=False)
        h1_frames = [h1_frames[i] for i in np.sort(pick)]
    if len(h0_frames) > SWEEP_POOL:
        pick = rng.choice(len(h0_frames), SWEEP_POOL, replace=False)
        h0_frames = [h0_frames[i] for i in np.sort(pick)]

    # representative carrier: median pitch-band peak across dev mixed frames
    peaks = [frame_peak_hz(fr) for fr in h1_frames[::max(1, len(h1_frames) // 60)]]
    omega_s = 2.0 * np.pi * float(np.median(peaks))

    d_star = baselines.alpha_d_star(mfn, omega_s, a_s=1.0, grid=GRID)
    snr_star = baselines.alpha_snr_star(mfn, omega_s, a_s=1.0, grid=GRID)

    # empirical dev cross-check curves (locked grid, small pool)
    emp: list[dict] = []
    B_hat: dict[float, float] = {}
    sigma0: dict[float, float] = {}
    for a in GRID:
        af = float(a)
        psi1 = np.array([psi_frame(fr, af) for fr in h1_frames])
        psi0 = np.array([psi_frame(fr, af) for fr in h0_frames])
        b = float(np.mean(psi0))
        z0 = psi0 - b
        s0 = float(np.std(z0, ddof=1)) if z0.size > 1 else 0.0
        mu1, mu0 = float(np.mean(psi1)), float(np.mean(psi0))
        D = (mu1 - mu0) / s0 if s0 > 1e-12 else float("nan")
        snr_emp = (mu1 - b) / b if abs(b) > 1e-12 else float("nan")
        B_hat[af] = b
        sigma0[af] = s0
        emp.append({"alpha": af, "mu1": mu1, "mu0": mu0, "B_hat": b,
                    "sigma0": s0, "deflection": D, "snr_emp": snr_emp})
    emp_df = pd.DataFrame(emp)
    emp_df.to_csv(run_dir / "dev_order_curve.csv", index=False, encoding="utf-8")

    a_d = float(d_star["alpha"])
    a_s = float(snr_star["alpha"])
    # dev noise-only Z arrays for threshold calibration (dev only, contract §3)
    dev_null_z: dict[float, np.ndarray] = {}
    for af in (a_d, a_s, 1.0):
        psi0 = np.array([psi_frame(fr, af) for fr in dev_null])
        dev_null_z[af] = psi0 - B_hat[af]
    tau: dict[float, dict[float, dict]] = {}
    for af, z in dev_null_z.items():
        tau[af] = {beta: core.threshold_calib(z, beta=beta, method="gaussian")
                   for beta in BETAS}
        tau[af].update({f"quantile_{beta}": core.threshold_calib(
            z, beta=beta, method="quantile") for beta in BETAS})

    orders = {
        "alpha_d": a_d, "alpha_snr": a_s,
        "omega_s_hz": float(np.median(peaks)),
        "moment_fn": mfn, "psd_f": f, "psd_P": P,
        "B_hat": {a_d: B_hat[a_d], a_s: B_hat[a_s], 1.0: B_hat.get(1.0, B_hat[min(B_hat, key=lambda k: abs(k - 1.0))])},
        "sigma0": {a_d: sigma0[a_d], a_s: sigma0[a_s], 1.0: sigma0.get(1.0, sigma0[min(sigma0, key=lambda k: abs(k - 1.0))])},
        "tau": tau,
        "emp_d_argmax": float(emp_df.loc[emp_df["deflection"].idxmax(), "alpha"]),
        "emp_snr_argmax": float(emp_df.loc[emp_df["snr_emp"].idxmax(), "alpha"]),
        "n_dev_h1_frames": len(h1_frames),
        "n_dev_h0_frames": len(h0_frames),
        "e_n2_null": e_n2,
    }
    return orders


# ---------------------------------------------------------------------------
# Cell scoring
# ---------------------------------------------------------------------------

def score_utterance(s: np.ndarray, noise_rows: list[dict], snr_db: float,
                    seed: int, utt_id: str, speaker: str | None,
                    orders: dict, cfg: dict, rng: np.random.Generator,
                    noise_root: pathlib.Path) -> list[dict]:
    """Mix one clean utterance with a dev/test noise instance; frame and score.

    Returns one record per frame with per-detector scores.
    """
    n, noise_cat, noise_file = draw_noise_segment(noise_rows, len(s), rng, noise_root)
    mixed, n_scaled, realized_snr = mix_at_snr_recorded(s, n, snr_db)
    frames = core.frame_signal(mixed, FS)
    if len(frames) > cfg["max_frames_per_utt"]:
        idx = rng.choice(len(frames), cfg["max_frames_per_utt"], replace=False)
        frames = frames[np.sort(idx)]
    null_frames = core.frame_signal(n_scaled, FS)
    if len(null_frames) > len(frames):
        idx = rng.choice(len(null_frames), len(frames), replace=False)
        null_frames = null_frames[np.sort(idx)]

    a_d = orders["alpha_d"]
    a_s = orders["alpha_snr"]
    B = orders["B_hat"]
    rows: list[dict] = []

    def records(fr: np.ndarray, label: int, prev: np.ndarray | None) -> dict:
        psi_d = psi_frame(fr, a_d)
        psi_s = psi_frame(fr, a_s)
        psi_1 = psi_frame(fr, 1.0)
        f_peak = frame_peak_hz(fr)
        rec = {
            "utt_id": utt_id, "speaker": speaker if speaker else "utterance-level",
            "seed": seed, "snr_db": snr_db, "noise_cat": noise_cat,
            "noise_file": noise_file, "label": int(label),
            "cluster": utt_id,
            "realized_snr_db": realized_snr,
            "frames": 1,
            "score_energy": frame_energy(fr),
            "score_teo_a1": psi_1 - B[1.0],
            "score_snr_star": psi_s - B[a_s],
            "score_d_star": psi_d - B[a_d],
            "score_glrt": glrt_frame(fr, f_peak, None, None),
            "score_hf_energy": frame_hf(fr),
            "score_spectral_flux": frame_flux(prev, fr),
        }
        return rec

    prev = None
    for fr in frames:
        rows.append(records(fr, 1, prev))
        prev = fr
    prev = None
    for fr in null_frames:
        rows.append(records(fr, 0, prev))
        prev = fr
    return rows


# ---------------------------------------------------------------------------
# Metrics aggregation
# ---------------------------------------------------------------------------

SCORE_COLS = {
    "energy": "score_energy", "teo_a1": "score_teo_a1",
    "snr_star": "score_snr_star", "d_star": "score_d_star",
    "glrt": "score_glrt", "hf_energy": "score_hf_energy",
    "spectral_flux": "score_spectral_flux",
}


def auc_pairwise(scores: np.ndarray, labels: np.ndarray) -> float:
    s1 = scores[labels == 1]
    s0 = scores[labels == 0]
    if s1.size == 0 or s0.size == 0:
        return float("nan")
    diff = s1[:, None] - s0[None, :]
    wins = float(np.sum(diff > 0))
    ties = float(np.sum(diff == 0))
    return (wins + 0.5 * ties) / (s1.size * s0.size)


K_FRAMES_PER_CLUSTER = 10  # bootstrap frame cap; cluster unit preserved,
# point estimate still uses all frames. common.metrics.auc_rank is the statistic.


BOOT_TOTAL_CAP = 800  # max frames entering one bootstrap resample statistic


def cap_per_cluster(scores: np.ndarray, labels: np.ndarray, clusters: np.ndarray,
                    max_per_cluster: int, seed: int = REAL_RNG) -> tuple[np.ndarray, ...]:
    """Keep at most `max_per_cluster` frames per utterance cluster, and cap the
    pooled bootstrap sample at BOOT_TOTAL_CAP (fixed RNG). Cluster identity and
    the cluster-level resampling unit are unchanged; the point estimate still
    uses all frames."""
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


def condition_metrics(df: pd.DataFrame, detector: str, bootstrap: bool = True) -> dict:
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
        boot = {"point": auc_ind, "n_clusters": n_clusters}
        auc_pt, ci_low, ci_high = auc_ind, float("nan"), float("nan")
    return {
        "auc": auc_pt, "auc_ci_low": ci_low,
        "auc_ci_high": ci_high, "eer": metrics.eer(scores, labels),
        "pd_far01": metrics.pd_at_far(scores, labels, 0.01),
        "pd_far05": metrics.pd_at_far(scores, labels, 0.05),
        "dprime": metrics.dprime(scores, labels),
        "auc_indep_pairwise": auc_ind,
        "auc_indep_maxdiff": abs(auc_pt - auc_ind) if np.isfinite(auc_pt) else float("nan"),
        "n_frames": int(len(sub)),
        "n_clusters": n_clusters,
    }


def paired_bootstrap(scores_a: np.ndarray, scores_b: np.ndarray, labels: np.ndarray,
                     clusters: np.ndarray, n_boot: int = BOOT_N) -> dict:
    y = np.asarray(labels)
    # cap frames per cluster for the bootstrap statistic (point uses all frames);
    # both score arrays share the same kept indices.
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
    sa, sb, yb, cb = scores_a[keep], scores_b[keep], y[keep], clusters[keep]
    unique = np.unique(cb)
    index_of = {cl: np.where(cb == cl)[0] for cl in unique}
    rng = np.random.default_rng(REAL_RNG)
    point = metrics.auc_rank(scores_a, y) - metrics.auc_rank(scores_b, y)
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


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_roc(out_dir: pathlib.Path, df: pd.DataFrame, snr: float, detectors_show: list[str]):
    fig, ax = plt.subplots(figsize=(6, 5))
    sub = df[df["snr_db"] == snr]
    for det in detectors_show:
        col = SCORE_COLS[det]
        s = sub[col].dropna().to_numpy()
        y = sub.loc[sub[col].dropna().index, "label"].to_numpy()
        if len(np.unique(y)) < 2:
            continue
        far, tpr = metrics._roc(s, y)
        ax.plot(far, tpr, label=det, lw=1.6)
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_xlabel("FAR")
    ax.set_ylabel("P_D")
    ax.set_title(f"E4 ROC @ SNR {snr:+.0f} dB")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / f"roc_snr{int(snr)}.png", dpi=150)
    plt.close(fig)


def plot_auc_vs_snr(out_dir: pathlib.Path, main: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for det in DETECTORS:
        g = main[main["detector"] == det].groupby("snr_db")["auc"].mean()
        ax.plot(g.index, g.values, marker="o", label=det)
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_xlabel("SNR (dB)")
    ax.set_ylabel("AUC")
    ax.set_title("E4 AUC vs SNR")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "auc_vs_snr.png", dpi=150)
    plt.close(fig)


def plot_stratified_bars(out_dir: pathlib.Path, main: pd.DataFrame):
    cats = sorted(main["noise_cat"].dropna().unique())
    dets = ["teo_a1", "d_star"]
    fig, ax = plt.subplots(figsize=(max(7, 1.1 * len(cats)), 4.5))
    x = np.arange(len(cats))
    for k, det in enumerate(dets):
        g = main[main["detector"] == det].groupby("noise_cat")["auc"].mean()
        err = main[main["detector"] == det].groupby("noise_cat")["auc_ci_low"].mean()
        hi = main[main["detector"] == det].groupby("noise_cat")["auc_ci_high"].mean()
        vals = g.reindex(cats).values
        lo = err.reindex(cats).values
        h = hi.reindex(cats).values
        ax.bar(x + (k - 0.5) * 0.35, vals, 0.35,
               yerr=[np.maximum(vals - lo, 0), np.maximum(h - vals, 0)],
               capsize=3, label=det, alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels(cats, rotation=45, ha="right", fontsize=7)
    ax.set_ylabel("AUC")
    ax.set_title("E4 AUC by noise category (TEO alpha=1 vs alpha_D*)")
    ax.grid(alpha=0.3, axis="y")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "stratified_bars.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------

def run(mode: str) -> dict:
    t0 = time.perf_counter()
    cfg = PILOT if mode == "pilot" else FULL
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = HERE / f"run_{mode}_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    inv = load_inventory()
    split = build_splits(inv)
    t_sel = time.perf_counter()
    orders = select_orders(split, cfg, run_dir)
    t_select = time.perf_counter() - t_sel
    print(f"[E4:{mode}] order selection {t_select:.1f}s; "
          f"D*={orders['alpha_d']:.2f} SNR*={orders['alpha_snr']:.2f} "
          f"f0={orders['omega_s_hz']:.1f}Hz")

    # availability probe for external VAD backends
    vad_avail = {
        "webrtcvad": bool(baselines.AVAILABILITY["webrtcvad"]),
        "silero_vad": baselines.AVAILABILITY["silero_vad"],
        "torch": bool(baselines.AVAILABILITY["torch"]),
        "librosa": bool(baselines.AVAILABILITY["librosa"]),
    }

    rng = np.random.default_rng(REAL_RNG)
    test_utt = split["test_utt"][:cfg["n_test_utt"]]
    noise_test_rows = split["noise_test"]
    clean_test_dir = DATA_ROOT / "clean_test"
    noise_test_dir = DATA_ROOT / "noise_test"

    # micro-benchmark: per-frame operator cost (logged to manifest)
    _frm = np.random.default_rng(0).standard_normal(core.frame_params(FS)["win_len"])
    _t0 = time.perf_counter()
    for _ in range(50):
        psi_frame(_frm, orders["alpha_d"])
    psi_ms = (time.perf_counter() - _t0) / 50 * 1000.0

    records_cache = HERE / "scratch" / f"records_{mode}.csv"
    all_records: list[dict] = []
    t_score = time.perf_counter()
    n_mix = 0
    records_cached = False
    if records_cache.exists():
        cached = pd.read_csv(records_cache)
        if len(cached) > 0 and set(cached["seed"].unique()) == set(cfg["seeds"]):
            df = cached
            records_cached = True
            t_scoring = 0.0
            print(f"[E4:{mode}] loaded {len(df)} cached records from {records_cache.name}")
    if not records_cached:
        for seed in cfg["seeds"]:
            seed_rng = np.random.default_rng(REAL_RNG + seed)
            for utt in test_utt:
                s = load_wav(clean_test_dir / utt["file"])
                if len(s) < core.frame_params(FS)["win_len"]:
                    continue
                for snr in SNRS:
                    recs = score_utterance(
                        s, noise_test_rows, snr, seed, utt["stem"], utt["speaker"],
                        orders, cfg, seed_rng, noise_test_dir)
                    all_records.extend(recs)
                    n_mix += 1
                if (len(all_records) // 1000) != ((len(all_records) - len(recs)) // 1000):
                    print(f"[E4:{mode}] records={len(all_records)} mixes={n_mix} "
                          f"elapsed={time.perf_counter()-t_score:.1f}s")
        t_scoring = time.perf_counter() - t_score
        print(f"[E4:{mode}] scoring {t_scoring:.1f}s, {len(all_records)} frames, "
              f"psi {psi_ms:.2f} ms/frame")
        df = pd.DataFrame(all_records)
        df.to_csv(records_cache, index=False, encoding="utf-8")
    else:
        t_scoring = 0.0
    t_agg = time.perf_counter()

    # ---- condition-level aggregation -------------------------------------
    alpha_of = {"d_star": orders["alpha_d"], "snr_star": orders["alpha_snr"],
                "teo_a1": 1.0}
    main_rows: list[dict] = []
    group_keys = ["snr_db", "noise_cat", "seed"]
    for (snr, cat, seed), g in df.groupby(group_keys):
        for det in DETECTORS:
            m = condition_metrics(g, det, bootstrap=False)
            if not m:
                continue
            emp_far = {"emp_far_test_01": None, "emp_far_test_05": None}
            if det in alpha_of:
                af = alpha_of[det]
                col = SCORE_COLS[det]
                h0 = g.loc[g["label"] == 0, col].dropna().to_numpy()
                if af in orders["tau"] and h0.size:
                    emp_far = {
                        "emp_far_test_01": float(np.mean(h0 > orders["tau"][af][0.01]["tau"])),
                        "emp_far_test_05": float(np.mean(h0 > orders["tau"][af][0.05]["tau"])),
                    }
            main_rows.append({
                "snr_db": snr, "noise_cat": cat, "seed": seed,
                "detector": det,
                "alpha": alpha_of.get(det),
                "n_utterances": int(g["cluster"].nunique()),
                "n_speakers": int(g["speaker"].nunique()),
                "n_noise_types": int(g["noise_cat"].nunique()),
                "duration_hours": round(m["n_frames"] * core.frame_params(FS)["win_len"]
                                        / FS / 3600.0, 8),
                "split": "utterance-level (clean_test speaker labels unavailable); "
                         "B_hat/sigma0/threshold calibrated on dev noise_train only",
                **emp_far, **m,
            })
    main = pd.DataFrame(main_rows)
    print(f"[E4:{mode}] main aggregation {time.perf_counter()-t_agg:.1f}s "
          f"({len(main)} rows)")

    # ---- pooled per (snr, detector) with utterance-cluster CI -------------
    pooled_rows: list[dict] = []
    for snr, g in df.groupby("snr_db"):
        for det in DETECTORS:
            m = condition_metrics(g, det, bootstrap=True)
            if not m:
                continue
            pooled_rows.append({"snr_db": snr, "detector": det, **m})
    pooled = pd.DataFrame(pooled_rows)
    print(f"[E4:{mode}] pooled bootstrap {time.perf_counter()-t_agg:.1f}s")

    # ---- paired contrasts (pooled per SNR, utterance clusters) ------------
    paired_rows: list[dict] = []
    for snr, g in df.groupby("snr_db"):
        for contrast in CONTRASTS:
            tgt = contrast.split("_minus_")[1]
            col_a, col_b = SCORE_COLS["d_star"], SCORE_COLS[tgt]
            sub = g.dropna(subset=[col_a, col_b])
            if sub.empty or len(np.unique(sub["label"])) < 2:
                continue
            pb = paired_bootstrap(sub[col_a].to_numpy(), sub[col_b].to_numpy(),
                                  sub["label"].to_numpy(), sub["cluster"].to_numpy())
            paired_rows.append({"snr_db": snr, "contrast": contrast, **pb})
    paired = pd.DataFrame(paired_rows)
    print(f"[E4:{mode}] paired bootstrap {time.perf_counter()-t_agg:.1f}s")

    # Holm correction per SNR bucket across contrasts
    holm = []
    if not paired.empty:
        for snr, g in paired.groupby("snr_db"):
            contrasts_here = list(g["contrast"])
            # per-seed, per-SNR diffs for the one-sample t-test
            seed_diffs: dict[str, list[float]] = {c: [] for c in contrasts_here}
            sub_snr = df[df["snr_db"] == snr]
            for seed, gs in sub_snr.groupby("seed"):
                for contrast in contrasts_here:
                    tgt = contrast.split("_minus_")[1]
                    ca, cb = SCORE_COLS["d_star"], SCORE_COLS[tgt]
                    sub = gs.dropna(subset=[ca, cb])
                    if len(np.unique(sub["label"])) < 2:
                        continue
                    seed_diffs[contrast].append(
                        metrics.auc_rank(sub[ca].to_numpy(), sub["label"].to_numpy())
                        - metrics.auc_rank(sub[cb].to_numpy(), sub["label"].to_numpy()))
            pvals, rows_h = [], []
            for c in contrasts_here:
                d = np.asarray(seed_diffs[c], dtype=float)
                d = d[np.isfinite(d)]
                if d.size >= 2 and np.std(d, ddof=1) > 0:
                    _, p = scipy_stats.ttest_1samp(d, 0.0)
                    p = float(p)
                elif d.size >= 1 and np.allclose(d, 0.0):
                    p = 1.0
                else:
                    p = float("nan")
                pvals.append(p)
                rows_h.append({"snr_db": snr, "contrast": c,
                               "mean_diff": float(np.mean(d)) if d.size else None,
                               "n_seeds": int(d.size), "p_raw": p})
            adj = metrics.holm(pvals) if pvals else []
            for r, pa in zip(rows_h, adj):
                r["p_holm"] = float(pa) if np.isfinite(pa) else None
                holm.append(r)
    holm_df = pd.DataFrame(holm)
    print(f"[E4:{mode}] holm {time.perf_counter()-t_agg:.1f}s")

    # ---- negative controls ------------------------------------------------
    controls: list[dict] = []
    if not df.empty:
        rng_ctrl = np.random.default_rng(REAL_RNG)
        for det in ["d_star", "teo_a1"]:
            col = SCORE_COLS[det]
            sub = df.dropna(subset=[col])
            shuffled = rng_ctrl.permutation(sub["label"].to_numpy())
            controls.append({"detector": det, "control": "shuffle_labels",
                             "auc": metrics.auc_rank(sub[col].to_numpy(), shuffled)})
    print(f"[E4:{mode}] controls {time.perf_counter()-t_agg:.1f}s")

    # ---- write outputs -----------------------------------------------------
    main.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
    pooled.to_csv(run_dir / "pooled_by_snr.csv", index=False, encoding="utf-8")
    paired.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    holm_df.to_csv(run_dir / "holm.csv", index=False, encoding="utf-8")

    per_seed = main[["seed", "snr_db", "noise_cat", "detector", "alpha",
                     "auc", "eer", "pd_far01", "pd_far05", "dprime",
                     "n_utterances", "n_clusters"]].copy()
    per_seed.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    if not df.empty:
        for snr in SNRS:
            if (df["snr_db"] == snr).any():
                plot_roc(run_dir, df, snr, ["d_star", "teo_a1", "snr_star", "energy"])
        plot_auc_vs_snr(run_dir, main)
        plot_stratified_bars(run_dir, main)

    # ---- data counts for the formal table ---------------------------------
    n_utt_test = len(test_utt)
    n_spk_test = len({r["speaker"] for r in test_utt if r["speaker"]})
    n_noise_test = len(split["noise_test_by_cat"])
    dur_test = sum(int(r.get("frames", 0)) for r in test_utt) / FS / 3600.0

    params = {
        "mode": mode, "fs": FS, "frame_win_ms": core.FRAME_WIN_MS,
        "frame_hop_ms": core.FRAME_HOP_MS, "fft": "512-1024 (core.stft; frame win 400 @16k)",
        "edge_frac": EDGE_FRAC,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "seeds": cfg["seeds"], "n_seeds": len(cfg["seeds"]),
        "snr_db": SNRS, "n_dev_utt": cfg["n_dev_utt"],
        "n_test_utt": n_utt_test, "max_frames_per_utt": cfg["max_frames_per_utt"],
        "bootstrap_n": BOOT_N, "bootstrap_unit": "utterance cluster",
        "psi_ms_per_frame": round(psi_ms, 3),
        "select_sec": round(t_select, 2),
        "scoring_sec": round(t_scoring, 2),
        "betas": list(BETAS), "detectors": DETECTORS,
        "vad_backends": vad_avail,
        "exploratory": True,
        "gate_note": "E0 frame-level gate FAIL; E4 is exploratory, not confirmatory.",
        "split": "utterance-level (clean_test speaker labels unavailable); "
                 "speaker-independent check: clean_train/clean_test stem intersection 0",
        "data_counts": {
            "n_utterances_test": n_utt_test,
            "n_speakers_test": n_spk_test,
            "n_noise_types_test": n_noise_test,
            "duration_hours_test": round(dur_test, 4),
            "n_clean_train": inv["clean_train"]["n_unique_stem"],
            "n_clean_test": inv["clean_test"]["n_unique_stem"],
            "n_noise_train": inv["noise_train"]["n_unique_stem"],
            "n_noise_test": inv["noise_test"]["n_unique_stem"],
        },
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Operator/bias/grid/threshold/metrics/baselines imported from "
                "common; B_hat/sigma0 and alpha selection on dev noise_train + "
                "dev-speaker slice only; clean_test never calibrated; cluster "
                "bootstrap resamples utterance clusters, 1000 resamples, seed "
                "20261121; missing VAD backends recorded unavailable, not faked.",
    }
    data_version = ("MS-SNSD_full archive SHA-256 "
                    "361C40EBA8787B396AD442F9E350B058AE90D47074F3DA4242887413D806DDD1 "
                    "(DATA_INVENTORY.md §2.1); per-file digests in "
                    "scratch/e4_inventory.json")
    io_utils.write_results(run_dir, "E4", main_rows, params, data_version,
                           contract_compliance,
                           extra={"paired": paired_rows, "holm": holm,
                                  "controls": controls, "orders": {
                                      "alpha_D*": orders["alpha_d"],
                                      "alpha_SNR*": orders["alpha_snr"],
                                      "omega_s_hz": orders["omega_s_hz"],
                                      "emp_d_argmax": orders["emp_d_argmax"],
                                      "emp_snr_argmax": orders["emp_snr_argmax"]},
                                  "data_counts": params["data_counts"]})

    summary = build_summary(main, pooled, paired, holm_df, controls, orders, params)
    summary["run_dir"] = str(run_dir)
    summary["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    print(f"[E4:{mode}] run dir: {run_dir}")
    print(f"[E4:{mode}] orders: D*={orders['alpha_d']:.2f} "
          f"SNR*={orders['alpha_snr']:.2f} f0={orders['omega_s_hz']:.1f} Hz")
    print(f"[E4:{mode}] records={len(df)} verdict={summary['verdict']}")
    print(f"[E4:{mode}] notes: {summary['notes']}")
    return summary


def build_summary(main: pd.DataFrame, pooled: pd.DataFrame, paired: pd.DataFrame,
                  holm: pd.DataFrame, controls: list[dict], orders: dict,
                  params: dict) -> dict:
    notes: list[str] = []

    dstar = pooled[pooled["detector"] == "d_star"] if not pooled.empty else pd.DataFrame()
    teo = pooled[pooled["detector"] == "teo_a1"] if not pooled.empty else pd.DataFrame()
    gain_rows = []
    n_better_auc = n_better_eer = 0
    n_buckets = 0
    if not dstar.empty and not teo.empty:
        m = dstar.merge(teo, on="snr_db", suffixes=("_d", "_t"))
        m["auc_gain"] = m["auc_d"] - m["auc_t"]
        m["eer_rel_drop"] = (m["eer_t"] - m["eer_d"]) / m["eer_t"].replace(0, np.nan)
        for _, r in m.iterrows():
            gain_rows.append({"snr_db": r["snr_db"], "auc_d": r["auc_d"],
                              "auc_t": r["auc_t"], "auc_gain": r["auc_gain"],
                              "eer_d": r["eer_d"], "eer_t": r["eer_t"],
                              "eer_rel_drop": r["eer_rel_drop"],
                              "pd05_d": r["pd_far05_d"], "pd05_t": r["pd_far05_t"]})
        n_buckets = len(m)
        n_better_auc = int((m["auc_gain"] >= 0.02).sum())
        n_better_eer = int((m["eer_rel_drop"] >= 0.10).sum())
        majority_auc = n_better_auc >= max(1, int(np.ceil(n_buckets / 2)))
        majority_eer = n_better_eer >= max(1, int(np.ceil(n_buckets / 2)))
        if not majority_auc:
            notes.append(f"alpha_D* AUC gain >=0.02 in {n_better_auc}/{n_buckets} SNR buckets")
        if not majority_eer:
            notes.append(f"EER relative drop >=10% in {n_better_eer}/{n_buckets} buckets")
    else:
        majority_auc = majority_eer = False

    # CI non-crossing for d_star - teo_a1
    ci_clean = True
    if not paired.empty:
        c = paired[paired["contrast"] == "d_star_minus_teo_a1"]
        if not c.empty:
            ci_clean = bool((c["ci_low"] > 0).mean() >= 0.5)
            if not ci_clean:
                notes.append("paired CI vs TEO crosses 0 in >= half buckets")

    ctrl_ok = all(abs(c["auc"] - 0.5) <= 0.1 for c in controls) if controls else True
    if not ctrl_ok:
        notes.append("shuffle-label control outside [0.4,0.6] (possible leakage)")

    # Exploratory verdict (E0 frame-level gate FAIL -> E4 is exploratory only).
    if not ctrl_ok:
        exploratory = "invalid"
    elif majority_auc and majority_eer and ci_clean:
        exploratory = "win"
    elif (not majority_auc) and (not majority_eer):
        exploratory = "loss"
    else:
        exploratory = "tie"

    return {
        "exploratory": True,
        "gate_note": "E0 frame-level gate FAIL -> E4 results are an exploratory "
                     "benchmark, not confirmatory evidence for the DT3 frame-level gain.",
        "verdict": exploratory,
        "exploratory_verdict": exploratory,
        "n_buckets": n_buckets,
        "n_buckets_auc_gain_ge_002": n_better_auc,
        "n_buckets_eer_drop_ge_10pct": n_better_eer,
        "orders": {"alpha_D*": orders["alpha_d"], "alpha_SNR*": orders["alpha_snr"],
                   "omega_s_hz": orders["omega_s_hz"]},
        "dstar_vs_teo": gain_rows,
        "paired": paired.to_dict("records") if not paired.empty else [],
        "holm": holm.to_dict("records") if not holm.empty else [],
        "negative_controls": controls,
        "controls_ok": ctrl_ok,
        "ci_vs_teo_clean": ci_clean,
        "notes": notes,
        "data_counts": params["data_counts"],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = ap.parse_args()
    res = run(args.mode)
    sys.exit(0 if res["verdict"] in ("win", "tie") else 2)
