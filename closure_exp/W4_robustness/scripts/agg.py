# -*- coding: utf-8 -*-
import json, pathlib, statistics as st
HERE = pathlib.Path(__file__).resolve().parent
RES = HERE.parent
d = json.load(open(RES / "results.json", encoding="utf-8"))

def show(section, key=None):
    print(f"\n### {section}")
    for r in d[section]["records"]:
        dep, rec = r["deployed"], r["recalibrated"]
        print(f"{r['id']:26s} dep FAR={dep['far']*100:6.2f}% [{dep['far_ci95'][0]*100:.2f},{dep['far_ci95'][1]*100:.2f}] "
              f"Pd={dep['pd']:.3f} AUC={dep['auc']:.3f} d'={dep['dprime']:.3f} | "
              f"rec FAR={rec['far']*100:6.2f}% Pd={rec['pd']:.3f} AUC={rec['auc']:.3f}")

show("impulsive")
show("device")
print("\n### frame_length")
for r in d["frame_length"]["records"]:
    e = r["envelope"]; dep, rec = r["deployed"], r["recalibrated"]
    print(f"{r['id']:18s} FAR={dep['far']*100:.2f} Pd={dep['pd']:.3f} AUC={dep['auc']:.3f} d'={dep['dprime']:.3f} | "
          f"Ba={e['Ba_median_hz']:.1f} f0={e['f0_median_hz']:.1f} L={e['rel_left_median']:.3f} R={e['bound_right_median']:.3f} frac={e['frac_left_le_right']:.2f}")

# axis-level verdict: max deployed FAR per axis at each SNR
print("\n### device axis max deployed FAR")
by = {}
for r in d["device"]["records"]:
    ax = r["axis"]
    by.setdefault(ax, []).append(r)
for ax, recs in by.items():
    for snr in (-5.0, 0.0, 5.0):
        rs = [r for r in recs if r["snr_db"] == snr]
        mx = max(rs, key=lambda r: r["deployed"]["far"])
        print(f"{ax:10s} snr={snr:4.1f} maxFAR={mx['deployed']['far']*100:6.2f}% ({mx['id']}) "
              f"recFAR={mx['recalibrated']['far']*100:.2f}% Pd={mx['deployed']['pd']:.3f}")
