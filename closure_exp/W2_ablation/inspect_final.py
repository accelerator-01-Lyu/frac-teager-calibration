# -*- coding: utf-8 -*-
import json, pathlib
import pandas as pd
HERE = pathlib.Path(__file__).resolve().parent
d = json.load(open(HERE / "results.json", encoding="utf-8"))
rows = d["ablation"]["rows"]
df = pd.DataFrame(rows)
for scope in ["pooled", -5.0, 0.0, 5.0, 10.0, 15.0]:
    g = df[df.snr_db == scope]
    print(f"### {scope}")
    for _, r in g.iterrows():
        print(f"{r.config}: AUC {r.auc:.4f} [{r.auc_ci95[0]:.4f},{r.auc_ci95[1]:.4f}] "
              f"EER {r.eer:.4f} Pd1 {r.pd_far01:.4f} Pd5 {r.pd_far05:.4f} "
              f"d' {r.dprime:.4f} FAR {r.dev_far*100:.2f}% "
              f"[{r.dev_far_ci95[0]*100:.2f},{r.dev_far_ci95[1]*100:.2f}] "
              f"natFAR {r.native_far*100:.2f}% natPd {r.native_pd:.4f} tau {r.tau:.3f}")
print("\ntaus:", json.dumps(d["ablation"]["dev_taus"], indent=1))
bn = d["bias_norm"]
print("\nbias_norm rank:", json.dumps(bn["rank_check"], indent=1))
print("bias_norm pooled Z:", json.dumps(bn["pooled_metrics"]["Z"], indent=1))
print("bias_norm pooled R:", json.dumps(bn["pooled_metrics"]["R"], indent=1))
print("delta:", json.dumps(bn["paired_delta"], indent=1))
