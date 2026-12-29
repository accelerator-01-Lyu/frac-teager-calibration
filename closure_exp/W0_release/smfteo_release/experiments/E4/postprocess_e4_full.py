import os  # injected by release builder
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

E4 = Path((os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4"))
EXP = E4.parent
if str(EXP) not in sys.path:
    sys.path.insert(0, str(EXP))
from common import metrics  # noqa: E402

RUN = E4 / "run_v2_20261121_123205"
COLS = {
    "energy": "score_energy",
    "teo_a1": "score_teo_a1",
    "d_star": "score_d_star",
    "raw_psi_d": "score_raw_psi_d",
    "fixed_05": "score_fixed_05",
    "fixed_15": "score_fixed_15",
    "snr_star": "score_snr_star",
    "hf_energy": "score_hf_energy",
}
BASELINES = ["energy", "teo_a1", "raw_psi_d", "fixed_05", "fixed_15",
             "snr_star", "hf_energy"]


def auc_fast(scores, labels):
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels)
    n1 = int((y == 1).sum())
    n0 = int((y == 0).sum())
    if not n1 or not n0:
        return float("nan")
    r = rankdata(s, method="average")
    u = r[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def main():
    use = ["utt_id", "speaker", "snr_db", "noise_cat", "label",
           "cluster"] + list(COLS.values())
    df = pd.read_csv(RUN / "records_checkpoint.csv", usecols=use)
    print("rows", len(df), "utts", df.utt_id.nunique(),
          "spk", df.speaker.nunique(), "cats", df.noise_cat.nunique())
    rows = []
    for snr in sorted(df.snr_db.unique()):
        sub = df[df.snr_db == snr]
        for det, col in COLS.items():
            rows.append({
                "snr_db": float(snr), "detector": det,
                "auc": auc_fast(sub[col].values, sub.label.values),
                "eer": metrics.eer(sub[col].values, sub.label.values),
                "n_frames": int(len(sub)),
                "n_utts": int(sub.cluster.nunique()),
                "n_speakers": int(sub.speaker.nunique()),
                "n_noise_cats": int(sub.noise_cat.nunique()),
            })
    out = pd.DataFrame(rows)
    out.to_csv(RUN / "e4_full_pooled_auc.csv", index=False)

    # Best non-FTEO baseline by pooled AUC per SNR, plus classical TEO.
    sel = []
    for snr, g in out.groupby("snr_db"):
        gd = g.set_index("detector")
        best = max(BASELINES, key=lambda d: gd.loc[d, "auc"])
        sel.append({
            "snr_db": float(snr),
            "d_star_auc": float(gd.loc["d_star", "auc"]),
            "d_star_eer": float(gd.loc["d_star", "eer"]),
            "teo_auc": float(gd.loc["teo_a1", "auc"]),
            "teo_eer": float(gd.loc["teo_a1", "eer"]),
            "best_baseline": best,
            "best_auc": float(gd.loc[best, "auc"]),
            "best_eer": float(gd.loc[best, "eer"]),
            "delta_best": float(gd.loc["d_star", "auc"] - gd.loc[best, "auc"]),
            "delta_teo": float(gd.loc["d_star", "auc"] - gd.loc["teo_a1", "auc"]),
        })
    s = pd.DataFrame(sel)
    s.to_csv(RUN / "e4_full_summary.csv", index=False)
    print(s.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main()
