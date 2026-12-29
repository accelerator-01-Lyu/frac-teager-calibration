# -*- coding: utf-8 -*-
import csv, json, pathlib
ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4")
r = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
rows = list(csv.DictReader((ROOT / "results.csv").open(encoding="utf-8-sig")))
m = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
print("json ok; items:", len(r["items"]), "; csv rows:", len(rows), "; manifest files:", len(m["files"]))
lv = r["g4_contam"]["levels"]
print("n_null:", [x["n_null"] for x in lv], "n_h1:", lv[0]["pd05"]["n_h1"])
print("monotone:", r["g4_contam"]["monotone"])
print("scale:", r["g4_contam"]["scale_check"])
# old values must be absent from authoritative artifacts
blob = (ROOT / "results.json").read_text(encoding="utf-8") + (ROOT / "results.csv").read_text(encoding="utf-8")
for bad in ["294", "0.0665", "0.0666", "0.0669", "1.1%", "6.6%", "1.4%", "5.5%"]:
    print("old", bad, "->", bad in blob)
