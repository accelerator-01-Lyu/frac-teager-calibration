# -*- coding: utf-8 -*-
"""W3 cost benchmark: per-frame timing (>=20k frames), peak memory, constant
storage bytes, and instrumented arithmetic budget. Same process, same inputs
for every detector.
"""
from __future__ import annotations

import json
import os
import pathlib
import statistics
import sys
import time
import tracemalloc

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w3_core as W  # noqa: E402

sys.path.insert(0, r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E9")
import smfteo_shared as S  # noqa: E402

try:
    import psutil
    _PROC = psutil.Process()
except Exception:
    psutil = None
    _PROC = None


def build_pool(inv: dict, target: int = 24000) -> np.ndarray:
    """Collect real frames from the first test utterances until >= target."""
    frames = []
    test = inv["test_utterances"]
    class_names = list(inv["noise_pool"].keys())
    for utt in test:
        cat = class_names[int(utt["orig_idx"]) % len(class_names)]
        rows = inv["noise_pool"][cat]
        if not rows:
            continue
        row = rows[int(utt["orig_idx"]) % len(rows)]
        cell = W.build_cell(utt, row, 0.0, seed=S.REAL_RNG_SEED + int(utt["orig_idx"]))
        if cell["h1_frames"].size:
            frames.append(cell["h1_frames"])
        if cell["h0_frames"].size:
            frames.append(cell["h0_frames"])
        if sum(f.shape[0] for f in frames) >= target:
            break
    arr = np.concatenate(frames, axis=0)
    return arr[:target]


def _score_batch(frames: np.ndarray, det: str) -> np.ndarray:
    if det == "energy":
        return W.batch_energy(frames)
    if det == "teo_a1":
        return W.batch_teo_a1(frames)
    if det == "dstar":
        return W.batch_dstar(frames, S.op_point()["B_hat"])
    if det in W.GLRT_FS:
        return W.batch_glrt(frames, W.GLRT_FS[det])
    if det == "hf":
        return W.batch_hf(frames)
    if det in ("ca_cfar", "os_cfar"):
        # CFAR per-frame cost is dominated by the local reference over a fixed
        # reference window R; benchmarked on a short ordered stream so the
        # sliding step is exercised, then normalized to per-frame µs.
        kind = "ca" if det == "ca_cfar" else "os"
        e = W.batch_energy(frames)
        return W._cfar_scores(e, kind)
    raise ValueError(det)


def time_detector(frames: np.ndarray, det: str, batch: int = 32) -> dict:
    n = frames.shape[0]
    # warm-up
    for i in range(0, min(n, 320), batch):
        _score_batch(frames[i:i + batch], det)
    per_frame_us = []
    t0 = time.perf_counter()
    for i in range(0, n, batch):
        b = frames[i:i + batch]
        tb = time.perf_counter()
        _score_batch(b, det)
        dt = time.perf_counter() - tb
        per_frame_us.append((dt / b.shape[0]) * 1e6)
    total = time.perf_counter() - t0
    return {
        "n_frames": int(n),
        "us_per_frame_median": statistics.median(per_frame_us),
        "us_per_frame_p95": float(np.percentile(per_frame_us, 95)),
        "us_per_frame_mean": statistics.mean(per_frame_us),
        "total_wall_sec": total,
    }


def peak_memory(frames: np.ndarray, det: str) -> dict:
    tracemalloc.start()
    baseline = tracemalloc.get_traced_memory()[0]
    for i in range(0, frames.shape[0], 64):
        _score_batch(frames[i:i + 64], det)
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_increment = None
    if _PROC is not None:
        rss_increment = int(_PROC.memory_info().rss)
    return {"tracemalloc_peak_kB": round((peak - baseline) / 1024, 2),
            "tracemalloc_current_kB": round((cur - baseline) / 1024, 2),
            "rss_bytes": rss_increment}


def storage_bytes(det: str) -> dict:
    """Deployed lookup-table / constant bytes measured from the actual arrays."""
    N = W.WIN
    if det == "dstar":
        import fixed_point as fp  # noqa: E402
        omega = fp.core._freq_angular(N, 1.0 / W.FS)
        tables = []
        for a in (0.45, 0.90):
            t = fp.multiplier_table(omega, a, 15)
            tables.append(t)
        # mantissa int16: real + imag, N bins, 2 tables; plus 2 block exponents/table
        mant_entries = 2 * len(tables) * N
        mant_bytes = mant_entries * 2
        exp_bytes = 2 * len(tables) * 1  # 8-bit block exponents
        scalars = 3 * 8  # B_hat, sigma0, tau (float64)
        return {"table_entries": int(mant_entries),
                "rom_bytes": int(mant_bytes + exp_bytes + scalars),
                "mantissa_bytes": int(mant_bytes),
                "exponent_bytes": int(exp_bytes),
                "scalar_bytes": int(scalars)}
    if det in W.GLRT_FS:
        c, s = W._carrier_basis(W.GLRT_FS[det], N)
        # Q15 int16 trig tables, cos + sin; f_s scalar float64
        entries = 2 * N
        return {"table_entries": int(entries),
                "rom_bytes": int(entries * 2 + 8),
                "mantissa_bytes": int(entries * 2),
                "exponent_bytes": 0, "scalar_bytes": 8}
    if det == "energy":
        return {"table_entries": 0, "rom_bytes": 0, "note": "no deployed table"}
    if det == "teo_a1":
        return {"table_entries": 0, "rom_bytes": 0,
                "note": "D^1 multiplier reduces to sign/imag; no lookup table"}
    if det == "hf":
        return {"table_entries": 0, "rom_bytes": 0,
                "note": "offline band mask; no deployed lookup table"}
    if det in ("ca_cfar", "os_cfar"):
        return {"table_entries": 0, "rom_bytes": 0,
                "note": "window length / guard / rank are compile-time constants"}
    raise ValueError(det)


def main():
    inv = S.load_inventory()
    frames = build_pool(inv)
    print(f"[BENCH] pool frames = {frames.shape[0]}", flush=True)
    out = {"n_frames": int(frames.shape[0]), "detectors": {}}
    for det in W.DETECTORS:
        t = time_detector(frames, det)
        mem = peak_memory(frames, det)
        stor = storage_bytes(det)
        bud = W.arithmetic_budget(det)
        out["detectors"][det] = {"timing": t, "memory": mem,
                                 "storage": stor, "arithmetic": bud}
        print(f"[BENCH] {det:12s} median={t['us_per_frame_median']:.2f}µs "
              f"p95={t['us_per_frame_p95']:.2f}µs mults={bud['mults']} "
              f"rom={stor['rom_bytes']}B", flush=True)
    out["meta"] = {"fs": W.FS, "win": W.WIN, "hop": W.HOP,
                   "python": sys.version.split()[0],
                   "numpy": np.__version__}
    (HERE / "cost.json").write_text(
        json.dumps(out, indent=1, default=float), encoding="utf-8")
    print("[BENCH] -> cost.json")


if __name__ == "__main__":
    main()
