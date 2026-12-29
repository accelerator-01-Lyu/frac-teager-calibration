# -*- coding: utf-8 -*-
"""
E6 v2 full rerun (RERUN_PROTOCOL_v2.md).

Grid: 4 noises x 20 seeds (0..19) x 5 SNR = 400 cells. Methods:
alpha_D*, alpha_SNR*, fixed {0.5,1.0,1.5}, kurtosis order, FRFT-kurtosis order
(new numpy DFrFT backend, dfrft.py, self-checked at startup).

Old run ``run_partial_20261121_065904`` is preserved in place; no old number is
rewritten. Cells are checkpointed after every evaluation. The FRFT arm stays in
the table as ``unavailable`` if the backend self-check fails; it is never faked.

Time box: process_time budget (default 165 min, leaving assembly margin inside
the 180 min protocol box). Cells not finished before the deadline are recorded
``not-run (time-boxed)``; nothing is imputed.
"""
from __future__ import annotations

import datetime
import json
import math
import pathlib
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e6 as e6  # noqa: E402
import dfrft  # noqa: E402

CFG = e6.FULL
NOISES = CFG["noises"]
SNRS = CFG["snrs"]
SEEDS = CFG["seeds"]
SUPERSEDES = "run_partial_20261121_065904"
THEORY_V2_COMMIT = "n_eff(null_variance)=n/a; dfrft_kurtosis=self-checked"

# process_time budget (seconds); protocol box 180 min, leave 15 min assembly.
BUDGET_PROCESS = 165.0 * 60.0


# ---------------------------------------------------------------------------
# FRFT-kurtosis selector (dev pool, averaged curve, argmax on KUR_GRID)
# ---------------------------------------------------------------------------

def select_frft(kind: str, params: dict, seed: int, r_select: int,
                backend_ok: bool) -> dict:
    if not backend_ok:
        return {"available": False,
                "reason": "DFrFT backend self-check failed; see frft_self_check.json",
                "alpha": None, "kurtosis": None, "curve": None}
    v_n = e6.noise_variance(0.0)
    curves = []
    for r in range(r_select):
        n = e6.gen_noise(kind, params, e6._realization_seed(seed, "frft_dev", r),
                         variance=v_n)
        x1 = e6.gen_mixed(kind, params, n, 0.0)
        res = dfrft.frft_kurtosis_order(x1, grid=e6.KUR_GRID)
        curves.append(np.asarray(res["kurtosis_curve"], dtype=float))
    mean_curve = np.nanmean(np.vstack(curves), axis=0)
    k = int(np.nanargmax(mean_curve))
    return {"available": True, "alpha": float(e6.KUR_GRID[k]),
            "kurtosis": float(mean_curve[k]), "curve": mean_curve}


# ---------------------------------------------------------------------------
# Seed-cluster pooled bootstrap (cluster = realization seed; 1000 resamples)
# ---------------------------------------------------------------------------

def seed_cluster_bootstrap(paired: pd.DataFrame, contrast: str,
                           n_boot: int = e6.BOOT_N,
                           seed: int = e6.REAL_RNG) -> dict | None:
    g = paired[paired["contrast"] == contrast].dropna(subset=["diff"])
    if g.empty:
        return None
    rng = np.random.default_rng(seed)
    seeds = np.unique(g["seed"].values)
    by_seed = {s: g.loc[g["seed"] == s, "diff"].values for s in seeds}
    point = float(g["diff"].mean())
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(seeds, size=seeds.size, replace=True)
        vals = np.concatenate([by_seed[int(s)] for s in drawn])
        boots.append(float(np.mean(vals)))
    boots = np.asarray(boots, dtype=float)
    return {"point": point,
            "ci_low": float(np.nanpercentile(boots, 2.5)),
            "ci_high": float(np.nanpercentile(boots, 97.5)),
            "n_seeds": int(seeds.size), "n_cells": int(len(g)),
            "n_boot": int(boots.size)}


def ceiling_split(results: pd.DataFrame, paired: pd.DataFrame,
                  target: str, contrast: str, ceiling: float = 0.99) -> dict:
    """Split paired cells into ceiling (both arms AUC >= ceiling) / discriminating."""
    main = results[results["control_tag"] == "main"]
    auc = {(r.noise_kind, int(r.seed), float(r.snr_db), r.method): r.auc
           for r in main.itertuples()}
    paired = paired[paired["contrast"] == contrast]
    disc, ceil = [], []
    for r in paired.itertuples():
        a_d = auc.get((r.noise_kind, int(r.seed), float(r.snr_db), "Dstar"))
        a_t = auc.get((r.noise_kind, int(r.seed), float(r.snr_db), target))
        if a_d is not None and a_t is not None and \
                np.isfinite(a_d) and np.isfinite(a_t) and \
                a_d >= ceiling and a_t >= ceiling:
            ceil.append(r)
        else:
            disc.append(r)

    def _stat(rows):
        if not rows:
            return {"n_cells": 0}
        d = pd.DataFrame(rows)
        return {"n_cells": int(len(d)), "mean_diff": float(d["diff"].mean()),
                "ci_low_pooled": float(d["ci_low"].mean()),
                "ci_high_pooled": float(d["ci_high"].mean()),
                "frac_diff_gt_0": float(np.mean(d["diff"] > 0))}

    return {"ceiling": _stat(ceil), "discriminating": _stat(disc)}


def checkpoint(out_dir: pathlib.Path, rows: list, paired: list):
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "results.csv", index=False, encoding="utf-8")
    if not df.empty:
        e6.build_per_seed(df).to_csv(out_dir / "per_seed.csv", index=False,
                                     encoding="utf-8")
    pd.DataFrame(paired).to_csv(out_dir / "paired_diffs.csv", index=False,
                                encoding="utf-8")


def main():
    t_start_wall = time.time()
    t_start_cpu = time.process_time()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = HERE / f"run_v2_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- FRFT backend self-check (once) -------------------------------------
    frft_check = dfrft.self_check(n=e6.N_WIN, seed=e6.REAL_RNG)
    backend_ok = bool(frft_check["passed"])
    (out_dir / "frft_self_check.json").write_text(
        json.dumps(e6._sanitize_json(frft_check), ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"[v2] DFrFT self-check passed={backend_ok} "
          f"reason={frft_check['reason']}", flush=True)

    # --- Selectors per noise -------------------------------------------------
    orders, kur, frft = {}, {}, {}
    for kind in NOISES:
        params = e6.NOISE_PARAMS[kind]
        orders[kind] = e6.select_orders(kind, params)
        kur[kind] = e6.select_kurtosis(kind, params, SEEDS[0], CFG["r_select"])
        frft[kind] = select_frft(kind, params, SEEDS[0], CFG["r_select"],
                                 backend_ok)
        print(f"[v2] {kind}: D*={orders[kind]['alpha_d']:.2f} "
              f"SNR*={orders[kind]['alpha_snr']:.2f} "
              f"kur={kur[kind]['alpha']:.2f} "
              f"frft={frft[kind].get('alpha')}", flush=True)

    rows, paired = [], []
    done, skipped = [], []
    deadline_cpu = t_start_cpu + BUDGET_PROCESS
    n_cells = len(NOISES) * len(SEEDS) * len(SNRS)
    cell_idx = 0

    for kind in NOISES:
        params = e6.NOISE_PARAMS[kind]
        for seed in SEEDS:
            for snr in SNRS:
                cell_idx += 1
                if time.process_time() > deadline_cpu:
                    skipped.append((kind, seed, snr))
                    continue
                cell = e6.evaluate_cell(kind, params, seed, snr, orders[kind],
                                        kur[kind], frft[kind],
                                        CFG["r_per_class"], CFG["r_dev"])
                rows.extend(cell["rows"])
                paired.extend(cell["paired"])
                done.append((kind, seed, snr))
                checkpoint(out_dir, rows, paired)
                if cell_idx % 10 == 0 or cell_idx == n_cells:
                    el = time.process_time() - t_start_cpu
                    print(f"[v2] {kind} seed={seed} snr={snr} "
                          f"cell={cell_idx}/{n_cells} cpu={el:.0f}s "
                          f"rows={len(rows)}", flush=True)
        # negative controls once per noise: seed 0, lowest SNR
        if time.process_time() <= deadline_cpu:
            ctrl = e6.negative_controls(kind, params, orders[kind], kur[kind],
                                        frft[kind], SEEDS[0], min(SNRS),
                                        CFG["r_per_class"], CFG["r_dev"])
            rows.extend(ctrl)
            checkpoint(out_dir, rows, paired)
        # sweep once per noise: seed 0, lowest SNR
        if time.process_time() <= deadline_cpu:
            sweep = e6.auc_sweep(kind, params, SEEDS[0], min(SNRS),
                                 CFG["r_per_class"], CFG["r_dev"])
            pd.DataFrame(sweep).to_csv(out_dir / "auc_sweep.csv",
                                       mode="a", index=False,
                                       header=not (out_dir / "auc_sweep.csv").exists(),
                                       encoding="utf-8")

    # --- Persist selector tables --------------------------------------------
    order_df = pd.DataFrame([{
        "noise_kind": k,
        "alpha_D*": v["alpha_d"], "alpha_SNR*": v["alpha_snr"],
        "alpha_kurtosis": kur[k]["alpha"],
        "alpha_frft": (frft[k]["alpha"] if frft[k]["available"] else None),
        "delta_alpha_D_minus_SNR": round(v["alpha_d"] - v["alpha_snr"], 4),
    } for k, v in orders.items()])
    order_df.to_csv(out_dir / "orders.csv", index=False, encoding="utf-8")

    done_df = pd.DataFrame(done, columns=["noise_kind", "seed", "snr_db"])
    done_df.to_csv(out_dir / "cells_done.csv", index=False, encoding="utf-8")
    skipped_df = pd.DataFrame(skipped, columns=["noise_kind", "seed", "snr_db"])
    skipped_df.to_csv(out_dir / "cells_skipped.csv", index=False, encoding="utf-8")

    # --- Assemble summary ----------------------------------------------------
    df = pd.DataFrame(rows)
    paired_df = pd.DataFrame(paired)
    holm = e6.holm_contrasts(paired_df)

    frft_global = {"available": backend_ok,
                   "reason": None if backend_ok else frft_check["reason"]}
    if backend_ok:
        # per-noise FRFT orders recorded in orders.csv; pooled arm availability
        # is global for the summary contrast.
        frft_global["alpha"] = float(np.nanmean(
            [f["alpha"] for f in frft.values() if f["available"]]))

    summary = e6.summarize(df, paired_df, holm, orders, kur, frft_global, CFG)

    # Seed-cluster pooled bootstrap for the two headline contrasts.
    summary["seed_cluster_bootstrap"] = {
        "Dstar_minus_kurtosis": seed_cluster_bootstrap(paired_df, "Dstar_minus_kurtosis"),
        "Dstar_minus_SNRstar": seed_cluster_bootstrap(paired_df, "Dstar_minus_SNRstar"),
        "Dstar_minus_frft": seed_cluster_bootstrap(paired_df, "Dstar_minus_frft"),
    }
    # Ceiling / discriminating split at cell level for headline contrasts.
    summary["ceiling_split"] = {
        "Dstar_minus_kurtosis": ceiling_split(df, paired_df, "kurtosis",
                                              "Dstar_minus_kurtosis"),
        "Dstar_minus_frft": ceiling_split(df, paired_df, "frft_kurtosis",
                                          "Dstar_minus_frft"),
    }

    if summary.get("per_condition"):
        pd.DataFrame(summary["per_condition"]).to_csv(
            out_dir / "per_condition.csv", index=False, encoding="utf-8")
    pd.DataFrame(holm).to_csv(out_dir / "holm.csv", index=False, encoding="utf-8")

    # Plots
    try:
        sweep_path = out_dir / "auc_sweep.csv"
        if sweep_path.exists() and sweep_path.stat().st_size > 2:
            sweep = pd.read_csv(sweep_path)
            e6.plot_auc_vs_alpha(out_dir, sweep, orders, kur, NOISES)
        e6.plot_method_bars(out_dir, df, NOISES)
    except Exception as exc:  # noqa: BLE001
        print("plot skipped:", exc, flush=True)

    # Full pre-registered grid vs actually-run cells.
    full_grid = pd.MultiIndex.from_product(
        [NOISES, SEEDS, SNRS],
        names=["noise_kind", "seed", "snr_db"]).to_frame(index=False)
    done_keys = set(zip(done_df["noise_kind"], done_df["seed"], done_df["snr_db"]))
    not_run = full_grid[~full_grid.apply(
        lambda r: (r["noise_kind"], int(r["seed"]), float(r["snr_db"])) in done_keys,
        axis=1)]
    not_run["status"] = "not-run (time-boxed)"
    not_run.to_csv(out_dir / "not_run.csv", index=False, encoding="utf-8")

    seeds_done = sorted({s for _, s, _ in done_keys})
    coverage = {}
    for kind in NOISES:
        ks = [(s, sn) for (k, s, sn) in done_keys if k == kind]
        coverage[kind] = {"n_seeds": len({s for s, _ in ks}),
                          "seeds": sorted({s for s, _ in ks}),
                          "n_cells": len(ks)}

    t_finish_wall = time.time()
    t_finish_cpu = time.process_time()
    meta = {
        "mode": "v2-full",
        "protocol_version": "v2",
        "supersedes": SUPERSEDES,
        "theory_v2_commit": THEORY_V2_COMMIT,
        "started_wall": datetime.datetime.fromtimestamp(t_start_wall).isoformat(),
        "finished_wall": datetime.datetime.fromtimestamp(t_finish_wall).isoformat(),
        "cpu_seconds": t_finish_cpu - t_start_cpu,
        "wall_seconds": t_finish_wall - t_start_wall,
        "budget_process_seconds": BUDGET_PROCESS,
        "n_cells_done": len(done_keys),
        "n_cells_not_run": int(len(not_run)),
        "seeds_done": seeds_done,
        "n_seeds_actual": len(seeds_done),
        "noises": NOISES, "snrs": SNRS,
        "r_per_class": CFG["r_per_class"], "r_dev": CFG["r_dev"],
        "r_select": CFG["r_select"],
        "frft_self_check": frft_check,
    }

    manifest = {
        "schema_version": "1.0",
        "experiment": "E6",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "command": "run_e6_v2.py (v2 full rerun)",
        "protocol_version": "v2",
        "supersedes": SUPERSEDES,
        "theory_v2_commit": THEORY_V2_COMMIT,
        "params": {
            "mode": "v2-full",
            "fs": e6.FS, "f_s_hz": e6.F_S_HZ, "a_s": e6.A_S,
            "n_win_samples": e6.N_WIN,
            "window_ms": round(e6.N_WIN / e6.FS * 1000, 3),
            "edge_frac": e6.EDGE_FRAC, "n_periods": e6.N_PERIODS,
            "alpha_grid": "[0,1.5] step 0.01 (core.alpha_grid)",
            "seeds_pre_registered": SEEDS,
            "n_seeds_pre_registered": len(SEEDS),
            "n_seeds": len(SEEDS),
            "n_seeds_actual": len(seeds_done),
            "seeds_done": seeds_done,
            "coverage": coverage,
            "seed_expansion": e6.SEED_EXPANSION,
            "noises": NOISES, "snr_db": SNRS,
            "r_per_class": CFG["r_per_class"], "r_dev": CFG["r_dev"],
            "r_select": CFG["r_select"],
            "bootstrap_n": e6.BOOT_N,
            "bootstrap_unit": "utterance/realization cluster; pooled headline contrasts also seed-cluster bootstrap 1000",
            "betas": list(e6.BETAS),
            "signal": "pure tone a cos(2 pi f_s t)",
            "noise_families": list(e6.NOISE_PARAMS.keys()),
            "methods": e6.MAIN_METHODS,
            "frft_available": backend_ok,
        },
        "data_version": "synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        "n_cells_done": len(done_keys),
        "n_cells_not_run": int(len(not_run)),
        "real_data_phase": "partial",
        "contract_compliance": {
            "shared_core": True, "same_split": True,
            "same_threshold_rule": True, "same_alpha_grid": True,
            "same_metric_implementation": True,
            "note": "v2: coverage completion + validated DFrFT-kurtosis backend "
                    "(self-check recorded in frft_self_check.json). B_hat/sigma0 "
                    "estimated on dev noise-only; test never calibrated; no baseline "
                    "weakened; unavailable backend stays in the table with reason.",
        },
        "run_meta": meta,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(e6._sanitize_json(manifest), ensure_ascii=False, indent=2),
        encoding="utf-8")

    (out_dir / "results.json").write_text(
        json.dumps(e6._sanitize_json(df.to_dict("records")),
                   ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(e6._sanitize_json(summary), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")

    stats = dict(meta)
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
        "frft_available": backend_ok,
        "frft_reason": frft_check["reason"],
        "ci_vs_kurtosis": summary["ci_vs_kurtosis"],
        "ci_vs_frft": summary["ci_vs_frft"],
        "ci_vs_kurtosis_clean": summary["ci_vs_kurtosis_clean"],
        "seed_cluster_bootstrap": summary["seed_cluster_bootstrap"],
        "ceiling_split": summary["ceiling_split"],
        "success_line": summary["success_line"],
        "manifest": manifest,
    })
    (out_dir / "stats.json").write_text(
        json.dumps(e6._sanitize_json(stats), ensure_ascii=False, indent=2,
                   default=str), encoding="utf-8")

    print(f"[v2] done={len(done_keys)} not_run={len(not_run)} "
          f"cpu={t_finish_cpu - t_start_cpu:.0f}s wall={t_finish_wall - t_start_wall:.0f}s",
          flush=True)
    print(f"[v2] verdict={summary['verdict']} winners={summary['winner_counts']}",
          flush=True)
    print(str(out_dir))


if __name__ == "__main__":
    main()
