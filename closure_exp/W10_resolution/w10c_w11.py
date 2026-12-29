# -*- coding: utf-8 -*-
"""W10c (cluster bootstrap vs i.i.d. DKW) + W11 (why recalibration is worse).

Input: audit/revA/rev_g1_recal_a020.csv  (340 cells x 3 arms, per-cell far01
over n_h0 = 30 evaluation frames, plus the per-cell threshold tau_01 actually
used and the threshold_rule string).

W10c: resample CELLS (not frames), 2000 reps, percentile 95 % CI for the pooled
      FAR of each arm; compare with the i.i.d. DKW radius (0.01355 as persisted,
      recomputed here from the same n) and with the i.i.d. Wilson interval.
W11 : reconcile 2.8235 % (transfer, gaussian rule) -> 3.5490 % (recal, 30-frame
      empirical quantile) with the 1/31 = 3.23 % resolution floor of a 30-frame
      1 % quantile, and with the per-arm threshold scatter.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib

import numpy as np

REVA = pathlib.Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\revA")
OUT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W10_resolution")
N_BOOT = 4000
BASE = 20261228


def load():
    rows = []
    with (REVA / "rev_g1_recal_a020.csv").open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append(r)
    return rows


def dkw(n, delta=0.05):
    return math.sqrt(math.log(2.0 / delta) / (2.0 * n))


def wilson(k, n, z=1.959963984540054):
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def main():
    rows = load()
    arms = sorted({r["arm"] for r in rows})
    res = {"input": str(REVA / "rev_g1_recal_a020.csv"), "n_rows": len(rows),
           "arms": {}, "notes": []}
    per_arm = {}
    for arm in arms:
        sub = [r for r in rows if r["arm"] == arm]
        k = np.array([int(round(float(r["far01"]) * int(r["n_h0"]))) for r in sub])
        n = np.array([int(r["n_h0"]) for r in sub])
        tau = np.array([float(r["tau_01"]) for r in sub])
        far = np.array([float(r["far01"]) for r in sub])
        B = np.array([float(r["B"]) for r in sub])
        s0 = np.array([float(r["sigma0_dev"]) for r in sub])
        rules = sorted({r["threshold_rule"] for r in sub})
        ndev = sorted({int(r["n_dev_null"]) for r in sub})
        K, N = int(k.sum()), int(n.sum())
        rng = np.random.default_rng(BASE)
        boots = np.empty(N_BOOT)
        for b in range(N_BOOT):
            idx = rng.integers(0, len(k), size=len(k))
            boots[b] = k[idx].sum() / n[idx].sum()
        lo, hi = np.percentile(boots, [2.5, 97.5])
        per_arm[arm] = {"k": K, "n": N, "far": K / N,
                        "cells": len(sub), "rules": rules, "n_dev_null": ndev,
                        "far_cell_mean": float(far.mean()),
                        "far_cell_sd": float(far.std(ddof=1)),
                        "tau_mean": float(tau.mean()), "tau_sd": float(tau.std(ddof=1)),
                        "tau_cv": float(tau.std(ddof=1) / abs(tau.mean())) if tau.mean() else None,
                        "B_mean": float(B.mean()), "B_sd": float(B.std(ddof=1)),
                        "sigma_mean": float(s0.mean()), "sigma_sd": float(s0.std(ddof=1)),
                        "cluster_ci": [float(lo), float(hi)],
                        "cluster_halfwidth": float((hi - lo) / 2),
                        "wilson_iid": list(wilson(K, N)),
                        "wilson_halfwidth": float((wilson(K, N)[1] - wilson(K, N)[0]) / 2),
                        "cells_at_zero": float(np.mean(k == 0)),
                        "cells_at_full": float(np.mean(k == n))}
    res["arms"] = per_arm
    res["dkw"] = {
        "radius_persisted_0p01355": 0.01355,
        "radius_recomputed_n10200_delta005": dkw(10200),
        "radius_n54400_delta005": dkw(54400),
        "n_total_frames": int(sum(a["n"] for a in per_arm.values()) // len(per_arm)),
    }
    # ---- W11 arithmetic -------------------------------------------------
    floor = 1.0 / 31.0
    a = per_arm
    res["W11"] = {
        "resolution_floor_1_over_31": floor,
        "transfer_far": a["transfer_uncal"]["far"],
        "recal_far": a["noise_recal"]["far"],
        "same_family_far": a["same_family"]["far"],
        "transfer_minus_floor_pp": 100 * (a["transfer_uncal"]["far"] - floor),
        "recal_minus_floor_pp": 100 * (a["noise_recal"]["far"] - floor),
        "recal_minus_transfer_pp": 100 * (a["noise_recal"]["far"] - a["transfer_uncal"]["far"]),
        "tau_sd_ratio_recal_over_transfer": (a["noise_recal"]["tau_sd"] /
                                             a["transfer_uncal"]["tau_sd"]),
        "n_dev_null_per_cell": a["noise_recal"]["n_dev_null"],
        "rule_transfer": a["transfer_uncal"]["rules"],
        "rule_recal": a["noise_recal"]["rules"],
    }
    (OUT / "w10c_w11.json").write_text(json.dumps(res, indent=1), encoding="utf-8")

    print("arm                far%     k/n         cluster95%           DKW(0.01355) halfwidth  tau_sd   rule")
    for arm in arms:
        d = per_arm[arm]
        print(f"{arm:18s} {100*d['far']:6.3f}%  {d['k']:5d}/{d['n']:<6d} "
              f"[{100*d['cluster_ci'][0]:.2f},{100*d['cluster_ci'][1]:.2f}]%  "
              f"half={100*d['cluster_halfwidth']:.3f}%  "
              f"tau_sd={d['tau_sd']:.4f}  {d['rules']} n_dev={d['n_dev_null']}")
    print()
    print(f"floor 1/31 = {100*floor:.4f}%")
    print(f"transfer - floor = {100*(a['transfer_uncal']['far']-floor):+.3f} pp")
    print(f"recal    - floor = {100*(a['noise_recal']['far']-floor):+.3f} pp")
    print(f"recal - transfer = {100*(a['noise_recal']['far']-a['transfer_uncal']['far']):+.3f} pp")
    print(f"tau_sd ratio recal/transfer = {a['noise_recal']['tau_sd']/a['transfer_uncal']['tau_sd']:.2f}")
    print(f"DKW recomputed at n=10,200: {dkw(10200):.5f}")


if __name__ == "__main__":
    main()
