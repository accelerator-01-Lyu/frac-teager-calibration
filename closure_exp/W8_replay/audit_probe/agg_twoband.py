# -*- coding: utf-8 -*-
import csv, collections, pathlib
p = pathlib.Path(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E3\results.csv")
rows = [r for r in csv.DictReader(p.open(encoding="utf-8")) if r["control_tag"] == "main"]
for arm in ["estimated_test", "oracle_test", "transferred"]:
    sub = [r for r in rows if r["arm"] == arm]
    tgt_two = [r for r in sub if r["test_noise"] == "two_band" and r["train_noise"] != "two_band"]
    src_two = [r for r in sub if r["train_noise"] == "two_band" and r["test_noise"] != "two_band"]
    diag = [r for r in sub if r["train_noise"] == r["test_noise"]]
    bb = [r for r in sub if r["train_noise"] in {"white","butterworth","pink"}
          and r["test_noise"] in {"white","butterworth","pink"} and r["train_noise"] != r["test_noise"]]
    print(arm, "diag", len(diag)*30, "bb_off", len(bb)*30,
          "test=two_band", len(tgt_two)*30, "src=two_band", len(src_two)*30,
          "total", len(sub)*30)
