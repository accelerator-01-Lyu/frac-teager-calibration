# -*- coding: utf-8 -*-
"""Assemble a time-boxed partial run into summary artifacts + stats.json.

Numbers come ONLY from the checkpoint CSVs written by run_e6_partial.py.
Not-run (noise, seed, SNR) combos are listed in not_run.csv and flagged
`not-run (time-boxed)`; nothing is imputed.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e6 as e6  # noqa: E402


def _latest_partial() -> pathlib.Path:
    dirs = sorted((d for d in HERE.iterdir()
                   if d.is_dir() and d.name.startswith("run_partial_")),
                  key=lambda d: d.name)
    if not dirs:
        raise SystemExit("no run_partial_* dir")
    return dirs[-1]


def main():
    run_dir = _latest_partial()
    print("assembling", run_dir)

    df = pd.read_csv(run_dir / "results.csv")
    paired = pd.read_csv(run_dir / "paired_diffs.csv")
    main_res0 = df[df["control_tag"] == "main"]
    orders_path = run_dir / "orders.csv"
    if orders_path.exists():
        orders_df = pd.read_csv(orders_path)
    else:
        # orders.csv is written at runner end; derive selectors' alphas from the
        # real main rows (alpha is a per-noise constant for D*/SNR*/kurtosis).
        orows = []
        for kind, g in main_res0.groupby("noise_kind"):
            def _a(m):
                v = g[g["method"] == m]["alpha"].dropna()
                return float(v.iloc[0]) if len(v) else None
            aD, aS, aK = _a("Dstar"), _a("SNRstar"), _a("kurtosis")
            orows.append({"noise_kind": kind, "alpha_D*": aD, "alpha_SNR*": aS,
                          "alpha_kurtosis": aK,
                          "delta_alpha_D_minus_SNR": (round(aD - aS, 4)
                                                      if aD is not None and aS is not None else None)})
        orders_df = pd.DataFrame(orows)
    sweep_path = run_dir / "auc_sweep.csv"
    if sweep_path.exists() and sweep_path.stat().st_size > 2:
        sweep = pd.read_csv(sweep_path)
    else:
        sweep = pd.DataFrame()

    done_path = run_dir / "cells_done.csv"
    done = pd.read_csv(done_path) if done_path.exists() else pd.DataFrame(
        columns=["noise_kind", "seed", "snr_db"])
    skipped_path = run_dir / "cells_skipped.csv"
    skipped = pd.read_csv(skipped_path) if skipped_path.exists() else pd.DataFrame(
        columns=["noise_kind", "seed", "snr_db"])

    meta = {}
    meta_path = run_dir / "partial_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not meta.get("started"):
        meta["started"] = datetime.datetime.fromtimestamp(
            run_dir.stat().st_mtime).isoformat()
    if not meta.get("wall_deadline"):
        meta["wall_deadline"] = "2026-11-21T07:30:00"
    if not meta.get("finished"):
        meta["finished"] = datetime.datetime.now().isoformat()

    # Reconstruct selector dicts for e6.summarize.
    orders, kur = {}, {}
    for _, r in orders_df.iterrows():
        orders[r["noise_kind"]] = {
            "alpha_d": float(r["alpha_D*"]),
            "alpha_snr": float(r["alpha_SNR*"]),
            "D_at_dstar": None, "snr_at_snrstar": None,
        }
        kur[r["noise_kind"]] = {"alpha": float(r["alpha_kurtosis"])}

    frft_rows = df[df["method"] == "frft_kurtosis"]
    frft_available = bool(frft_rows["available"].any()) if not frft_rows.empty else False
    frft_reason = None
    if not frft_rows.empty:
        frft_reason = frft_rows["unavailable_reason"].dropna().iloc[0] \
            if frft_rows["unavailable_reason"].notna().any() else None
    frft_global = {"available": frft_available, "reason": frft_reason}
    if frft_available:
        fa = frft_rows[frft_rows["available"] == True]["alpha"].iloc[0]  # noqa: E712
        frft_global["alpha"] = float(fa)

    holm = e6.holm_contrasts(paired)
    summary = e6.summarize(df, paired, holm, orders, kur, frft_global, e6.FULL)

    # Persist derived tables.
    if summary.get("per_condition"):
        pd.DataFrame(summary["per_condition"]).to_csv(
            run_dir / "per_condition.csv", index=False, encoding="utf-8")
    pd.DataFrame(holm).to_csv(run_dir / "holm.csv", index=False, encoding="utf-8")

    # Plots (guarded: sweep may be empty if deadline hit before sweeps).
    try:
        if not sweep.empty:
            e6.plot_auc_vs_alpha(run_dir, sweep, orders, kur, e6.FULL["noises"])
        e6.plot_method_bars(run_dir, df, e6.FULL["noises"])
    except Exception as exc:  # noqa: BLE001
        print("plot skipped:", exc)

    # Full pre-registered grid vs actually-run cells.
    full_grid = pd.MultiIndex.from_product(
        [e6.FULL["noises"], e6.FULL["seeds"], e6.FULL["snrs"]],
        names=["noise_kind", "seed", "snr_db"]).to_frame(index=False)
    if not done.empty:
        done_keys = set(zip(done["noise_kind"], done["seed"], done["snr_db"]))
    else:
        main = df[df["control_tag"] == "main"]
        done_keys = set(zip(main["noise_kind"], main["seed"], main["snr_db"]))
    not_run = full_grid[~full_grid.apply(
        lambda r: (r["noise_kind"], int(r["seed"]), float(r["snr_db"])) in done_keys,
        axis=1)]
    not_run["status"] = "not-run (time-boxed)"
    not_run.to_csv(run_dir / "not_run.csv", index=False, encoding="utf-8")

    seeds_done = sorted({s for _, s, _ in done_keys})
    n_seeds_actual = len(seeds_done)

    # Per-noise coverage (seed set is pooled across noises; report per-noise).
    coverage = {}
    for kind in e6.FULL["noises"]:
        ks = [(s, sn) for (k, s, sn) in done_keys if k == kind]
        coverage[kind] = {
            "n_seeds": len({s for s, _ in ks}),
            "seeds": sorted({s for s, _ in ks}),
            "n_cells": len(ks),
        }

    # Negative controls.
    ctrl = df[df["control_tag"] == "negative_control"]
    ctrl_stats = {r["method"]: float(r["auc"]) for _, r in ctrl.iterrows()}

    manifest = {
        "schema_version": "1.0",
        "experiment": "E6",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "command": "run_e6_partial.py (time-boxed full-partial)",
        "mode": "full-partial",
        "params": {
            "mode": "full-partial",
            "fs": e6.FS, "f_s_hz": e6.F_S_HZ, "a_s": e6.A_S,
            "n_win_samples": e6.N_WIN,
            "window_ms": round(e6.N_WIN / e6.FS * 1000, 3),
            "edge_frac": e6.EDGE_FRAC, "n_periods": e6.N_PERIODS,
            "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
            "seeds_pre_registered": e6.FULL["seeds"],
            "n_seeds_pre_registered": len(e6.FULL["seeds"]),
            "n_seeds_pooled": n_seeds_actual,
            "seeds_done": seeds_done,
            "coverage": coverage,
            "seed_expansion": "10->20, pre-registered; actual run under time box: "
                              f"{n_seeds_actual}/20 seeds",
            "noises": e6.FULL["noises"], "snr_db": e6.FULL["snrs"],
            "r_per_class": e6.FULL["r_per_class"],
            "r_dev": e6.FULL["r_dev"], "r_select": e6.FULL["r_select"],
            "bootstrap_n": e6.BOOT_N,
            "bootstrap_unit": "utterance/realization cluster",
            "betas": list(e6.BETAS),
            "signal": "pure tone a cos(2 pi f_s t)",
            "noise_families": list(e6.NOISE_PARAMS.keys()),
            "methods": e6.MAIN_METHODS,
            "frft_available": frft_available,
        },
        "data_version": "synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        "n_cells_done": len(done_keys),
        "n_cells_not_run": int(len(not_run)),
        "wall_deadline": meta.get("wall_deadline"),
        "started": meta.get("started"),
        "finished": meta.get("finished"),
        "real_data_phase": "partial",
        "contract_compliance": {
            "shared_core": True, "same_split": True,
            "same_threshold_rule": True, "same_alpha_grid": True,
            "same_metric_implementation": True,
            "note": "All five order-selection arms called from common.baselines; "
                    "B_hat/sigma0 estimated on dev noise-only; test never calibrated; "
                    "FRFT backend absence recorded as unavailable, not faked. "
                    "Partial: only cells actually run under the time box are reported; "
                    "missing cells are marked not-run (time-boxed), not imputed.",
        },
    }
    (run_dir / "manifest.json").write_text(
        json.dumps(e6._sanitize_json(manifest), ensure_ascii=False, indent=2),
        encoding="utf-8")

    # results.json + summary.json for contract artifact parity.
    (run_dir / "results.json").write_text(
        json.dumps(e6._sanitize_json(df.to_dict("records")),
                   ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "summary.json").write_text(
        json.dumps(e6._sanitize_json(summary), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")

    stats = {
        "run_dir": str(run_dir),
        "mode": "full-partial",
        "n_seeds_pre_registered": len(e6.FULL["seeds"]),
        "n_seeds_actual": n_seeds_actual,
        "seeds_done": seeds_done,
        "coverage": coverage,
        "n_cells_done": len(done_keys),
        "n_cells_not_run": int(len(not_run)),
        "verdict": summary["verdict"],
        "n_noise_conditions": summary["n_noise_conditions"],
        "n_conditions_Dstar_top": summary["n_conditions_Dstar_top"],
        "winner_counts": summary["winner_counts"],
        "noise_winners": summary["noise_winners"],
        "per_condition": summary["per_condition"],
        "order_table": summary["order_table"],
        "dstar_vs_snr": summary["dstar_vs_snr"],
        "contrast_summary": summary["contrast_summary"],
        "holm": holm,
        "negative_controls_auc": ctrl_stats,
        "frft_available": frft_available,
        "frft_reason": frft_reason,
        "ci_vs_kurtosis": summary["ci_vs_kurtosis"],
        "ci_vs_frft": summary["ci_vs_frft"],
        "ci_vs_kurtosis_clean": summary["ci_vs_kurtosis_clean"],
        "success_line": summary["success_line"],
        "real_data_phase": "partial",
        "manifest": manifest,
    }
    (run_dir / "stats.json").write_text(
        json.dumps(e6._sanitize_json(stats), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")
    print(json.dumps({k: stats[k] for k in
                      ["n_seeds_actual", "n_cells_done", "n_cells_not_run",
                       "verdict", "n_conditions_Dstar_top", "winner_counts"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
