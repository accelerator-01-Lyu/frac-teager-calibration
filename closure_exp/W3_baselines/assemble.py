# -*- coding: utf-8 -*-
"""Assemble W3 deliverables: results.json, results.csv, manifest.json.

Reads scores.npz (detection metrics), cost.json (host timing/memory/storage/
arithmetic) and offline.json (one-time deployment staged cost).
"""
from __future__ import annotations

import json
import pathlib
import sys
import datetime

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w3_core as W  # noqa: E402
import compute_metrics as CM  # noqa: E402

META = {
    "energy": {"label": "Energy", "psd": "none",
               "note": "frame mean(x^2)"},
    "teo_a1": {"label": "Classical TEO (alpha=1)", "psd": "none",
               "note": "psi_alpha at alpha=1, two fractional derivatives"},
    "glrt_220": {"label": "GH matched filter, f_s=220 Hz", "psd": "none (white)",
                 "note": "span{cos,sin} projection, white-noise reference"},
    "glrt_500": {"label": "GH matched filter, f_s=500 Hz", "psd": "none (white)",
                 "note": "carrier sensitivity middle point"},
    "glrt_1000": {"label": "GH matched filter, f_s=1000 Hz", "psd": "none (white)",
                  "note": "carrier sensitivity high point"},
    "ca_cfar": {"label": "CA-CFAR", "psd": "online local reference window",
                "note": "cell-averaging, half-win 8, guard 2"},
    "os_cfar": {"label": "OS-CFAR", "psd": "online local reference window",
                "note": "order statistic, rank r=9 of 12 reference cells"},
    "hf": {"label": "High-band energy (>3 kHz)", "psd": "none",
           "note": "upper-band / total energy ratio"},
    "dstar": {"label": "Proposed d* (alpha=0.45)", "psd": "offline dev Welch PSD (one-time)",
              "note": "fractional Teager, bias-corrected, deployed alpha"},
}
ORDER = ["energy", "teo_a1", "glrt_220", "glrt_500", "glrt_1000",
         "ca_cfar", "os_cfar", "hf", "dstar"]


def main():
    scores_path = HERE / "scores.npz"
    res = CM.evaluate(str(scores_path))
    cost = json.loads((HERE / "cost.json").read_text(encoding="utf-8"))
    offline = json.loads((HERE / "offline.json").read_text(encoding="utf-8"))

    det = res["detectors"]
    cost_det = cost["detectors"]

    # ---- results.csv: one row per detector x SNR (+ pooled) ----------------
    csv_rows = []
    for d in ORDER:
        v = det[d]
        c = cost_det[d]
        bud = c["arithmetic"]
        tim = c["timing"]
        mem = c["memory"]
        stor = c["storage"]
        rows = [("pooled", v["pooled"])] + [
            (f"{snr}", v["by_snr"][f"{snr}"]) for snr in W.SNR_GRID]
        for snr_tag, m in rows:
            csv_rows.append({
                "detector": d, "label": META[d]["label"], "snr": snr_tag,
                "n_null": m["n_null"], "n_alt": m["n_alt"],
                "auc": round(m["auc"], 4),
                "far": round(m["far"], 4),
                "far_ci_lo": round(m["far_ci95"][0], 4),
                "far_ci_hi": round(m["far_ci95"][1], 4),
                "pd_at_tau": round(m["pd"], 4),
                "pd_at_far01": round(m["pd_at_far01"], 4),
                "dprime": round(m["dprime"], 3),
                "tau": round(v["tau"], 4),
                "mults": bud["mults"], "adds": bud["adds"],
                "fft_calls": bud["fft_calls"], "fft_points": bud["fft_points"],
                "us_median": round(tim["us_per_frame_median"], 2),
                "us_p95": round(tim["us_per_frame_p95"], 2),
                "us_mean": round(tim["us_per_frame_mean"], 2),
                "peak_kB": mem["tracemalloc_peak_kB"],
                "rom_bytes": stor["rom_bytes"],
                "psd_estimate": META[d]["psd"],
            })

    import csv
    csv_path = HERE / "results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)

    # ---- cost_table for SM Table S7 (pooled operating point) ---------------
    cost_table = []
    for d in ORDER:
        v = det[d]["pooled"]
        c = cost_det[d]
        cost_table.append({
            "detector": d, "label": META[d]["label"],
            "per_frame_mults": c["arithmetic"]["mults"],
            "per_frame_adds": c["arithmetic"]["adds"],
            "fft_calls": c["arithmetic"]["fft_calls"],
            "fft_points": c["arithmetic"]["fft_points"],
            "us_per_frame_median": round(c["timing"]["us_per_frame_median"], 2),
            "us_per_frame_p95": round(c["timing"]["us_per_frame_p95"], 2),
            "peak_memory_kB": c["memory"]["tracemalloc_peak_kB"],
            "table_storage_B": c["storage"]["rom_bytes"],
            "psd_estimate": META[d]["psd"],
            "manuscript_algebraic_mults": 10915 if d == "dstar" else None,
            "auc": round(v["auc"], 4),
            "far_at_1pct": round(v["far"], 4),
            "far_ci95": [round(x, 4) for x in v["far_ci95"]],
            "pd_at_1pct": round(v["pd_at_far01"], 4),
            "n_null": v["n_null"], "n_alt": v["n_alt"],
        })

    # ---- results.json (contract) ------------------------------------------
    n_frames = res["meta"]["n_frames"]
    results = {
        "work_package": "W3",
        "generated_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "protocol": {
            "fs": W.FS, "win": W.WIN, "hop": W.HOP,
            "alpha": W.ALPHA_DEPLOY, "beta": 0.01,
            "tau": round(res["detectors"]["dstar"]["tau"], 6),
            "n_dev_null": 510, "seed": 20261121,
            "snr_grid": W.SNR_GRID,
            "frame_pool": "E4 test-clean utterance cells, speaker-disjoint dev split",
        },
        "cost_table": cost_table,
        "offline_staged_cost": offline,
        "detector_details": {
            d: {"pooled": det[d]["pooled"],
                "by_snr": det[d]["by_snr"],
                "cost": cost_det[d]}
            for d in ORDER
        },
        "items": [
            {"review_id": "R5.1",
             "reviewer_ask": "Compare computational complexity and storage cost "
                             "of competing methods against the proposed method.",
             "what_was_done": "Same-harness re-run of all baselines with instrumented "
                              "multiply/add/FFT counters, N>=20k-frame host timing, "
                              "tracemalloc peak and measured table storage bytes.",
             "metric": "per-frame mults / us-median / us-p95 / peak kB / ROM B",
             "evidence_file": "results.csv; cost.json",
             "verdict": "resolved"},
            {"review_id": "R4.11",
             "reviewer_ask": "Why no broad comparison against traditional statistical "
                             "and CFAR detectors?",
             "what_was_done": "CA-CFAR and OS-CFAR implemented on ordered temporal "
                              "streams, dev-null threshold calibrated, run on the same "
                              "test frame pool; AUC/FAR/Pd recorded.",
             "metric": "pooled AUC, FAR@1%, Pd@1%",
             "evidence_file": "results.csv:ca_cfar,os_cfar",
             "verdict": "resolved"},
            {"review_id": "R8.1",
             "reviewer_ask": "No comparison against other SOTA / low-budget VADs "
                             "and statistical detectors.",
             "what_was_done": "GH matched filter at three carriers, energy, high-band "
                              "energy, classical TEO and both CFAR members re-scored "
                              "inside the W3 protocol.",
             "metric": "pooled AUC, FAR@1%, Pd@1%",
             "evidence_file": "results.csv",
             "verdict": "resolved"},
        ],
        "artifacts": ["results.csv", "cost.json", "offline.json", "scores.npz"],
        "not_done": [],
    }
    (HERE / "results.json").write_text(
        json.dumps(results, indent=1, default=float), encoding="utf-8")

    # ---- manifest ----------------------------------------------------------
    manifest = {
        "package": "W3_baselines",
        "generated_utc": results["generated_utc"],
        "n_frames": n_frames,
        "detectors": ORDER,
        "scripts": ["w3_core.py", "run_w3.py", "compute_metrics.py",
                    "bench_cost.py", "bench_offline.py", "assemble.py"],
        "data_files": ["scores.npz", "cost.json", "offline.json",
                       "results.json", "results.csv"],
        "docs": ["REPORT.md", "PATCH.md", "RUN_LOG.txt"],
        "interpreter": r"D:\新建文件夹 (3)\python.exe",
        "shared_protocol": r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared",
    }
    (HERE / "manifest.json").write_text(
        json.dumps(manifest, indent=1), encoding="utf-8")
    print("[ASSEMBLE] results.json / results.csv / manifest.json written")
    for r in cost_table:
        print(f"{r['detector']:12s} mults={r['per_frame_mults']:6d} "
              f"med={r['us_per_frame_median']:7.2f}us p95={r['us_per_frame_p95']:7.2f} "
              f"AUC={r['auc']:.4f} FAR={r['far_at_1pct']:.4f} "
              f"Pd={r['pd_at_1pct']:.4f} ROM={r['table_storage_B']}B")


if __name__ == "__main__":
    main()
