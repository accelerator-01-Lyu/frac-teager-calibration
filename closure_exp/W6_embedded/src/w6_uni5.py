# -*- coding: utf-8 -*-
import os, sys, time, csv
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from unicorn_run import UniRunner, FIRM

elf = os.path.join(FIRM, "firmware_Os.elf")
r = UniRunner(elf)
AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
inputs = [[int(x) for x in rr[1:]] for rr in rows]
for k in range(5):
    t0 = time.time()
    res = r.run_frame(inputs[k])
    print(k, "psi", res["psi"], "z", res["z"], "fire", res["fire"],
          "ins", res["ins"], "dt", round(time.time()-t0, 2))
