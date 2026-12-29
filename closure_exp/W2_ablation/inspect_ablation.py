# -*- coding: utf-8 -*-
import json, pathlib
import pandas as pd
HERE = pathlib.Path(__file__).resolve().parent
d = json.load(open(HERE / "ablation_metrics.json", encoding="utf-8"))
df = pd.DataFrame(d["rows"])
for snr in ["pooled", -5.0, 0.0, 5.0, 10.0, 15.0]:
    g = df[df.snr_db == snr]
    print("---", snr)
    for _, r in g.iterrows():
        print(f"{r.config} n={r.n_frames} AUC={r.auc:.4f} "
              f"[{r.auc_ci95[0]:.3f},{r.auc_ci95[1]:.3f}] EER={r.eer:.4f} "
              f"Pd1={r.pd_far01:.4f} Pd5={r.pd_far05:.4f} d'={r.dprime:.4f} "
              f"FAR={r.dev_far*100:.2f}% natFAR={r.native_far*100:.2f}%")
print("n_frames per config pooled:", df[df.snr_db == "pooled"].n_frames.unique())
print("rank diag:", json.dumps(d["rank_diagnostics"]))
print("contrasts:", json.dumps(d["paired_auc_contrasts"], indent=1))
