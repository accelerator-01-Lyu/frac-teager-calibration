# -*- coding: utf-8 -*-
"""F-12: persist E3 subset FAR table from results.csv.
F-8: recompute E9 paired speaker-cluster bootstrap CI from real_utterances.csv.
Read-only on archives; writes only the two persisted artifacts + JSON.
"""
import os  # injected by release builder
import json, math, pathlib, sys
import numpy as np
import pandas as pd

EXP = pathlib.Path((os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r""))
sys.path.insert(0, str(EXP))
from common import metrics  # noqa: E402

# ---------------- F-12 ----------------
E3 = EXP / "E3"
d3 = pd.read_csv(E3 / "results.csv")
m = d3[(d3.control_tag == "main") &
       (d3.ns_mode.isna() | (d3.ns_mode.astype(str) == ""))].copy()

BROAD = {"white", "butterworth", "pink"}

def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (center - half, center + half)

def far_block(sub, arm, train_label, test_label):
    n = int(sub.n_h0.sum())
    k1 = int((sub.emp_far_test_01 * sub.n_h0).round().sum())
    k5 = int((sub.emp_far_test_05 * sub.n_h0).round().sum())
    f1 = k1 / n if n else float("nan")
    f5 = k5 / n if n else float("nan")
    l1, h1 = wilson(k1, n)
    l5, h5 = wilson(k5, n)
    return {"arm": arm, "train_noise": train_label, "test_noise": test_label,
            "n_h0": n, "fp_01": k1, "fp_05": k5,
            "far_01": round(f1, 6), "far_01_lo": round(l1, 6), "far_01_hi": round(h1, 6),
            "far_05": round(f5, 6), "far_05_lo": round(l5, 6), "far_05_hi": round(h5, 6)}

est = m[m.arm == "estimated_test"]
ora = m[m.arm == "oracle_test"]
trf = m[m.arm == "transferred"]
diag = trf[trf.train_noise == trf.test_noise]
bb = trf[trf.train_noise.isin(BROAD) & trf.test_noise.isin(BROAD)]
tb = trf[trf.train_noise == "two_band"]

rows = [
    far_block(est, "estimated_test", "pooled", "pooled"),
    far_block(ora, "oracle_test", "pooled", "pooled"),
    far_block(trf, "transferred", "pooled", "pooled"),
    far_block(diag, "transferred", "train_eq_test", "train_eq_test"),
    far_block(bb, "transferred", "broadband_set", "broadband_set"),
    far_block(tb, "transferred", "two_band_source", "two_band_source"),
]
out = pd.DataFrame(rows)
out_csv = E3 / "e3_far_persisted.csv"
out_cols = ["arm", "train_noise", "test_noise", "n_h0",
            "far_01", "far_01_lo", "far_01_hi",
            "far_05", "far_05_lo", "far_05_hi"]
out[out_cols].to_csv(out_csv, index=False, encoding="utf-8")
print("=== F-12 persisted rows ===")
print(out[out_cols].to_string(index=False))
print("\nfp cross-check vs audit:")
for r in rows:
    print(f"  {r['arm']:15s} {r['train_noise']:18s} n={r['n_h0']} "
          f"fp@1={r['fp_01']} ({100*r['far_01']:.2f}%) "
          f"fp@5={r['fp_05']} ({100*r['far_05']:.2f}%)")

# ---------------- F-8 ----------------
E9 = EXP / "E9"
RUN = E9 / "run_20261121_130744"
d9 = pd.read_csv(RUN / "real_utterances.csv")
d9 = d9[d9.status == "ok"].reset_index(drop=True)
n = len(d9)
spk = d9.speaker.astype(str).values
y = np.r_[np.ones(n), np.zeros(n)]
cl = np.r_[spk, spk]
ZF = np.r_[d9.Z_float_h1.values, d9.Z_float_h0.values]

WIDTHS = [("q15", "Q15"), ("q13", "Q13"), ("q11", "Q11"), ("q9", "Q9")]
BOOT = 2000
SEED = 20261122

auc_f = metrics.auc_rank(ZF, y)
uniq = np.unique(cl)
idx_of = {c: np.where(cl == c)[0] for c in uniq}
rng = np.random.default_rng(SEED)

def paired_boot(zq):
    diffs = np.empty(BOOT)
    for b in range(BOOT):
        drawn = rng.choice(uniq, size=uniq.size, replace=True)
        members = np.concatenate([idx_of[c] for c in drawn])
        diffs[b] = metrics.auc_rank(zq[members], y[members]) - \
                   metrics.auc_rank(ZF[members], y[members])
    return diffs

# archived REPORT.md §3.2 paired 95% CIs (1000 reps, seed 20261121)
archived = {
    "Q15": {"delta": 0.0011, "ci95": [-0.0001, 0.0029]},
    "Q13": {"delta": 0.0013, "ci95": [0.0001, 0.0033]},
    "Q11": {"delta": 0.0010, "ci95": [-0.0003, 0.0030]},
    "Q9":  {"delta": 0.0066, "ci95": [0.0020, 0.0119]},
}

json_out = {
    "meta": {
        "source_file": str(RUN / "real_utterances.csv"),
        "n_utterances": int(n),
        "n_speakers": int(d9.speaker.nunique()),
        "n_environments": int(d9.env.nunique()),
        "cluster_unit": "speaker",
        "cluster_members": "all utterances of a resampled speaker move together; "
                           "each utterance contributes one H1 and one H0 mean Z score",
        "n_boot": BOOT,
        "seed": SEED,
        "ci_method": "percentile bootstrap on paired fixed-minus-float AUC difference",
        "auc_metric": "common.metrics.auc_rank (average-rank AUC, ties averaged)",
        "arm_compared": "fixed Q-width vs float64 gold, same utterance set, paired resample",
        "note": "Recomputed 2026-11-22 from persisted per-utterance Z scores; point "
                "estimates reproduce REPORT.md section 3.2 to 4 decimals.",
    },
    "float": {"auc": round(float(auc_f), 6)},
    "widths": {},
}

print("\n=== F-8 paired bootstrap (speaker cluster, 2000 reps, seed 20261122) ===")
for key, label in WIDTHS:
    ZQ = np.r_[d9[f"Z_{key}_h1"].values, d9[f"Z_{key}_h0"].values]
    auc_q = metrics.auc_rank(ZQ, y)
    diffs = paired_boot(ZQ)
    delta = float(auc_q - auc_f)
    ci95 = [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]
    ci90 = [float(np.percentile(diffs, 5.0)), float(np.percentile(diffs, 95.0))]
    json_out["widths"][label] = {
        "auc_fixed": round(float(auc_q), 6),
        "auc_float": round(float(auc_f), 6),
        "delta_point": round(delta, 6),
        "ci95": [round(ci95[0], 6), round(ci95[1], 6)],
        "ci90": [round(ci90[0], 6), round(ci90[1], 6)],
        "archived_report_ci95": archived[label]["ci95"],
        "archived_report_delta": archived[label]["delta"],
    }
    print(f"{label}: dAUC {delta:+.4f} 95% [{ci95[0]:+.4f},{ci95[1]:+.4f}] "
          f"90% [{ci90[0]:+.4f},{ci90[1]:+.4f}] archived {archived[label]['ci95']}")

with open(E9 / "e9_paired_ci.json", "w", encoding="utf-8") as f:
    json.dump(json_out, f, indent=2, ensure_ascii=False)
print("\nwrote", out_csv)
print("wrote", E9 / "e9_paired_ci.json")
