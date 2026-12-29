# -*- coding: utf-8 -*-
"""
E6 v2 assembly: rebuild aggregates from checkpointed CSVs in a run_v2 dir.

Idempotent. Used both after a natural finish and when the time box stops the
runner early (partial). Writes per_condition.csv, holm.csv, summary.json,
stats.json, cells_done.csv, cells_skipped.csv, not_run.csv and refreshes the
root mirror CSVs. Old run_partial_* artifacts are never touched.
"""
from __future__ import annotations

import datetime
import json
import math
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
import run_e6_v2 as v2  # noqa: E402
import dfrft  # noqa: E402

SUPERSEDES = "run_partial_20261121_065904"
THEORY_V2_COMMIT = "n_eff(null_variance)=n/a; dfrft_kurtosis=self-checked"


def latest_run() -> pathlib.Path:
    runs = sorted(HERE.glob("run_v2_*"))
    if not runs:
        raise SystemExit("no run_v2_* directory found")
    return runs[-1]


def main(run_dir: pathlib.Path | None = None):
    run_dir = run_dir or latest_run()
    print("[assemble] run dir:", run_dir)

    df = pd.read_csv(run_dir / "results.csv")
    paired = pd.read_csv(run_dir / "paired_diffs.csv")
    main = df[df["control_tag"] == "main"]

    # Selected orders per noise from checkpointed rows (constant across cells).
    alpha_lookup = {}
    for (kind, method), g in main.groupby(["noise_kind", "method"]):
        a = g["alpha"].dropna()
        alpha_lookup[(kind, method)] = float(a.iloc[0]) if len(a) else None

    orders, kur, frft = {}, {}, {}
    for kind in e6.FULL["noises"]:
        orders[kind] = e6.select_orders(kind, e6.NOISE_PARAMS[kind])
        kur[kind] = {"alpha": alpha_lookup.get((kind, "kurtosis"))}
        frft[kind] = {"available": bool(alpha_lookup.get((kind, "frft_kurtosis")) is not None),
                      "alpha": alpha_lookup.get((kind, "frft_kurtosis"))}

    holm = e6.holm_contrasts(paired)

    chk_path = run_dir / "frft_self_check.json"
    frft_check = json.loads(chk_path.read_text(encoding="utf-8")) if chk_path.exists() \
        else {"passed": False, "reason": "missing self-check file"}
    # Re-run the anchor self-check under a timer to record backend CPU cost.
    import time as _time
    _t0 = _time.process_time()
    _recheck = dfrft.self_check(n=e6.N_WIN, seed=e6.REAL_RNG)
    frft_check["self_check_seconds_cpu"] = round(_time.process_time() - _t0, 4)
    frft_check["recheck_passed"] = bool(_recheck["passed"])
    chk_path.write_text(
        json.dumps(e6._sanitize_json(frft_check), ensure_ascii=False, indent=2),
        encoding="utf-8")
    backend_ok = bool(frft_check.get("passed"))
    frft_global = {"available": backend_ok,
                   "reason": None if backend_ok else frft_check.get("reason")}
    if backend_ok:
        vals = [f["alpha"] for f in frft.values() if f["available"]]
        frft_global["alpha"] = float(np.nanmean(vals)) if vals else None

    summary = e6.summarize(df, paired, holm, orders, kur, frft_global, e6.FULL)
    summary["seed_cluster_bootstrap"] = {
        "Dstar_minus_kurtosis": v2.seed_cluster_bootstrap(paired, "Dstar_minus_kurtosis"),
        "Dstar_minus_SNRstar": v2.seed_cluster_bootstrap(paired, "Dstar_minus_SNRstar"),
        "Dstar_minus_frft": v2.seed_cluster_bootstrap(paired, "Dstar_minus_frft"),
    }
    summary["ceiling_split"] = {
        "Dstar_minus_kurtosis": v2.ceiling_split(df, paired, "kurtosis",
                                                 "Dstar_minus_kurtosis"),
        "Dstar_minus_frft": v2.ceiling_split(df, paired, "frft_kurtosis",
                                             "Dstar_minus_frft"),
    }

    # Orders table CSV
    order_df = pd.DataFrame([{
        "noise_kind": k,
        "alpha_D*": v["alpha_d"], "alpha_SNR*": v["alpha_snr"],
        "alpha_kurtosis": kur[k]["alpha"],
        "alpha_frft": frft[k]["alpha"],
        "delta_alpha_D_minus_SNR": round(v["alpha_d"] - v["alpha_snr"], 4),
        "D_at_Dstar": v["D_at_dstar"], "SNR_at_SNRstar": v["snr_at_snrstar"],
    } for k, v in orders.items()])
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")

    if summary.get("per_condition"):
        pd.DataFrame(summary["per_condition"]).to_csv(
            run_dir / "per_condition.csv", index=False, encoding="utf-8")
    pd.DataFrame(holm).to_csv(run_dir / "holm.csv", index=False, encoding="utf-8")

    # Done / skipped / not-run grid
    done_keys = set(zip(main["noise_kind"], main["seed"].astype(int),
                        main["snr_db"].astype(float)))
    done_df = pd.DataFrame(sorted(done_keys),
                           columns=["noise_kind", "seed", "snr_db"])
    done_df.to_csv(run_dir / "cells_done.csv", index=False, encoding="utf-8")

    full_grid = pd.MultiIndex.from_product(
        [e6.FULL["noises"], e6.FULL["seeds"], e6.FULL["snrs"]],
        names=["noise_kind", "seed", "snr_db"]).to_frame(index=False)
    not_run = full_grid[~full_grid.apply(
        lambda r: (r["noise_kind"], int(r["seed"]), float(r["snr_db"])) in done_keys,
        axis=1)]
    not_run["status"] = "not-run (time-boxed)"
    not_run.to_csv(run_dir / "not_run.csv", index=False, encoding="utf-8")
    pd.DataFrame(columns=["noise_kind", "seed", "snr_db"]).to_csv(
        run_dir / "cells_skipped.csv", index=False, encoding="utf-8")

    seeds_done = sorted({s for _, s, _ in done_keys})
    coverage = {}
    for kind in e6.FULL["noises"]:
        ks = [(s, sn) for (k, s, sn) in done_keys if k == kind]
        coverage[kind] = {"n_seeds": len({s for s, _ in ks}),
                          "seeds": sorted({s for s, _ in ks}),
                          "n_cells": len(ks)}

    # Manifest (preserve runner-written meta if present)
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) \
        if manifest_path.exists() else {}
    manifest.update({
        "schema_version": "1.0", "experiment": "E6",
        "protocol_version": "v2", "supersedes": SUPERSEDES,
        "theory_v2_commit": THEORY_V2_COMMIT,
        "params": {
            "mode": "v2-full", "fs": e6.FS, "f_s_hz": e6.F_S_HZ, "a_s": e6.A_S,
            "n_win_samples": e6.N_WIN,
            "window_ms": round(e6.N_WIN / e6.FS * 1000, 3),
            "edge_frac": e6.EDGE_FRAC, "n_periods": e6.N_PERIODS,
            "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
            "seeds_pre_registered": e6.FULL["seeds"],
            "n_seeds_pre_registered": len(e6.FULL["seeds"]),
            "n_seeds": len(e6.FULL["seeds"]),
            "n_seeds_actual": len(seeds_done), "seeds_done": seeds_done,
            "coverage": coverage, "seed_expansion": e6.SEED_EXPANSION,
            "noises": e6.FULL["noises"], "snr_db": e6.FULL["snrs"],
            "r_per_class": e6.FULL["r_per_class"], "r_dev": e6.FULL["r_dev"],
            "r_select": e6.FULL["r_select"], "bootstrap_n": e6.BOOT_N,
            "bootstrap_unit": "utterance/realization cluster; pooled headline contrasts also seed-cluster bootstrap 1000",
            "betas": list(e6.BETAS), "methods": e6.MAIN_METHODS,
            "frft_available": backend_ok,
        },
        "data_version": "synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        "n_cells_done": len(done_keys), "n_cells_not_run": int(len(not_run)),
        "real_data_phase": "partial",
        "contract_compliance": {
            "shared_core": True, "same_split": True,
            "same_threshold_rule": True, "same_alpha_grid": True,
            "same_metric_implementation": True,
            "note": "v2: coverage completion + validated DFrFT-kurtosis backend "
                    "(self-check in frft_self_check.json). B_hat/sigma0 dev-only; "
                    "test never calibrated; no baseline weakened; unavailable "
                    "backend stays in the table with reason.",
        },
    })
    manifest.setdefault("run_meta", {})
    manifest["run_meta"].update({
        "n_cells_done": len(done_keys), "n_cells_not_run": int(len(not_run)),
        "seeds_done": seeds_done, "n_seeds_actual": len(seeds_done),
        "coverage": coverage, "frft_self_check": frft_check,
    })
    manifest_path.write_text(
        json.dumps(e6._sanitize_json(manifest), ensure_ascii=False, indent=2),
        encoding="utf-8")

    stats = dict(manifest.get("run_meta", {}))
    stats.update({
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
        "negative_controls_auc": summary["negative_controls_auc"],
        "frft_available": backend_ok, "frft_reason": frft_check.get("reason"),
        "ci_vs_kurtosis": summary["ci_vs_kurtosis"],
        "ci_vs_frft": summary["ci_vs_frft"],
        "ci_vs_kurtosis_clean": summary["ci_vs_kurtosis_clean"],
        "ci_vs_frft_clean": summary["ci_vs_frft_clean"],
        "seed_cluster_bootstrap": summary["seed_cluster_bootstrap"],
        "ceiling_split": summary["ceiling_split"],
        "success_line": summary["success_line"],
        "manifest": manifest,
    })
    (run_dir / "stats.json").write_text(
        json.dumps(e6._sanitize_json(stats), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")
    (run_dir / "summary.json").write_text(
        json.dumps(e6._sanitize_json(summary), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")
    df.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
    e6.build_per_seed(df).to_csv(run_dir / "per_seed.csv", index=False,
                                 encoding="utf-8")
    (run_dir / "results.json").write_text(
        json.dumps(e6._sanitize_json(df.to_dict("records")),
                   ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[assemble] done={len(done_keys)} not_run={len(not_run)} "
          f"verdict={summary['verdict']} winners={summary['winner_counts']}")
    return run_dir, summary, stats, manifest


if __name__ == "__main__":
    main()
