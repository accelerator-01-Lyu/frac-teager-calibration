# -*- coding: utf-8 -*-
import csv, collections, pathlib, json

p = pathlib.Path(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E3\results.csv")
rows = list(csv.DictReader(p.open(encoding="utf-8")))
main = [r for r in rows if r["control_tag"] == "main"]

BROAD = {"white", "butterworth", "pink"}

def layer(r):
    tr, te = r["train_noise"], r["test_noise"]
    if tr == te:
        return "diagonal"
    if te == "two_band" or tr == "two_band":
        return "two_band_offdiag"
    return "broadband_offdiag"

by = collections.defaultdict(lambda: collections.Counter())
for r in main:
    a = r["arm"]
    by[a]["cells_all"] += 1
    by[a]["h0_all"] += int(float(r["n_h0"]))
    by[a][layer(r)] += 1
    by[a][layer(r) + "_h0"] += int(float(r["n_h0"]))
    snr = r["snr_db"]
    by[a][f"snr_{snr}_cells"] += 1
    by[a][f"snr_{snr}_h0"] += int(float(r["n_h0"]))

for a, c in by.items():
    print("==", a)
    for k in sorted(c):
        print("  ", k, c[k])

# SNR x layer cell cross for transferred
print("\n-- transferred layer x SNR cells --")
x = collections.Counter()
for r in main:
    if r["arm"] == "transferred":
        x[(layer(r), r["snr_db"])] += 1
for k in sorted(x):
    print("  ", k, x[k])

# family pairs present
pairs = sorted({(r["train_noise"], r["test_noise"]) for r in main})
print("\npairs:", pairs)
snrs = sorted({r["snr_db"] for r in main})
print("snrs:", snrs)
seeds = sorted({r["seed"] for r in main})
print("n seeds:", len(seeds))
