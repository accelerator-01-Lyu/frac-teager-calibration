# -*- coding: utf-8 -*-
import sys, os, json
sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
import smfteo_shared as S
import numpy as np

inv = S.load_inventory()
print("n_dev_utt", len(inv["dev_utterances"]), "n_test_utt", len(inv["test_utterances"]))
print("n_test_spk", inv["n_test_speakers"], "n_dev_spk", inv["n_dev_speakers"],
      "intersection", inv["n_speaker_intersection"])
print("noise classes", len(inv["noise_pool"]),
      "rows", sum(len(v) for v in inv["noise_pool"].values()))
op = S.op_point()
print("op_point", {k: (round(v,6) if isinstance(v,float) else v) for k,v in op.items()})
dp = S.calibrate()
print("dev null", dp["dev_n_null"], "dev h1", dp["dev_n_h1"])
# quick smoke cell
utt = inv["test_utterances"][0]
rows = inv["noise_pool"][list(inv["noise_pool"].keys())[0]]
cell = S.build_cell_frames(utt, rows[0], 0.0, seed=1)
print("cell h1", cell["h1_frames"].shape, "h0", cell["h0_frames"].shape,
      "realized", round(cell["realized_snr_db"],3))
