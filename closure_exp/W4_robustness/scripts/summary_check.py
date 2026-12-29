# -*- coding: utf-8 -*-
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
RES = HERE.parent / "results"
for f in ["impulsive_raw.json", "device_raw.json", "frame_len_raw.json"]:
    d = json.load(open(RES / f, encoding="utf-8"))
    print("===", f, len(d["records"]))
    for r in d["records"]:
        dep, rec = r["deployed"], r["recalibrated"]
        line = (f"{r['id']:26s} n0={dep['n_null']:4d} dep FAR={dep['far']:.4f} "
                f"Pd={dep['pd']:.3f} AUC={dep['auc']:.3f} d'={dep['dprime']:.3f} | "
                f"rec FAR={rec['far']:.4f} Pd={rec['pd']:.3f} AUC={rec['auc']:.3f}")
        print(line)
    if "envelope" in d["records"][0]:
        for r in d["records"]:
            e = r["envelope"]
            print(f"  {r['id']:18s} Ba={e['Ba_median_hz']:.1f} f0={e['f0_median_hz']:.1f} "
                  f"left={e['rel_left_median']:.3f} right={e['bound_right_median']:.3f} "
                  f"frac={e['frac_left_le_right']:.2f} n={e['n_utts']}")
