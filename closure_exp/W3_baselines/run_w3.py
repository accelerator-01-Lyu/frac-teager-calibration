# -*- coding: utf-8 -*-
"""W3 scoring runner: same E4 frame pool, all detectors, dev-only calibration.

Outputs scores.npz (per-detector per-SNR h1/h0 scores + cluster ids) and
calibration.json (thresholds). Run on the test-clean split; dev-clean / dev
noise pool is used only for threshold calibration.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w3_core as W  # noqa: E402

import smfteo_shared as S  # noqa: E402
from common import metrics  # noqa: E402

DETECTORS = W.DETECTORS
CFAR = {"ca_cfar", "os_cfar"}
GLRT_FS = W.GLRT_FS


def dev_null_frames():
    import numpy as np
    npz = np.load(S.DEVPOOL_NPZ)
    return npz["null"], npz["h1"]


def score_batch(frames: np.ndarray, det: str) -> np.ndarray:
    if frames.shape[0] == 0:
        return np.zeros(0)
    if det == "energy":
        return W.batch_energy(frames)
    if det == "teo_a1":
        return W.batch_teo_a1(frames)
    if det == "dstar":
        return W.batch_dstar(frames, S.op_point()["B_hat"])
    if det in GLRT_FS:
        return W.batch_glrt(frames, GLRT_FS[det])
    if det == "hf":
        return W.batch_hf(frames)
    raise ValueError(det)


def calibrate_thresholds(inv: dict) -> dict:
    """Dev-only threshold per detector (99% null quantile); dstar locked op tau."""
    null, _ = dev_null_frames()
    calib = {}
    for det in DETECTORS:
        if det == "dstar":
            op = S.op_point()
            calib[det] = {"tau": op["tau"], "rule": "locked gaussian op tau",
                          "null_mean": None, "null_std": None}
            continue
        if det in CFAR:
            continue  # CFAR thresholds calibrated on ordered dev streams below
        raw = score_batch(null, det)
        mu, sd = float(np.mean(raw)), float(np.std(raw, ddof=1))
        tau = float(np.quantile(raw, 0.99))
        calib[det] = {"tau": tau, "rule": "dev-null 99% empirical quantile",
                      "null_mean": mu, "null_std": sd}
    # CFAR dev ordered streams
    rows = [r for rows in inv["noise_pool"].values() for r in rows]
    rng = np.random.default_rng(S.REAL_RNG_SEED)
    cfar_raw = {k: [] for k in ("ca_cfar", "os_cfar")}
    for seg in range(12):
        n, _, _ = W.H.draw_noise(rows, int(round(W.FS * 4.0)), rng)
        frames = W.core.frame_signal(np.asarray(n, float), W.FS)
        for kind in ("ca", "os"):
            e = W.batch_energy(frames)
            cfar_raw[f"{kind}_cfar"].append(W._cfar_scores(e, kind))
    for kind in ("ca", "os"):
        k = f"{kind}_cfar"
        raw = np.concatenate(cfar_raw[k])
        calib[k] = {"tau": float(np.quantile(raw, 0.99)),
                    "rule": "dev-null ordered-stream 99% quantile",
                    "null_mean": float(np.mean(raw)),
                    "null_std": float(np.std(raw, ddof=1))}
    return calib


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="cap utterances")
    ap.add_argument("--out", type=str, default=str(HERE / "scores.npz"))
    ap.add_argument("--seed-offset", type=int, default=0)
    args = ap.parse_args()

    t0 = time.perf_counter()
    inv = S.load_inventory()
    op = S.op_point()
    calib = calibrate_thresholds(inv)

    test_utt = inv["test_utterances"]
    if args.limit:
        test_utt = test_utt[:args.limit]
    class_names = list(inv["noise_pool"].keys())

    # accumulate scores per detector per SNR
    store = {det: {snr: {"h1": [], "h0": [], "cluster": []} for snr in W.SNR_GRID}
             for det in DETECTORS}

    n_utt = 0
    n_frames = 0
    for k, utt in enumerate(test_utt):
        cat = class_names[int(utt["orig_idx"]) % len(class_names)]
        rows = inv["noise_pool"][cat]
        if not rows:
            continue
        noise_row = rows[int((utt["orig_idx"]) % len(rows))]
        seed = S.REAL_RNG_SEED + int(utt["orig_idx"])
        for snr in W.SNR_GRID:
            cell = W.build_cell(utt, noise_row, snr, seed=seed)
            if cell["h1_idx"].size == 0:
                continue
            h1, h0 = cell["h1_frames"], cell["h0_frames"]
            cluster = cell["utt_id"]
            for det in DETECTORS:
                if det in CFAR:
                    kind = "ca" if det == "ca_cfar" else "os"
                    sc_mix, sc_null = W.cfar_stream_scores(
                        cell["mixed_frames"], cell["null_frames"], kind)
                    s1 = sc_mix[cell["h1_idx"]]
                    s0 = sc_null[cell["h0_idx"]]
                else:
                    s1 = score_batch(h1, det)
                    s0 = score_batch(h0, det)
                store[det][snr]["h1"].append(s1)
                store[det][snr]["h0"].append(s0)
                store[det][snr]["cluster"].append(np.full(s1.size, cluster))
            n_frames += h1.shape[0] + h0.shape[0]
        n_utt += 1
        if n_utt % 100 == 0:
            print(f"[W3] utt={n_utt}/{len(test_utt)} frames={n_frames} "
                  f"elapsed={time.perf_counter()-t0:.1f}s", flush=True)

    # serialize
    out = {"calib": json.dumps(calib), "meta": {
        "n_utt": n_utt, "n_frames": int(n_frames),
        "snr_grid": W.SNR_GRID, "detectors": DETECTORS,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "op_point": op}}
    for det in DETECTORS:
        for snr in W.SNR_GRID:
            g = store[det][snr]
            out[f"{det}|{snr}|h1"] = (
                np.concatenate(g["h1"]) if g["h1"] else np.zeros(0))
            out[f"{det}|{snr}|h0"] = (
                np.concatenate(g["h0"]) if g["h0"] else np.zeros(0))
            out[f"{det}|{snr}|cluster"] = (
                np.concatenate(g["cluster"]) if g["cluster"] else np.zeros(0))
    np.savez_compressed(args.out, **out)
    print(f"[W3] done utt={n_utt} frames={n_frames} -> {args.out}")


if __name__ == "__main__":
    main()
