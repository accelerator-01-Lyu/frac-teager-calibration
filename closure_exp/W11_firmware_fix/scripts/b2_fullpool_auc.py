# -*- coding: utf-8 -*-
"""W11 B2 chain c: full-pool AUC. New detector psi (audit_v7.exe output,
628,580 rows, chunk-file order) vs scores_float.npy (paper float psi, same
order) and vs frames_meta.csv labels. Pooled + per-SNR AUC and deltas."""
import json, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
WORK = os.path.join(W11, "work")
W6W = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work"
Q15DIR = os.path.join(W6W, "q15_frontend_auc_20261229")


def auc_rank(s, y):
    s = np.asarray(s, dtype=float)
    y = np.asarray(y)
    n1 = int((y == 1).sum())
    n0 = int((y == 0).sum())
    r = pd.Series(s).rank(method="average").to_numpy()
    u = r[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return u / (n0 * n1)


def main():
    per = pd.read_csv(os.path.join(WORK, "pool628k_perframe.csv"))
    psi_new = per["psi"].to_numpy(dtype=np.int64)
    n = len(psi_new)
    assert n == 628580, n

    meta = pd.read_csv(os.path.join(W6W, "frames_meta.csv"))
    y = meta["label"].to_numpy()
    snr = meta["snr_db"].to_numpy(dtype=float)
    assert len(y) == n

    sf = np.load(os.path.join(Q15DIR, "scores_float.npy"))
    assert len(sf) == n

    res = {"frames": int(n), "pooled": {}, "per_snr": {}}
    res["pooled"] = {
        "auc_float": float(auc_rank(sf, y)),
        "auc_new": float(auc_rank(psi_new, y)),
        "delta": float(auc_rank(psi_new, y) - auc_rank(sf, y)),
    }
    for s in sorted(set(snr.tolist())):
        m = snr == s
        res["per_snr"][str(s)] = {
            "n": int(m.sum()),
            "auc_float": float(auc_rank(sf[m], y[m])),
            "auc_new": float(auc_rank(psi_new[m], y[m])),
            "delta": float(auc_rank(psi_new[m], y[m]) - auc_rank(sf[m], y[m])),
        }
    res["corr_new_vs_float"] = float(np.corrcoef(psi_new.astype(float), sf)[0, 1])
    res["sat_summary"] = json.load(open(
        os.path.join(WORK, "pool628k_summary.json"), encoding="utf-8"))
    print(json.dumps(res, indent=1))
    with open(os.path.join(W11, "validation", "b2_fullpool_auc.json"), "w",
              encoding="utf-8") as f:
        json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
