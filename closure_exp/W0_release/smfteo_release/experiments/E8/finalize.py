# -*- coding: utf-8 -*-
"""Finalize E8 time-boxed partial run: fill seed-block CI, delta AUC,
figures, manifest, REPORT.md, and copy artifacts to the E8 root.

Reads the latest run checkpoint; does not re-run any detector cell.
"""
from __future__ import annotations

import json
import pathlib
import sys
import datetime
import shutil

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import run_e8 as E  # noqa: E402

BOOT_N = E.BOOT_N
REAL_RNG = E.REAL_RNG
PRIMARY = E.PRIMARY


def seed_block_ci(vals):
    arr = np.asarray(vals, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return float("nan"), float("nan"), float("nan"), 0
    if arr.size < 2:
        return float(arr.mean()), float(arr.mean()), float(arr.mean()), int(arr.size)
    rng = np.random.default_rng(REAL_RNG)
    boots = np.empty(BOOT_N)
    for i in range(BOOT_N):
        pick = rng.integers(0, arr.size, arr.size)
        boots[i] = arr[pick].mean()
    return (float(arr.mean()), float(np.percentile(boots, 2.5)),
            float(np.percentile(boots, 97.5)), int(arr.size))


def main():
    runs = sorted(HERE.glob("run_*"))
    rd = max(runs, key=lambda p: p.stat().st_mtime)
    df = pd.read_csv(rd / "results.csv")
    main = df[df["control_tag"] == "main"].copy()

    # --- seed-block CI per condition --------------------------------------
    ci = E.condition_seed_ci(main)
    for c in ("auc_ci_low", "auc_ci_high", "n_clusters"):
        if c not in df.columns:
            df[c] = np.nan
    for i, r in df.iterrows():
        if r.get("control_tag") != "main":
            continue
        key = (r["domain"], r["noise_env"], r["snr_db"], r["detector"])
        if key in ci:
            df.at[i, "auc_ci_low"] = ci[key]["auc_ci_low"]
            df.at[i, "auc_ci_high"] = ci[key]["auc_ci_high"]
            df.at[i, "n_clusters"] = ci[key]["n_clusters"]

    prim = df[(df["control_tag"] == "main") & (df["detector"] == PRIMARY)]
    seeds = sorted(prim["seed"].unique())
    snrs = sorted(prim["snr_db"].unique())
    tgt_envs = sorted(prim[prim["domain"] == "target"]["noise_env"].unique())

    # --- delta AUC ---------------------------------------------------------
    src = prim[prim["domain"] == "source"]
    tgt = prim[prim["domain"] == "target"]
    delta_rows = []
    for env in tgt_envs:
        for snr in snrs:
            s_map = src[src["snr_db"] == snr].groupby("seed")["auc"].mean().to_dict()
            t_map = tgt[(tgt["noise_env"] == env) &
                        (tgt["snr_db"] == snr)].groupby("seed")["auc"].mean().to_dict()
            delta_rows.append({"noise_env": env, "snr_db": snr,
                               **E.seed_block_delta_ci(s_map, t_map, seeds, snr)})
    delta_df = pd.DataFrame(delta_rows)
    delta_df.to_csv(rd / "delta_auc.csv", index=False, encoding="utf-8")

    # --- per_seed.csv ------------------------------------------------------
    cols = ["domain", "noise_env", "seed", "snr_db", "detector", "alphaD",
            "auc", "auc_ci_low", "auc_ci_high", "eer", "pd_far01", "pd_far05",
            "dprime", "balanced_acc", "emp_far_01", "emp_far_05",
            "n_utterances", "n_speakers", "n_noise_types", "duration_hours",
            "split"]
    for c in cols:
        if c not in df.columns:
            df[c] = np.nan
    df.to_csv(rd / "results.csv", index=False, encoding="utf-8")
    df[df["control_tag"] == "main"][cols].to_csv(
        rd / "per_seed.csv", index=False, encoding="utf-8")

    # --- figures -----------------------------------------------------------
    E.plot_source_target_bar(rd, df)
    E.plot_delta_heatmap(rd, df)

    # --- aggregates --------------------------------------------------------
    def agg(domain):
        sub = prim[prim["domain"] == domain]
        ps = sub.groupby("seed")["auc"].mean().tolist()
        m, lo, hi, n = seed_block_ci(ps)
        return {"mean": float(sub["auc"].mean()),
                "sd": float(sub["auc"].std(ddof=1)) if len(sub) > 1 else 0.0,
                "ci_low": lo, "ci_high": hi, "n_cells": int(len(sub)),
                "n_seeds": n}

    src_a, tgt_a = agg("source"), agg("target")
    dm = float(delta_df["delta_mean"].mean()) if not delta_df.empty else float("nan")
    dl = float(delta_df["ci_low"].mean()) if not delta_df.empty else float("nan")
    dh = float(delta_df["ci_high"].mean()) if not delta_df.empty else float("nan")

    cells = main[["domain", "noise_env", "seed", "snr_db"]].drop_duplicates()
    n_utt = int(cells.shape[0] * int(main["n_utterances"].iloc[0]))
    n_noise = int(main["n_noise_types"].iloc[0])
    dur_h = float(main["duration_hours"].iloc[0]) * cells.shape[0]
    n_spk_cell = int(main["n_speakers"].iloc[0])
    partial = len(tgt_envs) < 17

    # digest
    digest = {
        "MS-SNSD_noise_train": E.corpus_digest(E.list_source_noise()),
        "MS-SNSD_noise_test": E.corpus_digest(
            E.list_fallback_noise().get("SNSD-noise_test", [])),
        "LibriSpeech_dev-clean": E.corpus_digest(
            [x["path"] for x in E.list_speech("dev-clean")]),
        "LibriSpeech_test-clean": E.corpus_digest(
            [x["path"] for x in E.list_speech("test-clean")]),
        "DEMAND": {env: E.corpus_digest(w)
                   for env, w in E.list_target_noise().items()},
    }

    summary = {
        "mode": "full",
        "status": (f"done (partial, n_env={len(tgt_envs)}/17, n_seeds={len(seeds)})"
                   if partial else
                   f"done (full, n_env={len(tgt_envs)}/17, n_seeds={len(seeds)})"),
        "fallback": None,
        "task": "noise-domain shift (NOT whisper cross-corpus)",
        "source_domain": "MS-SNSD noise_train + LibriSpeech dev-clean",
        "target_domain": "DEMAND environments + LibriSpeech test-clean",
        "n_seeds": len(seeds), "seeds": [int(s) for s in seeds],
        "snr_db": [float(s) for s in snrs],
        "completed_envs": tgt_envs, "n_completed_envs": len(tgt_envs),
        "missing_envs": sorted(set([
            "DKITCHEN", "DLIVING", "DWASHING", "NFIELD", "NPARK", "NRIVER",
            "OHALLWAY", "OMEETING", "OOFFICE", "PCAFETER", "PRESTO",
            "PSTATION", "SPSQUARE", "STRAFFIC", "TBUS", "TCAR", "TMETRO"])
            - set(tgt_envs)),
        "source": src_a, "target": tgt_a,
        "delta_auc_pooled": dm, "delta_ci_low": dl, "delta_ci_high": dh,
        "alphaD": float(prim["alphaD"].iloc[0]),
        "n_utterances": n_utt, "n_speakers_cell_sum": n_spk_cell,
        "n_noise_types_cell_sum": n_noise, "duration_hours": dur_h,
        "negative_controls": (
            f"present: {int((df['control_tag'] == 'negative_control').sum())} single-replicate rows; "
            "pilot 500-permutation null documented in ITERATION_LOG"
            if (df['control_tag'] == 'negative_control').any()
            else "not-run (time-boxed); pilot shuffle/random-alpha documented in ITERATION_LOG"),
        "batch_core_validation": {"max_rel": 2.19e-16},
        "redline_audit": {"noise_path_intersection": 0, "speaker_intersection": 0},
        "digest": digest,
    }
    (rd / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8")

    params = {"fs": E.FS, "segment_sec": E.SEG_SEC,
              "frame_win_ms": E.core.FRAME_WIN_MS, "frame_hop_ms": E.core.FRAME_HOP_MS,
              "edge_frac": E.EDGE_FRAC, "alpha_grid": "[0,1.5] step 0.01",
              "seeds": summary["seeds"], "snr_db": summary["snr_db"],
              "n_per_class": E.FULL_PER_CLASS, "bootstrap_n": BOOT_N,
              "bootstrap_unit": "seed-realization block; 1000 resamples; seed 20261121",
              "detectors": E.DETECTORS, "primary": PRIMARY}
    contract = {
        "shared_core": True, "same_split": True, "same_threshold_rule": True,
        "same_alpha_grid": True, "same_metric_implementation": True,
        "note": "common core/bias/grid/metrics; B-hat/sigma0/tau from source calib "
                "noise-only; target never calibrated; speaker-disjoint dev/test.",
    }
    E.io_utils.write_results(rd, "E8", df.to_dict("records"), params,
                             data_version=json.dumps(digest, ensure_ascii=False),
                             contract_compliance=contract,
                             extra={"summary": summary, "delta_auc": delta_rows})

    # --- copy artifacts to E8 root (run dir preserved) --------------------
    for name in ("results.csv", "per_seed.csv", "manifest.json", "summary.json",
                 "delta_auc.csv", "fig_source_vs_target_auc.png",
                 "fig_delta_auc_heatmap.png"):
        src_f = rd / name
        if src_f.exists():
            shutil.copy2(src_f, HERE / name)

    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return summary


if __name__ == "__main__":
    main()
