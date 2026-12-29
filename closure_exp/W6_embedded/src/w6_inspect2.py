# -*- coding: utf-8 -*-
import json, os, csv, hashlib
import numpy as np

AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
SCR = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\scratch"
for fn in ["rev_bitcompare_v6_internal.json"]:
    j = json.load(open(os.path.join(AUD, fn), encoding="utf-8"))
    print("=== ", fn)
    for k, v in j.items():
        if isinstance(v, list):
            print(k, "list len", len(v), "sample", str(v[0])[:160] if v else "")
        elif isinstance(v, dict):
            print(k, "dict keys", list(v.keys())[:12])
        else:
            print(k, "=", str(v)[:160])

# inputs csv
ic = os.path.join(AUD, "rev_bitcompare_v4_inputs.csv")
with open(ic, encoding="utf-8") as f:
    r = list(csv.reader(f))
print("\ninputs rows", len(r), "cols", len(r[0]), "first row head:", r[0][:5])
# value range
arr = np.array([[int(x) for x in row[1:]] for row in r])
print("inputs min/max", arr.min(), arr.max())

for fn in ["rev_bitcompare_v4_firmware_out.csv", "rev_bitcompare_v4_corrected_out.csv"]:
    p = os.path.join(AUD, fn)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            rr = list(csv.reader(f))
        print(fn, "rows", len(rr), "head", rr[0], rr[1])

# scratch audit sources
for fn in ["ftq_audit.c", "ftq_audit2.c"]:
    p = os.path.join(SCR, fn)
    print(fn, os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else "")
import glob
print("scratch exes:", [os.path.basename(x) for x in glob.glob(os.path.join(SCR, "*.exe"))])
