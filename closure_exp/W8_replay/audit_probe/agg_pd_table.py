# -*- coding: utf-8 -*-
import csv, collections, statistics, pathlib, json

p = pathlib.Path(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E3\results.csv")
rows = [r for r in csv.DictReader(p.open(encoding="utf-8")) if r["control_tag"] == "main"]
BROAD = {"white", "butterworth", "pink"}

def layer(r):
    tr, te = r["train_noise"], r["test_noise"]
    if tr == te:
        return "diagonal"
    if te == "two_band" and tr != "two_band":
        return "two_band_target"
    if tr == "two_band" and te != "two_band":
        return "two_band_source"
    return "broadband_offdiag"

out = {}
for arm in ["estimated_test", "oracle_test", "transferred"]:
    sub = [r for r in rows if r["arm"] == arm]
    out[arm] = {"pooled": {}, "layers": {}}
    out[arm]["pooled"] = {
        "cells": len(sub), "n_h0": len(sub) * 30,
        "pd01_mean": statistics.mean(float(r["pd_far01"]) for r in sub),
        "pd05_mean": statistics.mean(float(r["pd_far05"]) for r in sub),
        "far01": statistics.mean(float(r["emp_far_test_01"]) for r in sub),
        "far05": statistics.mean(float(r["emp_far_test_05"]) for r in sub),
    }
    for L in ["diagonal", "broadband_offdiag", "two_band_target", "two_band_source"]:
        g = [r for r in sub if layer(r) == L]
        out[arm]["layers"][L] = {
            "cells": len(g), "n_h0": len(g) * 30,
            "pd01_mean": statistics.mean(float(r["pd_far01"]) for r in g),
            "pd05_mean": statistics.mean(float(r["pd_far05"]) for r in g),
            "far01": statistics.mean(float(r["emp_far_test_01"]) for r in g),
            "far05": statistics.mean(float(r["emp_far_test_05"]) for r in g),
        }

dst = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W8_replay\audit_probe\e3t_layer_agg.json")
dst.write_text(json.dumps(out, indent=2), encoding="utf-8")
for arm, d in out.items():
    print("==", arm, "pooled", d["pooled"]["cells"], d["pooled"]["n_h0"],
          "Pd01", round(d["pooled"]["pd01_mean"], 4), "Pd05", round(d["pooled"]["pd05_mean"], 4))
    for L, v in d["layers"].items():
        print("   ", L, v["cells"], v["n_h0"],
              "Pd01", round(v["pd01_mean"], 4), "Pd05", round(v["pd05_mean"], 4),
              "FAR01", round(v["far01"], 4), "FAR05", round(v["far05"], 4))
