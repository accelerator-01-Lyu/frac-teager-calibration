# -*- coding: utf-8 -*-
"""
E0 synthetic theory self-check — pilot / full runner.

Usage:
    python run_e0.py pilot     # seeds 0-4, white/butterworth, tone (gate check)
    python run_e0.py full      # seeds 0-19, 4 noises, tone + amfm

Boundaries (EXPERIMENT_CONTRACT.md):
- imports experiments/common only; writes under experiments/E0/
- B_hat / sigma0_hat come from dev null only; test realizations never calibrate
- two empirical alpha localizations are reported side by side:
    * frame-level AUC argmax  : deployed frame-mean detector (literal gate)
    * MC-instantaneous D argmax: theory口径 (§2.6 instantaneous working
      variance, DT1/DT5). Frame aggregation changes the high-alpha variance
      shape; that shift is a documented scope boundary, not relabeled a pass.
- seed expansion 10->20 is pre-registered (contract §5 item 7): no seed
  deletion, replacement, or cherry-picking.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import time

import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import e0_harness as H
from common import smfteo_core as core, baselines, metrics, io_utils

E0_DIR = pathlib.Path(__file__).resolve().parent
DATA_VERSION = ("synth-16k-N1024-edge20pct-carrier312.5Hz-bin20-SNR0dB-"
                "bands-v2")

GATE_ALPHA_ERR = 0.05
GATE_GAIN = 0.02
GATE_VAR_REL = 0.10


def _now() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _baseline_auc(null_scores, h1_scores) -> float:
    labels = np.concatenate([np.ones(len(h1_scores)),
                             np.zeros(len(null_scores))])
    scores = np.concatenate([h1_scores, null_scores])
    return metrics.auc_rank(scores, labels)


def _plateau_run(auc: np.ndarray) -> int:
    diffs = np.abs(np.diff(auc))
    run, best = 1, 1
    for d in diffs:
        run = run + 1 if d < 1e-3 else 1
        best = max(best, run)
    return best


def _inst_var(cell_or_list) -> np.ndarray:
    if isinstance(cell_or_list, list):
        inst_sum = np.sum([c["inst_sum"] for c in cell_or_list], axis=0)
        inst_sq = np.sum([c["inst_sq"] for c in cell_or_list], axis=0)
        inst_n = sum(c["inst_n"] for c in cell_or_list)
    else:
        inst_sum, inst_sq, inst_n = (cell_or_list["inst_sum"],
                                     cell_or_list["inst_sq"],
                                     cell_or_list["inst_n"])
    var = inst_sq / inst_n - (inst_sum / inst_n) ** 2
    return np.maximum(var, 1e-30), inst_n


def _inst_deflection(Z_null, Z_h1, inst_var: np.ndarray) -> np.ndarray:
    mu = Z_h1.mean(axis=0) - Z_null.mean(axis=0)
    return mu / np.sqrt(inst_var)


def run(mode: str) -> dict:
    t_start = time.perf_counter()
    run_id = f"run_{_now()}"
    out_dir = E0_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    if mode == "pilot":
        seeds = list(core.SYNTH_SEEDS[:5])
        noises = ["white", "butterworth"]
        signals = ["tone"]
        counts = H.COUNT_PILOT
    else:
        seeds = list(core.SYNTH_SEEDS)
        noises = list(H.NOISE_KINDS)
        signals = list(H.SIGNAL_KINDS)
        counts = H.COUNT_FULL

    ma, m2 = H.build_multipliers(H.N_FRAME)
    theory = {k: H.theory_curves(k) for k in noises}
    s2_fft = {k: H.build_design_s2_fft(k, H.N_FRAME) for k in noises}

    rows = []
    per_seed = []
    pooled_summary = []
    cells_by_group: dict[tuple, list] = {}

    for kind in noises:
        for signal in signals:
            cell_list = []
            for seed in seeds:
                cell = H.generate_cell(kind, signal, seed, counts, ma, m2,
                                       s2_fft[kind])
                cell["metrics"] = H.cell_alpha_metrics(cell["Z_null"],
                                                       cell["Z_h1"])
                cell_list.append(cell)

                # per-seed record (frame-level AUC localization + MC-inst D)
                rec = _per_seed_record(kind, signal, seed, cell, theory[kind])
                per_seed.append(rec)

                for j, a in enumerate(H.GRID):
                    rows.append(_row(run_id, mode, kind, signal, seed, a,
                                     cell, cell["metrics"], theory[kind], j))
            cells_by_group[(kind, signal)] = cell_list

            # ---- pooled across seeds (primary gate curve) -----------------
            ZN = np.vstack([c["Z_null"] for c in cell_list])
            ZH = np.vstack([c["Z_h1"] for c in cell_list])
            pooled = H.pooled_metrics(
                [c["Z_null"] for c in cell_list],
                [c["Z_h1"] for c in cell_list])
            var_mc, inst_n = _inst_var(cell_list)
            D_inst = _inst_deflection(ZN, ZH, var_mc)

            for j, a in enumerate(H.GRID):
                rows.append(_row(run_id, mode, kind, signal, "pooled", a,
                                 {"Z_null": ZN, "Z_h1": ZH}, pooled,
                                 theory[kind], j, var_mc=var_mc))

            summ = _summarize(kind, signal, cell_list, pooled, D_inst,
                              var_mc, inst_n, per_seed, theory[kind],
                              mode, run_id)
            pooled_summary.append(summ)

    # ---- controls: label shuffle + random alpha (pooled, tone primary) ----
    controls = _controls(cells_by_group, theory)

    # ---- bootstrap CIs on pooled gain at alpha_D* vs alpha=1 --------------
    bootstrap = _bootstrap(cells_by_group, theory)

    elapsed = time.perf_counter() - t_start

    # ---- gate evaluation --------------------------------------------------
    gates = _evaluate_gates(pooled_summary, mode)

    payload = {
        "run_id": run_id, "mode": mode, "data_version": DATA_VERSION,
        "elapsed_s": elapsed, "config": {
            "fs": H.FS, "n_frame": H.N_FRAME, "dt": H.DT,
            "edge_frac": H.EDGE_FRAC, "f_s_hz": H.F_S_HZ,
            "omega_s": H.OMEGA_S, "a_s": H.A_S, "snr_db": H.SNR_DB,
            "alpha_grid": [float(x) for x in H.GRID],
            "seeds": seeds, "n_seeds": len(seeds),
            "noises": noises, "signals": signals,
            "counts": counts, "noise_params": H.NOISE_PARAMS,
        },
        "pooled_summary": pooled_summary,
        "per_seed": per_seed,
        "controls": controls, "bootstrap": bootstrap, "gates": gates,
    }

    # ---- write artifacts --------------------------------------------------
    params = payload["config"]
    contract = {
        "shared_core_used": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": ("B_hat/sigma0_hat estimated from dev null only; test never "
                 "calibrates. Operator/multiplier/bias/grid/metrics imported "
                 "from experiments/common."),
    }
    n_real = sum(c["n_dev"] + c["n_null"] + c["n_h1"]
                 for grp in cells_by_group.values() for c in grp)
    duration_h = n_real * H.N_FRAME / H.FS / 3600.0
    extra = {
        "n_utterances": n_real,
        "n_speakers": 0,
        "n_noise_types": len(noises),
        "duration_hours": duration_h,
        "split": {"dev_null": counts["dev_null"],
                  "test_null": counts["test_null"],
                  "test_h1": counts["test_h1"],
                  "unit": "synthetic realizations per (noise,signal,seed)"},
        "seed_expansion": "10->20, pre-registered",
        "n_seeds": len(seeds),
        "controls": controls, "bootstrap": bootstrap, "gates": gates,
        "pooled_summary": pooled_summary,
        "per_seed": per_seed,
    }
    io_utils.write_results(out_dir, "E0", rows, params, DATA_VERSION,
                           contract, extra=extra)
    # top-level manifest fields per contract §5 item 3
    mpath = out_dir / "manifest.json"
    with open(mpath, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    manifest["seed_expansion"] = "10->20, pre-registered"
    manifest["n_seeds"] = len(seeds)
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, default=str)

    # per_seed.csv (contract §5 item 2): full grid of seed x noise x signal
    import csv
    ps_path = out_dir / "per_seed.csv"
    cols = ["seed", "noise_type", "signal_type", "alpha_pred",
            "alpha_emp_peak", "abs_diff", "auc_pred", "auc_alpha1",
            "auc_peak", "grid_edge", "plateau", "verdict",
            "alpha_emp_Dinst", "abs_diff_Dinst"]
    with open(ps_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in per_seed:
            w.writerow({k: r[k] for k in cols})
    # also copy a root-level snapshot for the hand-off
    with open(E0_DIR / "per_seed.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in per_seed:
            w.writerow({k: r[k] for k in cols})

    with open(out_dir / "curves.json", "w", encoding="utf-8") as f:
        json.dump({k: {"alpha_D_star": v["alpha_D_star"],
                       "alpha_SNR_star": v["alpha_SNR_star"],
                       "grid": list(map(float, v["grid"])),
                       "D": list(map(float, v["D"])),
                       "auc_th": list(map(float, v["auc_th"])),
                       "B": list(map(float, v["B"])),
                       "var_work": list(map(float, v["var_work"]))}
                   for k, v in theory.items()},
                  f, indent=2, ensure_ascii=False)

    _plot(out_dir, pooled_summary, theory, mode)
    payload["out_dir"] = str(out_dir)
    return payload


def _per_seed_record(kind, signal, seed, cell, th) -> dict:
    m = cell["metrics"]
    grid = H.GRID
    auc = m["auc"]
    i_emp = int(np.nanargmax(auc))
    i_d = H.index_of_alpha(th["alpha_D_star"])
    i_1 = H.index_of_alpha(1.0)
    var_inst, _ = _inst_var(cell)
    D_inst = _inst_deflection(cell["Z_null"], cell["Z_h1"], var_inst)
    i_inst = int(np.nanargmax(D_inst))
    diff = abs(float(grid[i_emp] - th["alpha_D_star"]))
    diff_inst = abs(float(grid[i_inst] - th["alpha_D_star"]))
    plateau = bool(_plateau_run(auc) >= 5)
    edge = bool(grid[i_emp] in (0.0, 1.5))
    gain = float(auc[i_emp] - auc[i_1])
    verdict = "PASS" if (diff <= GATE_ALPHA_ERR and gain >= GATE_GAIN) \
        else "FAIL"
    return {
        "seed": seed, "noise_type": kind, "signal_type": signal,
        "alpha_pred": float(th["alpha_D_star"]),
        "alpha_emp_peak": float(grid[i_emp]),
        "abs_diff": float(diff),
        "auc_pred": float(auc[i_d]),
        "auc_alpha1": float(auc[i_1]),
        "auc_peak": float(auc[i_emp]),
        "grid_edge": edge, "plateau": plateau, "verdict": verdict,
        "alpha_emp_Dinst": float(grid[i_inst]),
        "abs_diff_Dinst": float(diff_inst),
    }


def _row(run_id, mode, kind, signal, seed, alpha, cell, metrics, th, j,
         var_mc=None) -> dict:
    var_work = float(th["var_work"][j])
    if var_mc is not None:
        vm = float(var_mc[j])
        rel = abs(vm - var_work) / vm if vm > 1e-30 else float("nan")
    else:
        vm = float("nan")
        rel = float("nan")
    b_hat = float(cell["B_hat"][j]) if "B_hat" in cell else float("nan")
    return {
        "run_id": run_id, "mode": mode, "kind": kind, "signal": signal,
        "seed": str(seed), "alpha": float(alpha),
        "auc": float(metrics["auc"][j]),
        "eer": float(metrics["eer"][j]),
        "pd05": float(metrics["pd05"][j]),
        "pd01": float(metrics["pd01"][j]),
        "dprime": float(metrics["dprime"][j]),
        "D_emp": float(metrics["D_emp"][j]),
        "D_th": float(th["D"][j]),
        "auc_th": float(th["auc_th"][j]),
        "B_hat": b_hat,
        "B_oracle": float(th["B"][j]),
        "var_mc_inst": vm, "var_work": var_work, "var_rel_err": rel,
    }


def _ci95(x: np.ndarray) -> tuple[float, float, float, float]:
    x = x[np.isfinite(x)]
    n = x.size
    if n == 0:
        return float("nan"), float("nan"), float("nan"), float("nan")
    mean = float(np.mean(x))
    sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
    if n > 1:
        tcrit = stats.t.ppf(0.975, n - 1)
        half = tcrit * sd / np.sqrt(n)
    else:
        half = 0.0
    return mean, sd, mean - half, mean + half


def _summarize(kind, signal, cell_list, pooled, D_inst, var_mc, inst_n,
               per_seed, th, mode, run_id) -> dict:
    grid = H.GRID
    auc = pooled["auc"]
    i_emp = int(np.nanargmax(auc))
    i_dstar = H.index_of_alpha(th["alpha_D_star"])
    i_1 = H.index_of_alpha(1.0)
    i_snr = H.index_of_alpha(th["alpha_SNR_star"])
    i_inst = int(np.nanargmax(D_inst))

    # variance calibration: primary mask alpha >= 0.10; full grid reported too
    mask = grid >= 0.10
    rel = np.abs(var_mc[mask] - th["var_work"][mask]) / np.maximum(
        var_mc[mask], 1e-30)
    rel_all = np.abs(var_mc - th["var_work"]) / np.maximum(var_mc, 1e-30)

    en_null = np.concatenate([c["energy_null"] for c in cell_list])
    en_h1 = np.concatenate([c["energy_h1"] for c in cell_list])
    gl_null = np.concatenate([c["glrt_null"] for c in cell_list])
    gl_h1 = np.concatenate([c["glrt_h1"] for c in cell_list])
    ZN = np.vstack([c["Z_null"] for c in cell_list])
    ZH = np.vstack([c["Z_h1"] for c in cell_list])
    base = {
        "energy_auc": _baseline_auc(en_null, en_h1),
        "glrt_auc": _baseline_auc(gl_null, gl_h1),
        "teo_a1_auc": float(auc[i_1]),
        "fixed_0.5_auc": float(auc[H.index_of_alpha(0.5)]),
        "fixed_1.5_auc": float(auc[H.index_of_alpha(1.5)]),
        "alpha_snr_star_auc": float(auc[i_snr]),
        "alpha_d_star_auc": float(auc[i_dstar]),
    }
    i_d_th = int(np.nanargmax(th["D"]))
    i_auc_th = int(np.nanargmax(th["auc_th"]))
    i_d_emp = int(np.nanargmax(pooled["D_emp"]))

    diffs = np.abs(np.diff(auc))
    plateau_run, max_run = 1, 1
    for d in diffs:
        plateau_run = plateau_run + 1 if d < 1e-3 else 1
        max_run = max(max_run, plateau_run)
    plateau = bool(max_run >= 5)
    boundary = bool(grid[i_emp] in (0.0, 1.5))

    # per-seed aggregate statistics
    seed_recs = [r for r in per_seed
                 if r["noise_type"] == kind and r["signal_type"] == signal]
    diffs_seed = np.array([r["abs_diff"] for r in seed_recs])
    diffs_inst = np.array([r["abs_diff_Dinst"] for r in seed_recs])
    diff_mean, diff_sd, diff_lo, diff_hi = _ci95(diffs_seed)
    dinst_mean, dinst_sd, dinst_lo, dinst_hi = _ci95(diffs_inst)
    n_consistent = int(np.sum(diffs_seed <= GATE_ALPHA_ERR))
    n_consistent_inst = int(np.sum(diffs_inst <= GATE_ALPHA_ERR))

    return {
        "kind": kind, "signal": signal,
        "n_seeds": len(seed_recs),
        "n_null": int(ZN.shape[0]), "n_h1": int(ZH.shape[0]),
        "alpha_D_star_pred": float(th["alpha_D_star"]),
        "alpha_SNR_star_pred": float(th["alpha_SNR_star"]),
        # frame-level deployed detector
        "alpha_emp_auc": float(grid[i_emp]),
        "alpha_emp_D": float(grid[i_d_emp]),
        "argmax_err_vs_Dstar": float(abs(grid[i_emp] - th["alpha_D_star"])),
        # MC-instantaneous theory口径
        "alpha_emp_Dinst": float(grid[i_inst]),
        "argmax_err_Dinst_vs_Dstar": float(abs(
            grid[i_inst] - th["alpha_D_star"])),
        "alpha_D_th": float(grid[i_d_th]),
        "alpha_auc_th": float(grid[i_auc_th]),
        "peak_auc": float(auc[i_emp]),
        "auc_at_a1": float(auc[i_1]),
        "auc_at_Dstar": float(auc[i_dstar]),
        "peak_gain_over_a1": float(auc[i_emp] - auc[i_1]),
        "D_emp_at_Dstar": float(pooled["D_emp"][i_dstar]),
        "D_th_at_Dstar": float(th["D"][i_dstar]),
        "var_mc_inst_n_samples": int(inst_n),
        "var_rel_err_mean": float(np.nanmean(rel)),
        "var_rel_err_median": float(np.nanmedian(rel)),
        "var_rel_err_max": float(np.nanmax(rel)),
        "var_rel_err_mean_fullgrid": float(np.nanmean(rel_all)),
        "var_rel_err_median_fullgrid": float(np.nanmedian(rel_all)),
        "plateau_ge5": plateau, "plateau_max_run": int(max_run),
        "boundary_hit": boundary,
        "dt1_D_auc_share_th": bool(abs(grid[i_d_th] - grid[i_auc_th])
                                   <= grid[1] - grid[0]),
        "dt5_D_auc_share_emp": bool(abs(grid[i_d_emp] - grid[i_emp])
                                    <= grid[1] - grid[0]),
        "dt2_Dstar_neq_SNRstar": bool(abs(th["alpha_D_star"]
                                          - th["alpha_SNR_star"]) > 1e-9),
        "seed_diff_mean": diff_mean, "seed_diff_sd": diff_sd,
        "seed_diff_ci95": [diff_lo, diff_hi],
        "seed_diff_Dinst_mean": dinst_mean, "seed_diff_Dinst_sd": dinst_sd,
        "seed_diff_Dinst_ci95": [dinst_lo, dinst_hi],
        "seed_consistent_le0.05": n_consistent,
        "seed_consistent_Dinst_le0.05": n_consistent_inst,
        "baselines": base,
        "auc_curve": [float(x) for x in auc],
        "D_emp_curve": [float(x) for x in pooled["D_emp"]],
        "D_inst_curve": [float(x) for x in D_inst],
        "eer_curve": [float(x) for x in pooled["eer"]],
    }


def _controls(cells_by_group, theory) -> dict:
    rng = np.random.default_rng(core.REAL_RNG_SEED)
    shuffle_aucs, random_alpha_aucs = [], []
    for (kind, signal), cell_list in cells_by_group.items():
        ZN = np.vstack([c["Z_null"] for c in cell_list])
        ZH = np.vstack([c["Z_h1"] for c in cell_list])
        i_d = H.index_of_alpha(theory[kind]["alpha_D_star"])
        scores = np.concatenate([ZH[:, i_d], ZN[:, i_d]])
        labels = np.concatenate([np.ones(ZH.shape[0]),
                                 np.zeros(ZN.shape[0])])
        for _ in range(50):
            perm = rng.permutation(labels.size)
            shuffle_aucs.append(metrics.auc_rank(scores, labels[perm]))
        n0, n1 = ZN.shape[0], ZH.shape[0]
        ridx0 = rng.integers(0, H.GRID.size, size=n0)
        ridx1 = rng.integers(0, H.GRID.size, size=n1)
        rand_scores = np.concatenate([ZH[np.arange(n1), ridx1],
                                      ZN[np.arange(n0), ridx0]])
        random_alpha_aucs.append(metrics.auc_rank(rand_scores, labels))
    return {
        "label_shuffle_auc_mean": float(np.mean(shuffle_aucs)),
        "label_shuffle_auc_sd": float(np.std(shuffle_aucs, ddof=1)),
        "random_alpha_auc": float(np.mean(random_alpha_aucs)),
    }


def _bootstrap(cells_by_group, theory) -> list:
    out = []
    for (kind, signal), cell_list in cells_by_group.items():
        ZN = np.vstack([c["Z_null"] for c in cell_list])
        ZH = np.vstack([c["Z_h1"] for c in cell_list])
        i_d = H.index_of_alpha(theory[kind]["alpha_D_star"])
        i_1 = H.index_of_alpha(1.0)
        scores = np.vstack([ZH, ZN])
        labels = np.concatenate([np.ones(ZH.shape[0]),
                                 np.zeros(ZN.shape[0])])
        clusters = np.arange(labels.size)

        def _auc_at(j):
            def fn(s, y):
                return metrics.auc_rank(s[:, j], y)
            return fn

        b_d = metrics.cluster_bootstrap(labels, scores, clusters,
                                        stat_fn=_auc_at(i_d),
                                        seed=core.REAL_RNG_SEED)
        b_1 = metrics.cluster_bootstrap(labels, scores, clusters,
                                        stat_fn=_auc_at(i_1),
                                        seed=core.REAL_RNG_SEED)
        gain_boot = b_d["boot"] - b_1["boot"]
        out.append({
            "kind": kind, "signal": signal,
            "auc_Dstar_point": b_d["point"],
            "auc_Dstar_ci": [b_d["ci_low"], b_d["ci_high"]],
            "auc_a1_point": b_1["point"],
            "auc_a1_ci": [b_1["ci_low"], b_1["ci_high"]],
            "gain_point": float(b_d["point"] - b_1["point"]),
            "gain_ci": [float(np.nanpercentile(gain_boot, 2.5)),
                        float(np.nanpercentile(gain_boot, 97.5))],
            "n_clusters": b_d["n_clusters"],
        })
    return out


def _evaluate_gates(summary: list, mode: str) -> dict:
    per_cell = []
    gate_frame, gate_inst, gate_gain, gate_var = [], [], [], []
    for s in summary:
        ok_err_frame = s["argmax_err_vs_Dstar"] <= GATE_ALPHA_ERR
        ok_err_inst = s["argmax_err_Dinst_vs_Dstar"] <= GATE_ALPHA_ERR
        ok_gain = s["peak_gain_over_a1"] >= GATE_GAIN
        ok_var = s["var_rel_err_mean"] <= GATE_VAR_REL
        gate_frame.append(ok_err_frame)
        gate_inst.append(ok_err_inst)
        gate_gain.append(ok_gain)
        gate_var.append(ok_var)
        per_cell.append({
            "kind": s["kind"], "signal": s["signal"],
            "err_le_0.05_frame": ok_err_frame,
            "err_le_0.05_Dinst": ok_err_inst,
            "gain_ge_0.02": ok_gain,
            "var_rel_err_le_10pct": ok_var,
        })
    overall_frame = bool(all(gate_frame) and all(gate_gain)
                         and all(gate_var))
    overall_inst = bool(all(gate_inst) and all(gate_gain) and all(gate_var))
    return {
        "mode": mode,
        "thresholds": {"alpha_err": GATE_ALPHA_ERR,
                       "auc_gain": GATE_GAIN,
                       "var_rel_err": GATE_VAR_REL},
        "per_cell": per_cell,
        "PASS_frame_level": overall_frame,
        "PASS_instantaneous_theory_calibration": overall_inst,
        "note": ("frame-level gate judges the deployed frame-mean detector; "
                 "instantaneous gate judges the §2.6 working-variance theory "
                 "on its own MC口径. A split outcome is reported, not merged."),
    }


def _plot(out_dir, summary, theory, mode):
    kinds = sorted({s["kind"] for s in summary})
    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4),
                             squeeze=False)
    for ax, kind in zip(axes[0], kinds):
        for s in [x for x in summary if x["kind"] == kind]:
            ax.plot(H.GRID, s["auc_curve"], "-", lw=1.6,
                    label=f"emp {s['signal']}")
        th = theory[kind]
        ax.plot(H.GRID, th["auc_th"], "--", lw=1.2, color="gray",
                label="theory AUC")
        ax.axvline(th["alpha_D_star"], color="C3", ls=":",
                   label=f"α_D*={th['alpha_D_star']:.2f}")
        ax.axvline(1.0, color="k", ls=":", alpha=0.5, label="α=1")
        ax.set_title(kind)
        ax.set_xlabel("α")
        ax.set_ylabel("AUC")
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_alpha_auc.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, len(kinds), figsize=(5 * len(kinds), 4),
                             squeeze=False)
    for ax, kind in zip(axes[0], kinds):
        for s in [x for x in summary if x["kind"] == kind]:
            ax.plot(H.GRID, s["D_emp_curve"], "-", lw=1.4,
                    label=f"frame D {s['signal']}")
            ax.plot(H.GRID, s["D_inst_curve"], "--", lw=1.2,
                    label=f"MC-inst D {s['signal']}")
        th = theory[kind]
        ax.plot(H.GRID, th["D"], ":", lw=1.2, color="gray",
                label="theory D")
        ax.set_title(kind)
        ax.set_xlabel("α")
        ax.set_ylabel("deflection D")
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "fig_alpha_deflection.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 6))
    for s in summary:
        ax.scatter(s["alpha_D_star_pred"], s["alpha_emp_auc"], s=60,
                   color="C0", label="frame AUC" if s is summary[0] else None)
        ax.scatter(s["alpha_D_star_pred"], s["alpha_emp_Dinst"], s=60,
                   marker="x", color="C3",
                   label="MC-inst D" if s is summary[0] else None)
        ax.annotate(f"{s['kind'][:4]}-{s['signal'][:4]}",
                    (s["alpha_D_star_pred"], s["alpha_emp_auc"]),
                    fontsize=7, xytext=(4, 4), textcoords="offset points")
    lim = [0, 1.5]
    ax.plot(lim, lim, "k--", lw=1, label="y=x")
    ax.set_xlabel("predicted α_D*")
    ax.set_ylabel("empirical argmax α")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "fig_pred_vs_emp.png", dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pilot", "full"])
    args = ap.parse_args()
    payload = run(args.mode)
    g = payload["gates"]
    print(f"[{payload['run_id']}] mode={args.mode} elapsed="
          f"{payload['elapsed_s']:.1f}s "
          f"PASS_frame={g['PASS_frame_level']} "
          f"PASS_inst={g['PASS_instantaneous_theory_calibration']}")
    for s in payload["pooled_summary"]:
        print(f"  {s['kind']:11s} {s['signal']:5s} "
              f"α_AUC={s['alpha_emp_auc']:.2f} α_Dinst={s['alpha_emp_Dinst']:.2f} "
              f"α_D*={s['alpha_D_star_pred']:.2f} "
              f"err_frame={s['argmax_err_vs_Dstar']:.3f} "
              f"err_inst={s['argmax_err_Dinst_vs_Dstar']:.3f} "
              f"peakAUC={s['peak_auc']:.3f} AUC1={s['auc_at_a1']:.3f} "
              f"gain={s['peak_gain_over_a1']:.3f} "
              f"varRel={s['var_rel_err_mean']:.3f} "
              f"consist={s['seed_consistent_le0.05']}/{s['n_seeds']}")
    print(f"  controls: shuffle AUC={payload['controls']['label_shuffle_auc_mean']:.3f} "
          f"random-α AUC={payload['controls']['random_alpha_auc']:.3f}")


if __name__ == "__main__":
    main()
