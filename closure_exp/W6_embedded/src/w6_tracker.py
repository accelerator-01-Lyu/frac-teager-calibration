# -*- coding: utf-8 -*-
import pandas as pd, os
for p in [r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\REVIEW_TRACKER.csv",
          r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\TRACKER_CLOSURE.csv"]:
    print("====", p)
    df = pd.read_csv(p)
    print("cols:", df.columns.tolist())
    mask = df.apply(lambda r: r.astype(str).str.contains("R2.6|R4.13|R4.14|R7.5|R4\.13|R4\.14|R7\.5|R2\.6", regex=True).any(), axis=1)
    sub = df[mask]
    for _, r in sub.iterrows():
        print("----")
        for c in df.columns:
            v = str(r[c])
            if v and v != "nan":
                print(f"  {c}: {v[:400]}")
