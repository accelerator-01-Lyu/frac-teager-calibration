# -*- coding: utf-8 -*-
import sys, os, time, json, pathlib
sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
t0 = time.perf_counter()
try:
    import smfteo_shared as S
    print("shared import OK", round(time.perf_counter()-t0, 2), "s")
    inv = S.load_inventory()
    print("inv keys:", list(inv.keys()))
    rows = [r for rows in inv["noise_pool"].values() for r in rows]
    print("noise rows:", len(rows))
    print("dev_utterances:", len(inv.get("dev_utterances", [])))
    op = S.op_point(alpha=0.45, beta=0.01)
    print("op_point:", {k: round(v,6) if isinstance(v,float) else v for k,v in op.items()})
    cal = S.calibrate()
    print("dev_n_null:", cal["dev_n_null"], "dev_n_h1:", cal["dev_n_h1"])
    print("probe elapsed", round(time.perf_counter()-t0,2), "s")
except Exception as e:
    import traceback; traceback.print_exc()
    sys.exit(1)
