# -*- coding: utf-8 -*-
"""Validate audit_det.c transcription is bit-exact with the shipped-source host
build (host_audit.exe) on the 240 frozen Q15 frames.

Writes work/audit_det_equivalence.json: psi/z/fire mismatch counts against the
shipped-source host exe; requires 240/240 match before the audit harness feeds
the 493k frame pool.
"""
import csv, json, os, subprocess, struct
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W6 = __import__("pathlib").Path(os.path.dirname(HERE))
WORK = W6 / "work"
AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
EXE_SHIPPED = os.path.join(W6, "work", "host_audit.exe")
EXE_AUDIT = os.path.join(W6, "work", "audit_host.exe")

rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
inputs = [[int(x) for x in r[1:]] for r in rows]
idxs = [int(r[0]) for r in rows]
q = np.array(inputs, dtype=np.int16)
bin_path = WORK / "frozen240.bin"
bin_path.write_bytes(q.tobytes())

# shipped-source host over stdin CSV
stdin = "".join(f"{r[0]}," + ",".join(r[1:]) + "\n" for r in rows)
p = subprocess.run([EXE_SHIPPED], input=stdin, capture_output=True, text=True)
shipped = {}
for line in p.stdout.splitlines():
    x = line.split(",")
    if len(x) == 4:
        shipped[int(x[0])] = dict(fire=int(x[1]), psi=int(x[2]), z=int(x[3]))

# instrumented audit host over binary chunk
summary = WORK / "frozen240_summary.json"
perframe = WORK / "frozen240_perframe.csv"
subprocess.run([EXE_AUDIT, str(summary), str(perframe), str(bin_path)],
               capture_output=True, text=True)
audit = {}
for line in perframe.read_text(encoding="utf-8").splitlines()[1:]:
    x = line.split(",")
    audit[int(x[0])] = dict(psi=int(x[1]), z=int(x[2]), fire=int(x[3]),
                            psi_raw=int(x[4]))

psi_bad = z_bad = fire_bad = 0
diffs = []
for k in idxs:
    s, a = shipped[k], audit[k]
    if s["psi"] != a["psi"]:
        psi_bad += 1; diffs.append((k, "psi", s["psi"], a["psi"]))
    if s["z"] != a["z"]:
        z_bad += 1; diffs.append((k, "z", s["z"], a["z"]))
    if s["fire"] != a["fire"]:
        fire_bad += 1; diffs.append((k, "fire", s["fire"], a["fire"]))

summ = json.loads(summary.read_text(encoding="utf-8"))
out = {
    "n_frames": len(inputs),
    "shipped_exe": os.path.basename(EXE_SHIPPED),
    "audit_exe": os.path.basename(EXE_AUDIT),
    "psi_mismatch": psi_bad, "z_mismatch": z_bad, "fire_mismatch": fire_bad,
    "audit_summary": summ,
    "diffs_sample": diffs[:20],
    "bit_exact": bool(psi_bad == 0 and z_bad == 0 and fire_bad == 0),
}
(WORK / "audit_det_equivalence.json").write_text(
    json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
