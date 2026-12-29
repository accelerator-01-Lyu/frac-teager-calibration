# -*- coding: utf-8 -*-
import os, sys, time, csv
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from unicorn_run import UniRunner, FIRM
import unicorn_run as UR

elf = os.path.join(FIRM, "firmware_Os.elf")
t0 = time.time()
r = UniRunner(elf)
print("init", round(time.time()-t0, 2), "detect=0x%x" % r.detect)

AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
fr = [int(x) for x in rows[0][1:]]
t0 = time.time()
res = r.run_frame(fr)
print("one frame", round(time.time()-t0, 2), "s", res)
print("hist", res["hist"])
