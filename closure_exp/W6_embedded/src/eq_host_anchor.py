# -*- coding: utf-8 -*-
"""Equivalence anchor: fresh host C exe built from the shipped source runs the
240 frozen Q15 frames; compare against the Python replica and the frozen v4.json
per-frame baseline. Writes work/eq_host_anchor.json.
"""
import csv, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W6 = os.path.dirname(HERE)
AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
EXE = os.path.join(W6, "work", "host_audit.exe")

sys.path.insert(0, HERE)
import q15replica as Q

rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
inputs = [[int(x) for x in r[1:]] for r in rows]
idxs = [int(r[0]) for r in rows]
print("frames", len(inputs))

stdin = "".join(f"{r[0]}," + ",".join(r[1:]) + "\n" for r in rows)
p = subprocess.run([EXE], input=stdin, capture_output=True, text=True)
print("host rc", p.returncode, "stderr:", p.stderr.strip())
host = {}
for line in p.stdout.splitlines():
    x = line.split(",")
    if len(x) == 4:
        host[int(x[0])] = dict(fire=int(x[1]), psi=int(x[2]), z=int(x[3]))
print("host frames", len(host))

counters, max_ratio, clamp_frames = {}, {}, {}
det = Q.Detector(counters=counters, max_ratio=max_ratio, clamp_frames=clamp_frames)
rep = {}
for k, fr in zip(idxs, inputs):
    psi, z, fire, psi_acc = det.detect(fr)
    rep[k] = dict(psi=psi, z=z, fire=fire, psi_acc=psi_acc)

psi_bad = z_bad = fire_bad = 0
diffs = []
for k in idxs:
    h, r = host[k], rep[k]
    if h["psi"] != r["psi"]:
        psi_bad += 1
        diffs.append((k, "psi", h["psi"], r["psi"]))
    if h["z"] != r["z"]:
        z_bad += 1
    if h["fire"] != r["fire"]:
        fire_bad += 1
print(f"replica vs fresh host C: psi bad {psi_bad}/240  z bad {z_bad}  fire bad {fire_bad}")
print("sample diffs:", diffs[:8])

j = json.load(open(os.path.join(AUD, "rev_bitcompare_v4.json"), encoding="utf-8"))
det4 = {int(d["idx"]): d for d in j["details"]}
for col in ["rep_corr_psi_q15", "fw_corr_psi_q15", "rep_raw_psi_q15", "fw_raw_psi_q15"]:
    if col in det4[idxs[0]]:
        match_h = sum(1 for k in idxs if host[k]["psi"] == det4[k][col])
        match_r = sum(1 for k in idxs if rep[k]["psi"] == det4[k][col])
        print(f"frozen {col}: host match {match_h}/240, replica match {match_r}/240")

out = {
    "n_frames": len(inputs),
    "host_exe": os.path.basename(EXE),
    "host_vs_replica": {"psi_mismatch": psi_bad, "z_mismatch": z_bad,
                        "fire_mismatch": fire_bad},
    "counters_replica": counters,
    "max_ratio_replica": max_ratio,
    "clamp_frames": {k: bool(v) for k, v in clamp_frames.items()},
    "host_stderr": p.stderr.strip(),
    "diffs_sample": diffs[:20],
}
os.makedirs(os.path.join(W6, "work"), exist_ok=True)
json.dump(out, open(os.path.join(W6, "work", "eq_host_anchor.json"), "w", encoding="utf-8"),
          indent=1, default=str)
print("written work/eq_host_anchor.json")
