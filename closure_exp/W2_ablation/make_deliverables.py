# -*- coding: utf-8 -*-
"""Consolidate W2 artifacts into the gate-contract results.json / results.csv
and manifest.json. Reads ablation_metrics.json + bias_norm_metrics.json
(produced by analyze_ablation.py / analyze_bias_norm.py).

Re-run: python make_deliverables.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import platform
import sys
import datetime
import subprocess

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
SHARED = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")

SCRIPT_FILES = ["build_pool.py", "analyze_ablation.py",
                "analyze_bias_norm.py", "make_deliverables.py"]
SHARED_FILES = ["smfteo_shared.py", "calibration.json", "inventory.json",
                "dev_pool.npz"]


def _sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _py_version() -> str:
    return f"{sys.version.split()[0]} ({platform.python_version()})"


def main() -> None:
    ab = json.load(open(HERE / "ablation_metrics.json", encoding="utf-8"))
    bn = json.load(open(HERE / "bias_norm_metrics.json", encoding="utf-8"))

    pooled = {r["config"]: r for r in ab["rows"] if r["snr_db"] == "pooled"}

    # ---- results.csv: long format ------------------------------------------
    csv_rows = []
    for r in ab["rows"]:
        for metric, key in [("AUC", "auc"), ("EER", "eer"),
                             ("Pd@1%", "pd_far01"), ("Pd@5%", "pd_far05"),
                             ("dprime", "dprime"),
                             ("dev_frozen_FAR", "dev_far"),
                             ("native_FAR", "native_far"),
                             ("Pd@native_tau", "native_pd")]:
            csv_rows.append({
                "snr_db": r["snr_db"], "config": r["config"],
                "metric": metric, "value": r[key],
                "ci95": json.dumps(r.get("auc_ci95") if key == "auc"
                                    else r.get("dev_far_ci95")),
                "n_frames": r["n_frames"], "n_h1": r["n_h1"],
                "n_h0": r["n_h0"]})
    pd.DataFrame(csv_rows).to_csv(HERE / "results.csv", index=False,
                                  encoding="utf-8")

    # ---- results.json -------------------------------------------------------
    c5, c1 = pooled["C5"], pooled["C1"]
    items = [
        {
            "review_id": "R4.18",
            "reviewer_ask": "Provide a full ablation: independent "
                            "contributions of order choice, bias correction, "
                            "noise-only calibration.",
            "what_was_done": "Five-config ablation on one shared test frame "
                             "pool (2620 utterances, 40 speakers, 14 noise "
                             "classes, 5 SNR); dev-frozen Gaussian FAR "
                             "calibrated on the 510 dev-null frames only.",
            "metric": "Pooled AUC, full deployment C5",
            "value": c5["auc"], "ci95": c5["auc_ci95"],
            "n_frames": c5["n_frames"],
            "comparison": {
                "C5_minus_C1_auc": ab["paired_auc_contrasts"]["C5_minus_C1"],
                "C5_dev_far": c5["dev_far"],
                "C5_dev_far_ci95": c5["dev_far_ci95"],
                "C5_native_far": c5["native_far"],
            },
            "evidence_file": "results.json#ablation.rows[config=C5, snr=pooled]",
            "verdict": "resolved"},
        {
            "review_id": "R4.18",
            "reviewer_ask": "Classical TEO alpha=1 baseline vs adaptive order.",
            "what_was_done": "C1 fixed alpha=1 vs C5 adaptive alpha=0.45 on "
                             "the same pool.",
            "metric": "Pooled AUC gap C5-C1",
            "value": ab["paired_auc_contrasts"]["C5_minus_C1"]["point"],
            "ci95": ab["paired_auc_contrasts"]["C5_minus_C1"]["ci95"],
            "n_frames": ab["n_frames"],
            "evidence_file": "results.json#ablation.paired_auc_contrasts.C5_minus_C1",
            "verdict": "resolved"},
        {
            "review_id": "R1.7",
            "reviewer_ask": "Revise 'normalization only' for bias subtraction "
                            "then division; locate the B(alpha) diagnostic.",
            "what_was_done": "Z=psi-Bhat vs R=Z/Bhat on the real test pool: "
                             "in-cell pairwise order check, cross-cell rank, "
                             "paired speaker-cluster bootstrap AUC/FAR/Pd.",
            "metric": "Fraction of in-cell pairs reordered by division by B(alpha)",
            "value": bn["rank_check"]["flipped_pair_fraction"],
            "n_frames": bn["n_frames"],
            "comparison": {
                "cells_with_flip_fraction":
                    bn["rank_check"]["cells_with_flip_fraction"],
                "auc_R_minus_Z": bn["paired_delta"]["auc_R_minus_Z"],
                "pooled_AUC_Z": bn["pooled_metrics"]["Z"]["auc"],
                "pooled_AUC_R": bn["pooled_metrics"]["R"]["auc"],
                "dev_FAR_Z": bn["pooled_metrics"]["Z"]["far_dev"],
                "dev_FAR_R": bn["pooled_metrics"]["R"]["far_dev"],
            },
            "evidence_file": "results.json#bias_norm.rank_check",
            "verdict": "resolved"},
    ]

    out = {
        "work_package": "W2",
        "generated_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "protocol": ab["protocol"],
        "items": items,
        "ablation": {
            "n_frames": ab["n_frames"], "n_h1": ab["n_h1"], "n_h0": ab["n_h0"],
            "n_utterances": ab["n_utterances"], "n_speakers": ab["n_speakers"],
            "n_noise_classes": ab["n_noise_classes"],
            "dev_taus": ab["dev_taus"], "native_taus": ab["native_taus"],
            "rank_diagnostics": ab["rank_diagnostics"],
            "pairwise_discriminability": ab["pairwise_discriminability"],
            "paired_auc_contrasts": ab["paired_auc_contrasts"],
            "rows": ab["rows"],
        },
        "bias_norm": bn,
        "artifacts": ["results.json", "results.csv", "REPORT.md", "PATCH.md",
                      "RUN_LOG.txt", "manifest.json",
                      "ablation_metrics.json", "bias_norm_metrics.csv",
                      "ablation_metrics.csv", "bias_norm_metrics.json"],
        "not_done": [],
    }
    (HERE / "results.json").write_text(
        json.dumps(out, indent=1, default=float), encoding="utf-8")

    # ---- manifest.json -----------------------------------------------------
    code_hashes = {}
    for f in SCRIPT_FILES:
        p = HERE / f
        if p.exists():
            code_hashes[f] = _sha256(p)
    for f in SHARED_FILES:
        p = SHARED / f
        if p.exists():
            code_hashes[f"shared/{f}"] = _sha256(p)

    manifest = {
        "work_package": "W2",
        "created_utc": out["generated_utc"],
        "machine": platform.node(),
        "python": _py_version(),
        "packages": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "seeds": {"frame_pool": ab["protocol"]["seed"],
                  "bootstrap": ab["protocol"]["seed"],
                  "bootstrap_n": ab["protocol"]["bootstrap_n"]},
        "data_scale": {
            "n_utterances": ab["n_utterances"],
            "n_speakers": ab["n_speakers"],
            "n_noise_classes": ab["n_noise_classes"],
            "snr_grid": [-5.0, 0.0, 5.0, 10.0, 15.0],
            "n_frames": ab["n_frames"], "n_h1": ab["n_h1"], "n_h0": ab["n_h0"],
            "n_cells": bn["rank_check"]["n_cells"],
            "frames_per_snr": 94310,
            "h1_per_cell_cap": 18, "h0_per_cell": "equal to H1",
        },
        "calibration": {"alpha_deploy": 0.45, "alpha_ref": 1.0,
                        "B_hat": ab["protocol"]["B_hat"],
                        "sigma0": ab["protocol"]["sigma0"],
                        "tau_deploy": ab["protocol"]["tau_deploy"],
                        "n_dev_null": ab["protocol"]["n_dev_null"]},
        "code_sha256": code_hashes,
        "reproduce_command": (
            "python build_pool.py ; python analyze_ablation.py ; "
            "python analyze_bias_norm.py ; python make_deliverables.py"),
    }
    (HERE / "manifest.json").write_text(
        json.dumps(manifest, indent=1), encoding="utf-8")
    print("[make_deliverables] results.json / results.csv / manifest.json written")


if __name__ == "__main__":
    main()
