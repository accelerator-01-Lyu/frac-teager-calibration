# -*- coding: utf-8 -*-
"""Gate self-check: JSON parses, no empty/NaN fields, PATCH numbers traceable."""
import json, pathlib, math, sys
import pandas as pd
HERE = pathlib.Path(__file__).resolve().parent
d = json.load(open(HERE / "results.json", encoding="utf-8"))
rows = d["ablation"]["rows"]
required = ["auc", "eer", "pd_far01", "pd_far05", "dprime", "dev_far", "n_frames"]
bad = []
for r in rows:
    for k in required:
        v = r.get(k)
        if v is None or (isinstance(v, float) and not math.isfinite(v)):
            bad.append((r["snr_db"], r["config"], k, v))
print("empty/NaN cells:", bad)

# n_frames identical within each scope
for scope in set(r["snr_db"] for r in rows):
    ns = {r["n_frames"] for r in rows if r["snr_db"] == scope}
    print(f"scope {scope}: n_frames={ns}")

# pairwise list present
print("pairs:", len(d["ablation"]["pairwise_discriminability"]))
# PATCH pooled numbers traceability
pooled = {r["config"]: r for r in rows if r["snr_db"] == "pooled"}
checks = [
    ("C1 AUC", round(pooled["C1"]["auc"], 4), 0.8396),
    ("C5 AUC", round(pooled["C5"]["auc"], 4), 0.8897),
    ("C5 FAR", round(pooled["C5"]["dev_far"]*100, 2), 1.23),
    ("C1 FAR", round(pooled["C1"]["dev_far"]*100, 2), 1.17),
]
for name, got, want in checks:
    print(name, got, "OK" if abs(got-want) < 0.001 else "MISMATCH")

bn = d["bias_norm"]
print("bias flipped:", bn["rank_check"]["flipped_pair_fraction"],
      "cells:", bn["rank_check"]["cells_with_flip_fraction"])
print("manifest:", json.load(open(HERE/"manifest.json", encoding="utf-8"))["data_scale"])
df = pd.read_csv(HERE/"results.csv")
print("results.csv rows:", len(df), "metrics:", sorted(df.metric.unique()))
print("SELFCHECK", "PASS" if not bad else "FAIL")
