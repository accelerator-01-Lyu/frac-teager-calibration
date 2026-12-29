# -*- coding: utf-8 -*-
"""
E0 v2 rerun — N_eff / corrected-null-variance theory upgrade (protocol v2).

Scope (RERUN_PROTOCOL_v2.md)
----------------------------
* Theory-upgrade-only change class (protocol §2.3): the only new variables are
  the P1 N_eff/kappa_var correction and the P3 corrected H0 variance feeding
  the P2 variable-CV detection optimum. Seeds, counts, alpha grid, frames, FFT,
  metrics, baselines and thresholds are frozen from run_20261121_035618.
* Empirical AUC / D / gain curves are frozen from the audited old run
  (same deterministic seeds; old results are not rewritten). Test-null
  frame-mean variance is regenerated (noise-only, signal-independent) to feed
  the v2 variance gate on its own frame-level basis.
* Old criterion results and new criterion results are reported side by side
  (protocol §5). Thresholds 0.05 / 0.02 / 10% are NOT relaxed.

Theory chain
------------
Old (frozen, reproduced for verification):
  var_work(a) = core.null_variance_working(moment_fn, a)   # instantaneous Isserlis
  D_old(a)    = mu_s(a) / sqrt(var_work(a))
  alpha_D*_old = argmax D_old  (baselines.alpha_d_star)

v2 (theory_v2.py):
  N_eff(a), kappa(a) = n_eff(a, N_inner, win, hop, psd_fn)
  CV_inst(a)         = sqrt(var_inst_mc(a)) / B(a)   # MC-calibrated, clipped
  var0_v2(a)         = null_variance(a, N_eff, B(a), cv_inst=CV_inst(a))
  D_v2(a)            = mu_s(a) / sqrt(var0_v2(a))
  alpha_D*_v2        = alpha_d_cv_corrected({alpha, deflection=D_v2}).alpha
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import sys
import time

import numpy as np
from scipy import stats

# numpy 2.x compat: theory_v2._bandwidth_factor calls np.trapz (renamed
# np.trapezoid in numpy 2.0). Runner-side in-process shim only; common module
# file is not modified.
if not hasattr(np, "trapz"):
    np.trapz = np.trapezoid

EXPERIMENTS_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(EXPERIMENTS_ROOT) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_ROOT))
if str(EXPERIMENTS_ROOT / "E0") not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_ROOT / "E0"))

import e0_harness as H  # noqa: E402
from common import smfteo_core as core  # noqa: E402
from common import baselines, metrics, theory_v2 as T2  # noqa: E402

E0_DIR = EXPERIMENTS_ROOT / "E0"
OLD_RUN = "run_20261121_035618"
OLD_DIR = E0_DIR / OLD_RUN
DATA_VERSION = ("synth-16k-N1024-edge20pct-carrier312.5Hz-bin20-SNR0dB-"
                "bands-v2")

# Frozen thresholds (contract §9 / DETECTION_THEORY §11.1); NOT relaxed in v2.
GATE_ALPHA_ERR = 0.05
GATE_GAIN = 0.02
GATE_VAR_REL = 0.10

# Locked framing for the P1 N_eff working form (contract 25 ms / 10 ms @16 kHz).
FP = core.frame_params()
WIN = FP["win_len"]      # 400
HOP = FP["hop_len"]      # 160
_K = int(round(H.EDGE_FRAC * H.N_FRAME))
N_INNER = H.N_FRAME - 2 * _K   # edge-trimmed interior length = 614

SEEDS = list(core.SYNTH_SEEDS)
COUNTS = H.COUNT_FULL


def _now() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def load_old() -> dict:
    with open(OLD_DIR / "results.json", encoding="utf-8") as f:
        old = json.load(f)
    summary = {(s["kind"], s["signal"]): s
               for s in old["extra"]["pooled_summary"]}
    pooled = [r for r in old["rows"] if r["seed"] == "pooled"]
    with open(OLD_DIR / "per_seed.csv", encoding="utf-8") as f:
        per_seed = list(csv.DictReader(f))
    return {"summary": summary, "pooled_rows": pooled,
            "controls": old["extra"]["controls"],
            "bootstrap": old["extra"]["bootstrap"],
            "per_seed": per_seed, "params": old["params"]}


def psd_hook(kind: str):
    """theory_v2 bandwidth hook: psd_fn(f_cycles_per_sample) -> P(f)."""
    _, f_hz, P = H.oracle_moment_fn(kind)
    f_hz = np.asarray(f_hz)
    P = np.asarray(P)

    def psd_fn(f):
        f = np.atleast_1d(np.asarray(f, dtype=float))
        f_hz_q = f * H.FS
        return np.interp(f_hz_q, f_hz, P, left=P[0], right=0.0)

    return psd_fn


def build_theory(kind: str, old: dict) -> dict:
    """Old theory curves (reproduced) + v2 corrected curves for one noise."""
    th = H.theory_curves(kind)
    grid = H.GRID
    moment_fn = th["moment_fn"]

    # --- old chain verification vs stored prediction ---------------------
    d_old = baselines.alpha_d_star(moment_fn, H.OMEGA_S, H.EFF_A_S, grid)
    snr_star = baselines.alpha_snr_star(moment_fn, H.OMEGA_S, H.EFF_A_S, grid)

    # frozen pooled instantaneous MC variance (tone rows; null is signal-free)
    rows_k = [r for r in old["pooled_rows"]
              if r["kind"] == kind and r["signal"] == "tone"]
    rows_k.sort(key=lambda r: r["alpha"])
    var_inst_mc = np.array([r["var_mc_inst"] for r in rows_k], dtype=float)

    B = th["B"]
    var_work = th["var_work"]
    # CV_inst(alpha) = sigma0_inst / B from the Isserlis working variance
    # (§2.6). No upper clip: near the a->0 removable singularity CV legitimately
    # diverges as B->0; clipping would destroy the 0/0 continuity structure.
    # MC-calibrated CV (frozen inst moments) is kept as a diagnostic only.
    cv_inst = np.full(grid.size, T2.CV_INST_DEFAULT)
    cv_inst_mc = np.full(grid.size, T2.CV_INST_DEFAULT)
    for j, a in enumerate(grid):
        b = B[j]
        if b > 1e-9 and var_work[j] > 1e-12:
            cv_inst[j] = float(np.sqrt(var_work[j]) / b)
        if b > 1e-9 and var_inst_mc[j] > 1e-12:
            cv_inst_mc[j] = float(np.sqrt(var_inst_mc[j]) / b)

    # --- P1 N_eff / kappa_var --------------------------------------------
    psd_fn = psd_hook(kind)
    n_eff = np.zeros(grid.size)
    kappa = np.zeros(grid.size)
    for j, a in enumerate(grid):
        n_eff[j], kappa[j] = T2.n_eff(float(a), N_INNER, WIN, HOP, psd_fn)

    # --- P3 corrected H0 variance (frame/record level) --------------------
    # sigma0^2(frame) = var_inst_work / N_eff  (equiv. B^2 CV_inst^2 / N_eff);
    # null_variance applies the B^2 CV^2 / N_eff working form with the Isserlis
    # CV above.
    var0_v2 = np.zeros(grid.size)
    std0_v2 = np.zeros(grid.size)
    for j, a in enumerate(grid):
        nv = T2.null_variance(float(a), float(n_eff[j]), float(B[j]),
                              cv_inst=float(cv_inst[j]))
        var0_v2[j] = nv["var0"]
        std0_v2[j] = nv["std0"]

    mu_s = th["mu_s"]
    eps = 1e-300
    D_v2 = np.where(std0_v2 > 0, mu_s / np.maximum(std0_v2, eps), np.nan)
    res_v2 = T2.alpha_d_cv_corrected(
        {"alpha": grid, "deflection": D_v2})

    return {
        "kind": kind, "grid": grid, "M": th["M"], "B": B,
        "var_work": th["var_work"], "mu_s": mu_s,
        "D_old": th["D"], "auc_th": th["auc_th"],
        "alpha_D_star_old": d_old["alpha"],
        "alpha_SNR_star": snr_star["alpha"],
        "alpha_D_star_v2": res_v2["alpha"],
        "D_v2": D_v2, "n_eff": n_eff, "kappa_var": kappa,
        "cv_inst": cv_inst, "cv_inst_mc": cv_inst_mc,
        "var0_v2": var0_v2, "std0_v2": std0_v2,
        "var_inst_mc": var_inst_mc,
        "foc_v2": res_v2["foc"], "obj_v2": res_v2["obj"],
    }


def regenerate_null_variance(kind: str, ma: np.ndarray, m2: np.ndarray) -> dict:
    """Regenerate test-null frame-mean Psi (noise-only) -> pooled variance.

    Deterministic seeds mirror H.generate_cell (base+5000+j). H1 and baselines
    are not regenerated: AUC/gain empirical curves stay frozen on the old run.
    """
    psi = []
    for seed in SEEDS:
        base = seed * 100000
        for j in range(COUNTS["test_null"]):
            n = H._noise(kind, base + 5000 + j)
            psi.append(H.sweep_psi(n, ma, m2))
    psi = np.array(psi)
    var_frame = psi.var(axis=0, ddof=1)
    mean_frame = psi.mean(axis=0)
    return {"var_null_frame": var_frame, "mean_null_frame": mean_frame,
            "n_null": int(psi.shape[0])}


def independent_audit(ma: np.ndarray, m2: np.ndarray, s2: np.ndarray) -> dict:
    """Independent MWU AUC recompute, white tone seed 0 (1 seed x 1 cell)."""
    cell = H.generate_cell("white", "tone", 0, COUNTS, ma, m2, s2)
    ZN, ZH = cell["Z_null"], cell["Z_h1"]
    labels = np.concatenate([np.ones(ZH.shape[0]), np.zeros(ZN.shape[0])])
    audit_alphas = [0.0, 0.10, 0.18, 0.21, 0.30, 0.35, 0.41, 0.43,
                    0.50, 0.62, 1.00, 1.50]
    rows = []
    max_diff = 0.0
    for a in audit_alphas:
        j = H.index_of_alpha(a)
        scores = np.concatenate([ZH[:, j], ZN[:, j]])
        auc_rank = metrics.auc_rank(scores, labels)
        U = stats.mannwhitneyu(ZH[:, j], ZN[:, j],
                               alternative="two-sided").statistic
        auc_mwu = U / (ZH.shape[0] * ZN.shape[0])
        max_diff = max(max_diff, abs(auc_rank - auc_mwu))
        rows.append({"alpha": float(a), "auc_rank": auc_rank,
                     "auc_mwu": float(auc_mwu),
                     "abs_diff": float(abs(auc_rank - auc_mwu))})
    # empirical peak for this seed, cross-check vs old per_seed.csv
    m = H.cell_alpha_metrics(ZN, ZH)
    i_emp = int(np.nanargmax(m["auc"]))
    return {"max_abs_diff": float(max_diff), "rows": rows,
            "alpha_emp_peak_seed0": float(H.GRID[i_emp]),
            "auc_peak_seed0": float(m["auc"][i_emp]),
            "n0": int(ZN.shape[0]), "n1": int(ZH.shape[0])}


def main() -> None:
    t_start = time.perf_counter()
    run_id = f"run_{_now()}"
    out_dir = E0_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    old = load_old()
    ma, m2 = H.build_multipliers(H.N_FRAME)
    s2_fft = {k: H.build_design_s2_fft(k, H.N_FRAME)
              for k in H.NOISE_KINDS}

    theory = {k: build_theory(k, old) for k in H.NOISE_KINDS}

    # --- regenerate test-null frame-mean variance (v2 variance gate) ------
    null_var = {}
    for k in H.NOISE_KINDS:
        t0 = time.perf_counter()
        null_var[k] = regenerate_null_variance(k, ma, m2)
        print(f"[null-var] {k}: n={null_var[k]['n_null']} "
              f"elapsed={time.perf_counter()-t0:.1f}s", flush=True)

    # --- independent MWU audit: white tone seed 0 ------------------------
    audit = independent_audit(ma, m2, s2_fft["white"])
    print(f"[audit] max |auc_rank - MWU| = {audit['max_abs_diff']:.2e}; "
          f"seed0 peak alpha={audit['alpha_emp_peak_seed0']:.2f}", flush=True)

    # --- assemble per-cell summaries (frozen empirical + v2 prediction) --
    cells = []
    for kind in H.NOISE_KINDS:
        for signal in H.SIGNAL_KINDS:
            s_old = old["summary"][(kind, signal)]
            th = theory[kind]
            nv = null_var[kind]
            grid = H.GRID

            err_old = float(s_old["argmax_err_vs_Dstar"])
            err_v2 = float(abs(s_old["alpha_emp_auc"] - th["alpha_D_star_v2"]))
            err_inst_old = float(s_old["argmax_err_Dinst_vs_Dstar"])
            err_inst_v2 = float(abs(s_old["alpha_emp_Dinst"]
                                    - th["alpha_D_star_v2"]))
            gain = float(s_old["peak_gain_over_a1"])

            mask = grid >= 0.10
            var_rel_old = float(s_old["var_rel_err_mean"])
            rel_v2 = np.abs(nv["var_null_frame"] - th["var0_v2"]) / np.maximum(
                nv["var_null_frame"], 1e-30)
            var_rel_v2 = float(np.nanmean(rel_v2[mask]))
            var_rel_v2_full = float(np.nanmean(rel_v2))

            # per-seed consistency under old and v2 prediction
            seed_rows = [r for r in old["per_seed"]
                         if r["noise_type"] == kind
                         and r["signal_type"] == signal]
            diffs_old = np.array([float(r["abs_diff"]) for r in seed_rows])
            diffs_v2 = np.array([abs(float(r["alpha_emp_peak"])
                                     - th["alpha_D_star_v2"])
                                 for r in seed_rows])

            gates_old = {
                "err_le_0.05": bool(err_old <= GATE_ALPHA_ERR),
                "gain_ge_0.02": bool(gain >= GATE_GAIN),
                "var_rel_err_le_10pct": bool(var_rel_old <= GATE_VAR_REL),
            }
            gates_v2 = {
                "err_le_0.05": bool(err_v2 <= GATE_ALPHA_ERR),
                "gain_ge_0.02": bool(gain >= GATE_GAIN),
                "var_rel_err_le_10pct": bool(var_rel_v2 <= GATE_VAR_REL),
            }
            cells.append({
                "kind": kind, "signal": signal,
                "n_seeds": len(seed_rows),
                "alpha_D_star_old": th["alpha_D_star_old"],
                "alpha_D_star_v2": th["alpha_D_star_v2"],
                "alpha_SNR_star": th["alpha_SNR_star"],
                "alpha_emp_auc": s_old["alpha_emp_auc"],
                "alpha_emp_D": s_old["alpha_emp_D"],
                "alpha_emp_Dinst": s_old["alpha_emp_Dinst"],
                "err_old": err_old, "err_v2": err_v2,
                "err_inst_old": err_inst_old, "err_inst_v2": err_inst_v2,
                "peak_auc": s_old["peak_auc"],
                "auc_at_a1": s_old["auc_at_a1"],
                "auc_at_Dstar_old": s_old["auc_at_Dstar"],
                "gain": gain,
                "var_rel_old": var_rel_old, "var_rel_v2": var_rel_v2,
                "var_rel_v2_fullgrid": var_rel_v2_full,
                "seed_consistent_old": int(np.sum(diffs_old <= GATE_ALPHA_ERR)),
                "seed_consistent_v2": int(np.sum(diffs_v2 <= GATE_ALPHA_ERR)),
                "seed_diff_v2_mean": float(np.mean(diffs_v2)),
                "seed_diff_v2_sd": float(np.std(diffs_v2, ddof=1)),
                "gates_old": gates_old, "gates_v2": gates_v2,
                "pass_old": bool(all(gates_old.values())),
                "pass_v2": bool(all(gates_v2.values())),
                "baselines": s_old["baselines"],
                "auc_curve": s_old["auc_curve"],
                "D_emp_curve": s_old["D_emp_curve"],
                "D_inst_curve": s_old["D_inst_curve"],
                "var_null_frame": list(map(float, nv["var_null_frame"])),
            })

    n_pass_old = sum(c["pass_old"] for c in cells)
    n_pass_v2 = sum(c["pass_v2"] for c in cells)
    gates_overall = {
        "thresholds": {"alpha_err": GATE_ALPHA_ERR, "auc_gain": GATE_GAIN,
                       "var_rel_err": GATE_VAR_REL},
        "n_cells": len(cells),
        "PASS_frame_level_old": bool(n_pass_old == len(cells)),
        "PASS_frame_level_v2": bool(n_pass_v2 == len(cells)),
        "n_pass_old": n_pass_old, "n_pass_v2": n_pass_v2,
        "per_cell": [{k: c[k] for k in ("kind", "signal", "err_old",
                                        "err_v2", "gain", "var_rel_old",
                                        "var_rel_v2", "pass_old",
                                        "pass_v2")} for c in cells],
        "note": ("Old and v2 thresholds identical (0.05 / 0.02 / 10%); only "
                 "the N_eff/corrected-variance input and variable-CV order "
                 "selection changed. Empirical AUC/gain frozen from "
                 f"{OLD_RUN}; test-null frame variance regenerated.")
    }

    elapsed = time.perf_counter() - t_start

    # --- write artifacts -------------------------------------------------
    config = dict(old["params"])
    config.update({
        "protocol_version": "v2",
        "theory_v2_commit": {
            "module": "experiments/common/theory_v2.py",
            "functions": ["n_eff(alpha, n_samples, win, hop, psd_fn)",
                          "null_variance(alpha, n_eff, B, cv_inst)",
                          "alpha_d_cv_corrected({alpha, deflection})"],
            "params": {"n_samples": N_INNER, "win": WIN, "hop": HOP,
                       "cv_inst_default": T2.CV_INST_DEFAULT,
                       "rho_s_max": T2.RHO_S_MAX, "rho_f_max": T2.RHO_F_MAX},
        },
        "supersedes": OLD_RUN,
        "empirical_source": OLD_RUN,
        "empirical_reused": "AUC/D/gain curves and per-seed peaks frozen from "
                            "audited old run; test-null frame-mean variance "
                            "regenerated on the same deterministic seeds.",
        "n_seeds": len(SEEDS),
        "seed_expansion": "10->20, pre-registered",
    })

    rows_out = []
    for c in cells:
        th = theory[c["kind"]]
        for j, a in enumerate(H.GRID):
            rows_out.append({
                "run_id": run_id, "protocol": "v2",
                "kind": c["kind"], "signal": c["signal"], "alpha": float(a),
                "auc": c["auc_curve"][j], "D_emp": c["D_emp_curve"][j],
                "D_inst": c["D_inst_curve"][j],
                "D_old": float(th["D_old"][j]),
                "D_v2": float(th["D_v2"][j]) if np.isfinite(th["D_v2"][j])
                else None,
                "var_work_old": float(th["var_work"][j]),
                "var0_v2": float(th["var0_v2"][j]),
                "var_inst_mc": float(th["var_inst_mc"][j]),
                "var_null_frame": c["var_null_frame"][j],
                "B_oracle": float(th["B"][j]),
                "M_oracle": float(th["M"][j]),
                "n_eff": float(th["n_eff"][j]),
                "kappa_var": float(th["kappa_var"][j]),
                "cv_inst": float(th["cv_inst"][j]),
            })

    summary = {
        "run_id": run_id, "supersedes": OLD_RUN, "mode": "full-v2",
        "elapsed_s": elapsed, "config": config,
        "controls": old["controls"], "bootstrap": old["bootstrap"],
        "gates": gates_overall, "cells": cells,
        "independent_audit": audit,
        "theory": {k: {kk: (vv.tolist() if isinstance(vv, np.ndarray) else vv)
                       for kk, vv in v.items() if kk not in
                       ("moment_fn", "f", "P")}
                   for k, v in theory.items()},
    }

    with open(out_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump({"experiment": "E0", "protocol_version": "v2",
                   "config": config, "rows": rows_out, "summary": summary},
                  f, indent=2, ensure_ascii=False, default=str)

    import pandas as pd
    pd.DataFrame(rows_out).to_csv(out_dir / "results.csv", index=False,
                                  encoding="utf-8")

    # per-seed v2 record
    ps_path = out_dir / "per_seed_v2.csv"
    cols = ["seed", "noise_type", "signal_type", "alpha_pred_old",
            "alpha_pred_v2", "alpha_emp_peak", "abs_diff_old",
            "abs_diff_v2", "verdict_old", "verdict_v2",
            "alpha_emp_Dinst", "abs_diff_Dinst_old", "abs_diff_Dinst_v2"]
    with open(ps_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in old["per_seed"]:
            th = theory[r["noise_type"]]
            ap_old = th["alpha_D_star_old"]
            ap_v2 = th["alpha_D_star_v2"]
            emp = float(r["alpha_emp_peak"])
            d_old = abs(emp - ap_old)
            d_v2 = abs(emp - ap_v2)
            w.writerow({
                "seed": r["seed"], "noise_type": r["noise_type"],
                "signal_type": r["signal_type"],
                "alpha_pred_old": ap_old, "alpha_pred_v2": ap_v2,
                "alpha_emp_peak": emp,
                "abs_diff_old": d_old, "abs_diff_v2": d_v2,
                "verdict_old": r["verdict"],
                "verdict_v2": "PASS" if d_v2 <= GATE_ALPHA_ERR else "FAIL",
                "alpha_emp_Dinst": r["alpha_emp_Dinst"],
                "abs_diff_Dinst_old": r["abs_diff_Dinst"],
                "abs_diff_Dinst_v2": abs(float(r["alpha_emp_Dinst"]) - ap_v2),
            })

    manifest = {
        "schema_version": "1.0", "experiment": "E0",
        "created_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "command": "run_e0_v2.py full", "python": sys.version.split()[0],
        "platform": sys.platform,
        "protocol_version": "v2",
        "theory_v2_commit": config["theory_v2_commit"],
        "supersedes": OLD_RUN,
        "n_seeds": len(SEEDS), "seed_expansion": config["seed_expansion"],
        "params": config, "data_version": DATA_VERSION,
        "contract_compliance": {
            "shared_core_used": True, "same_split": True,
            "same_threshold_rule": True, "same_alpha_grid": True,
            "same_metric_implementation": True,
            "thresholds_relaxed": False,
            "compat_shim": "np.trapz -> np.trapezoid in-process (numpy 2.x); "
                           "common source file unchanged.",
            "note": ("Theory-upgrade-only change (protocol §2.3). Seeds, "
                     "counts, grid 151, frames 25/10 ms, FFT 512/1024, "
                     "metrics and baselines frozen from old run.")},
        "n_rows": len(rows_out), "results_files": ["results.csv",
                                                   "results.json",
                                                   "per_seed_v2.csv"],
        "gates": gates_overall,
        "elapsed_s": elapsed,
    }
    with open(out_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, default=str)

    print(f"\n[{run_id}] elapsed={elapsed:.1f}s")
    print(f"PASS old: {n_pass_old}/8 ; PASS v2: {n_pass_v2}/8")
    for c in cells:
        print(f"  {c['kind']:11s} {c['signal']:5s} "
              f"aD*old={c['alpha_D_star_old']:.2f} aD*v2={c['alpha_D_star_v2']:.2f} "
              f"aAUC={c['alpha_emp_auc']:.2f} "
              f"err_old={c['err_old']:.3f} err_v2={c['err_v2']:.3f} "
              f"gain={c['gain']:.4f} varRel_old={c['var_rel_old']:.3f} "
              f"varRel_v2={c['var_rel_v2']:.3f} "
              f"PASS_old={c['pass_old']} PASS_v2={c['pass_v2']}")
    print(f"  audit MWU max diff={audit['max_abs_diff']:.2e}; "
          f"shuffle={old['controls']['label_shuffle_auc_mean']:.4f}")


if __name__ == "__main__":
    main()
