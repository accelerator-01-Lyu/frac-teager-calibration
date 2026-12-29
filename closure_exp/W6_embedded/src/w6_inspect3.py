# -*- coding: utf-8 -*-
import pandas as pd, json, os
p = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\frames.csv"
df = pd.read_csv(p, nrows=5)
print("cols:", df.columns.tolist())
print(df.head(3).to_string())
# row count via fast line count
import subprocess
with open(p, "rb") as f:
    n = sum(1 for _ in f)
print("rows incl header:", n)

j = json.load(open(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\results.json", encoding="utf-8"))
def walk(d, pre=""):
    if isinstance(d, dict):
        for k,v in d.items():
            if isinstance(v,(dict,list)): walk(v, pre+k+".")
            else:
                s=str(v)
                if any(t in k.lower() for t in ["n_frame","n_utt","n_speaker","count","data_count"]):
                    print(pre+k, "=", s[:120])
walk(j)
