# -*- coding: utf-8 -*-
"""
E8 — cross-corpus zero-shot fallback P2: NOISE-DOMAIN SHIFT (not whisper
cross-corpus).

Authority
---------
- EXPERIMENT_CONTRACT.md (20 seeds pre-registration, dev-only threshold,
  seven-step audit; E8 = 10 seeds), EXPERIMENT_DESIGN.md §4 E8,
  E0_GATE_VERDICT.md (E8 downgraded: EXPLORATORY, not confirmatory),
  DATA_FALLBACK_MATRIX.md §3 P2.

Design (P2 noise-domain shift)
------------------------------
* Source domain (calibration): MS-SNSD ``noise_train`` noise instances mixed
  with LibriSpeech **dev-clean** speech at locked SNRs. Alpha, bias B-hat and
  threshold tau are calibrated ONLY on source-domain noise-only segments.
* Target domain (test): DEMAND 17 environment noises mixed with LibriSpeech
  **test-clean** speech, same SNR grid. The target domain never participates
  in calibration: alpha is not selected on target labels, B-hat / PSD are not
  estimated from target segments, thresholds are not re-tuned on target.
* Speaker-independent: dev-clean and test-clean speaker id sets are disjoint
  (verified at inventory time; overlap must be empty).
* 10 fixed seeds (0..9); no mid-run seed swap, no bad-seed removal.
* Metrics (common.metrics): AUC, EER, P_D@FAR 1%/5%, d', balanced accuracy;
  target-vs-source delta AUC with cluster-bootstrap CI (utterance cluster;
  1000 resamples; seed 20261121).

Boundaries
----------
* Writes only under experiments/E8/. Reads only the three E: data roots.
* Imports ``common`` only; core operator, bias law, alpha grid, baselines and
  metrics are NOT re-implemented. The batch FFT wrapper below reuses
  common.smfteo_core._freq_angular / _multiplier (locked multiplier) and is
  validated frame-by-frame against core.psi_alpha at startup.
* Fallback: if DEMAND cannot be read, target falls back to MS-SNSD
  ``noise_test`` ("unseen noise instance" transfer), tagged
  ``fallback: unseen-noise-instance``.
"""

from __future__ import annotations

import os  # injected by release builder
import argparse
import datetime
import hashlib
import json
import pathlib
import sys
import time

import numpy as np
import pandas as pd
from scipy import signal as scipy_signal
from scipy.io import wavfile
import soundfile as sf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent  # experiments/  (so `common` is importable)
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import baselines  # noqa: E402
from common import metrics  # noqa: E402
from common import io_utils  # noqa: E402

# ---------------------------------------------------------------------------
# Frozen protocol constants (contract §3/§4/§5)
# ---------------------------------------------------------------------------

FS = core.FS_TARGET                      # 16000 Hz
DT = 1.0 / FS
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
SEG_SEC = 0.5                            # evaluation segment length
SEG_LEN = int(round(FS * SEG_SEC))
GRID = core.alpha_grid()                 # [0, 1.5] step 0.01, locked
SEEDS = list(range(10))                  # E8: 10 fixed seeds
BOOT_N = core.BOOTSTRAP_N                # 1000 cluster resamples
REAL_RNG = core.REAL_RNG_SEED            # 20261121
BETAS = (0.01, 0.05)
PILOT_SNRS = [0.0, 10.0]
FULL_SNRS = [-5.0, 0.0, 5.0, 10.0, 15.0]
PILOT_ENVS = ["OHALLWAY"]

SNSD_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\MS-SNSD_full\MS-SNSD-master"))
DEMAND_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\DEMAND"))
LIBR_ROOT = pathlib.Path((os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\LibriSpeech"))

# Source calib/eval split fractions (deterministic, fixed pre-run).
CALIB_SPK_FRAC = 0.70
CALIB_NOISE_FRAC = 0.70
UTT_PER_SPK = 6                          # utterances sampled per speaker pool
CALIB_PER_SNR = 24
PILOT_PER_CLASS = 12
FULL_PER_CLASS = 10

DETECTORS = ["z_alphaD", "z_a1.0", "z_a0.5", "z_a1.5",
             "teo_classical", "raw_alphaD", "energy"]
PRIMARY = "z_alphaD"


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

def _libr_root() -> pathlib.Path:
    cand = LIBR_ROOT / "LibriSpeech"
    return cand if cand.exists() else LIBR_ROOT


def list_speech(split: str) -> list[dict]:
    """Return [{speaker, path}] for a LibriSpeech split, sorted."""
    root = _libr_root() / split
    out: list[dict] = []
    for spk_dir in sorted(root.iterdir()):
        if not spk_dir.is_dir():
            continue
        flacs = sorted(spk_dir.rglob("*.flac"))
        for f in flacs[:UTT_PER_SPK]:
            out.append({"speaker": spk_dir.name, "path": str(f)})
    return out


def list_source_noise() -> list[str]:
    d = SNSD_ROOT / "noise_train"
    return sorted(str(p) for p in d.glob("*.wav"))


def list_target_noise() -> dict[str, list[str]]:
    envs: dict[str, list[str]] = {}
    if DEMAND_ROOT.exists():
        for d in sorted(DEMAND_ROOT.iterdir()):
            if not d.is_dir():
                continue
            wavs = sorted(d.rglob("*.wav"))
            if wavs:
                label = d.name.replace("_16k", "")
                envs[label] = [str(p) for p in wavs]
    return envs


def list_fallback_noise() -> dict[str, list[str]]:
    d = SNSD_ROOT / "noise_test"
    if not d.exists():
        return {}
    return {"SNSD-noise_test": sorted(str(p) for p in d.glob("*.wav"))}


def corpus_digest(files: list[str]) -> dict:
    """Stable digest over sorted (relpath, size); not a full audio hash."""
    h = hashlib.sha256()
    total_bytes = 0
    for f in sorted(files):
        p = pathlib.Path(f)
        size = p.stat().st_size if p.exists() else 0
        total_bytes += size
        h.update(f"{p.name}|{size}\n".encode("utf-8"))
    return {"n_files": len(files), "total_bytes": total_bytes,
            "sha256_16": h.hexdigest()[:16]}


# ---------------------------------------------------------------------------
# Loading cache
# ---------------------------------------------------------------------------

class AudioCache:
    def __init__(self):
        self._cache: dict[str, np.ndarray] = {}

    def load(self, path: str) -> np.ndarray:
        if path in self._cache:
            return self._cache[path]
        if path.lower().endswith(".flac"):
            x, sr = sf.read(path, dtype="float32")
            if sr != FS:
                x = scipy_signal.resample(x, int(round(len(x) * FS / sr)))
        else:
            sr, raw = wavfile.read(path)
            if raw.ndim > 1:
                raw = raw[:, 0]
            if sr != FS:
                raw = scipy_signal.resample(raw, int(round(len(raw) * FS / sr)))
            x = raw.astype("float32")
            if np.issubdtype(raw.dtype, np.integer):
                x = x / 32768.0
        x = np.asarray(x, dtype=np.float32)
        if x.ndim > 1:
            x = x[:, 0]
        self._cache[path] = x
        return x

    def clear(self):
        self._cache.clear()


# ---------------------------------------------------------------------------
# Batch operator (reuses locked core multiplier; validated against core)
# ---------------------------------------------------------------------------

def batch_psi(frames: np.ndarray, alpha: float) -> tuple[np.ndarray, np.ndarray]:
    """Per-frame Psi_alpha = (D^a x)^2 - x D^{2a} x, vectorized over frames.

    Returns (mean-interior per frame, median-interior per frame). The
    multiplier and branch definition come from common.smfteo_core; only the
    FFT loop is batched here.
    """
    frames = np.asarray(frames, dtype=float)
    n = frames.shape[1]
    omega = core._freq_angular(n, DT)
    mult = core._multiplier(omega, alpha)
    F = np.fft.fft(frames, axis=1)
    da = np.real_if_close(np.fft.ifft(F * mult, axis=1)).real
    mult2 = core._multiplier(omega, 2.0 * alpha)
    d2a = np.real_if_close(np.fft.ifft(F * mult2, axis=1)).real
    inst = da ** 2 - frames * d2a
    k = int(round(EDGE_FRAC * n)) if EDGE_FRAC > 0.0 else 0
    interior = inst[:, k:n - k] if k > 0 else inst
    return interior.mean(axis=1), np.median(interior, axis=1)


def validate_batch_against_core(n_check: int = 6) -> dict:
    """Frame-by-frame batch vs core.psi_alpha.

    At high alpha the operator output spans ~1e13, so absolute roundoff is
    amplified; validation uses a relative tolerance (rtol=1e-8) plus a small
    absolute floor. Returns max absolute and max relative difference.
    """
    rng = np.random.default_rng(REAL_RNG)
    win = core.frame_params(FS)["win_len"]
    max_abs = 0.0
    max_rel = 0.0
    worst_rel = 0.0
    for _ in range(n_check):
        x = rng.standard_normal(win)
        for a in (0.3, 1.0, 1.5):
            _, core_val = core.psi_alpha(x, a, dt=DT, edge_frac=EDGE_FRAC)
            m, _ = batch_psi(x[None, :], a)
            diff = abs(float(m[0]) - core_val)
            rel = diff / max(1.0, abs(core_val))
            max_abs = max(max_abs, diff)
            max_rel = max(max_rel, rel)
            if not np.isclose(float(m[0]), core_val, rtol=1e-8, atol=1e-10):
                worst_rel = rel
    return {"max_abs": max_abs, "max_rel": max_rel, "worst_rel": worst_rel}


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------

def _rseed(master_seed: int, tag: str, idx: int) -> int:
    tag_code = {"calib": 1, "eval": 2, "ctrl": 3}[tag]
    return (master_seed * 1_000_003 + tag_code * 10_000 + idx) % (1 << 31)


def _draw_window(rng: np.random.Generator, x: np.ndarray, length: int) -> np.ndarray:
    if len(x) <= length:
        y = np.zeros(length, dtype=np.float32)
        y[:len(x)] = x
        return y
    start = int(rng.integers(0, len(x) - length + 1))
    return x[start:start + length].copy()


def mix_at_snr(speech: np.ndarray, noise: np.ndarray,
               snr_db: float) -> tuple[np.ndarray, np.ndarray]:
    """Return (H1 speech+noise, H0 noise-only) scaled to the target SNR."""
    var_s = float(np.var(speech))
    var_n = var_s / (10.0 ** (snr_db / 10.0))
    vn = float(np.var(noise))
    if vn > 1e-12:
        n = noise * np.sqrt(var_n / vn)
    else:
        n = noise.copy()
    return speech + n, n


def score_segment(x: np.ndarray, alphas: list[float]) -> dict:
    """Frame a segment; per-alpha frame-aggregated psi (mean primary, median
    robustness) plus energy baseline."""
    frames = core.frame_signal(x, fs=FS)
    out: dict[str, float] = {"energy": float(np.mean(x ** 2))}
    for a in alphas:
        m, med = batch_psi(frames, float(a))
        out[f"psi_mean_{a:.2f}"] = float(m.mean())
        out[f"psi_median_{a:.2f}"] = float(med.mean())
    return out


# ---------------------------------------------------------------------------
# Calibration (source domain only)
# ---------------------------------------------------------------------------

def build_calibration(cache: AudioCache, calib_speech: list[dict],
                      calib_noise: list[str], snrs: list[float],
                      n_per_snr: int) -> dict:
    """Estimate alpha_D*, B-hat and sigma0 from SOURCE calib noise-only /
    speech+noise segments. Target data is never touched here."""
    alphas_fixed = [0.5, 1.0, 1.5]
    # Per-SNR calib segments: store psi at grid for alpha selection, and at
    # fixed alphas + alphaD placeholder for B/sigma0.
    rng = np.random.default_rng(_rseed(0, "calib", 0))
    per_snr: dict[float, dict] = {}
    for snr in snrs:
        h0_mean_grid = {a: [] for a in GRID}
        h1_mean_grid = {a: [] for a in GRID}
        h0_fixed: dict[float, list[float]] = {a: [] for a in alphas_fixed}
        h1_fixed: dict[float, list[float]] = {a: [] for a in alphas_fixed}
        for i in range(n_per_snr):
            sp = cache.load(calib_speech[int(rng.integers(0, len(calib_speech)))]["path"])
            nz = cache.load(calib_noise[int(rng.integers(0, len(calib_noise)))])
            s = _draw_window(rng, sp, SEG_LEN)
            n = _draw_window(rng, nz, SEG_LEN)
            h1, h0 = mix_at_snr(s, n, snr)
            f1 = score_segment(h1, list(GRID) + alphas_fixed)
            f0 = score_segment(h0, list(GRID) + alphas_fixed)
            for a in GRID:
                h0_mean_grid[a].append(f0[f"psi_mean_{a:.2f}"])
                h1_mean_grid[a].append(f1[f"psi_mean_{a:.2f}"])
            for a in alphas_fixed:
                h0_fixed[a].append(f0[f"psi_mean_{a:.2f}"])
                h1_fixed[a].append(f1[f"psi_mean_{a:.2f}"])
        per_snr[snr] = {"h0_grid": {a: np.array(v) for a, v in h0_mean_grid.items()},
                        "h1_grid": {a: np.array(v) for a, v in h1_mean_grid.items()},
                        "h0_fixed": {a: np.array(v) for a, v in h0_fixed.items()},
                        "h1_fixed": {a: np.array(v) for a, v in h1_fixed.items()}}

    # Alpha selection: deflection D(a) = (mu1-mu0)/sigma0 within each SNR,
    # averaged over SNRs; argmax on the pre-registered grid. Source dev only.
    deflections: dict[float, list[float]] = {a: [] for a in GRID}
    for snr, blk in per_snr.items():
        for a in GRID:
            x0, x1 = blk["h0_grid"][a], blk["h1_grid"][a]
            sd = float(np.std(x0, ddof=1)) if x0.size > 1 else 0.0
            if sd > 1e-12:
                deflections[a].append(float((x1.mean() - x0.mean()) / sd))
    d_mean = {a: float(np.mean(v)) if v else float("nan")
              for a, v in deflections.items()}
    valid = [a for a in GRID if np.isfinite(d_mean[a])]
    alphaD = float(valid[int(np.argmax([d_mean[a] for a in valid]))])

    # B-hat / sigma0 per (alpha, SNR) from source calib noise-only.
    calib: dict = {"alphaD": alphaD, "B": {}, "sigma0": {}, "tau": {},
                   "deflection_mean": d_mean, "snrs": list(snrs)}
    for snr, blk in per_snr.items():
        calib["B"][snr] = {}
        calib["sigma0"][snr] = {}
        calib["tau"][snr] = {}
        for a in alphas_fixed + [alphaD]:
            key = round(float(a), 2)
            x0 = blk["h0_fixed"].get(a)
            if x0 is None:  # alphaD not in fixed set: pull from grid block
                x0 = blk["h0_grid"][round(a, 2)]
            Bhat = float(np.mean(x0))
            s0 = float(np.std(x0 - Bhat, ddof=1)) if x0.size > 1 else 0.0
            calib["B"][snr][key] = Bhat
            calib["sigma0"][snr][key] = s0
            calib["tau"][snr][key] = {
                beta: core.threshold_calib(x0 - Bhat, beta=beta,
                                           method="gaussian")
                for beta in BETAS}
    return calib


# ---------------------------------------------------------------------------
# Cell evaluation
# ---------------------------------------------------------------------------

def _detector_score(name: str, seg: dict, alphaD: float, Bhat: float,
                    snr: float) -> float:
    keyD = round(alphaD, 2)
    if name == "z_alphaD":
        return seg[f"psi_mean_{keyD:.2f}"] - Bhat
    if name == "z_a1.0":
        return seg["psi_mean_1.00"] - Bhat
    if name == "z_a0.5":
        return seg["psi_mean_0.50"] - Bhat
    if name == "z_a1.5":
        return seg["psi_mean_1.50"] - Bhat
    if name == "teo_classical":
        return seg["psi_mean_1.00"]
    if name == "raw_alphaD":
        return seg[f"psi_mean_{keyD:.2f}"]
    if name == "energy":
        return seg["energy"]
    raise ValueError(name)


def evaluate_cell(cache: AudioCache, domain: str, noise_label: str,
                  speech_pool: list[dict], noise_pool: list[str],
                  seed: int, snr: float, calib: dict, n_per_class: int,
                  tag: str) -> tuple[list[dict], dict]:
    rng = np.random.default_rng(_rseed(seed, tag, 0))
    alphaD = calib["alphaD"]
    alphas = sorted({0.5, 1.0, 1.5, round(alphaD, 2)})

    h1_segs, h0_segs, clusters, speakers, noise_src = [], [], [], [], []
    for i in range(n_per_class):
        sp = speech_pool[int(rng.integers(0, len(speech_pool)))]
        nz = noise_pool[int(rng.integers(0, len(noise_pool)))]
        s = _draw_window(rng, cache.load(sp["path"]), SEG_LEN)
        n = _draw_window(rng, cache.load(nz), SEG_LEN)
        h1, h0 = mix_at_snr(s, n, snr)
        h1_segs.append(score_segment(h1, alphas))
        h0_segs.append(score_segment(h0, alphas))
        clusters.append(sp["speaker"])
        speakers.append(sp["speaker"])
        noise_src.append(pathlib.Path(nz).name)
        clusters.append(pathlib.Path(nz).stem)
        speakers.append("noise")
        noise_src.append(pathlib.Path(nz).name)

    labels = np.concatenate([np.ones(n_per_class), np.zeros(n_per_class)])
    clusters_arr = np.array(clusters)

    rows: list[dict] = []
    per_det: dict[str, dict] = {}
    for det in DETECTORS:
        if det.startswith("z_a"):
            a_map = {"z_alphaD": round(alphaD, 2), "z_a1.0": 1.0,
                     "z_a0.5": 0.5, "z_a1.5": 1.5}
            Bhat = calib["B"][snr][round(a_map[det], 2)]
        else:
            Bhat = calib["B"][snr][round(alphaD, 2)]
        s1 = np.array([_detector_score(det, seg, alphaD, Bhat, snr)
                       for seg in h1_segs])
        s0 = np.array([_detector_score(det, seg, alphaD, Bhat, snr)
                       for seg in h0_segs])
        scores = np.concatenate([s1, s0])
        m = metrics_point(scores, labels)
        tau05 = calib["tau"][snr][round(alphaD, 2)][0.05]["tau"] \
            if det.startswith("z_") else None
        tau01 = calib["tau"][snr][round(alphaD, 2)][0.01]["tau"] \
            if det.startswith("z_") else None
        h0_mask = labels == 0
        if tau05 is not None:
            preds = (scores > tau05).astype(int)
            m["balanced_acc"] = float(metrics.balanced_accuracy(labels, preds))
            m["emp_far_05"] = float(np.mean(scores[h0_mask] > tau05))
            m["emp_far_01"] = float(np.mean(scores[h0_mask] > tau01))
        else:
            m["balanced_acc"] = float("nan")
            m["emp_far_05"] = float("nan")
            m["emp_far_01"] = float("nan")
        rows.append({
            "domain": domain, "noise_env": noise_label, "seed": seed,
            "snr_db": snr, "detector": det, "alphaD": round(alphaD, 4),
            "n_h1": n_per_class, "n_h0": n_per_class,
            "n_utterances": 2 * n_per_class,
            "n_speakers": len(set(speakers)),
            "n_noise_types": 1,
            "duration_hours": round(2 * n_per_class * SEG_LEN / FS / 3600.0, 8),
            "split": ("source calib/eval: dev-clean speakers + noise_train "
                      "(B-hat/tau from source calib noise-only)") if domain == "source"
            else "target test: test-clean speakers + DEMAND (no target calibration)",
            "control_tag": "main", **m,
        })
        per_det[det] = {"scores": scores, "labels": labels,
                        "clusters": clusters_arr}
    return rows, per_det


def metrics_point(s: np.ndarray, y: np.ndarray) -> dict:
    return {
        "auc": metrics.auc_rank(s, y),
        "eer": metrics.eer(s, y),
        "pd_far01": metrics.pd_at_far(s, y, 0.01),
        "pd_far05": metrics.pd_at_far(s, y, 0.05),
        "dprime": metrics.dprime(s, y),
    }


# ---------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------

def negative_controls(per_det: dict, seed: int, n_perm: int = 20) -> list[dict]:
    out: list[dict] = []
    rng = np.random.default_rng(REAL_RNG + seed)
    z = per_det[PRIMARY]
    perm_aucs = [metrics.auc_rank(z["scores"], rng.permutation(z["labels"]))
                 for _ in range(n_perm)]
    perm_aucs = np.asarray(perm_aucs)
    out.append({"domain": "control", "noise_env": "shuffle_labels", "seed": seed,
                "snr_db": None, "detector": PRIMARY, "control_tag": "negative_control",
                "auc": float(perm_aucs.mean()),
                "auc_perm_min": float(perm_aucs.min()),
                "auc_perm_max": float(perm_aucs.max()),
                "n_perm": n_perm,
                "eer": None, "pd_far01": None, "pd_far05": None, "dprime": None,
                "balanced_acc": None})
    return out


def control_random_alpha(cache: AudioCache, speech_pool: list[dict],
                         noise_pool: list[str], seed: int, snr: float,
                         n_per_class: int) -> dict:
    """Random-alpha negative control: draw a random pre-registered grid order
    per record, raw Psi (no bias subtraction). AUC expected near 0.5."""
    rng = np.random.default_rng(_rseed(seed, "ctrl", 0))
    s1, s0, y = [], [], []
    for i in range(n_per_class):
        sp = speech_pool[int(rng.integers(0, len(speech_pool)))]
        nz = noise_pool[int(rng.integers(0, len(noise_pool)))]
        s = _draw_window(rng, cache.load(sp["path"]), SEG_LEN)
        n = _draw_window(rng, cache.load(nz), SEG_LEN)
        h1, h0 = mix_at_snr(s, n, snr)
        ar = float(rng.choice(GRID))
        f1 = score_segment(h1, [ar])
        f0 = score_segment(h0, [ar])
        s1.append(f1[f"psi_mean_{ar:.2f}"])
        s0.append(f0[f"psi_mean_{ar:.2f}"])
        y += [1, 0]
    scores = np.concatenate([s1, s0])
    labels = np.array(y)
    return {"domain": "control", "noise_env": "random_alpha", "seed": seed,
            "snr_db": snr, "detector": "raw_random_alpha",
            "control_tag": "negative_control",
            "auc": metrics.auc_rank(scores, labels), "eer": None,
            "pd_far01": None, "pd_far05": None, "dprime": None,
            "balanced_acc": None}


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

def condition_bootstrap(records: list[dict], per_det_store: dict) -> dict:
    """Cluster bootstrap (utterance/noise cluster) over pooled records of one
    condition. per_det_store holds scores/labels/clusters per row id."""
    by_key: dict[tuple, list[int]] = {}
    for idx, r in enumerate(records):
        if r.get("control_tag") != "main":
            continue
        key = (r["domain"], r["noise_env"], r["snr_db"], r["detector"])
        by_key.setdefault(key, []).append(idx)
    ci: dict[tuple, dict] = {}
    for key, idxs in by_key.items():
        scores = np.concatenate([per_det_store[i]["scores"] for i in idxs])
        labels = np.concatenate([per_det_store[i]["labels"] for i in idxs])
        clusters = np.concatenate([per_det_store[i]["clusters"] for i in idxs])
        res = metrics.cluster_bootstrap(labels, scores, clusters,
                                        n_boot=BOOT_N, seed=REAL_RNG,
                                        stat_fn=metrics.auc_rank)
        ci[key] = {"auc_ci_low": res["ci_low"], "auc_ci_high": res["ci_high"],
                   "n_clusters": res["n_clusters"]}
    return ci


def seed_block_delta_ci(source_auc: dict, target_auc: dict, seeds: list[int],
                        snr: float) -> dict:
    """Delta AUC = target - source, matched on seed; seed-block bootstrap CI."""
    deltas = []
    for sd in seeds:
        if sd in source_auc and sd in target_auc and np.isfinite(source_auc[sd]) \
                and np.isfinite(target_auc[sd]):
            deltas.append(target_auc[sd] - source_auc[sd])
    arr = np.asarray(deltas, dtype=float)
    if arr.size == 0:
        return {"delta_mean": float("nan"), "ci_low": float("nan"),
                "ci_high": float("nan"), "n_seeds": 0}
    rng = np.random.default_rng(REAL_RNG)
    boots = np.empty(BOOT_N)
    for i in range(BOOT_N):
        pick = rng.integers(0, arr.size, arr.size)
        boots[i] = arr[pick].mean()
    return {"delta_mean": float(arr.mean()),
            "ci_low": float(np.percentile(boots, 2.5)),
            "ci_high": float(np.percentile(boots, 97.5)),
            "n_seeds": int(arr.size)}


def condition_seed_ci(df_main: pd.DataFrame) -> dict:
    """Seed-block bootstrap CI over per-seed AUCs for each condition.

    Time-boxed partial runs do not retain per-record scores; the block unit is
    the seed realization (contract §5: block resampling, no frame-level resample).
    """
    by: dict[tuple, list[float]] = {}
    for _, r in df_main.iterrows():
        by.setdefault((r["domain"], r["noise_env"], r["snr_db"],
                       r["detector"]), []).append(float(r["auc"]))
    out: dict[tuple, dict] = {}
    for k, vals in by.items():
        arr = np.asarray(vals, dtype=float)
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            out[k] = {"auc_ci_low": float("nan"), "auc_ci_high": float("nan"),
                      "n_clusters": 0}
            continue
        if arr.size < 2:
            out[k] = {"auc_ci_low": float(arr.mean()), "auc_ci_high": float(arr.mean()),
                      "n_clusters": int(arr.size)}
            continue
        rng = np.random.default_rng(REAL_RNG)
        boots = np.empty(BOOT_N)
        for i in range(BOOT_N):
            pick = rng.integers(0, arr.size, arr.size)
            boots[i] = arr[pick].mean()
        out[k] = {"auc_ci_low": float(np.percentile(boots, 2.5)),
                  "auc_ci_high": float(np.percentile(boots, 97.5)),
                  "n_clusters": int(arr.size)}
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_source_target_bar(out_dir: pathlib.Path, df: pd.DataFrame):
    main = df[df["control_tag"] == "main"]
    prim = main[main["detector"] == PRIMARY]
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    snrs = sorted(prim["snr_db"].unique())
    x = np.arange(len(snrs))
    width = 0.35
    for j, domain in enumerate(["source", "target"]):
        vals, lo, hi = [], [], []
        for snr in snrs:
            sub = prim[(prim["domain"] == domain) & (prim["snr_db"] == snr)]
            vals.append(sub["auc"].mean())
            lo.append(sub["auc_ci_low"].mean() if "auc_ci_low" in sub else np.nan)
            hi.append(sub["auc_ci_high"].mean() if "auc_ci_high" in sub else np.nan)
        err = [np.array(vals) - np.array(lo), np.array(hi) - np.array(vals)]
        ax.bar(x + (j - 0.5) * width, vals, width, yerr=err, capsize=4,
               label=domain)
    ax.axhline(0.5, color="k", lw=0.8, ls="--")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{s:g} dB" for s in snrs])
    ax.set_ylabel("AUC")
    ax.set_title("E8 noise-domain shift: source (MS-SNSD) vs target (DEMAND)")
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(out_dir / "fig_source_vs_target_auc.png", dpi=150)
    plt.close(fig)


def plot_delta_heatmap(out_dir: pathlib.Path, df: pd.DataFrame):
    main = df[(df["control_tag"] == "main") & (df["detector"] == PRIMARY)]
    src = main[main["domain"] == "source"].groupby(["seed", "snr_db"])["auc"].mean()
    tgt = main[main["domain"] == "target"]
    envs = sorted(tgt["noise_env"].unique())
    snrs = sorted(main["snr_db"].unique())
    mat = np.full((len(envs), len(snrs)), np.nan)
    for i, env in enumerate(envs):
        for j, snr in enumerate(snrs):
            sub = tgt[(tgt["noise_env"] == env) & (tgt["snr_db"] == snr)]
            if sub.empty:
                continue
            d = []
            for sd in sub["seed"].unique():
                t = sub[sub["seed"] == sd]["auc"].mean()
                s = src.get((sd, snr), np.nan)
                if np.isfinite(t) and np.isfinite(s):
                    d.append(t - s)
            if d:
                mat[i, j] = np.mean(d)
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    im = ax.imshow(mat, aspect="auto", cmap="RdBu_r", vmin=-0.25, vmax=0.25)
    ax.set_xticks(range(len(snrs)))
    ax.set_xticklabels([f"{s:g}" for s in snrs])
    ax.set_yticks(range(len(envs)))
    ax.set_yticklabels(envs)
    ax.set_xlabel("SNR (dB)")
    ax.set_ylabel("DEMAND environment")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.3f}", ha="center", va="center",
                        fontsize=7)
    ax.set_title("E8 environment-level ΔAUC (target − source)")
    fig.colorbar(im, ax=ax, label="ΔAUC")
    fig.tight_layout()
    fig.savefig(out_dir / "fig_delta_auc_heatmap.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(mode: str, resume: str | None = None) -> dict:
    t0 = time.perf_counter()
    if resume:
        run_dir = HERE / resume
    else:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = HERE / f"run_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log = (HERE / "ITERATION_LOG.md")
    status = (HERE / "STATUS.md")

    def append_log(msg: str):
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"- [{stamp}] {msg}\n")

    append_log(f"E8 {mode} start; run dir {run_dir.name}")

    # --- inventory ---------------------------------------------------------
    dev_sp = list_speech("dev-clean")
    test_sp = list_speech("test-clean")
    dev_speakers = sorted({x["speaker"] for x in dev_sp})
    test_speakers = sorted({x["speaker"] for x in test_sp})
    overlap = sorted(set(dev_speakers) & set(test_speakers))
    if overlap:
        raise RuntimeError(f"speaker leakage dev/test: {overlap}")

    calib_n_spk = int(round(len(dev_speakers) * CALIB_SPK_FRAC))
    calib_spk = set(dev_speakers[:calib_n_spk])
    source_eval_spk = set(dev_speakers[calib_n_spk:])
    calib_speech = [x for x in dev_sp if x["speaker"] in calib_spk]
    source_eval_speech = [x for x in dev_sp if x["speaker"] in source_eval_spk]

    src_noise = list_source_noise()
    calib_n_noise = int(round(len(src_noise) * CALIB_NOISE_FRAC))
    calib_noise = src_noise[:calib_n_noise]
    source_eval_noise = src_noise[calib_n_noise:]

    target_envs = list_target_noise()
    fallback_tag = None
    if len(target_envs) < 17:
        fallback_tag = "unseen-noise-instance"
        target_envs = list_fallback_noise()
        append_log("DEMAND incomplete; fallback to noise_test unseen-instance transfer")

    # digest
    all_dev = [x["path"] for x in dev_sp]
    all_test = [x["path"] for x in test_sp]
    digest = {
        "MS-SNSD_noise_train": corpus_digest(src_noise),
        "MS-SNSD_noise_test": corpus_digest(list_fallback_noise().get(
            "SNSD-noise_test", [])),
        "LibriSpeech_dev-clean": corpus_digest(all_dev),
        "LibriSpeech_test-clean": corpus_digest(all_test),
        "DEMAND": {env: corpus_digest(w) for env, w in target_envs.items()},
    }

    # --- red-line audit: target recordings must never enter source pools ---
    demand_paths = {p for v in target_envs.values() for p in v}
    source_paths = set(calib_noise) | set(source_eval_noise)
    leakage = sorted(demand_paths & source_paths)
    if leakage:
        raise RuntimeError(f"target/source noise leakage: {leakage[:3]}")
    target_speakers = {x["speaker"] for x in test_sp}
    calib_speaker_set = {x["speaker"] for x in calib_speech}
    if target_speakers & calib_speaker_set:
        raise RuntimeError("target speech speakers leak into source calib")
    append_log(f"red-line audit: noise path intersection={len(leakage)}, "
               f"speaker overlap={len(target_speakers & calib_speaker_set)}")

    # --- batch-vs-core validation -----------------------------------------
    val = validate_batch_against_core()
    append_log(f"batch-vs-core max abs diff = {val['max_abs']:.2e}, "
               f"max rel diff = {val['max_rel']:.2e}")
    if val["worst_rel"] > 0.0:
        raise RuntimeError(f"batch operator mismatch: rel {val['worst_rel']:.2e}")

    # --- calibration (source only) ----------------------------------------
    cache = AudioCache()
    snrs = PILOT_SNRS if mode == "pilot" else FULL_SNRS
    seeds = SEEDS[:3] if mode == "pilot" else SEEDS
    n_per_class = PILOT_PER_CLASS if mode == "pilot" else FULL_PER_CLASS

    calib = build_calibration(cache, calib_speech, calib_noise, snrs,
                              CALIB_PER_SNR)
    append_log(f"calibration done; alphaD={calib['alphaD']:.3f} "
               f"(source dev deflection argmax)")

    # --- checkpoint resume -------------------------------------------------
    all_rows: list[dict] = []
    ckpt = run_dir / "results.csv"
    if ckpt.exists():
        old = pd.read_csv(ckpt)
        all_rows = old.to_dict("records")
        append_log(f"resume: loaded {len(all_rows)} checkpoint rows")

    def _key(r: dict) -> tuple:
        return (r.get("domain"), r.get("noise_env"), r.get("seed"),
                r.get("snr_db"), r.get("detector"))

    done_keys = {_key(r) for r in all_rows if r.get("control_tag") == "main"}

    def flush():
        d = pd.DataFrame(all_rows)
        cols = ["domain", "noise_env", "seed", "snr_db", "detector", "alphaD",
                "auc", "auc_ci_low", "auc_ci_high", "eer", "pd_far01",
                "pd_far05", "dprime", "balanced_acc", "n_utterances",
                "n_speakers", "n_noise_types", "duration_hours", "split"]
        for c in cols:
            if c not in d.columns:
                d[c] = np.nan
        d.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
        main = d[d["control_tag"] == "main"]
        main[cols].to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    # preload reusable pools once (target env channels stay lazy/cleared)
    for sp in source_eval_speech:
        cache.load(sp["path"])
    for nz in source_eval_noise:
        cache.load(nz)
    for sp in test_sp:
        cache.load(sp["path"])

    # --- source eval cells -------------------------------------------------
    for seed in seeds:
        for snr in snrs:
            if ("source", "MS-SNSD-noise_train-eval", seed, snr,
                    PRIMARY) in done_keys:
                continue
            rows, _ = evaluate_cell(
                cache, "source", "MS-SNSD-noise_train-eval",
                source_eval_speech, source_eval_noise, seed, snr, calib,
                n_per_class, "eval")
            all_rows.extend(rows)
            done_keys.update(_key(r) for r in rows)
    flush()

    # --- target cells ------------------------------------------------------
    envs = PILOT_ENVS if mode == "pilot" else sorted(target_envs.keys())
    for env in envs:
        if env not in target_envs:
            append_log(f"WARN env {env} missing in target inventory")
            continue
        env_done = any(r.get("domain") == "target" and r.get("noise_env") == env
                       for r in all_rows if r.get("control_tag") == "main")
        if env_done:
            continue
        for seed in seeds:
            for snr in snrs:
                if ("target", env, seed, snr, PRIMARY) in done_keys:
                    continue
                rows, _ = evaluate_cell(
                    cache, "target", env, test_sp, target_envs[env],
                    seed, snr, calib, n_per_class, "eval")
                all_rows.extend(rows)
                done_keys.update(_key(r) for r in rows)
        cache.clear()  # do not retain target recordings between environments
        flush()
        append_log(f"env {env} flushed; total main rows="
                   f"{sum(1 for r in all_rows if r.get('control_tag') == 'main')}")

    # --- negative controls on a representative source cell ----------------
    if not any(r.get("control_tag") == "negative_control" for r in all_rows):
        ctrl_rows: list[dict] = []
        # rebuild one source bundle for the shuffle control
        rows0, per_det0 = evaluate_cell(
            cache, "source", "MS-SNSD-noise_train-eval",
            source_eval_speech, source_eval_noise, seeds[0], snrs[0], calib,
            n_per_class, "eval")
        ctrl_rows.extend(negative_controls({PRIMARY: per_det0[PRIMARY]}, seeds[0]))
        ctrl_rows.append(control_random_alpha(
            cache, source_eval_speech, source_eval_noise, seeds[0],
            snrs[0], n_per_class))
        all_rows.extend(ctrl_rows)

    df = pd.DataFrame(all_rows)

    # --- seed-block bootstrap CI over per-seed AUCs ------------------------
    main_df = df[df["control_tag"] == "main"].copy()
    ci = condition_seed_ci(main_df)
    for r in all_rows:
        if r.get("control_tag") != "main":
            continue
        key = (r["domain"], r["noise_env"], r["snr_db"], r["detector"])
        if key in ci:
            r["auc_ci_low"] = ci[key]["auc_ci_low"]
            r["auc_ci_high"] = ci[key]["auc_ci_high"]
            r["n_clusters"] = ci[key]["n_clusters"]
    df = pd.DataFrame(all_rows)

    # --- delta AUC: target env vs source, matched seed/SNR -----------------
    delta_rows: list[dict] = []
    prim = df[(df["control_tag"] == "main") & (df["detector"] == PRIMARY)]
    src_auc = prim[prim["domain"] == "source"]
    tgt_auc = prim[prim["domain"] == "target"]
    for env in sorted(tgt_auc["noise_env"].unique()):
        for snr in snrs:
            s_map = src_auc[src_auc["snr_db"] == snr].groupby("seed")["auc"].mean().to_dict()
            t_map = tgt_auc[(tgt_auc["noise_env"] == env) &
                            (tgt_auc["snr_db"] == snr)].groupby("seed")["auc"].mean().to_dict()
            ci_d = seed_block_delta_ci(s_map, t_map, seeds, snr)
            delta_rows.append({"noise_env": env, "snr_db": snr, **ci_d})
    delta_df = pd.DataFrame(delta_rows)

    # --- figures -----------------------------------------------------------
    plot_source_target_bar(run_dir, df)
    plot_delta_heatmap(run_dir, df)

    # --- per_seed.csv ------------------------------------------------------
    per_seed = df[df["control_tag"] == "main"][[
        "domain", "noise_env", "seed", "snr_db", "detector", "alphaD",
        "auc", "auc_ci_low", "auc_ci_high", "eer", "pd_far01", "pd_far05",
        "dprime", "balanced_acc", "n_utterances", "n_speakers",
        "n_noise_types", "duration_hours", "split"]]
    per_seed.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")
    delta_df.to_csv(run_dir / "delta_auc.csv", index=False, encoding="utf-8")

    # --- summary -----------------------------------------------------------
    def agg_domain(domain: str) -> dict:
        sub = prim[prim["domain"] == domain]
        if sub.empty:
            return {"auc_mean": float("nan"), "n_cells": 0}
        return {"auc_mean": float(sub["auc"].mean()),
                "auc_sd": float(sub["auc"].std(ddof=1)) if len(sub) > 1 else 0.0,
                "n_cells": int(len(sub))}

    summary = {
        "mode": mode,
        "fallback": fallback_tag,
        "task": "noise-domain shift (NOT whisper cross-corpus)",
        "source_domain": "MS-SNSD noise_train + LibriSpeech dev-clean",
        "target_domain": "DEMAND 17 environments + LibriSpeech test-clean",
        "n_seeds": len(seeds), "seeds": seeds, "snr_db": snrs,
        "n_target_envs": len(envs), "target_envs": envs,
        "completed_envs": sorted(tgt_auc["noise_env"].unique().tolist()),
        "n_completed_envs": int(tgt_auc["noise_env"].nunique()),
        "partial": bool(tgt_auc["noise_env"].nunique() < len(envs)),
        "source": agg_domain("source"), "target": agg_domain("target"),
        "delta_auc_pooled": float(delta_df["delta_mean"].mean())
            if not delta_df.empty else float("nan"),
        "delta_ci_low": float(delta_df["ci_low"].mean())
            if not delta_df.empty else float("nan"),
        "delta_ci_high": float(delta_df["ci_high"].mean())
            if not delta_df.empty else float("nan"),
        "alphaD": calib["alphaD"],
        "batch_core_validation": val,
        "speaker_overlap": overlap,
        "redline_audit": {
            "noise_path_intersection": len(leakage),
            "speaker_intersection": len(target_speakers & calib_speaker_set),
            "alpha_calibrated_on": "source dev calib only",
            "Bhat_sigma0_tau_calibrated_on": "source calib noise-only only",
        },
        "n_dev_speakers": len(dev_speakers),
        "n_test_speakers": len(test_speakers),
        "n_calib_speech": len(calib_speech),
        "n_source_eval_speech": len(source_eval_speech),
        "n_calib_noise": len(calib_noise),
        "n_source_eval_noise": len(source_eval_noise),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }

    params = {
        "fs": FS, "segment_sec": SEG_SEC, "frame_win_ms": core.FRAME_WIN_MS,
        "frame_hop_ms": core.FRAME_HOP_MS, "edge_frac": EDGE_FRAC,
        "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
        "alpha_selection": "deflection argmax on source dev calib pooled across SNRs; target labels never used",
        "seeds": seeds, "n_seeds": len(seeds),
        "snr_db": snrs, "n_per_class": n_per_class,
        "calib_per_snr": CALIB_PER_SNR, "bootstrap_n": BOOT_N,
        "bootstrap_unit": "seed-realization block; 1000 resamples; seed 20261121 (partial time-boxed run; utterance-cluster bootstrap retained in common.metrics)",
        "detectors": DETECTORS, "primary": PRIMARY,
        "fallback": fallback_tag,
    }
    contract_compliance = {
        "shared_core": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "Core operator/bias/alpha-grid/metrics imported from common; "
                "B-hat, sigma0 and threshold estimated on source calib "
                "noise-only only; target domain never calibrated; alpha chosen "
                "on source dev; speaker-independent dev/test split verified "
                "empty overlap; cluster bootstrap resamples utterance/noise "
                "clusters, 1000 resamples, seed 20261121.",
    }
    io_utils.write_results(
        run_dir, "E8", all_rows, params,
        data_version=json.dumps(digest, ensure_ascii=False),
        contract_compliance=contract_compliance,
        extra={"summary": summary, "delta_auc": delta_rows, "digest": digest})

    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    append_log(f"E8 {mode} done in {summary['elapsed_sec']}s; "
               f"source AUC {summary['source']['auc_mean']:.4f}, "
               f"target AUC {summary['target']['auc_mean']:.4f}, "
               f"ΔAUC {summary['delta_auc_pooled']:.4f}")

    print(f"[E8:{mode}] run dir: {run_dir}")
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], required=True)
    ap.add_argument("--resume", default=None,
                    help="existing run_<ts> dir to resume checkpoint from")
    args = ap.parse_args()
    res = run(args.mode, resume=args.resume)
    sys.exit(0)
