# -*- coding: utf-8 -*-
"""Tiny smoke test: one white-noise cell, 5 realizations/class, no figures."""
import pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import numpy as np
import run_e1 as e1

orders = e1.select_orders("white", e1.NOISE_PARAMS["white"])
print("alpha_D* =", orders["alpha_d"], " alpha_SNR* =", orders["alpha_snr"],
      " D@D* =", round(orders["D_at_dstar"], 4))

cell = e1.evaluate_cell("white", e1.NOISE_PARAMS["white"], 0, 5.0, orders,
                        r_per_class=5, r_dev=5)
for r in cell["rows"]:
    print(r["detector"], "alpha=", r["alpha"], "AUC=", round(r["auc"], 3),
          "CI=", round(r["auc_ci_low"], 3), round(r["auc_ci_high"], 3),
          "P_D@5%=", round(r["pd_far05"], 3), "d'=", round(r["dprime"], 3),
          "indep diff=", f"{r['auc_indep_maxdiff']:.2e}")
for p in cell["paired"]:
    print(p["contrast"], "diff=", round(p["diff"], 3),
          "CI=", round(p["ci_low"], 3), round(p["ci_high"], 3))

sweep = e1.monotonicity_sweep("white", e1.NOISE_PARAMS["white"], orders,
                              0, 5.0, r_per_class=5, r_dev=5)
aucs = [r["auc"] for r in sweep]
Ds = [r["deflection_D"] for r in sweep]
print("sweep n=", len(sweep), "AUC range=", round(np.nanmin(aucs), 3),
      round(np.nanmax(aucs), 3), "D finite=", np.isfinite(Ds).all())
print("SMOKE OK")
