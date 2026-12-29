# -*- coding: utf-8 -*-
"""W11 B2 chain 1: host C (audit_v7.exe) vs Python mirror on 240 frozen frames."""
import json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(W11, "scripts"))
import q15replica_v7 as Q7  # noqa: E402

FROZEN = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work\frozen240.bin"

frames = np.fromfile(FROZEN, dtype="<i2").reshape(-1, 400)
det = Q7.Detector()
mir = np.array([det.detect(fr.tolist()) for fr in frames], dtype=np.int64)

csv = os.path.join(W11, "work", "eq240_perframe.csv")
rows = np.loadtxt(csv, delimiter=",", skiprows=1, dtype=np.int64)
c_psi = rows[:, 1]

mismatch = int(np.sum(mir != c_psi))
result = {
    "n_frames": int(len(frames)),
    "mismatches": mismatch,
    "bit_exact": bool(mismatch == 0),
    "max_abs_diff_lsb": int(np.max(np.abs(mir - c_psi))),
    "mirror_range": [int(mir.min()), int(mir.max())],
    "c_range": [int(c_psi.min()), int(c_psi.max())],
    "summary": json.load(open(os.path.join(W11, "work", "eq240_summary.json"),
                              encoding="utf-8")),
}
print(json.dumps(result, indent=1))
with open(os.path.join(W11, "validation", "b2_equivalence_240.json"), "w",
          encoding="utf-8") as f:
    json.dump(result, f, indent=1)
