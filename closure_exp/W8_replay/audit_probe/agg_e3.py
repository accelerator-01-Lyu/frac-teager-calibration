# -*- coding: utf-8 -*-
import csv, collections, pathlib
p = pathlib.Path(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E3\results.csv")
rows = list(csv.DictReader(p.open(encoding="utf-8")))
main = [r for r in rows if r["control_tag"] == "main"]
by_arm = collections.defaultdict(lambda: {"rows": 0, "n_h0": 0, "n_h1": 0})
for r in main:
    a = r["arm"]
    by_arm[a]["rows"] += 1
    by_arm[a]["n_h0"] += int(float(r["n_h0"]))
    by_arm[a]["n_h1"] += int(float(r["n_h1"]))
for a, v in by_arm.items():
    print(a, v)
# distinct test families / seeds / snr
print("test families:", sorted({r["test_noise"] for r in main}))
print("seeds:", sorted({r["seed"] for r in main}))
print("snr:", sorted({r["snr_db"] for r in main}))
print("train families:", sorted({r["train_noise"] for r in main}))
