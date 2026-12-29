# -*- coding: utf-8 -*-
import csv, json, os
base = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W1_consistency"
rows = list(csv.DictReader(open(os.path.join(base, "FIX_LIST.csv"), encoding="utf-8")))
print("FIX rows:", len(rows), "cols:", list(rows[0].keys()))
for r in rows:
    assert r["file"] and r["authoritative_value"] and r["evidence"] and r["review_id"], r
d = json.load(open(os.path.join(base, "results.json"), encoding="utf-8"))
print("results records:", len(d["records"]))
for r in d["records"]:
    assert r["evidence"] and r["command"] and r["value"], r["id"]
print("ids:", [r["id"] for r in d["records"]])
# required deliverables
for f in ["results.json", "results.csv", "FIX_LIST.csv", "PATCH.md", "REPORT.md", "RUN_LOG.txt"]:
    p = os.path.join(base, f)
    print(f, os.path.exists(p), os.path.getsize(p))
