# -*- coding: utf-8 -*-
"""W10: calibration-resolution replay for G3 re-qualification.

Question: is the 2.79-3.55 % FAR of the three replay arms caused by transfer
between environments, or by the resolution of a per-cell 1 % quantile estimated
from 30 null frames?

Design (frozen in audit/verify_1228/GATES_W10_resolution.md BEFORE running):
  cells  : 17 DEMAND environments x 10 seeds = 170 independent null cells
           (the revA replay's 340 = 170 x 2 SNR labels duplicates the SAME null
           draw, because null frames do not depend on SNR)
  frames : 320 calibration frames + 320 held-out evaluation frames per cell
           (independent draws), 400-sample frames, 10 ms hop, 16 kHz
  arms   : A1 transfer gaussian (dev pool, n=510)
           A2 transfer empirical 1 % quantile (dev pool, n=510)
           B1 per-cell 1 % quantile, n=30   <- the rule that produced 2.79-3.55 %
           B2 per-cell gaussian refit, n=30 <- W11 probe: re-estimation noise
           C1 per-cell 1 % quantile, n=320  <- W10b
           D1 pooled 1 % quantile + per-cell median offset  <- W10a
  blocks : alpha = 0.20 (revA comparability) and alpha = 0.45 (deployed order)

Writes only inside 15_Closure_Exp/W10_resolution/.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

import numpy as np

W10 = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W10_resolution")
W10.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
import smfteo_shared as S  # noqa: E402

DEMAND = pathlib.Path(r"E:\SCI_Datasets\SMFTEO\DEMAND")
N_SEEDS = 10
N_CAL = 320
N_EVAL = 320
BASE_SEED = 20261228
ALPHAS = (0.20, 0.45)
N_BOOT = 2000
Z99 = 2.3263478740408408


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def env_files():
    out = []
    for d in sorted(p for p in DEMAND.iterdir() if p.is_dir()):
        hits = sorted(d.rglob("ch01.wav"))
        if hits:
            out.append((d.name, hits[0]))
    return out


MODE = sys.argv[1] if len(sys.argv) > 1 else "overlap"


def draw_frames(x, n, rng):
    L = x.shape[0]
    if L <= S.WIN:
        raise RuntimeError("signal too short")
    if MODE == "disjoint":
        # non-overlapping 25 ms tiles: candidates are disjoint, so the 1 % order
        # statistic of 30 calibration frames is a resolution statement about 30
        # independent observations (the overlapping 10 ms-hop grid re-uses the
        # same samples and correlates the order statistics).
        grid = np.arange(0, L - S.WIN + 1, S.WIN)
        off = rng.choice(grid, size=int(n), replace=False)
    else:
        off = rng.integers(0, L - S.WIN, size=int(n))
    idx = off[:, None] + np.arange(S.WIN)[None, :]
    return x[idx]


def main():
    t0 = time.time()
    envs = env_files()
    log(f"environments: {len(envs)}")
    for name, p in envs:
        log(f"  {name}: {p}")
    assert len(envs) == 17, len(envs)

    cells = []          # list of dicts: env, seed, calib frames, eval frames
    for ei, (name, path) in enumerate(envs):
        x = S.H.load_audio(str(path))
        x = np.asarray(x, dtype=float)
        if x.ndim > 1:
            x = x[:, 0]
        for si in range(N_SEEDS):
            rc = np.random.default_rng(BASE_SEED + 1000 * ei + si)
            re_ = np.random.default_rng(BASE_SEED + 500000 + 1000 * ei + si)
            cells.append({"env": name, "env_idx": ei, "seed": si,
                          "calib_frames": draw_frames(x, N_CAL, rc),
                          "eval_frames": draw_frames(x, N_EVAL, re_)})
        log(f"  cut {name}: {N_SEEDS} cells ({len(cells)} total)")
    del x

    results = {"protocol": {
        "fs": S.FS, "win": S.WIN, "hop": S.HOP, "edge_frac": S.EDGE_FRAC,
        "n_cells": len(cells), "n_cal": N_CAL, "n_eval": N_EVAL,
        "n_seeds": N_SEEDS, "base_seed": BASE_SEED, "n_boot": N_BOOT,
        "frame_draw": MODE,
        "note": ("170 independent null cells (17 DEMAND env x 10 seeds); the "
                 "revA 340-cell grid duplicates each null draw across two SNR "
                 "labels, and null frames are SNR-independent.")}, "blocks": {}}

    for alpha in ALPHAS:
        log(f"=== alpha = {alpha} ===")
        block = {"alpha": alpha, "cells": [], "arms": {}}
        for ei, c in enumerate(cells):
            p_cal = S.psi_batch(c["calib_frames"], alpha)
            p_ev = S.psi_batch(c["eval_frames"], alpha)
            block["cells"].append({"env": c["env"], "env_idx": c["env_idx"],
                                   "seed": c["seed"],
                                   "calib": p_cal, "eval": p_ev})
            if (ei + 1) % 34 == 0:
                log(f"  scored {ei + 1}/{len(cells)} cells")
        cal_all = np.concatenate([cc["calib"] for cc in block["cells"]])
        ev_all = np.concatenate([cc["eval"] for cc in block["cells"]])
        med_all = float(np.median(cal_all))
        cv = S.calibrate()["per_alpha"][f"{alpha:.6f}"]
        B_src, s_src = float(cv["B_hat"]), float(cv["sigma0"])
        tau_gauss = float(cv["tau"]["0.01"]["gaussian"])
        tau_quant = float(cv["null_q"]["0.99"])
        q_pool = float(np.quantile(cal_all, 0.99, method="linear"))

        taus = {k: [] for k in ("A1", "A2", "B1", "B1max", "B2", "C1", "D1")}
        info = {k: {} for k in taus}
        for cc in block["cells"]:
            cal, ev = cc["calib"], cc["eval"]
            c30 = cal[:30]
            taus["A1"].append(tau_gauss)
            taus["A2"].append(tau_quant)
            # codebase rule: core.threshold_calib(method="quantile") ==
            # np.quantile(x, 1-beta) with default linear interpolation
            taus["B1"].append(float(np.quantile(c30, 0.99)))
            # inverse-ECDF rule at n=30 == the maximum order statistic
            taus["B1max"].append(float(np.quantile(c30, 0.99, method="higher")))
            b30, s30 = float(np.mean(c30)), float(np.std(c30, ddof=1))
            taus["B2"].append(b30 + Z99 * s30)
            taus["C1"].append(float(np.quantile(cal, 0.99)))
            taus["D1"].append(q_pool + (float(np.median(cal)) - med_all))
        for k in taus:
            taus[k] = np.asarray(taus[k], dtype=float)

        labels = {
            "B1max": "cell_quantile30_max: per-cell 1% quantile, n=30, inverse-ECDF (max order stat)",
            "A1": "transfer_gauss510: tau = B_src + z_99 sigma_src (dev pool n=510)",
            "A2": "transfer_quantile510: tau = empirical 1% quantile of dev pool (n=510)",
            "B1": "cell_quantile30: per-cell 1% quantile, n=30 (the defect rule)",
            "B2": "cell_gauss30: per-cell Gaussian refit, n=30 (W11 probe)",
            "C1": "cell_quantile320: per-cell 1% quantile, n=320 (W10b)",
            "D1": "pooled320_offset: pooled 1% quantile (54,400 frames) + per-cell median offset (W10a)",
        }
        for k in ("A1", "A2", "B1", "B1max", "B2", "C1", "D1"):
            per_cell_k, per_cell_n, far_cell = [], [], []
            for cc, tau in zip(block["cells"], taus[k]):
                kk = int(np.sum(cc["eval"] > tau))
                nn = int(cc["eval"].size)
                per_cell_k.append(kk)
                per_cell_n.append(nn)
                far_cell.append(kk / nn)
            K = int(np.sum(per_cell_k))
            N = int(np.sum(per_cell_n))
            rng = np.random.default_rng(7)
            boots = []
            karr, narr = np.asarray(per_cell_k), np.asarray(per_cell_n)
            for _ in range(N_BOOT):
                idx = rng.integers(0, len(karr), size=len(karr))
                boots.append(karr[idx].sum() / narr[idx].sum())
            boots = np.asarray(boots)
            info[k] = {
                "label": labels[k],
                "far": K / N, "k": K, "n": N,
                "far_ci_cluster": [float(np.percentile(boots, 2.5)),
                                   float(np.percentile(boots, 97.5))],
                "far_ci_cluster_halfwidth": float(
                    (np.percentile(boots, 97.5) - np.percentile(boots, 2.5)) / 2),
                "far_ci_binomial_iid": list(S.wilson(K, N)),
                "tau_mean": float(np.mean(taus[k])),
                "tau_sd": float(np.std(taus[k], ddof=1)),
                "tau_min": float(np.min(taus[k])),
                "tau_max": float(np.max(taus[k])),
                "per_cell_far_mean": float(np.mean(far_cell)),
                "per_cell_far_sd": float(np.std(far_cell, ddof=1)),
                "per_cell_zero_frac": float(np.mean(np.asarray(far_cell) == 0.0)),
            }
            log(f"  {k:3s} FAR={100*K/N:7.4f}%  k={K}/{N}  tau_sd={info[k]['tau_sd']:.4f}")
        block["arms"] = info
        block["calib_ref"] = {"B_src": B_src, "sigma_src": s_src,
                              "tau_gauss": tau_gauss, "tau_quantile": tau_quant,
                              "q_pool": q_pool, "median_all": med_all,
                              "n_cal_total": int(cal_all.size),
                              "n_eval_total": int(ev_all.size),
                              "resolution_pooled": 1.0 / (cal_all.size + 1),
                              "resolution_cell30": 1.0 / 31.0,
                              "resolution_cell320": 1.0 / (N_CAL + 1)}
        block["dkw_radius"] = {
            "n_eval_total": float(np.sqrt(np.log(2 / 0.05) / (2 * ev_all.size))),
            "n_10200": float(np.sqrt(np.log(2 / 0.05) / (2 * 10200))),
            "as_persisted": 0.01355}
        # persist per-cell table (small: one row per cell per arm)
        rows = [{"env": cc["env"], "env_idx": cc["env_idx"], "seed": cc["seed"]}
                for cc in block["cells"]]
        for k in ("A1", "A2", "B1", "B1max", "B2", "C1", "D1"):
            for r, tau in zip(rows, taus[k]):
                r[f"tau_{k}"] = float(tau)
            for r, cc, tau in zip(rows, block["cells"], taus[k]):
                r[f"far_{k}"] = float(np.mean(cc["eval"] > tau))
        block["per_cell_rows"] = rows
        block["cells"] = [{kk: vv for kk, vv in cc.items() if kk in ("env", "env_idx", "seed")}
                          for cc in block["cells"]]
        results["blocks"][f"{alpha:.2f}"] = block
        log(f"  --- ref: B_src={B_src:.4f} sigma_src={s_src:.4f} tau_gauss={tau_gauss:.4f} "
            f"tau_quant={tau_quant:.4f} q_pool={q_pool:.4f}")

    out = W10 / "results.json"
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    log(f"wrote {out}  ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()

