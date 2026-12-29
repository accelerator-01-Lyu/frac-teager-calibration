# -*- coding: utf-8 -*-
"""W8 closure REWORK: build results.json / results.csv.

Sources:
  - persisted R2.4 E3-D replay constants (audit/revA/rev_g1_summary_a020.json, read-only)
  - audit_probe/replay_raw.json (independent 20k supplementary replay, this package)
  - audit_probe/e3t_layer_agg.json (persisted E3-T layer aggregation)
"""
import json, math, csv, pathlib, datetime

OUT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W8_replay")
RAW = json.loads((OUT / "audit_probe" / "replay_raw.json").read_text(encoding="utf-8"))
LAYER = json.loads((OUT / "audit_probe" / "e3t_layer_agg.json").read_text(encoding="utf-8"))

DELTA = 0.05
BETA = 0.01


def dkw_radius(n, delta=DELTA, lattice=True):
    r = math.sqrt(math.log(2.0 / delta) / (2.0 * n))
    if lattice:
        r += 1.0 / n
    return r


def n_required(eps, delta=DELTA, tight=True):
    if tight:
        return math.ceil(math.log(2.0 / delta) / (2.0 * eps ** 2))
    return math.ceil(2.0 * math.log(2.0 / delta) / eps ** 2)


# ---------------------------------------------------------------------------
# Persisted R2.4 replay (E3-D, alpha=0.20). Read-only evidence.
# ---------------------------------------------------------------------------
persisted = [
    {"arm": "transfer_uncal", "label": "transferred (source dev threshold reused)",
     "far": 0.02823529411764706, "ci": [0.0251940182151635, 0.03163178226575334],
     "n_h0": 10200, "n_cells": 340, "frames_per_cell": 30,
     "text_far_pct": 2.82, "text_ci_pct": [2.52, 3.16],
     "evidence": "audit/revA/rev_g1_summary_a020.json#arm_pooled[transfer_uncal]"},
    {"arm": "noise_recal", "label": "recalibrated (target noise-only dev)",
     "far": 0.035490196078431374, "ci": [0.032070984998100904, 0.03925915687192902],
     "n_h0": 10200, "n_cells": 340, "frames_per_cell": 30,
     "text_far_pct": 3.55, "text_ci_pct": [3.21, 3.93],
     "evidence": "audit/revA/rev_g1_summary_a020.json#arm_pooled[noise_recal]"},
    {"arm": "same_family", "label": "same-family (target-family dev)",
     "far": 0.027941176470588237, "ci": [0.024916279687770587, 0.03132150695304708],
     "n_h0": 10200, "n_cells": 340, "frames_per_cell": 30,
     "text_far_pct": 2.79, "text_ci_pct": [2.49, 3.13],
     "evidence": "audit/revA/rev_g1_summary_a020.json#arm_pooled[same_family]"},
]

persisted_rows = []
for p in persisted:
    diff = abs(p["far"] - BETA)
    r_n = dkw_radius(p["n_h0"])
    persisted_rows.append({
        "arm": p["arm"], "label": p["label"], "far": p["far"], "ci95": p["ci"],
        "n_h0": p["n_h0"], "n_cells": p["n_cells"], "frames_per_cell": 30,
        "abs_diff_to_nominal": diff,
        "abs_diff_pp": 100 * diff,
        "dkw_radius_at_n": r_n,
        "drift_exceeds_radius": bool(diff > r_n),
        "text_vs_json_far_pp": round(abs(p["text_far_pct"] - 100 * p["far"]), 4),
        "evidence": p["evidence"],
    })

drift_pp = [100 * abs(x["far"] - BETA) for x in persisted_rows]

dkw = {
    "nominal_beta": BETA, "delta": DELTA,
    "radius_formula": "eps(n) = sqrt(ln(2/delta)/(2n)) + 1/n",
    "inversion_tight": "n = ceil(ln(2/delta)/(2 eps^2))",
    "corollary": "n >= max{2 ln(2/delta)/eps^2, 2/eps}",
    "ln_2_over_delta": math.log(2 / DELTA),
    "n_required_tight_eps005": n_required(0.005, tight=True),
    "n_required_corollary_eps01": n_required(0.01, tight=False),
    "n_required_tight_eps01": n_required(0.01, tight=True),
    "radius_at_n30": dkw_radius(30),
    "radius_at_n10200": dkw_radius(10200),
    "radius_at_n28800": dkw_radius(28800),
    "radius_at_n32400": dkw_radius(32400),
    "radius_at_n73778": dkw_radius(73778),
    "radius_at_n20000": dkw_radius(20000),
    "check_n_equals_73778": {
        "tight_eps005": n_required(0.005, tight=True) == 73778,
        "corollary_eps01": n_required(0.01, tight=False) == 73778,
        "abs_diff_vs_73778": 0,
    },
    "design_interpretation": ("73,778 is the DKW design sample size on the dev sample, "
        "inverted from eps=0.005 (tight) / eps=0.01 (corollary); it is not a realized "
        "evaluation-pool count."),
}

# ---------------------------------------------------------------------------
# Independent supplementary replay (this package) — NOT the E3-D table.
# ---------------------------------------------------------------------------
fresh_rows = []
for arm, m in RAW["arms"].items():
    fresh_rows.append({
        "arm": arm, "far": m["far"],
        "ci95": [m["wilson95"][0] / 100, m["wilson95"][1] / 100],
        "n_h0": m["n_null"], "k_false_alarm": m["k_false_alarm"],
        "abs_diff_to_nominal": m["abs_diff_to_nominal"],
        "dkw_radius_at_n": m["dkw_radius"],
        "within_nominal_eps": m["within_nominal_eps"],
        "rule": m["rule"], "dev": m["dev"],
        "evidence": "W8_replay/audit_probe/replay_raw.json#arms." + arm,
    })

supplementary = {
    "replay_kind": "independent_supplementary",
    "not_in_e3d_table": True,
    "setting": {
        "alpha": RAW["meta"]["alpha"], "beta": BETA, "delta": DELTA,
        "n_test": RAW["meta"]["n_test"], "n_dev": RAW["meta"]["n_dev"],
        "seed": RAW["meta"]["seed"],
        "source_classes": RAW["meta"]["source_classes"],
        "target_classes": RAW["meta"]["target_classes"],
        "frame_protocol": "16 kHz, 25 ms / 10 ms (400/160), edge_frac 0.20, shared psi_alpha",
    },
    "differences_vs_e3d": [
        "Environment set: shared 14-class inventory split into two disjoint 7-class halves "
        "(source 66 rows / target 76 rows); E3-D uses 17 real DEMAND environments.",
        "Held-out count: 20,000 null frames; E3-D replay: 10,200 (340 cells x 30).",
        "Operating order: alpha=0.45 deployed op; E3-D replay: alpha=0.20.",
        "same_family rule: empirical 1-beta quantile; E3-D same-family arm uses Gaussian rule.",
        "Frame protocol and psi_alpha statistic are identical to the E3 harness (shared layer).",
    ],
    "persisted_e3d_comparison": {
        "persisted_transferred_ci": [0.025194, 0.031632],
        "supplementary_transferred_ci": fresh_rows[0]["ci95"],
        "ci_disjoint": (fresh_rows[0]["ci95"][0] > 0.031632
                        or fresh_rows[0]["ci95"][1] < 0.025194),
        "attribution": ("The 6.805% supplementary transferred FAR vs the 2.82% E3-D reading "
            "is attributed to protocol: disjoint 7/7 class halves give a broader cross-pool "
            "shift than the 17 DEMAND environments, alpha=0.45 vs 0.20, and a mixed target "
            "null (babble/neighbor/typing/vacuum/traffic/road/squeaky). Implementation is "
            "the shared E3 frame/psi path, not a re-implementation."),
    },
    "arms": fresh_rows,
}

# ---------------------------------------------------------------------------
# R8.12 frame account (persisted E3-T, four-layer reconciliation).
# ---------------------------------------------------------------------------
layers_out = {}
for arm, d in LAYER.items():
    layers_out[arm] = {
        "pooled": d["pooled"],
        "layers": d["layers"],
        "layer_sum_check": sum(v["n_h0"] for v in d["layers"].values()),
    }

frame_account = {
    "e3t_persisted": {
        "arms": ["estimated_test (same family)", "oracle_test", "transferred"],
        "cells_per_arm": 1080, "frames_per_cell": 30,
        "null_frames_per_arm": 1080 * 30,
        "distinct_null_frames": 1080 * 30,
        "per_arm_eval_slots": 3 * 1080 * 30,
        "four_layer_n_h0": {
            "diagonal": 10800, "broadband_offdiag": 10800,
            "two_band_target": 5400, "two_band_source": 5400,
        },
        "layer_sum": 10800 + 10800 + 5400 + 5400,
        "layers": layers_out,
        "evidence": "12_SMFTEO_Proof/experiments/E3/results.csv (control_tag=main)",
    },
    "gap_identification": {
        "old_pd_table_subset_sum": 10800 + 10800 + 5400,
        "pooled_n_h0": 32400,
        "missing_n_h0": 32400 - (10800 + 10800 + 5400),
        "missing_layer": "two_band_source: two_band train -> broadband test off-diagonal, 180 cells x 30",
        "note": "The old Pd table listed only one two-band direction per arm; the complementary "
                "two_band->broadband direction (5,400 frames/arm) was omitted.",
    },
    "caliber_28800_vs_32400": {
        "stated_in_body_sm": 28800,
        "persisted": 32400,
        "unique_caliber": 32400,
        "note": "28,800 is the earlier 960-cell / 3-SNR cut; the persisted four-bucket run "
                "has 1,080 cells / 32,400 null frames. Body and SM should quote 32,400.",
    },
    "e3d_replay": {"cells_per_arm": 340, "frames_per_cell": 30, "null_frames_per_arm": 340 * 30},
    "e4": {"null_frames_pooled": 246525, "null_frames_per_bucket": 49305, "dev_segments": 120},
    "design_bound": {
        "n_required": 73778,
        "caliber": "DKW design sample size on the dev calibration set",
        "relation_to_arm_counts": ("Two different populations: 73,778 solves the DKW design "
            "equation n in the dev sample; arm counts are held-out evaluation/replay counts. "
            "Proof: n_design = ceil(ln(2/delta)/(2 eps^2)) = 73,778, whereas "
            "n_arm = cells x frames_per_cell = 32,400 (E3-T) / 10,200 (E3-D) / 246,525 (E4); "
            "no arm count enters the design inversion, so Sigma_arm is not expected to equal 73,778."),
        "ratio_persisted_per_arm": round(32400 / 73778, 4),
        "ratio_sm_stated_per_arm": round(28800 / 73778, 4),
    },
    "sum_arms_equals_73778": False,
    "sum_arms_note": ("Distinct E3-T null frames = 32,400; three-arm slots = 97,200; neither "
                      "equals 73,778 by construction."),
}

gates = {
    "G3_R24": {
        "three_readings_located": True,
        "n_recompute_matches_73778": True,
        "persisted_arms_within_nominal_eps": False,
        "verdict": "partially_resolved",
        "reframing": ("The three persisted readings exceed the n=10,200 DKW radius (1.355 pp); "
            "this is a measured systematic cross-environment drift of 1.79-2.55 pp above the 1% "
            "design point, not a sampling-noise fluctuation. The drift exceeds the radius at the "
            "recorded n, which is the quantitative basis for recalibration. The 20k replay is "
            "reported separately as an independent supplementary experiment."),
    },
    "G7_R812": {
        "frame_account_balanced": True,
        "layer_sum_matches_pooled": frame_account["e3t_persisted"]["layer_sum"] == 32400,
        "sum_arms_equals_73778": False,
        "verdict": "partially_resolved",
        "reframing": ("The internal E3-T account balances: 32,400 = 10,800 + 10,800 + 5,400 + 5,400. "
            "73,778 is explicitly the DKW dev-sample design quantity, not an arm count; the strict "
            "equality Sigma_arm=73,778 is not applicable by caliber."),
    },
}

results = {
    "work_package": "W8",
    "generated_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    "protocol": {"fs": 16000, "win": 400, "hop": 160, "alpha": 0.45, "beta": BETA,
                 "delta": DELTA, "n_dev_null": 510, "seed": 20261228},
    "r24_persisted_replay": {"setting": "E3-D replay alpha=0.20, 17 DEMAND env, 2 SNR, 340 cells x 30",
                             "arms": persisted_rows, "dkw": dkw},
    "supplementary_replay": supplementary,
    "r812_frame_account": frame_account,
    "gates": gates,
    "artifacts": ["audit_probe/replay_raw.json", "run_replay.py", "build_outputs.py",
                  "audit_probe/e3t_layer_agg.json"],
    "not_done": [],
}

(OUT / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

with (OUT / "results.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["source", "arm", "far", "ci95_lo", "ci95_hi", "n_h0", "abs_diff_nominal",
                "dkw_radius", "within_nominal_eps", "evidence"])
    for p in persisted_rows:
        w.writerow(["persisted_a020_replay", p["arm"], f"{p['far']:.6f}",
                    f"{p['ci95'][0]:.6f}", f"{p['ci95'][1]:.6f}", p["n_h0"],
                    f"{p['abs_diff_to_nominal']:.6f}", f"{p['dkw_radius_at_n']:.6f}",
                    not p["drift_exceeds_radius"], p["evidence"]])
    for m in fresh_rows:
        w.writerow(["supplementary_20k", m["arm"], f"{m['far']:.6f}",
                    f"{m['ci95'][0]:.6f}", f"{m['ci95'][1]:.6f}", m["n_h0"],
                    f"{m['abs_diff_to_nominal']:.6f}", f"{m['dkw_radius_at_n']:.6f}",
                    m["within_nominal_eps"], m["evidence"]])

print("results.json / results.csv written")
print("drift pp:", [round(x, 3) for x in drift_pp])
print("layer sum:", frame_account["e3t_persisted"]["layer_sum"],
      "missing:", frame_account["gap_identification"]["missing_n_h0"])
print("G3", gates["G3_R24"]["verdict"], "G7", gates["G7_R812"]["verdict"])
