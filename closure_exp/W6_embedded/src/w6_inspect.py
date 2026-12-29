# -*- coding: utf-8 -*-
import sys, json, os
import numpy as np
import pandas as pd
import unicorn
print("python", sys.version.split()[0], "unicorn", unicorn.__version__)

AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
j = json.load(open(os.path.join(AUD, "rev_bitcompare_v4.json"), encoding="utf-8"))
det = j["details"]
print("n details", len(det))
print("detail keys:", list(det[0].keys()))
df = pd.DataFrame(det)
print(df.head(3).to_string())
cols = [c for c in df.columns if "psi" in c]
print("psi cols:", cols)
for a, b in [("rep_corr_psi_q15", "fw_corr_psi_q15"), ("rep_raw_psi_q15", "fw_raw_psi_q15")]:
    if a in df.columns:
        print(a, "==", b, int((df[a] == df[b]).sum()), "/", len(df))
print("replica_exact True:", int(df.replica_exact.sum()) if "replica_exact" in df else "NA")

j6 = json.load(open(os.path.join(AUD, "rev_bitcompare_v6_internal.json"), encoding="utf-8"))
print("\nv6 keys:", list(j6.keys()))
for k in list(j6)[:12]:
    print(k, "=", str(j6[k])[:240])
