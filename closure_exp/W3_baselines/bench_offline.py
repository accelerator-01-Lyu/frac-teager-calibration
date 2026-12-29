# -*- coding: utf-8 -*-
"""W3 offline / staged deployment cost (one-time, not amortized per frame).

Two offline stages, measured once on the dev-only pool:
  O1. Noise PSD / moment estimate (Welch PSD, moments M(q) on the dev null).
  O2. 151-point alpha grid sweep (psi_batch per grid point on the dev frames).

These are deployment-time costs; the online per-frame cost lives in cost.json.
"""
from __future__ import annotations

import json
import os
import pathlib
import statistics
import sys
import time

import numpy as np
from scipy import signal as scipy_signal

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w3_core as W  # noqa: E402
import smfteo_shared as S  # noqa: E402
from common import smfteo_core as core  # noqa: E402

FS = W.FS
WIN = W.WIN


def welch_moments(dev_null: np.ndarray) -> dict:
    """Reproduce E4 calibrate Welch PSD + moment grid (offline PSD estimate)."""
    rng = np.random.default_rng(S.REAL_RNG_SEED)
    f, Pxx = scipy_signal.welch(dev_null, fs=FS, window="hann", nperseg=256,
                                noverlap=128, scaling="density", axis=1)
    P = Pxx.mean(axis=0)
    df = float(f[1] - f[0])
    e_n2 = float(np.mean(np.var(dev_null, axis=1, ddof=1)))
    integ = float(np.sum(P) * df)
    if integ > 0:
        P = P * e_n2 / integ
    moments = {}
    for q in core.alpha_grid():
        moments[f"{q:.2f}"] = core.moment_one_sided_cyclic(P, f, float(q))
    return {"psd_bins": int(f.size), "moments": moments}


def main():
    npz = np.load(S.DEVPOOL_NPZ, allow_pickle=True)
    null = np.asarray(npz["null"], float)
    h1 = np.asarray(npz["h1"], float)
    grid = core.alpha_grid()

    # O1: PSD / moment estimate
    t0 = time.perf_counter()
    psd = welch_moments(null)
    t_psd = time.perf_counter() - t0

    # O2: 151-point alpha sweep (psi_batch per point, both pools)
    per_point = []
    t0 = time.perf_counter()
    for a in grid:
        tb = time.perf_counter()
        _ = S.psi_batch(null, float(a))
        _ = S.psi_batch(h1, float(a))
        per_point.append((time.perf_counter() - tb) * 1e6)
    t_sweep = time.perf_counter() - t0

    online_budget = W.arithmetic_budget("dstar")
    offline = {
        "psd_estimate": {
            "stage": "O1 Welch PSD + moments M(q) on dev null",
            "wall_sec": round(t_psd, 6),
            "n_null_frames": int(null.shape[0]),
            "psd_bins": int(psd["psd_bins"]),
            "note": "one-time deployment; dev-only, not repeated per frame",
        },
        "alpha_sweep": {
            "stage": "O2 151-point alpha grid sweep",
            "grid_points": int(grid.size),
            "wall_sec": round(t_sweep, 6),
            "per_point_us_median": statistics.median(per_point),
            "per_point_us_p95": float(np.percentile(per_point, 95)),
            "per_point_us_mean": statistics.mean(per_point),
            "mults_per_point": online_budget["mults"],
            "mults_sweep_total": int(online_budget["mults"] * grid.size),
            "note": "one-time deployment; online path runs one fixed alpha",
        },
        "online": {"per_frame_mults": online_budget["mults"],
                   "note": "see cost.json for host µs/frame and peak memory"},
    }
    (HERE / "offline.json").write_text(
        json.dumps(offline, indent=1, default=float), encoding="utf-8")
    print(f"[OFFLINE] PSD={t_psd*1e3:.2f} ms  sweep={t_sweep:.3f} s "
          f"({statistics.median(per_point):.1f} µs/pt)")
    print("[OFFLINE] -> offline.json")


if __name__ == "__main__":
    main()
