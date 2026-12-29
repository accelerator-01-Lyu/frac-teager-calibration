# -*- coding: utf-8 -*-
"""Assemble per-detector pooled / per-SNR metrics from scores.npz."""
from __future__ import annotations

import json
import pathlib

import numpy as np

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import w3_core as W  # noqa: E402
import smfteo_shared as S  # noqa: E402
from common import metrics  # noqa: E402


def _evaluate(h1: np.ndarray, h0: np.ndarray, tau: float) -> dict:
    h1 = np.asarray(h1, float)
    h0 = np.asarray(h0, float)
    n1, n0 = h1.size, h0.size
    if n1 == 0 or n0 == 0:
        return {"auc": float("nan"), "far": float("nan"),
                "far_ci95": [float("nan"), float("nan")], "pd": float("nan"),
                "dprime": float("nan"), "n_null": n0, "n_alt": n1}
    scores = np.concatenate([h1, h0])
    labels = np.concatenate([np.ones(n1, int), np.zeros(n0, int)])
    auc = S.auc(scores, labels)
    fp = S.far_pd(h0, h1, tau)
    dp = metrics.dprime(scores, labels)
    pd_far01 = metrics.pd_at_far(scores, labels, 0.01)
    return {"auc": auc, "far": fp["far"], "far_ci95": fp["far_ci95"],
            "far_k": fp["far_k"], "n_null": n0, "pd": fp["pd"],
            "n_alt": n1, "dprime": dp, "pd_at_far01": pd_far01}


def evaluate(npz_path: str) -> dict:
    d = np.load(npz_path, allow_pickle=True)
    def _decode(a):
        v = a.item() if hasattr(a, "item") else a
        return v
    calib = _decode(d["calib"])
    if isinstance(calib, str):
        calib = json.loads(calib)
    meta = _decode(d["meta"])
    if isinstance(meta, str):
        meta = json.loads(meta)
    out = {"meta": meta, "calibration": calib, "detectors": {}}
    for det in W.DETECTORS:
        tau = calib[det]["tau"]
        pooled = {"h1": [], "h0": [], "cluster": []}
        by_snr = {}
        for snr in W.SNR_GRID:
            h1 = d[f"{det}|{snr}|h1"]
            h0 = d[f"{det}|{snr}|h0"]
            cl = d[f"{det}|{snr}|cluster"]
            m = _evaluate(h1, h0, tau)
            m["n_clusters"] = int(np.unique(cl).size)
            by_snr[f"{snr}"] = m
            pooled["h1"].append(h1)
            pooled["h0"].append(h0)
            pooled["cluster"].append(cl)
        h1p = np.concatenate(pooled["h1"])
        h0p = np.concatenate(pooled["h0"])
        clp = np.concatenate(pooled["cluster"])
        mp = _evaluate(h1p, h0p, tau)
        mp["n_clusters"] = int(np.unique(clp).size)
        out["detectors"][det] = {"pooled": mp, "by_snr": by_snr, "tau": tau}
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", default=str(pathlib.Path(__file__).resolve().parent
                                           / "scores.npz"))
    args = ap.parse_args()
    res = evaluate(args.scores)
    for det, v in res["detectors"].items():
        p = v["pooled"]
        print(f"{det:12s} AUC={p['auc']:.4f} FAR={p['far']:.4f} "
              f"Pd={p['pd']:.4f} d'={p['dprime']:.3f} "
              f"n={p['n_null']}/{p['n_alt']}")
        for snr, m in v["by_snr"].items():
            print(f"   {snr:>5} AUC={m['auc']:.4f} FAR={m['far']:.4f} "
                  f"Pd={m['pd']:.4f} d'={m['dprime']:.3f}")
