# -*- coding: utf-8 -*-
import json, csv, pathlib
out = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W8_replay")
d = json.load(open(out / "results.json", encoding="utf-8"))
m = json.load(open(out / "manifest.json", encoding="utf-8"))
rows = list(csv.DictReader(open(out / "results.csv", encoding="utf-8")))
assert len(rows) == 6, len(rows)
for r in rows:
    lo, hi = float(r["ci95_lo"]), float(r["ci95_hi"])
    assert 0 <= lo <= hi <= 1, r
# layer balance
ea = d["r812_frame_account"]["e3t_persisted"]
assert ea["layer_sum"] == 32400
assert d["r812_frame_account"]["gap_identification"]["missing_n_h0"] == 5400
# dkw self-consistency
assert d["r24_persisted_replay"]["dkw"]["n_required_tight_eps005"] == 73778
assert d["r24_persisted_replay"]["dkw"]["n_required_corollary_eps01"] == 73778
print("json ok, csv rows", len(rows), "manifest", len(m["deliverables"]))
print("G3", d["gates"]["G3_R24"]["verdict"], "G7", d["gates"]["G7_R812"]["verdict"])
print("drift pp:", [round(x["abs_diff_pp"], 3) for x in d["r24_persisted_replay"]["arms"]])
