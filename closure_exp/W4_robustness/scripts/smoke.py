# -*- coding: utf-8 -*-
import sys, time, pathlib, os
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w4_common as C
import smfteo_shared as S

inv = S.load_inventory(); op = S.op_point()
pair = C.sample_utts(inv)
print("n pair", len(pair))
t = time.time()
imp = {"kind": "bg", "p": 0.01, "ratio": 10.0}
m = C.score_condition(inv, pair, 0.0, imp, None, op, 25.0, 10.0, 20261228)
print("impulsive", {k: round(v, 4) if isinstance(v, float) else v
                    for k, v in m.items() if k in ("far", "n_null", "pd", "n_alt", "auc")})
print("elapsed", round(time.time() - t, 2))
t = time.time()
ax = {"axis": "gain", "db": 6.0}
m2 = C.score_condition(inv, pair, 0.0, None, ax, op, 25.0, 10.0, 20261228)
print("gain", {k: round(v, 4) if isinstance(v, float) else v
               for k, v in m2.items() if k in ("far", "n_null", "pd", "n_alt", "auc")})
print("elapsed", round(time.time() - t, 2))
