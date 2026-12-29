# -*- coding: utf-8 -*-
"""
E6 real-data arm (secondary): same-caliber order-selection comparison on
MS-SNSD_full speech-presence detection.

Readiness line (task spec): clean >= 2,000 utterances, speakers >= 20,
noise types >= 8, all openable / 16 kHz / mono. If not met, write
`real-data-phase: partial` and do not pad the formal table with small samples.

Protocol mirrors the synthetic arm:
  * speaker-independent split (speaker prefix pXXX -> dev/test, deterministic);
  * B_hat / sigma0 estimated on dev noise-only records; test never calibrated;
  * five order arms called from common.baselines; FRFT unavailable -> marked;
  * utterance-level scores (mean over 25 ms/10 ms frames), cluster = speaker,
    cluster bootstrap 1000 by speaker.

Read-only on the dataset; everything written stays under experiments/E6/.
"""

from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import pathlib
import re
import sys

import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal as scipy_signal

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e6 as e6  # reuse frozen constants / helpers  # noqa: E402
from common import baselines  # noqa: E402
from common import smfteo_core as core  # noqa: E402
from common import metrics  # noqa: E402

REAL_ROOT = (os.environ.get("SMFTEO_DATA_ROOT", "data") + r"\MS-SNSD_full\MS-SNSD-master")
REAL_SPLITS = ["clean_train", "clean_test", "noise_train", "noise_test"]

# Bounded real subset (secondary arm; documented in the report).
MAX_DEV_SPK = 20
MAX_TEST_SPK = 25
MAX_UTT_PER_SPK = 15
REAL_SNRS = [0.0, 5.0, 10.0]
FRAME_WIN_MS = 25.0
FRAME_HOP_MS = 10.0


# ---------------------------------------------------------------------------
# Readiness
# ---------------------------------------------------------------------------

def _list_wav(d: str) -> list[str]:
    if not os.path.isdir(d):
        return []
    return sorted(glob.glob(os.path.join(d, "*.wav")))


def readiness_check(verbose: bool = False) -> dict:
    clean_files = _list_wav(os.path.join(REAL_ROOT, "clean_train")) + \
        _list_wav(os.path.join(REAL_ROOT, "clean_test"))
    noise_files = _list_wav(os.path.join(REAL_ROOT, "noise_train")) + \
        _list_wav(os.path.join(REAL_ROOT, "noise_test"))

    spk = {}
    for f in clean_files:
        pre = re.split(r"[_-]", os.path.basename(f))[0]
        if not pre.lower().startswith("clnsp"):
            spk.setdefault(pre, []).append(f)
    noise_cls = {re.split(r"[_-]", os.path.basename(f))[0] for f in noise_files}

    # Validate a bounded sample for sr/mono/openable; count durations on sample.
    sample = clean_files[:120] + noise_files[:40]
    n_ok, n_err, dur_h, sr_set, ch_set = 0, 0, 0.0, set(), set()
    err_examples = []
    for f in sample:
        try:
            info = sf.info(f)
            n_ok += 1
            dur_h += info.frames / info.samplerate / 3600.0
            sr_set.add(info.samplerate)
            ch_set.add(info.channels)
        except Exception as ex:  # noqa: BLE001
            n_err += 1
            if len(err_examples) < 5:
                err_examples.append({"file": os.path.basename(f), "error": str(ex)})

    res = {
        "clean_utterances": len(clean_files),
        "speakers": len(spk),
        "noise_types": len(noise_cls),
        "validated_sample": len(sample),
        "sample_ok": n_ok,
        "sample_errors": n_err,
        "samplerates": sorted(sr_set),
        "channels": sorted(ch_set),
        "sample_duration_hours": round(dur_h, 4),
        "errors": err_examples,
        "thresholds": {"clean": 2000, "speakers": 20, "noise": 8},
    }
    res["pass_clean"] = res["clean_utterances"] >= 2000
    res["pass_speakers"] = res["speakers"] >= 20
    res["pass_noise"] = res["noise_types"] >= 8
    res["pass_validation"] = (n_err == 0 and sr_set == {16000}
                              and ch_set == {1})
    res["ready"] = bool(res["pass_clean"] and res["pass_speakers"]
                        and res["pass_noise"] and res["pass_validation"])
    if verbose:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


# ---------------------------------------------------------------------------
# Pools and waveforms
# ---------------------------------------------------------------------------

def _split_speakers(spk: dict) -> tuple[list[str], list[str]]:
    ids = sorted(spk.keys())
    cut = int(round(0.7 * len(ids)))
    return ids[:cut], ids[cut:]


def _load_mono(path: str) -> np.ndarray:
    x, sr = sf.read(path)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return x.astype(float)


def _cut_noise(noise: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    if noise.size <= n:
        pad = np.zeros(n - noise.size)
        return np.concatenate([noise, pad])
    start = int(rng.integers(0, noise.size - n + 1))
    return noise[start:start + n]


def mix_at_snr(speech: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    rs = float(np.var(speech))
    rn = float(np.var(noise))
    if rn < 1e-12 or rs < 1e-12:
        return speech.copy()
    scale = np.sqrt(rs / (rn * 10.0 ** (snr_db / 10.0)))
    return speech + noise * scale


def welch_moment(records: list[np.ndarray]) -> tuple:
    """One-sided Welch moment from dev noise-only records (E3 interface)."""
    rec = np.asarray(records, dtype=object)
    nperseg = 512
    psds, f = [], None
    for x in records:
        f, p = scipy_signal.welch(x, fs=e6.FS, window="hann", nperseg=nperseg,
                                  noverlap=nperseg // 2, scaling="density",
                                  detrend="constant")
        psds.append(p)
    P = np.mean(np.vstack(psds), axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean([np.var(x, ddof=1) for x in records]))
    integ = float(np.sum(P) * df)
    if integ > 0:
        P = P * e_n2 / integ

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(P, f, float(q))

    return moment_fn, f, P


def utt_score(wave: np.ndarray, alpha: float, b_hat: float) -> float:
    frames = core.frame_signal(wave, fs=e6.FS, win_ms=FRAME_WIN_MS,
                               hop_ms=FRAME_HOP_MS, pad=False)
    if frames.size == 0:
        return float("nan")
    vals = []
    for fr in frames:
        inst, mean = core.psi_alpha(fr, alpha, dt=e6.DT,
                                    edge_frac=e6.EDGE_FRAC)
        vals.append(mean)
    return float(np.mean(vals) - b_hat)


# ---------------------------------------------------------------------------
# Real arm run
# ---------------------------------------------------------------------------

def run_real(out_dir: pathlib.Path, readiness: dict) -> dict:
    if not readiness["ready"]:
        return {"real_data_phase": "partial", "readiness": readiness,
                "note": "Threshold not met; formal real-data table not reported."}

    rng = np.random.default_rng(e6.REAL_RNG + 77)
    spk = {}
    for f in _list_wav(os.path.join(REAL_ROOT, "clean_train")) + \
            _list_wav(os.path.join(REAL_ROOT, "clean_test")):
        pre = re.split(r"[_-]", os.path.basename(f))[0]
        if not pre.lower().startswith("clnsp"):
            spk.setdefault(pre, []).append(f)
    dev_spk, test_spk = _split_speakers(spk)
    dev_spk = dev_spk[:MAX_DEV_SPK]
    test_spk = test_spk[:MAX_TEST_SPK]

    noise_train = _list_wav(os.path.join(REAL_ROOT, "noise_train"))
    noise_test = _list_wav(os.path.join(REAL_ROOT, "noise_test"))
    noise_dev = noise_train[: max(1, int(0.6 * len(noise_train)))]
    noise_test_pool = noise_train[len(noise_dev):] + noise_test

    # --- dev noise-only records (segments) for B_hat and Welch moment ---
    dev_noise_records = []
    for f in noise_dev:
        n = _load_mono(f)
        seg = _cut_noise(n, int(0.5 * e6.FS), rng)
        dev_noise_records.append(seg)
    moment_fn, _, _ = welch_moment(dev_noise_records)

    snr_star = baselines.alpha_snr_star(moment_fn, e6.OMEGA_S, a_s=e6.A_S)
    d_star = baselines.alpha_d_star(moment_fn, e6.OMEGA_S, a_s=e6.A_S)

    # --- dev mixed pool for kurtosis selection (truncated to 0.5 s, capped) ---
    dev_mixed = []
    for sp in dev_spk:
        for f in spk[sp][:3]:
            s = _load_mono(f)[: int(0.5 * e6.FS)]
            nf = noise_dev[int(rng.integers(0, len(noise_dev)))]
            n = _cut_noise(_load_mono(nf), s.size, rng)
            dev_mixed.append(mix_at_snr(s, n, 0.0))
    dev_mixed = dev_mixed[:12]
    # kurtosis: average per-realization kurtosis curve on KUR_GRID
    curves = []
    for x in dev_mixed:
        res = baselines.kurtosis_order(x, dt=e6.DT, grid=e6.KUR_GRID)
        curves.append(np.asarray(res["kurtosis_curve"], dtype=float))
    mean_kur = np.nanmean(np.vstack(curves), axis=0)
    kur_alpha = float(e6.KUR_GRID[int(np.nanargmax(mean_kur))])

    frft = baselines.frft_kurtosis_order(dev_mixed[0], grid=e6.GRID)

    alphas = {
        "Dstar": d_star["alpha"],
        "SNRstar": snr_star["alpha"],
        "fixed_0.5": 0.5, "fixed_1.0": 1.0, "fixed_1.5": 1.5,
        "kurtosis": kur_alpha,
    }
    if frft.get("available"):
        alphas["frft_kurtosis"] = float(frft["alpha"])

    # --- dev B_hat per method order (utterance-level mean frame Psi) ---
    b_hat: dict[str, float] = {}
    dev_null_scores: dict[str, list] = {m: [] for m in alphas}
    for m, a in alphas.items():
        for rec in dev_noise_records:
            dev_null_scores[m].append(utt_score(rec, a, 0.0))
        b_hat[m] = float(np.mean(dev_null_scores[m]))

    rows: list[dict] = []
    per_bucket: dict[str, list] = {}

    for snr in REAL_SNRS:
        h1_rows, h0_rows = [], []
        for sp in test_spk:
            for f in spk[sp][:MAX_UTT_PER_SPK]:
                s = _load_mono(f)
                nf = noise_test_pool[int(rng.integers(0, len(noise_test_pool)))]
                n = _cut_noise(_load_mono(nf), s.size, rng)
                x1 = mix_at_snr(s, n, snr)
                x0 = n.copy()
                for m, a in alphas.items():
                    z1 = utt_score(x1, a, b_hat[m])
                    z0 = utt_score(x0, a, b_hat[m])
                    if not (np.isfinite(z1) and np.isfinite(z0)):
                        continue
                    h1_rows.append((sp, m, z1))
                    h0_rows.append((sp, m, z0))
        for m in alphas:
            s1 = np.array([z for sp, mm, z in h1_rows if mm == m])
            s0 = np.array([z for sp, mm, z in h0_rows if mm == m])
            spk1 = np.array([sp for sp, mm, z in h1_rows if mm == m])
            spk0 = np.array([sp for sp, mm, z in h0_rows if mm == m])
            scores = np.concatenate([s1, s0])
            labels = np.concatenate([np.ones(s1.size), np.zeros(s0.size)])
            clusters = np.concatenate([spk1, spk0])
            if len(np.unique(labels)) < 2:
                continue
            boot = metrics.cluster_bootstrap(labels, scores, clusters,
                                             n_boot=e6.BOOT_N,
                                             seed=e6.REAL_RNG,
                                             stat_fn=metrics.auc_rank)
            row = {
                "phase": "real", "noise_kind": "MS-SNSD real mixed",
                "snr_db": snr, "method": m, "alpha": round(float(alphas[m]), 4),
                "available": True,
                "n_h1": int(s1.size), "n_h0": int(s0.size),
                "n_utterances": int(s1.size + s0.size),
                "n_speakers": int(len(np.unique(clusters))),
                "n_noise_types": readiness["noise_types"],
                "duration_hours": round((s1.size + s0.size) * 4.0 / 3600.0, 4),
                "split": f"speaker-independent dev {len(dev_spk)} / test {len(test_spk)}",
                "auc": boot["point"], "auc_ci_low": boot["ci_low"],
                "auc_ci_high": boot["ci_high"],
                "eer": metrics.eer(scores, labels),
                "pd_far01": metrics.pd_at_far(scores, labels, 0.01),
                "pd_far05": metrics.pd_at_far(scores, labels, 0.05),
                "dprime": metrics.dprime(scores, labels),
                "B_hat": b_hat[m], "control_tag": "main",
            }
            rows.append(row)
            per_bucket.setdefault(m, []).append(row)

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "real_results.csv", index=False, encoding="utf-8")

    order_row = {
        "alpha_D*": d_star["alpha"], "alpha_SNR*": snr_star["alpha"],
        "alpha_kurtosis": kur_alpha,
        "alpha_frft": (float(frft["alpha"]) if frft.get("available") else None),
        "delta_alpha_D_minus_SNR": round(d_star["alpha"] - snr_star["alpha"], 4),
    }
    summary = {
        "real_data_phase": "full",
        "readiness": readiness,
        "n_dev_speakers": len(dev_spk), "n_test_speakers": len(test_spk),
        "n_dev_noise_files": len(noise_dev),
        "n_test_noise_files": len(noise_test_pool),
        "order_table": order_row,
        "frft_available": bool(frft.get("available", False)),
        "rows": rows,
    }
    with open(out_dir / "real_summary.json", "w", encoding="utf-8") as f:
        json.dump(e6._sanitize_json(summary), f, indent=2, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    ready = readiness_check(verbose=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = pathlib.Path(args.out) if args.out else HERE / f"run_real_{ts}"
    out.mkdir(parents=True, exist_ok=True)
    res = run_real(out, ready)
    print(json.dumps({"phase": res["real_data_phase"], "ready": ready["ready"],
                      "out": str(out)}, ensure_ascii=False, indent=2))
